"""Stage 2+ egress (Practice companion; origin GitPromo 51e3fed): reaches only allow-listed host:port pairs, never sees plaintext.

The Stage 2 API sits on an internal Docker network. This proxy is the one
container on both that network and an egress network. Two listeners:

- EGRESS_PORT (8888): HTTP CONNECT, for clients that honour a proxy.
- EGRESS_TLS_PORT (443): TLS passthrough for clients that ignore proxies
  (django-cfg's bounded chat model builds httpx with trust_env=False). The
  caller resolves openrouter.ai to this container; the proxy reads the SNI
  from the ClientHello, refuses any name not allow-listed for 443, and
  forwards the untouched bytes. The client still verifies the real certificate.
"""

from __future__ import annotations

import asyncio
import os
import sys

MAX_HEADER = 8192
CONNECT_TIMEOUT = 10.0


def parse_allow(raw: str) -> frozenset[tuple[str, int]]:
    pairs = set()
    for item in raw.split(","):
        item = item.strip().lower()
        if not item:
            continue
        host, sep, port = item.rpartition(":")
        if not sep or not host or not port.isdigit():
            raise ValueError(f"EGRESS_ALLOW entry must be host:port, got {item!r}")
        pairs.add((host, int(port)))
    if not pairs:
        raise ValueError("EGRESS_ALLOW is empty")
    return frozenset(pairs)


def decide(request_line: str, allow: frozenset[tuple[str, int]]) -> tuple[int, str | None, int | None]:
    """Return (status, host, port); status 200 means tunnel."""
    parts = request_line.split()
    if len(parts) != 3 or not parts[2].startswith("HTTP/1."):
        return 400, None, None
    method, target, _ = parts
    if method != "CONNECT":
        return 405, None, None
    host, sep, port = target.rpartition(":")
    if not sep or not port.isdigit() or not host:
        return 400, None, None
    host = host.strip("[]").lower().rstrip(".")
    pair = (host, int(port))
    if pair not in allow:
        return 403, host, int(port)
    return 200, host, int(port)


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.IncompleteReadError):
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


REASONS = {400: "Bad Request", 403: "Forbidden", 405: "Method Not Allowed", 502: "Bad Gateway"}


async def handle(reader, writer, allow) -> None:
    peer = writer.get_extra_info("peername")
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
    except (asyncio.LimitOverrunError, asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError):
        writer.close()
        return
    line = head.split(b"\r\n", 1)[0].decode("latin-1")
    status, host, port = decide(line, allow)
    if status == 200:
        try:
            up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(host, port), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            status = 502
    print(f"egress {status} {host}:{port} from={peer[0] if peer else '-'}", flush=True)
    if status != 200:
        writer.write(f"HTTP/1.1 {status} {REASONS[status]}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
        await writer.drain()
        writer.close()
        return
    writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
    await writer.drain()
    await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))


def sni_from_client_hello(record: bytes) -> str | None:
    """Server name from one complete TLS handshake record holding a ClientHello, else None."""
    try:
        if len(record) < 5 or record[0] != 0x16:
            return None
        end = 5 + int.from_bytes(record[3:5], "big")
        body = record[5:end]
        if len(record) < end or not body or body[0] != 0x01:
            return None
        hello_end = 4 + int.from_bytes(body[1:4], "big")
        if len(body) < hello_end:
            return None
        i = 4 + 2 + 32
        i += 1 + body[i]
        i += 2 + int.from_bytes(body[i:i + 2], "big")
        i += 1 + body[i]
        ext_end = i + 2 + int.from_bytes(body[i:i + 2], "big")
        i += 2
        if ext_end > hello_end:
            return None
        while i + 4 <= ext_end:
            ext_type = int.from_bytes(body[i:i + 2], "big")
            ext_len = int.from_bytes(body[i + 2:i + 4], "big")
            data = body[i + 4:i + 4 + ext_len]
            i += 4 + ext_len
            if ext_type != 0:
                continue
            j = 2
            while j + 3 <= len(data):
                name_type = data[j]
                name_len = int.from_bytes(data[j + 1:j + 3], "big")
                name = data[j + 3:j + 3 + name_len]
                j += 3 + name_len
                if name_type == 0 and len(name) == name_len:
                    return name.decode("ascii").lower().rstrip(".")
            return None
        return None
    except (IndexError, UnicodeDecodeError):
        return None


async def handle_tls(reader, writer, allow, port: int = 443) -> None:
    peer = writer.get_extra_info("peername")
    host, status = None, 400
    try:
        head = await asyncio.wait_for(reader.readexactly(5), timeout=10)
        length = int.from_bytes(head[3:5], "big")
        if head[0] == 0x16 and length <= 16384:
            record = head + await asyncio.wait_for(reader.readexactly(length), timeout=10)
            host = sni_from_client_hello(record)
            if host is not None:
                status = 200 if (host, port) in allow else 403
    except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError):
        status = 400
    if status == 200:
        try:
            up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(host, port), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            status = 502
    print(f"egress-tls {status} {host}:{port} from={peer[0] if peer else '-'}", flush=True)
    if status != 200:
        writer.close()
        return
    up_writer.write(record)
    await up_writer.drain()
    await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))


async def main() -> None:
    allow = parse_allow(os.environ.get("EGRESS_ALLOW", ""))  # required; empty refuses to start
    port = int(os.environ.get("EGRESS_PORT", "8888"))
    tls_port = int(os.environ.get("EGRESS_TLS_PORT", "443"))
    server = await asyncio.start_server(lambda r, w: handle(r, w, allow), "0.0.0.0", port, limit=MAX_HEADER)
    tls = await asyncio.start_server(lambda r, w: handle_tls(r, w, allow, 443), "0.0.0.0", tls_port)
    print(f"egress proxy on :{port} (CONNECT) and :{tls_port} (TLS SNI) allow={sorted(allow)}", flush=True)
    async with server, tls:
        await asyncio.gather(server.serve_forever(), tls.serve_forever())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
