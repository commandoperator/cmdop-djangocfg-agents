"""The Stage 2 egress proxy tunnels only allow-listed host:port pairs (no network needed)."""

import asyncio
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("egress_proxy", pathlib.Path(__file__).with_name("egress-proxy.py"))
proxy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy)

ALLOW = proxy.parse_allow("openrouter.ai:443")


class DecideTests(unittest.TestCase):
    def test_only_the_allowed_pair_tunnels(self):
        self.assertEqual(proxy.decide("CONNECT openrouter.ai:443 HTTP/1.1", ALLOW)[0], 200)
        self.assertEqual(proxy.decide("CONNECT OpenRouter.AI.:443 HTTP/1.1", ALLOW)[0], 200)
        for line in ("CONNECT openrouter.ai:80 HTTP/1.1", "CONNECT api.openai.com:443 HTTP/1.1",
                     "CONNECT evil.openrouter.ai:443 HTTP/1.1", "CONNECT openrouter.ai.evil.com:443 HTTP/1.1",
                     "CONNECT 104.18.2.115:443 HTTP/1.1", "CONNECT integration-db:5432 HTTP/1.1"):
            with self.subTest(line=line):
                self.assertEqual(proxy.decide(line, ALLOW)[0], 403)

    def test_plain_http_and_garbage_are_refused(self):
        self.assertEqual(proxy.decide("GET http://openrouter.ai/ HTTP/1.1", ALLOW)[0], 405)
        for line in ("", "CONNECT", "CONNECT openrouter.ai HTTP/1.1", "CONNECT openrouter.ai:443 SPDY/3", "CONNECT :443 HTTP/1.1"):
            with self.subTest(line=line):
                self.assertEqual(proxy.decide(line, ALLOW)[0], 400)

    def test_allow_list_must_be_explicit(self):
        for raw in ("", " , ", "openrouter.ai", "openrouter.ai:https"):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    proxy.parse_allow(raw)


def client_hello(server_name):
    import ssl
    ctx = ssl.create_default_context()
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = ctx.wrap_bio(incoming, outgoing, server_hostname=server_name)
    try:
        tls.do_handshake()
    except ssl.SSLWantReadError:
        pass
    return outgoing.read()


class SniTests(unittest.TestCase):
    def test_reads_the_real_client_hello_name(self):
        for name in ("openrouter.ai", "api.openai.com", "evil.openrouter.ai"):
            with self.subTest(name=name):
                self.assertEqual(proxy.sni_from_client_hello(client_hello(name)), name)

    def test_garbage_and_truncation_have_no_name(self):
        hello = client_hello("openrouter.ai")
        for data in (b"", b"GET / HTTP/1.1\r\n\r\n", hello[:20], hello[:-10], b"\x16\x03\x01\x00\x05hello"):
            with self.subTest(size=len(data)):
                self.assertIsNone(proxy.sni_from_client_hello(data))


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = await asyncio.start_server(lambda r, w: proxy.handle(r, w, ALLOW), "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def ask(self, payload: bytes) -> bytes:
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(payload)
        await writer.drain()
        data = await asyncio.wait_for(reader.read(200), 5)
        writer.close()
        return data

    async def test_denied_target_gets_403_without_dialing(self):
        dialed = []
        real = asyncio.open_connection

        async def spy(host, port, *a, **k):
            if port != self.port:
                dialed.append((host, port))
            return await real(host, port, *a, **k)

        proxy.asyncio.open_connection = spy
        try:
            data = await self.ask(b"CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n")
        finally:
            proxy.asyncio.open_connection = real
        self.assertTrue(data.startswith(b"HTTP/1.1 403"), data)
        self.assertEqual(dialed, [])

    async def test_tls_listener_drops_other_names_without_dialing(self):
        dialed = []
        real = asyncio.open_connection
        tls = await asyncio.start_server(lambda r, w: proxy.handle_tls(r, w, ALLOW, 443), "127.0.0.1", 0)
        tls_port = tls.sockets[0].getsockname()[1]

        async def spy(host, port, *a, **k):
            if port != tls_port:
                dialed.append((host, port))
            return await real(host, port, *a, **k)

        proxy.asyncio.open_connection = spy
        try:
            for payload in (client_hello("api.openai.com"), b"GET / HTTP/1.1\r\nHost: x\r\n\r\n"):
                reader, writer = await real("127.0.0.1", tls_port)
                writer.write(payload)
                await writer.drain()
                self.assertEqual(await asyncio.wait_for(reader.read(10), 5), b"")
                writer.close()
        finally:
            proxy.asyncio.open_connection = real
            tls.close()
            await tls.wait_closed()
        self.assertEqual(dialed, [])

    async def test_plain_get_gets_405(self):
        data = await self.ask(b"GET http://openrouter.ai/ HTTP/1.1\r\nHost: openrouter.ai\r\n\r\n")
        self.assertTrue(data.startswith(b"HTTP/1.1 405"), data)


if __name__ == "__main__":
    unittest.main()
