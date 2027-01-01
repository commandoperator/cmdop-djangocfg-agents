#!/usr/bin/env python3
"""host-window: one shared heavy-write window on a build host used by several projects.

Practice companion (host/build-host.md, "Shared build host: one heavy-write window").
Everything host-specific comes from a JSON config (--config, or $HOST_WINDOW_CONFIG):
  {"state_dir": ".../capacity", "queue": ".../QUEUE.md", "mail_root": ".../agents-mail",
   "coordinator": "<mailbox>", "floor": <bytes on the Docker filesystem>, "floor_reason": "...",
   "docker_fs": "/var", "data_fs": "/data", "light_max": <bytes>, "light_slots": 3,
   "priority_projects": ["<mailbox>", ...], "priority_wait_s": 1800}

What it does for a project's own phases (it adds no build logic):
  - light job (planned <= light_max): no queue grant, one of light_slots;
  - heavy job: an open queue line for the project (the coordinator's grant) + the one exclusive lock;
  - both: atomic admission on free - floor - other reservations (2x planned for light, 1x for heavy),
    2 s sampling of both filesystems, abort of the running phase (own process group) below the floor,
    rollback tags before the phases, receipt.json (0600), release mail to the next holder + coordinator;
  - priority: a heavy run of a priority project that finds the lock busy leaves a waiting mark; while a mark
    younger than priority_wait_s exists, no other project's heavy run takes the free lock (a running job
    is never interrupted). The priority project retries with flock -n as usual.

  host-window run --project <mailbox> [--next <mailbox>] --out <lab> --planned-bytes N [--heavy] \
      [--rollback src=dst ...] --phase name=command [...] [--image ref ...] [--write-image ref ...]
  host-window retire LIST     # only plan-retire-generated LIST + LIST.proposal.json; exact source SHA, plans, newest2, no containers; manual, no force/prune
  host-window plan-retire [--family project/name] --prefix <repo prefix> --plans <open plan dir> [--toolchain list] [--pin-coverage manifest.json] [--write list]
                              # no code-backed release pin proof => HOLD; RETIRE/--write need reviewed current source hashes
  host-window status          # heavy holder, reservations, headroom and queue
"""
import argparse, datetime, pathlib, fcntl, hashlib, json, os, re, shlex, signal, stat, subprocess, sys, tempfile, threading, time
from contextlib import contextmanager

CFG = {}
STATE = LOCK = QUEUE = MAIL = RESV = ADMIT = COORD = DOCKER_FS = DATA_FS = None
FLOOR = LIGHT_MAX = LIGHT_SLOTS = None
PRIORITY, PRIORITY_WAIT = (), 1800


def load_config(path):
    global CFG, STATE, LOCK, QUEUE, MAIL, RESV, ADMIT, COORD, DOCKER_FS, DATA_FS, FLOOR, LIGHT_MAX, LIGHT_SLOTS
    global PRIORITY, PRIORITY_WAIT
    path = path or os.environ.get("HOST_WINDOW_CONFIG")
    if not path:
        sys.exit("host-window: give --config or HOST_WINDOW_CONFIG (host JSON)")
    CFG = json.load(open(os.path.expanduser(path)))
    STATE = os.path.expanduser(CFG["state_dir"])
    LOCK = os.path.join(STATE, "heavy-write.lock")
    QUEUE = os.path.expanduser(CFG["queue"])
    MAIL = os.path.expanduser(CFG.get("mail_root", ""))
    RESV = os.path.join(STATE, "reservations")
    ADMIT = os.path.join(STATE, "admission.lock")
    COORD = CFG.get("coordinator", "")
    DOCKER_FS = CFG.get("docker_fs", "/var")
    DATA_FS = CFG.get("data_fs", DOCKER_FS)
    FLOOR = int(CFG["floor"])
    LIGHT_MAX = int(CFG.get("light_max", 15 * 1024 ** 3))
    LIGHT_SLOTS = int(CFG.get("light_slots", 3))
    PRIORITY = tuple(CFG.get("priority_projects", ()))
    PRIORITY_WAIT = int(CFG.get("priority_wait_s", 1800))


def waiting_dir():
    return os.path.join(STATE, "waiting")


def priority_waiters(except_project):
    """Priority projects that found the heavy lock busy less than PRIORITY_WAIT seconds ago."""
    out, d = [], waiting_dir()
    if not os.path.isdir(d):
        return out
    now = time.time()
    for f in os.listdir(d):
        name = f[:-5] if f.endswith(".wait") else None
        if not name or name == except_project or name not in PRIORITY:
            continue
        if now - os.path.getmtime(os.path.join(d, f)) < PRIORITY_WAIT:
            out.append(name)
    return sorted(out)


def mark_waiting(project, on):
    path = os.path.join(waiting_dir(), project + ".wait")
    if on:
        os.makedirs(waiting_dir(), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(utc() + "\n")
    elif os.path.exists(path):
        os.unlink(path)


EXIT_BUSY, EXIT_NO_GRANT, EXIT_FLOOR, EXIT_OUTPUT_IMAGE_BUSY, EXIT_FRESHNESS_HOLD = 75, 76, 3, 77, 78


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def reservations():
    out = []
    os.makedirs(RESV, exist_ok=True)
    for n in os.listdir(RESV):
        p = os.path.join(RESV, n)
        try:
            r = json.load(open(p))
        except (OSError, ValueError):
            continue
        if alive(int(r.get("pid", 0))):
            out.append(r)
        else:
            try:
                os.unlink(p)
            except OSError:
                pass
    return out


def still_reserved(r, free_now):
    """What a reservation still holds: planned minus what the job has already written since it started.

    Written = /var free at start minus free now (never below 0). A record without ``var_free_start`` (written by an
    older host-window, or before the job started) keeps its full planned figure. With two jobs running at once the
    drop is shared and each is credited all of it: an approximation that errs towards admitting, bounded by the floor.
    """
    planned = int(r.get("planned", 0))
    start = r.get("var_free_start")
    if start is None:
        return planned
    written = max(0, int(start) - int(free_now))
    return max(0, planned - written)


def measured_dip(project, label, last=3):
    """Largest of the last measured Docker-filesystem dips for this project and job label."""
    try:
        rows = [ln.rstrip("\n").split("\t") for ln in open(os.path.join(STATE, "dips.tsv"))]
    except OSError:
        return 0
    dips = [int(r[3]) for r in rows if len(r) == 4 and r[1] == project and r[2] == label]
    return max(dips[-last:]) if dips else 0


def utc(ts=None):
    return datetime.datetime.fromtimestamp(ts or time.time(), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def avail(path):
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


# Queue entries use UTC timestamps; the history is never treated as a fresh grant.
_QUEUE_ROW = re.compile(r"^(\s*\d+[a-z]?\.\s+)([a-z0-9-]+):\s*(\w+)(.*)$", re.I)
_QUEUE_ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?Z\Z")
_QUEUE_CLOCK = re.compile(r"\d{2}:\d{2}\Z")
_QUEUE_STALE_SEC = 12 * 60 * 60


@contextmanager
def queue_lock(queue, *, exclusive=False):
    """Lock a separate stable inode: replacing QUEUE.md cannot orphan the lock."""
    fd = os.open(str(queue) + ".lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o664)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _queue_timestamp(tail, day, previous_clock):
    """Explicit UTC or legacy HH:MM with day inferred from the dated queue header."""
    token_match = re.match(r"\s+(\S+)", tail)
    token = token_match.group(1) if token_match else ""
    if not (_QUEUE_ISO.fullmatch(token) or _QUEUE_CLOCK.fullmatch(token)):
        old = re.search(r"\b(?:queued|started|granted)\s+(\d{2}:\d{2})\b", tail, re.I)
        token = old.group(1) if old else ""
    if _QUEUE_ISO.fullmatch(token):
        try:
            value = datetime.datetime.fromisoformat(token.replace("Z", "+00:00"))
        except ValueError:
            return None, day, previous_clock
        return value, value.date(), value.hour * 60 + value.minute
    if _QUEUE_CLOCK.fullmatch(token):
        hour, minute = map(int, token.split(":"))
        if hour > 23 or minute > 59 or day is None:
            return None, day, previous_clock
        clock = hour * 60 + minute
        if previous_clock is not None and previous_clock - clock > 12 * 60:
            day += datetime.timedelta(days=1)
        value = datetime.datetime.combine(day, datetime.time(hour, minute, tzinfo=datetime.timezone.utc))
        return value, day, clock
    return None, day, previous_clock


def _queue_rows(text):
    """Keep row order, including previous-day legacy HH:MM records."""
    header = re.search(r"\bupdated\s+(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}(?::\d{2})?Z", text)
    try:
        day = datetime.date.fromisoformat(header.group(1)) if header else None
    except ValueError:
        day = None
    previous_clock = None
    for number, line in enumerate(text.splitlines(), start=1):
        match = _QUEUE_ROW.match(line)
        if not match:
            continue
        prefix, project, state, tail = match.groups()
        when, day, previous_clock = _queue_timestamp(tail, day, previous_clock)
        yield number, prefix, project, state.upper(), tail, when, line


def _queue_candidate(text, exclude=(), now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    skipped, first = [], None
    for number, _, project, state, _, when, _ in _queue_rows(text):
        if project in exclude or state not in ("QUEUED", "GRANTED"):
            continue
        age = None if when is None else (now - when).total_seconds()
        if age is None:
            skipped.append(f"line {number} {project}: no verifiable UTC queue timestamp")
        elif age > _QUEUE_STALE_SEC:
            skipped.append(f"line {number} {project}: stale, age {age / 3600:.1f}h > 12h")
        elif age < 0:
            skipped.append(f"line {number} {project}: future UTC queue timestamp")
        elif first is None:
            first = project
    return first, skipped


def next_in_queue(queue, exclude=(), *, now=None, skipped=None):
    """Only a fresh QUEUED/GRANTED row, never stale, completed or undated."""
    try:
        with queue_lock(queue):
            text = pathlib.Path(queue).read_text(encoding="utf-8")
    except OSError:
        return None
    project, ignored = _queue_candidate(text, exclude, now)
    if skipped is not None:
        skipped.extend(ignored)
    return project


class AmbiguousGrant(Exception):
    """More than one fresh GRANTED row for the project and no --grant to choose one."""


def granted(queue, project, item=None):
    """Only an exact, fresh GRANTED row authorizes a heavy job; QUEUED only schedules.

    One run consumes one grant. With several open grants for the project (stage A, then a
    release B) the run names its row (--grant 162); an unnamed run never takes one of them,
    or a second run of A would close B's grant (seen 2026-12-14).
    """
    try:
        with queue_lock(queue):
            text = pathlib.Path(queue).read_text(encoding="utf-8")
    except OSError:
        return None
    now = datetime.datetime.now(datetime.timezone.utc)
    open_rows = []
    for _, prefix, who, state, _, when, line in _queue_rows(text):
        # A QUEUED line is only a scheduling request, never a grant. The
        # host operator's exact GRANTED token is required to run heavy phases.
        if who != project or state != "GRANTED" or when is None:
            continue
        age = (now - when).total_seconds()
        if 0 <= age <= _QUEUE_STALE_SEC:
            open_rows.append((prefix.strip().rstrip("."), line.strip()))
    if item is not None:
        return next((line for number, line in open_rows if number == str(item)), None)
    if len(open_rows) > 1:
        raise AmbiguousGrant(", ".join(number for number, _ in open_rows))
    return open_rows[0][1] if open_rows else None


def close_queue_run(queue, *, project, original, rc, finished, receipt, digest, exclude=()):
    """Close only the originally admitted heavy grant under a stable queue lock.

    Preserve operator comments and the original leading time for midnight
    ordering. An edited/withdrawn grant is never overwritten by project name.
    """
    with queue_lock(queue, exclusive=True):
        path = pathlib.Path(queue)
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode):
            raise OSError("queue is not a regular file")
        # A group-writable root-owned queue may be readable to this user,
        # but replacing it would silently change its owner. Refuse instead.
        if st.st_uid != os.geteuid():
            raise OSError("queue owner differs from tool user; refusing replacement")
        before = path.read_bytes()
        content = before.decode("utf-8")
        lines = content.splitlines(keepends=True)
        hits = [i for i, line in enumerate(lines) if line.strip() == original]
        note = "queue state was changed; original grant not overwritten"
        if len(hits) == 1:
            i = hits[0]
            match = _QUEUE_ROW.match(lines[i].rstrip("\r\n"))
            if match is not None and match.group(2) == project and match.group(3).upper() == "GRANTED":
                prefix, _, previous, tail = match.groups()
                state = "DONE" if rc == 0 else "FAILED"
                ending = "\r\n" if lines[i].endswith("\r\n") else "\n" if lines[i].endswith("\n") else ""
                lines[i] = (f"{prefix}{project}: {state}{tail} "
                            f"[host-window finalized={finished} rc={rc} receipt={receipt} "
                            f"sha256={digest} was={previous.upper()}]" + ending)
                updated = "".join(lines).encode("utf-8")
                tmp = None
                try:
                    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="." + path.name + ".",
                                                     mode="wb", delete=False) as stream:
                        tmp = stream.name
                        os.fchmod(stream.fileno(), stat.S_IMODE(st.st_mode))
                        if os.fstat(stream.fileno()).st_gid != st.st_gid:
                            os.fchown(stream.fileno(), -1, st.st_gid)
                        stream.write(updated)
                        stream.flush()
                        os.fsync(stream.fileno())
                    current = path.lstat()
                    if (current.st_ino, current.st_mtime_ns, current.st_size) != (st.st_ino, st.st_mtime_ns, st.st_size):
                        note = "queue state was changed while closing; grant not overwritten"
                    else:
                        os.replace(tmp, path)
                        tmp = None
                        note = f"Queue close: {state} (rc={rc})"
                        content = updated.decode("utf-8")
                finally:
                    if tmp is not None:
                        os.unlink(tmp)
        elif len(hits) > 1:
            note = "queue state was changed; duplicate grant not overwritten"
        next_project, skipped = _queue_candidate(content, exclude)
        return note, next_project, skipped


class Sampler(threading.Thread):
    def __init__(self, floor, interval=2.0):
        super().__init__(daemon=True)
        self.floor, self.interval = floor, interval
        self.samples, self.stop_ev, self.breach = [], threading.Event(), None
        self.on_breach = None
        self.others = set()  # other writers (reservations) seen during the run

    def look_for_others(self):
        for r in reservations():
            if int(r.get("pid", 0)) != os.getpid():
                self.others.add(f"{r.get('project')}:{r.get('pid')}")

    def take(self):
        s = (time.time(), avail(DOCKER_FS), avail(DATA_FS))
        self.samples.append(s)
        if s[1] < self.floor and self.breach is None:
            self.breach = s
            if self.on_breach:
                self.on_breach(s)
        return s

    def run(self):
        n = 0
        while not self.stop_ev.is_set():
            self.take()
            if n % 5 == 0:
                self.look_for_others()
            n += 1
            self.stop_ev.wait(self.interval)

    def summary(self, idx):
        vals = [s[idx] for s in self.samples]
        return {"start": vals[0], "min": min(vals), "end": vals[-1]} if vals else {}


def image_id(ref):
    r = sh(["docker", "image", "inspect", ref, "--format", "{{.Id}}"])
    return r.stdout.strip() if r.returncode == 0 else None


_IMAGE_COMPONENT = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_IMAGE_TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")
_IMAGE_DIGEST = re.compile(r"^(?:sha256:|[a-z0-9./:_-]+@sha256:)[0-9a-f]{64}$")


def normalize_write_image(ref):
    """One canonical Docker mutable tag for host-wide file-lock identity.

    docker.io/library/foo:tag and foo:tag name the same mutable ref.
    A digest is immutable and cannot be a write claim. Reject ambiguous
    paths, extra separators, Unicode and shell characters.
    """
    if not isinstance(ref, str) or len(ref) > 250 or not ref or ref != ref.strip():
        raise ValueError("write-image must be one literal Docker image tag")
    if ("@" in ref or "://" in ref or "\\" in ref or any(ord(c) < 33 or ord(c) > 126 for c in ref)):
        raise ValueError("write-image cannot contain a digest, URL or shell characters")
    segments = ref.split("/")
    last = segments[-1]
    if ":" in last:
        repo, tag = last.rsplit(":", 1)
    else:
        repo, tag = last, "latest"
    if not _IMAGE_COMPONENT.fullmatch(repo) or not _IMAGE_TAG.fullmatch(tag):
        raise ValueError("write-image repository or tag is not a safe Docker name")
    for i, segment in enumerate(segments[:-1]):
        if i == 0 and ":" in segment:
            host, port = segment.rsplit(":", 1)
            if (not _IMAGE_COMPONENT.fullmatch(host) or not port.isascii() or not port.isdigit()
                    or not 0 < int(port) <= 65535 or str(int(port)) != port):
                raise ValueError("write-image registry host/port invalid")
        elif not _IMAGE_COMPONENT.fullmatch(segment):
            raise ValueError("write-image repository path invalid")
    # Docker Hub's historical index hostname and its public registry
    # spelling select the same mutable local Docker reference.
    if segments[0] == "index.docker.io":
        segments[0] = "docker.io"
    if len(segments) == 1:
        segments = ["docker.io", "library", repo]
    elif segments[0] == "docker.io" and len(segments) == 2:
        segments.insert(1, "library")
    elif "." not in segments[0] and ":" not in segments[0] and segments[0] != "localhost":
        segments.insert(0, "docker.io")
    return "/".join([*segments[:-1], segments[-1].split(":")[0]]) + ":" + tag


def image_write_claims(args):
    """Explicit phase outputs; rollback SRC and DST are also mutable refs."""
    refs = list(args.write_image)
    for entry in args.rollback:
        src, sep, dst = entry.partition("=")
        if not sep or not dst or not src:
            raise ValueError("rollback needs exact SRC=DST image refs")
        if not _IMAGE_DIGEST.fullmatch(src):
            refs.append(src)
        refs.append(dst)
    return sorted({normalize_write_image(ref) for ref in refs})


class OutputImageBusy(Exception):
    def __init__(self, image):
        self.image = image
        super().__init__(image)


def acquire_image_write_locks(images):
    """Nonblocking per-tag kernel locks; explicit stable host STATE namespace."""
    if not images:
        return []
    folder = os.path.join(os.path.expanduser(CFG["state_dir"]), "image-writers")
    os.makedirs(folder, mode=0o775, exist_ok=True)
    require_dir = os.lstat(folder)
    if not stat.S_ISDIR(require_dir.st_mode):
        raise ValueError("shared image writer lock folder must be a real directory")
    owned = []
    try:
        for image in images:
            key = hashlib.sha256(image.encode("ascii")).hexdigest()
            path = os.path.join(folder, key + ".lock")
            handle = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o664)
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                os.close(handle)
                raise OutputImageBusy(image) from exc
            except BaseException:
                os.close(handle)
                raise
            owned.append(handle)
        return owned
    except BaseException:
        release_image_write_locks(owned)
        raise


def release_image_write_locks(handles):
    # NEVER call LOCK_UN: all writers share the same open-file description.
    # We explicitly pass these descriptors to the running phase. If an
    # uncatchable SIGKILL takes out the host-window parent, the child still
    # owns the flock until it finishes; unlocking here would defeat that
    # protection even if a child is still writing.
    for handle in reversed(handles):
        os.close(handle)



# The coordinator owns this trust configuration and signing key. A project
# cannot substitute its own registry reader or self-approve a waiver.
_FRESHNESS_MAX_SECONDS = 60
_FRESHNESS_READER_TIMEOUT = 45
_SHA256 = re.compile(r"[a-f0-9]{64}")
_VERSION = re.compile(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}")


def freshness_require(condition, reason):
    if not condition:
        raise ValueError(reason)


def bounded_bytes(path, limit):
    p = pathlib.Path(path)
    freshness_require(p.is_absolute() and p.resolve() == p, "freshness input must be an absolute regular path")
    with os.fdopen(os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | os.O_NONBLOCK), "rb") as f:
        st = os.fstat(f.fileno())
        freshness_require(stat.S_ISREG(st.st_mode) and st.st_size <= limit, "invalid freshness file")
        raw = f.read(limit + 1)
    freshness_require(len(raw) <= limit, "oversized freshness file")
    return raw


def exact_hash(path, expected, limit=16 * 1024 * 1024):
    freshness_require(isinstance(expected, str) and _SHA256.fullmatch(expected), "missing exact freshness SHA-256")
    raw = bounded_bytes(path, limit)
    freshness_require(hashlib.sha256(raw).hexdigest() == expected, "freshness file SHA-256 changed")
    return raw


def freshness_time(value):
    freshness_require(isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z", value), "invalid freshness timestamp")
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def release_set(value):
    freshness_require(isinstance(value, dict) and "practice" in value and 1 < len(value) <= 64,
                      "missing reviewed release family coverage")
    for name, item in value.items():
        freshness_require(name in ("django-cfg", "practice") or re.fullmatch(r"@djangocfg/[a-z0-9-]+", name),
                          "unknown release family")
        freshness_require(isinstance(item, dict) and set(item) == {"version", "identity"}
                          and isinstance(item["version"], str) and _VERSION.fullmatch(item["version"])
                          and isinstance(item["identity"], str) and _SHA256.fullmatch(item["identity"]),
                          "invalid release identity")
    return value


def version_parts(value):
    return tuple(map(int, value.split(".")))


def freshness_command(argv, timeout=10, cwd=None):
    result = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=timeout, check=False)
    freshness_require(result.returncode == 0 and len(result.stdout) <= 1024 * 1024,
                      "freshness command failed or returned oversized output")
    return result.stdout


def review_phase_digest(phases):
    return hashlib.sha256(json.dumps(phases, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            freshness_require(key not in result, "duplicate freshness JSON key")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def consume_release_review(digest, project):
    # A signed exception admits one receiving attempt, not an unlimited
    # retry budget. Use the stable host namespace even with a custom lock.
    folder = pathlib.Path(CFG["state_dir"]).expanduser() / "release-reviews"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    freshness_require(folder.is_dir() and folder.resolve() == folder,
                      "invalid release review custody directory")
    try:
        fd = os.open(folder / (digest + ".used"),
                     os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except FileExistsError as exc:
        raise ValueError("signed release review already consumed") from exc
    with os.fdopen(fd, "w") as f:
        json.dump({"project": project, "review_sha256": digest, "consumed_at": utc()}, f)
        f.flush()
        os.fsync(f.fileno())


def reader_config_digest(cfg):
    return hashlib.sha256(json.dumps({"argv": cfg["reader_argv"], "files": cfg["reader_files"]},
                                     sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def rehearsal_command(review):
    scope = review["scope"]
    freshness_require(isinstance(scope, dict) and set(scope) == {"kind", "runner", "plan", "port"}
                      and scope["kind"] == "isolated_rehearsal",
                      "unknown rehearsal scope")
    port = scope["port"]
    freshness_require(type(port) is int and 1 <= port <= 65535, "invalid rehearsal listener port")
    runner, plan = scope["runner"], scope["plan"]
    for path in (runner, plan):
        reviewed_relative(path)
        freshness_require(str(pathlib.PurePosixPath(path)) == path and path != "."
                          and path in review["runner_files"], "unbound rehearsal runner or plan")
    freshness_require(runner != plan and not review["write_images"] and not review["rollback"],
                      "rehearsal requires distinct inputs and zero image writes")
    return ["/bin/sh", "./" + runner, "--plan", "./" + plan,
            "--listen", "https://127.0.0.1:" + str(port), "--postgres-storage", "tmpfs",
            "--synthetic-requests", "2"]


def retained_command(review):
    scope = review["scope"]
    fields = {"kind", "action", "runner", "plan", "network", "network_id", "volume", "volume_created_at"}
    if review["schema"] == 4:
        kind = "private_production_receiver"
        actions = ("provision-readback", "activate-receiver", "disable-binding")
        registry = "production_receivers"
        interpreter = ["/usr/bin/python3", "-I", "-B"]
        mode = "--production"
    else:
        kind = "retained_private_integration"
        actions = ("qualify-restart-readback", "disable-binding")
        registry = "retained_integrations"
        interpreter = ["/bin/sh"]
        mode = "--synthetic-only"
    freshness_require(isinstance(scope, dict) and set(scope) == fields
                      and scope["kind"] == kind and scope["action"] in actions
                      and review["write_images"] == [] and review["rollback"] == [],
                      "invalid retained runtime scope")
    config = CFG["release_freshness"]
    trust = config.get(registry, {}).get(review["project"])
    freshness_require(isinstance(trust, dict) and set(trust) == {
        "commit", "runner_sha256", "plan_sha256", "network", "network_id", "volume", "volume_created_at"},
        "retained runtime is not enrolled")
    freshness_require(review["commit"] == trust["commit"], "retained source differs from enrollment")
    for field in ("network", "network_id", "volume", "volume_created_at"):
        freshness_require(scope[field] == trust[field], "retained integration resource differs")
    for field in ("network", "volume"):
        freshness_require(re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,127}", scope[field]),
                          "invalid retained resource name")
    freshness_require(_SHA256.fullmatch(scope["network_id"]) and scope["runner"] != scope["plan"],
                      "invalid retained network or controller inputs")
    for field in ("runner", "plan"):
        path = reviewed_relative(scope[field])
        freshness_require(_SHA256.fullmatch(trust[field + "_sha256"])
                          and review["runner_files"].get(path) == trust[field + "_sha256"],
                          "retained controller or plan is not operator-approved")
    if review["schema"] == 4:
        for other in config.get("retained_integrations", {}).values():
            freshness_require(all(trust[k] != other[k] for k in ("network", "network_id", "volume")),
                              "production receiver overlaps an enrolled integration")
    return [*interpreter, "./" + scope["runner"], scope["action"], "--plan", "./" + scope["plan"],
            "--internal-network", scope["network_id"], "--retain-volume", scope["volume"],
            mode, "--no-published-ports"]


def private_web_rc_command(review):
    scope = review["scope"]
    fields = {"kind", "action", "runner", "plan", "port"}
    freshness_require(isinstance(scope, dict) and set(scope) == fields
                      and scope["kind"] == "private_web_rc"
                      and scope["action"] in ("provision-private", "stop-private")
                      and review["write_images"] == [] and review["rollback"] == [],
                      "invalid private Web RC scope")
    port = scope["port"]
    freshness_require(type(port) is int and 1024 <= port <= 65535,
                      "invalid private Web RC port")
    runner = reviewed_relative(scope["runner"])
    plan = reviewed_relative(scope["plan"])
    freshness_require(runner != plan and all(
        path != "." and str(pathlib.PurePosixPath(path)) == path for path in (runner, plan)),
        "invalid private Web RC controller paths")
    files = review["runner_files"]
    trust = CFG["release_freshness"].get("private_web_rcs", {}).get(review["project"])
    freshness_require(isinstance(trust, dict) and runner in files and plan in files
                      and trust == {"source": review["source"], "commit": review["commit"],
                                    "runner": runner, "runner_sha256": files[runner],
                                    "plan": plan, "plan_sha256": files[plan], "port": port},
                      "private Web RC controller, plan or port differs from enrollment")
    return ["/usr/bin/python3", "-I", "-B", "./" + runner, scope["action"], "--plan", "./" + plan,
            "--listen", f"127.0.0.1:{port}", "--synthetic-only", "--no-public-router"]


def public_web_rc_command(review):
    scope = review["scope"]
    freshness_require(isinstance(scope, dict) and set(scope) == {"kind", "action", "runner", "plan", "host"}
                      and scope["kind"] == "public_web_rc"
                      and scope["action"] in ("publish-web", "restore-private")
                      and review["write_images"] == [] and review["rollback"] == [],
                      "invalid public Web RC scope")
    host = scope["host"]
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    freshness_require(isinstance(host, str) and len(host) <= 253
                      and re.fullmatch(rf"(?:{label}\.)+[a-z][a-z0-9-]*[a-z0-9]", host)
                      and len(host.rsplit(".", 1)[1]) <= 63, "invalid public Web RC hostname")
    runner = reviewed_relative(scope["runner"])
    plan = reviewed_relative(scope["plan"])
    files = review["runner_files"]
    freshness_require(runner != plan and all(
        p != "." and str(pathlib.PurePosixPath(p)) == p and p in files for p in (runner, plan)),
        "invalid public Web RC controller paths")
    trust = CFG["release_freshness"].get("public_web_rcs", {}).get(review["project"])
    freshness_require(isinstance(trust, dict), "public Web RC is not enrolled")
    image = trust.get("web_image")
    images = review["images"]
    freshness_require(isinstance(image, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", image)
                      and isinstance(images, dict) and isinstance(images.get("current"), dict)
                      and image in images["current"].values()
                      and trust == {"source": review["source"], "commit": review["commit"],
                                    "runner": runner, "runner_sha256": files[runner],
                                    "plan": plan, "plan_sha256": files[plan], "host": host, "web_image": image},
                      "public Web RC differs from enrollment")
    return ["/usr/bin/python3", "-I", "-B", "./" + runner, scope["action"], "--plan", "./" + plan,
            "--host", host]


PRODUCTION_WEB_ENROLLMENT = {"source", "commit", "runner", "runner_sha256", "plan", "plan_sha256", "publish",
                             "host", "port", "images", "networks", "volume", "volume_created_at", "secret_dir"}
PRODUCTION_WEB_IMAGES = {"web", "django", "postgres", "cache"}
# What may stand beside them, never on the backend network: the guest page of a project's calls.
PRODUCTION_WEB_OPTIONAL_IMAGES = {"meet"}
PRODUCTION_WEB_NETWORKS = {"backend", "egress", "preview"}
# The internal network of the reply chat, enrolled only when the plan switches the chat on; the private Web stands on it too.
PRODUCTION_WEB_OPTIONAL_NETWORKS = {"chat"}
PRODUCTION_WEB_INTERNAL_NETWORKS = {"backend", "chat"}


def _public_host(host, what):
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    freshness_require(isinstance(host, str) and len(host) <= 253
                      and re.fullmatch(rf"(?:{label}\.)+[a-z][a-z0-9-]*[a-z0-9]", host)
                      and len(host.rsplit(".", 1)[1]) <= 63, f"invalid {what} hostname")
    return host


def production_web_trust(review):
    """The enrolled production Web of this project, shape-checked. publish is null until the host operator
    binds the recovery-checked publish plan: {"commit": <full sha>, "plan_sha256": <sha256>}."""
    trust = CFG["release_freshness"].get("production_webs", {}).get(review["project"])
    freshness_require(isinstance(trust, dict) and set(trust) == PRODUCTION_WEB_ENROLLMENT,
                      "production Web is not enrolled")
    freshness_require(type(trust["port"]) is int and 1024 <= trust["port"] <= 65535
                      and isinstance(trust["images"], dict)
                      and PRODUCTION_WEB_IMAGES <= set(trust["images"]) <= PRODUCTION_WEB_IMAGES | PRODUCTION_WEB_OPTIONAL_IMAGES
                      and all(isinstance(v, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", v)
                              for v in trust["images"].values())
                      # An optional image is told from the others by its ID alone, so it may share none.
                      and all(list(trust["images"].values()).count(trust["images"][r]) == 1
                              for r in PRODUCTION_WEB_OPTIONAL_IMAGES & set(trust["images"]))
                      and isinstance(trust["networks"], dict)
                      and PRODUCTION_WEB_NETWORKS <= set(trust["networks"]) <= PRODUCTION_WEB_NETWORKS | PRODUCTION_WEB_OPTIONAL_NETWORKS
                      and all(isinstance(n, dict) and set(n) == {"name", "id"}
                              and isinstance(n["name"], str) and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,127}", n["name"])
                              and isinstance(n["id"], str) and _SHA256.fullmatch(n["id"])
                              for n in trust["networks"].values())
                      and len({n["id"] for n in trust["networks"].values()}) == len(trust["networks"])
                      and isinstance(trust["volume"], str) and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,127}", trust["volume"])
                      and isinstance(trust["volume_created_at"], str) and trust["volume_created_at"]
                      and isinstance(trust["secret_dir"], str) and pathlib.PurePosixPath(trust["secret_dir"]).is_absolute()
                      and ".." not in pathlib.PurePosixPath(trust["secret_dir"]).parts
                      and isinstance(trust["commit"], str) and re.fullmatch(r"[a-f0-9]{40}", trust["commit"])
                      and _SHA256.fullmatch(str(trust["runner_sha256"])) and _SHA256.fullmatch(str(trust["plan_sha256"])),
                      "invalid production Web enrollment")
    publish = trust["publish"]
    freshness_require(publish is None or (isinstance(publish, dict) and set(publish) == {"commit", "plan_sha256"}
                                          and isinstance(publish["commit"], str)
                                          and re.fullmatch(r"[a-f0-9]{40}", publish["commit"])
                                          and _SHA256.fullmatch(str(publish["plan_sha256"]))),
                      "invalid production Web publish binding")
    _public_host(trust["host"], "production Web")
    return trust


def production_web_command(review):
    scope = review["scope"]
    freshness_require(isinstance(scope, dict) and set(scope) == {"kind", "action", "runner", "plan", "host"}
                      and scope["kind"] == "production_web"
                      and scope["action"] in ("provision-private", "publish-web", "unpublish-web")
                      and review["write_images"] == [] and review["rollback"] == [],
                      "invalid production Web scope")
    host = _public_host(scope["host"], "production Web")
    runner = reviewed_relative(scope["runner"])
    plan = reviewed_relative(scope["plan"])
    files = review["runner_files"]
    freshness_require(runner != plan and all(
        p != "." and str(pathlib.PurePosixPath(p)) == p and p in files for p in (runner, plan)),
        "invalid production Web controller paths")
    trust = production_web_trust(review)
    if scope["action"] == "publish-web":
        # The recovery record is bound into a new plan, so a publish runs on the operator's publish binding.
        freshness_require(trust["publish"] is not None, "production Web publish has no recovery-bound plan")
        commit, plan_sha = trust["publish"]["commit"], trust["publish"]["plan_sha256"]
    else:
        commit, plan_sha = trust["commit"], trust["plan_sha256"]
    freshness_require(trust["source"] == review["source"] and commit == review["commit"]
                      and trust["runner"] == runner and trust["runner_sha256"] == files[runner]
                      and trust["plan"] == plan and plan_sha == files[plan] and trust["host"] == host,
                      "production Web source, controller, plan or host differs from enrollment")
    images = review["images"]
    freshness_require(isinstance(images, dict) and isinstance(images.get("current"), dict)
                      and set(trust["images"].values()) <= set(images["current"].values()),
                      "production Web images are not all in the signed current images")
    return ["/usr/bin/python3", "-I", "-B", "./" + runner, scope["action"], "--plan", "./" + plan,
            "--host", host]


def _docker_json(*args):
    rows = strict_json(freshness_command(["docker", *args]))
    freshness_require(isinstance(rows, list), "unexpected Docker inventory")
    return rows


def production_web_backend(trust):
    """{container id: image} of every container on the enrolled backend network, the Web excluded.
    Refuses when an optional image stands there: it is open to guests and has no business next to the database."""
    outside = {trust["images"][r]: r for r in PRODUCTION_WEB_OPTIONAL_IMAGES & set(trust["images"])}
    name = trust["networks"]["backend"]["name"]
    rows = _docker_json("network", "inspect", name)
    freshness_require(len(rows) == 1 and rows[0]["Id"] == trust["networks"]["backend"]["id"],
                      "production Web backend network differs")
    found = {}
    for cid in sorted((rows[0].get("Containers") or {})):
        c = _docker_json("container", "inspect", cid)
        freshness_require(len(c) == 1, "incomplete production Web container inventory")
        freshness_require(c[0]["Image"] not in outside,
                          f"production Web {outside.get(c[0]['Image'])} image is on the backend network")
        if c[0]["Image"] != trust["images"]["web"]:
            found[c[0]["Id"]] = c[0]["Image"]
    return found


def production_web_web_private(trust):
    """True when every running Web container of the enrolled image sits only on the backend, preview and enrolled chat networks."""
    allowed = {trust["networks"][r]["id"] for r in ("backend", "preview", "chat") if r in trust["networks"]}
    rows = _docker_json("network", "inspect", trust["networks"]["backend"]["name"])
    freshness_require(len(rows) == 1, "production Web backend network missing")
    seen = False
    for cid in sorted((rows[0].get("Containers") or {})):
        c = _docker_json("container", "inspect", cid)[0]
        if c["Image"] != trust["images"]["web"]:
            continue
        seen = True
        nets = {n.get("NetworkID") for n in (c["NetworkSettings"].get("Networks") or {}).values()}
        if not nets <= allowed:
            return False
    return seen


def verify_production_web(review):
    """Host-side admission of an enrolled production Web: resources, plan content, secrets, recovery record."""
    trust = production_web_trust(review)
    scope = review["scope"]
    for role, net in trust["networks"].items():
        rows = _docker_json("network", "inspect", net["name"])
        freshness_require(len(rows) == 1 and rows[0]["Name"] == net["name"] and rows[0]["Id"] == net["id"]
                          and rows[0]["Driver"] == "bridge" and rows[0]["Scope"] == "local"
                          and rows[0]["Internal"] is (role in PRODUCTION_WEB_INTERNAL_NETWORKS),
                          f"production Web {role} network differs")
    vols = _docker_json("volume", "inspect", trust["volume"])
    freshness_require(len(vols) == 1 and vols[0]["Name"] == trust["volume"]
                      and vols[0]["CreatedAt"] == trust["volume_created_at"]
                      and vols[0]["Driver"] == "local" and vols[0]["Options"] in (None, {}),
                      "production Web database volume differs")
    users = freshness_command(["docker", "ps", "-aq", "--no-trunc", "--filter",
                               "volume=" + trust["volume"]]).decode().split()
    for cid in users:
        c = _docker_json("container", "inspect", cid)
        nets = {n.get("NetworkID") for n in (c[0]["NetworkSettings"].get("Networks") or {}).values()} if len(c) == 1 else set()
        freshness_require(trust["networks"]["backend"]["id"] in nets,
                          "foreign consumer of the production Web volume")
    root = pathlib.Path(review["source"])
    plan = strict_json(bounded_bytes(root / scope["plan"], 256 * 1024))
    freshness_require(isinstance(plan, dict) and plan.get("images") == trust["images"]
                      and plan.get("networks") == {r: trust["networks"][r]["id"] for r in sorted(PRODUCTION_WEB_NETWORKS)}
                      and plan.get("volume_created_at") == trust["volume_created_at"]
                      and plan.get("secret_dir") == trust["secret_dir"],
                      "production Web plan differs from enrollment")
    chat = plan.get("chat", {"enabled": False})
    enrolled_chat = trust["networks"].get("chat")
    freshness_require(isinstance(chat, dict)
                      and chat.get("enabled") is (enrolled_chat is not None)
                      and (chat.get("network_id") == enrolled_chat["id"] if enrolled_chat else "network_id" not in chat),
                      "production Web chat network differs from enrollment")
    names = plan.get("secret_files")
    freshness_require(isinstance(names, list) and names and len(names) == len(set(names))
                      and all(isinstance(n, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", n) for n in names),
                      "production Web plan lists no valid secret file names")
    uid = os.geteuid()
    folder = os.lstat(trust["secret_dir"])
    freshness_require(stat.S_ISDIR(folder.st_mode) and stat.S_IMODE(folder.st_mode) == 0o700
                      and folder.st_uid == uid, "production Web secret folder is not a 0700 folder of the runner")
    for name in names:
        # Metadata only: a secret value is never opened, read or logged.
        try:
            f = os.lstat(os.path.join(trust["secret_dir"], name))
        except FileNotFoundError:
            freshness_require(False, f"production Web secret file missing: {name}")
        freshness_require(stat.S_ISREG(f.st_mode) and stat.S_IMODE(f.st_mode) == 0o600
                          and f.st_uid == uid and f.st_size > 0,
                          f"production Web secret file is not a non-empty 0600 file of the runner: {name}")
    if scope["action"] == "publish-web":
        recovery = plan.get("recovery_file")
        freshness_require(isinstance(recovery, str) and pathlib.PurePosixPath(recovery).is_absolute()
                          and isinstance(plan.get("recovery_sha256"), str)
                          and _SHA256.fullmatch(plan["recovery_sha256"]),
                          "production Web publish plan carries no recovery record")
        raw = exact_hash(recovery, plan["recovery_sha256"], 1024 * 1024)
        record = strict_json(raw)
        freshness_require(isinstance(record, dict) and record.get("result") == "PASS"
                          and isinstance(record.get("project"), str) and record["project"]
                          and record.get("volume_created_at") == trust["volume_created_at"]
                          and record.get("images") == trust["images"],
                          "production Web recovery record does not pass for this target")
    else:
        freshness_require("recovery_file" not in plan and "recovery_sha256" not in plan,
                          "a recovery-bound plan is for publish-web only")


RUNTIME_COMMANDS = {2: rehearsal_command, 3: retained_command, 4: retained_command,
                    5: private_web_rc_command, 6: public_web_rc_command, 7: production_web_command}


def verify_retained_resources(scope):
    def inspect(kind, name):
        raw = freshness_command(["docker", kind, "inspect", name])
        rows = strict_json(raw)
        freshness_require(isinstance(rows, list) and len(rows) == 1 and rows[0]["Name"] == name,
                          "incomplete retained resource inventory")
        return rows[0]
    network = inspect("network", scope["network"])
    freshness_require(network["Id"] == scope["network_id"] and network["Driver"] == "bridge"
                      and network["Scope"] == "local" and network["Internal"] is True,
                      "retained network differs or allows external traffic")
    volume = inspect("volume", scope["volume"])
    freshness_require(isinstance(scope["volume_created_at"], str) and scope["volume_created_at"]
                      and volume["CreatedAt"] == scope["volume_created_at"]
                      and volume["Driver"] == "local" and volume["Scope"] == "local"
                      and volume["Options"] in (None, {}), "retained database volume differs")


def verified_release_review(a, phases, now=None):
    """Load one signed source-bound build-only admission. No phase has run."""
    cfg = CFG.get("release_freshness")
    freshness_require(isinstance(cfg, dict), "host release freshness trust is not configured")
    freshness_require(a.release_review and a.release_signature, "signed release review is required")
    raw = bounded_bytes(a.release_review, 256 * 1024)
    signature = bounded_bytes(a.release_signature, 16 * 1024)
    key = exact_hash(cfg["public_key"], cfg["public_key_sha256"], 32 * 1024)
    with tempfile.TemporaryDirectory(prefix="host-window-review-") as tmp:
        folder = pathlib.Path(tmp)
        for name, data in (("review", raw), ("signature", signature), ("key", key)):
            (folder / name).write_bytes(data)
        freshness_command(["/usr/bin/openssl", "dgst", "-sha256", "-verify", str(folder / "key"),
                           "-signature", str(folder / "signature"), str(folder / "review")])
    review = strict_json(raw)
    required = {"schema", "project", "source", "commit", "python_dir", "frontend_dir", "locks",
                "runner_files", "phase_sha256", "images", "pinned", "issued_at", "expires_at",
                "build_only", "waiver", "reader_sha256", "write_images", "rollback"}
    freshness_require(isinstance(review, dict) and type(review.get("schema")) is int,
                      "invalid release review schema")
    if review["schema"] in RUNTIME_COMMANDS:
        required = (required - {"build_only"}) | {"scope"}
        freshness_require(set(review) == required and
                          phases == [(review["scope"]["kind"], shlex.join(
                              RUNTIME_COMMANDS[review["schema"]](review)))],
                          "runtime scope requires its exact reviewed command")
    else:
        freshness_require(review["schema"] == 1 and set(review) == required
                          and review["build_only"] is True, "invalid build-only review")
    freshness_require(review["project"] == a.project
                      and review["phase_sha256"] == review_phase_digest(phases)
                      and review["write_images"] == image_write_claims(a)
                      and review["rollback"] == a.rollback
                      and review["reader_sha256"] == reader_config_digest(cfg),
                      "release review scope, phase list, write claims or reader differs")
    now = time.time() if now is None else now
    issued, expires = freshness_time(review["issued_at"]), freshness_time(review["expires_at"])
    freshness_require(issued <= now < expires and 0 < expires - issued <= 1800,
                      "release review is expired, future-dated or too broad")
    pins = release_set(review["pinned"])
    freshness_require(bool(review["python_dir"]) == ("django-cfg" in pins)
                      and bool(review["frontend_dir"]) == any(k.startswith("@djangocfg/") for k in pins),
                      "configured source directories do not cover reviewed release families")
    waiver = review["waiver"]
    if waiver is not None:
        freshness_require(isinstance(waiver, dict) and set(waiver) == {"impact", "reason", "latest"}
                          and waiver["impact"] == "unrelated" and isinstance(waiver["reason"], str)
                          and 0 < len(waiver["reason"].strip()) <= 1000
                          and expires - issued <= 900, "waiver is not narrow, unrelated and short-lived")
        release_set(waiver["latest"])
    return review, hashlib.sha256(raw).hexdigest()


def reviewed_relative(value, allow_empty=False):
    freshness_require(isinstance(value, str) and (allow_empty or value)
                      and not pathlib.PurePosixPath(value).is_absolute()
                      and ".." not in pathlib.PurePosixPath(value).parts
                      and not any(ord(c) < 32 for c in value), "invalid reviewed source path")
    return value


def verify_review_inputs(review):
    root = pathlib.Path(review["source"])
    freshness_require(root.is_absolute() and root.resolve() == root and root.is_dir(),
                      "reviewed source must be a real absolute checkout")
    freshness_require(isinstance(review["commit"], str) and re.fullmatch(r"[a-f0-9]{40}", review["commit"]),
                      "reviewed source commit missing")
    def git(*args):
        return freshness_command(["git", "--literal-pathspecs", "-C", str(root), *args]).decode().strip()
    freshness_require(git("rev-parse", "--show-toplevel") == str(root)
                      and git("rev-parse", "HEAD") == review["commit"]
                      and not git("status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none"), "reviewed checkout drifted or dirty")
    py = reviewed_relative(review["python_dir"], allow_empty=True)
    fe = reviewed_relative(review["frontend_dir"], allow_empty=True)
    required_locks = {"@workflow/practice.lock"}
    if py:
        required_locks.add(str(pathlib.PurePosixPath(py) / "uv.lock"))
    if fe:
        required_locks.add(str(pathlib.PurePosixPath(fe) / "pnpm-lock.yaml"))
    freshness_require(isinstance(review["locks"], dict) and set(review["locks"]) == required_locks,
                      "review must bind the exact configured frozen locks")
    freshness_require(isinstance(review["runner_files"], dict) and review["runner_files"],
                      "review must bind executable source inputs")
    freshness_require(not set(review["locks"]) & set(review["runner_files"]),
                      "lock and runner file coverage overlaps")
    for relative, digest in {**review["locks"], **review["runner_files"]}.items():
        reviewed_relative(relative)
        git("ls-files", "--error-unmatch", "--", relative)
        exact_hash(root / relative, digest)
    if review["schema"] in (3, 4):
        verify_retained_resources(review["scope"])
    if review["schema"] == 7:
        verify_production_web(review)
    images = review["images"]
    freshness_require(isinstance(images, dict) and set(images) == {"runner", "current", "previous"},
                      "runner/current/previous image identities required")
    for role in images.values():
        freshness_require(isinstance(role, dict) and role and len(role) <= 16, "empty or excessive image role")
        for ref, expected in role.items():
            freshness_require(isinstance(ref, str) and ref and not ref.startswith("-") and len(ref) <= 250
                              and isinstance(expected, str) and re.fullmatch(r"sha256:[a-f0-9]{64}", expected),
                              "invalid reviewed image identity")
            actual = freshness_command(["docker", "image", "inspect", "--format", "{{.Id}}", ref]).decode().strip()
            freshness_require(actual == expected, "reviewed runner/current/previous image drift")


def read_release_marker(review):
    cfg = CFG["release_freshness"]
    pins = cfg["reader_files"]
    argv = cfg["reader_argv"]
    freshness_require(isinstance(pins, dict) and pins and isinstance(argv, list) and argv
                      and all(isinstance(x, str) and x and "\0" not in x for x in argv)
                      and pathlib.Path(argv[0]).is_absolute(), "invalid trusted release reader")
    for path, digest in pins.items():
        exact_hash(path, digest)
    # A coordinator-configured argv, never a project-supplied shell command.
    # It must execute the pinned official reader with bounded network access.
    raw = freshness_command([*argv, "--project", review["source"], "--py-dir", review["python_dir"],
                             "--fe-dir", review["frontend_dir"]], timeout=_FRESHNESS_READER_TIMEOUT)
    for path, digest in pins.items():
        exact_hash(path, digest)
    return strict_json(raw)


def freshness_verdict(review, marker, now=None, initial=None):
    now = time.time() if now is None else now
    freshness_require(isinstance(marker, dict) and set(marker) == {"schema", "started_at", "observed_at", "pinned", "latest"}
                      and marker["schema"] == 1, "unknown release marker schema")
    start, end = freshness_time(marker["started_at"]), freshness_time(marker["observed_at"])
    freshness_require(start <= end <= now + 5 and now - start <= _FRESHNESS_MAX_SECONDS
                      and end - start <= _FRESHNESS_READER_TIMEOUT, "stale, future or incomplete release marker")
    pinned, latest = release_set(marker["pinned"]), release_set(marker["latest"])
    freshness_require(pinned == review["pinned"] and set(latest) == set(pinned), "frozen release identities or family coverage changed")
    changes = sorted(name for name in pinned if pinned[name] != latest[name])
    for name in changes:
        freshness_require(version_parts(latest[name]["version"]) > version_parts(pinned[name]["version"]),
                          "registry identity changed without a newer release, or regressed")
    if initial is not None:
        freshness_require(latest == initial["latest"], "publication changed during the immutable transaction")
    if not changes:
        return {"decision": "EQUAL", "changed": []}
    waiver = review["waiver"]
    freshness_require(waiver is not None and waiver["latest"] == latest and now < freshness_time(review["expires_at"]),
                      "new release requires owner impact review before writer or promotion")
    return {"decision": "REVIEWED_UNRELATED", "changed": changes}


def run_freshness_check(review, evidence, initial=None, *, before_writer=False):
    verify_review_inputs(review)
    marker = read_release_marker(review)
    evidence["marker"] = marker
    verify_review_inputs(review)
    if before_writer:
        freshness_require(time.time() < freshness_time(review["expires_at"]), "release review expired before writer")
    evidence.update(freshness_verdict(review, marker, initial=initial))
    return evidence


def cmd_run(a):
    global RESV, STATE
    STATE = os.path.dirname(os.path.abspath(a.lock))
    RESV = os.path.join(STATE, "reservations")
    try:
        write_images = image_write_claims(a)
    except ValueError as exc:
        print(f"host-window: {exc}", file=sys.stderr)
        return 2
    phases = []
    for p in a.phase:
        name, _, cmd = p.partition("=")
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name.strip()) or not cmd.strip():
            print("host-window: bad --phase (use name=command)", file=sys.stderr)
            return 2
        phases.append((name.strip(), cmd.strip()))
    if len({name for name, _ in phases}) != len(phases):
        print("host-window: duplicate phase names", file=sys.stderr)
        return 2
    freshness_config = CFG.get("release_freshness") or {}
    freshness_requested = bool(a.release_review or a.release_signature
                               or a.project in freshness_config.get("required_projects", ()))
    if freshness_requested and not phases:
        print("host-window: release freshness requires a nonempty reviewed phase list", file=sys.stderr)
        return EXIT_FRESHNESS_HOLD
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    # Phases inherit the caller's umask (a stage checkout may need group modes); only our own
    # logs, samples and receipt are private (0600 via os.open below).
    caller_umask = os.umask(0o077)
    os.umask(caller_umask)
    declared = a.planned_bytes
    learned = measured_dip(a.project, a.label)
    if declared > 0 and learned > declared:
        a.planned_bytes = int(learned * 1.1)
        print(f"host-window: {a.project}/{a.label} measured a {learned} B dip before; planning {a.planned_bytes} B "
              f"instead of the declared {declared} B", file=sys.stderr)
    light = (not a.heavy) and 0 < a.planned_bytes <= LIGHT_MAX
    if not a.heavy and a.planned_bytes <= 0:
        print("host-window: give --planned-bytes (light if <= 15 GiB) or --heavy", file=sys.stderr)
        return 2
    try:
        line = "light (no queue grant needed)" if light else granted(a.queue, a.project, a.grant)
    except AmbiguousGrant as many:
        print(f"host-window: '{a.project}' has several open grants ({many}) in {a.queue}; "
              f"name this run's row with --grant <number>", file=sys.stderr)
        return EXIT_NO_GRANT
    if not line:
        print(f"host-window: no open grant for '{a.project}' in {a.queue}; ask the coordinator", file=sys.stderr)
        return EXIT_NO_GRANT
    # Admission is atomic: check the shared budget and register under one short lock.
    os.makedirs(RESV, exist_ok=True)
    afd = os.open(a.admit or os.path.join(STATE, "admission.lock"), os.O_RDWR | os.O_CREAT, 0o664)
    fcntl.flock(afd, fcntl.LOCK_EX)
    fd = None
    output_lock_fds = []
    try:
        if light:
            for i in range(1, LIGHT_SLOTS + 1):
                cand = os.open(os.path.join(os.path.dirname(a.lock), f"light-{i}.lock"), os.O_RDWR | os.O_CREAT, 0o664)
                try:
                    fcntl.flock(cand, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fd = cand
                    break
                except BlockingIOError:
                    os.close(cand)
            if fd is None:
                print(f"host-window: all {LIGHT_SLOTS} light slots busy; retry later", file=sys.stderr)
                return EXIT_BUSY
        else:
            ahead = [] if a.project in PRIORITY else priority_waiters(a.project)
            if ahead:
                print(f"host-window: priority project(s) waiting for the heavy lock: {', '.join(ahead)}; "
                      "retry after they run", file=sys.stderr)
                return EXIT_BUSY
            fd = os.open(a.lock, os.O_RDWR | os.O_CREAT, 0o664)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if a.project in PRIORITY:
                    mark_waiting(a.project, True)
                    print("host-window: heavy-write lock busy; priority wait recorded, other projects hold back",
                          file=sys.stderr)
                else:
                    print("host-window: heavy-write lock busy", file=sys.stderr)
                return EXIT_BUSY
            mark_waiting(a.project, False)
            # The grant might have been withdrawn while this process was
            # trying for the lock. Check the same exact row again before use.
            try:
                still = granted(a.queue, a.project, a.grant)
            except AmbiguousGrant:
                still = None
            if still != line:
                print("host-window: original heavy grant changed before admission; no phase started",
                      file=sys.stderr)
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
                return EXIT_NO_GRANT
        # An ordinary --image is read-only receipt metadata. Output
        # ownership requires --write-image; rollback src/dst are claimed
        # automatically as they can be retagged or inspected mid-write.
        try:
            output_lock_fds = acquire_image_write_locks(write_images)
        except OutputImageBusy as exc:
            owner = next((r.get("project") for r in reservations()
                          if exc.image in r.get("write_images", ())), None)
            print(json.dumps({"result": "OUTPUT_IMAGE_BUSY", "image": exc.image,
                              "owner_project": owner, "project": a.project,
                              "phase_started": False}))
            if fd is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
                fd = None
            return EXIT_OUTPUT_IMAGE_BUSY
        res = reservations()
        free_now = avail(DOCKER_FS)
        others = sum(still_reserved(r, free_now) for r in res)
        if light and not any(r.get("class") == "heavy" for r in res):
            # A legacy slot script may hold the heavy lock without a reservation: assume 25 GiB for it.
            probe = os.open(a.lock, os.O_RDWR | os.O_CREAT, 0o664)
            try:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(probe, fcntl.LOCK_UN)
            except BlockingIOError:
                others += 25 * 1024 ** 3
            finally:
                os.close(probe)
        head = free_now - a.floor - others
        need = a.planned_bytes * (2 if light else 1)
        if head < need:
            print(f"host-window: /var headroom {head} B (free - floor - reserved {others}) < needed {need} B; wait",
                  file=sys.stderr)
            fcntl.flock(fd, fcntl.LOCK_UN)
            release_image_write_locks(output_lock_fds)
            output_lock_fds = []
            return EXIT_FLOOR
        resv_path = os.path.join(RESV, f"{a.project}-{os.getpid()}.json")
        with open(resv_path, "w") as reservation_file:
            json.dump({"project": a.project, "pid": os.getpid(), "planned": a.planned_bytes,
                       "write_images": write_images, "class": "light" if light else "heavy",
                       "start": utc(), "var_free_start": avail(DOCKER_FS)}, reservation_file)
    finally:
        fcntl.flock(afd, fcntl.LOCK_UN)
        os.close(afd)
    rec = {"tool": "host-window", "label": a.label, "declared_bytes": declared, "class": "light" if light else "heavy", "reserved_by_others": others,
           "project": a.project, "grant": line, "out": out,
           "write_images": write_images,
           "floor_var": a.floor, "planned_bytes": a.planned_bytes, "start": utc(),
           "phases": [], "rollback": [], "images": {}, "result": None}
    current = {"proc": None}
    sampler = Sampler(a.floor)
    interrupted = {"signal": None}

    def breach(s):
        p = current["proc"]
        if p and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    def signal_stop(signum, _frame):
        # Keep the writer's tag locks until the child process group has
        # stopped AND its failed/aborted receipt has been written. Simply
        # allowing SIGTERM to exit would release flock while a spawned
        # docker build keeps writing the very same mutable image tag.
        interrupted["signal"] = signum
        breach(None)

    previous_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    for sig in previous_handlers:
        signal.signal(sig, signal_stop)
    sampler.on_breach = breach
    first = sampler.take()
    rc = 0
    if first[1] - a.planned_bytes < a.floor:
        rec["result"] = f"PREFLIGHT_BELOW_FLOOR /var {first[1]} - planned {a.planned_bytes} < {a.floor}"
        rc = EXIT_FLOOR
    else:
        sampler.start()
        review = initial = reviewed_argv = None
        if freshness_requested:
            rec["freshness"] = {"before": None, "after": None}
            try:
                review, review_sha = verified_release_review(a, phases)
                if review["schema"] in RUNTIME_COMMANDS:
                    reviewed_argv = RUNTIME_COMMANDS[review["schema"]](review)
                    rec["freshness"]["scope"] = review["scope"]
                rec["freshness"]["review_sha256"] = review_sha
                rec["freshness"]["before"] = {}
                initial = run_freshness_check(review, rec["freshness"]["before"], before_writer=True)
                if interrupted["signal"] is None and not sampler.breach:
                    consume_release_review(review_sha, a.project)
                    rec["freshness"]["review_consumed"] = True
                rec["freshness"]["promotion"] = "PENDING"
            except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
                rec["freshness"]["promotion"] = "HOLD"
                rec["result"] = "FRESHNESS_HOLD before writer: " + str(exc)[:240]
                rc = EXIT_FRESHNESS_HOLD
        for spec in a.rollback:
            if rc or sampler.breach:
                break
            if interrupted["signal"] is not None:
                break
            src, _, dst = spec.partition("=")
            sid = image_id(src)
            if not sid:
                rec["rollback"].append({"src": src, "dst": dst, "error": "source missing"})
                continue
            if not image_id(dst):
                sh(["docker", "tag", src, dst])
            rec["rollback"].append({"src": src, "dst": dst, "id": image_id(dst)})
        for name, cmd in phases:
            if rc or interrupted["signal"] is not None:
                break
            # Rollback tag operations may have consumed the observation's
            # freshness window. Recheck before the actual first phase.
            if freshness_requested and not rec["phases"] and a.rollback:
                try:
                    rec["freshness"]["before_writer"] = {}
                    initial = run_freshness_check(review, rec["freshness"]["before_writer"],
                                                  initial["marker"], before_writer=True)
                except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
                    rec["freshness"]["promotion"] = "HOLD"
                    rec["result"] = "FRESHNESS_HOLD before writer: " + str(exc)[:240]
                    rc = EXIT_FRESHNESS_HOLD
                    break
            if sampler.breach:
                rec["result"] = "ABORTED_FLOOR before phase " + name
                rc = EXIT_FLOOR
                break
            web_publish = (freshness_requested and review["schema"] == 7
                           and review["scope"]["action"] == "publish-web")
            if web_publish:
                # The backend must be the same containers after the Web switch; read it before the writer.
                try:
                    web_trust = production_web_trust(review)
                    backend_before = production_web_backend(web_trust)
                    freshness_require(backend_before, "production Web backend is not running")
                except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
                    rec["freshness"]["promotion"] = "HOLD"
                    rec["result"] = "FRESHNESS_HOLD before writer: " + str(exc)[:240]
                    rc = EXIT_FRESHNESS_HOLD
                    break
            ph = {"name": name, "cmd": cmd, "start": utc(), "var_start": avail(DOCKER_FS)}
            with os.fdopen(os.open(os.path.join(out, f"{name}.log"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as log:
                current["proc"] = subprocess.Popen(
                    reviewed_argv or cmd, shell=reviewed_argv is None, stdout=log, stderr=subprocess.STDOUT,
                    cwd=review["source"] if freshness_requested else None,
                    start_new_session=True, preexec_fn=lambda: os.umask(caller_umask),
                    # Kernel tag claims survive a SIGKILL of this wrapper
                    # until the actual child exits, without a global mutex.
                    pass_fds=tuple(output_lock_fds),
                )
                prc = current["proc"].wait()
            ph.update(end=utc(), var_end=avail(DOCKER_FS), rc=prc)
            rec["phases"].append(ph)
            if web_publish:
                try:
                    ph["backend_unchanged"] = production_web_backend(web_trust) == backend_before
                    if prc != 0:
                        ph["web_private_restored"] = production_web_web_private(web_trust)
                except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
                    ph["backend_unchanged"] = False
                    ph["readback_error"] = str(exc)[:240]
                if not ph["backend_unchanged"] or ph.get("web_private_restored") is False:
                    rec["freshness"]["promotion"] = "HOLD"
                    rec["result"] = ("PRODUCTION_WEB_BACKEND_CHANGED in " + name if not ph["backend_unchanged"]
                                     else "PRODUCTION_WEB_NOT_RESTORED in " + name + f" rc={prc}")
                    rc = EXIT_FRESHNESS_HOLD
                    break
            if interrupted["signal"] is not None:
                rec["result"] = f"ABORTED_SIGNAL {interrupted['signal']} in {name}"
                rc = 128 + interrupted["signal"]
                break
            if sampler.breach:
                rec["result"] = f"ABORTED_FLOOR in {name}: /var {sampler.breach[1]} < {a.floor}"
                rc = EXIT_FLOOR
                break
            if prc != 0:
                rec["result"] = f"FAILED phase {name} rc={prc}"
                rc = prc if 0 < prc < 256 else 1
                break
        if freshness_requested and initial is not None and rc == 0 and interrupted["signal"] is None:
            rec["artifact_result"] = "OK"
            try:
                rec["freshness"]["after"] = {}
                run_freshness_check(review, rec["freshness"]["after"], initial["marker"])
                rec["freshness"]["promotion"] = "REVIEWED"
            except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
                rec["freshness"]["promotion"] = "HOLD"
                rec["result"] = "FRESHNESS_HOLD promotion: " + str(exc)[:240]
                rc = EXIT_FRESHNESS_HOLD
        sampler.stop_ev.set()
        sampler.join(timeout=5)
        sampler.take()
        if sampler.breach and rc == 0:
            rec["result"] = "ABORTED_FLOOR after phases"
            rc = EXIT_FLOOR
            if freshness_requested:
                rec["freshness"]["promotion"] = "HOLD"
    if interrupted["signal"] is not None and not rec["result"]:
        rec["result"] = f"ABORTED_SIGNAL {interrupted['signal']}"
        rc = 128 + interrupted["signal"]
    for ref in dict.fromkeys([*a.image, *a.write_image]):
        rec["images"][ref] = image_id(ref)
    rec["var"], rec["data"] = sampler.summary(1), sampler.summary(2)
    rec["samples"] = len(sampler.samples)
    sampler.look_for_others()
    rec["concurrent_writers"] = sorted(sampler.others)
    rec["end"] = utc()
    if freshness_requested and rc:
        rec.setdefault("freshness", {})["promotion"] = "HOLD"
    rec["result"] = rec["result"] or "OK"
    with os.fdopen(os.open(os.path.join(out, "samples.tsv"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        for t, v, d in sampler.samples:
            f.write(f"{int(t)}\t{v}\t{d}\n")
    rpath = os.path.join(out, "receipt.json")
    with os.fdopen(os.open(rpath, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(rec, f, indent=2)
    digest = hashlib.sha256(open(rpath, "rb").read()).hexdigest()
    released = utc()
    queue_close, next_holder, skipped = "not applicable (light)", None, []
    if not light:
        try:
            # Complete this exact grant and select the next from one locked
            # queue snapshot, BEFORE releasing the exclusive writer lock.
            queue_close, next_holder, skipped = close_queue_run(
                a.queue, project=a.project, original=line, rc=rc, finished=released,
                receipt=rpath, digest=digest, exclude={a.project, COORD},
            )
        except (OSError, ValueError, UnicodeError) as exc:
            queue_close = f"queue close failed ({type(exc).__name__}); escalate to coordinator"
            next_holder = next_in_queue(a.queue, exclude={a.project, COORD}, skipped=skipped)
            print(f"host-window: {queue_close}", file=sys.stderr)
    try:
        os.unlink(resv_path)
    except OSError:
        pass
    fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)

    dip = (rec["var"].get("start") or 0) - (rec["var"].get("min") or 0)
    # A dip is learned only from a run that had /var to itself: another writer's bytes are not this job's.
    if rec["phases"] and dip > 0 and not sampler.others:
        with open(os.path.join(STATE, "dips.tsv"), "a") as f:
            f.write(f"{released}\t{a.project}\t{a.label}\t{dip}\n")
    if light:
        with open(os.path.join(STATE, "light-log.tsv"), "a") as f:
            f.write(f"{released}\t{a.project}\t{a.planned_bytes}\t{rec['var'].get('start')}\t"
                    f"{rec['var'].get('min')}\t{rec['var'].get('end')}\t{rec['result']}\t{rpath}\n")
    else:
        # --next was historically an unchecked routing hint. Never mail a
        # stale hint: the actual queue order, age and completed state win.
        requested = (f"Requested --next={a.next!r} was ignored: not the first fresh queue holder.\n"
                     if a.next and a.next not in (COORD, next_holder) else "")
        ignored = ("Skipped stale/undated QUEUED or GRANTED lines (>12h or unknown age):\n"
                   + "\n".join(f"  - {x}" for x in skipped[:12])
                   + (f"\n  - ... {len(skipped) - 12} further lines" if len(skipped) > 12 else "")
                   + "\n") if skipped else "Skipped stale queue lines: none.\n"
        next_name = next_holder or "none (no fresh eligible queue entry)"
        boxes = list(dict.fromkeys(x for x in (next_holder, COORD) if x))
        body = (f"from: {a.project}\nto: {', '.join(boxes)}\nkind: handoff\npriority: urgent\n\n"
                f"{a.project} RELEASES heavy-write.lock at {released} (host-window; flock -n free). "
                f"Next holder per QUEUE.md: {next_name}.\n"
                f"Queue close: {queue_close}\n" + requested + ignored + "\n"
                f"Result: {rec['result']} (rc={rc})\n"
                f"/var start {rec['var'].get('start')} B, min {rec['var'].get('min')} B, end {rec['var'].get('end')} B; "
                f"floor {a.floor}.\n/data start {rec['data'].get('start')} B, min {rec['data'].get('min')} B, "
                f"end {rec['data'].get('end')} B.\n"
                f"Phases: " + ", ".join(f"{p['name']} rc={p['rc']}" for p in rec["phases"]) + "\n"
                f"Receipt: {rpath} sha256 {digest}\n")
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
        for box in boxes:
            directory = os.path.join(a.mail_root, box, "inbox")
            if os.path.isdir(directory):
                path = os.path.join(directory, f"{stamp}-{a.project}-{digest[:10]}-window-released.md")
                try:
                    with open(path, "x") as f:
                        f.write(body)
                    os.chmod(path, 0o664)
                except FileExistsError:
                    pass
    release_image_write_locks(output_lock_fds)
    for sig, previous in previous_handlers.items():
        signal.signal(sig, previous)
    print(json.dumps({"result": rec["result"], "receipt": rpath, "sha256": digest,
                      "var": rec["var"], "released": released, "queue_close": queue_close,
                      "next_holder": next_holder, "skipped_queue_lines": skipped[:12]}))
    return rc


def list_file_problem(path):
    """Why a retire list file must not be trusted, or None. It must be a regular file owned by the caller and not
    writable by group or others: a fixed /tmp name can hold another user's list (cmdop-web, 2026-12-08)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError as exc:
        return f"cannot stat ({exc})"
    import pwd, stat as st_mod
    owner = st.st_uid
    try:
        owner = pwd.getpwuid(st.st_uid).pw_name
    except KeyError:
        pass
    if st_mod.S_ISLNK(st.st_mode) or not st_mod.S_ISREG(st.st_mode):
        return f"not a regular file (owner {owner})"
    if st.st_uid != os.getuid():
        return f"owned by {owner}, not by you; use a path of your own (e.g. under your lab dir)"
    if st.st_mode & 0o002:
        return f"writable by others (mode {oct(st.st_mode & 0o777)}); chmod o-w it first"
    if st.st_mode & 0o020 and not _private_group(st.st_gid):
        return f"writable by a shared group (mode {oct(st.st_mode & 0o777)}); chmod g-w it first"
    return None


def _private_group(gid):
    """A user private group (umask 002 hosts): the caller's own primary group with no other members."""
    import grp, pwd
    if gid != os.getgid():
        return False
    try:
        members = set(grp.getgrgid(gid).gr_mem)
        me = pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        return False
    return members <= {me}


def parse_retire_list(path):
    """`ID TAG` lines (remove the image once every tag is listed) and `TAG <repo:tag>` lines (untag only).
    Returns (wanted {id: [tags]}, untag [tags], errors [str]). A line with one token is an error, not a skip."""
    wanted, untag, errors = {}, [], []
    for n, raw in enumerate(pathlib.Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if parts[0] == "TAG":
            if len(parts) != 2 or ":" not in parts[1]:
                errors.append(f"line {n}: TAG takes one repo:tag, got {line!r}")
            else:
                untag.append(parts[1])
        elif len(parts) == 2:
            wanted.setdefault(parts[0], []).append(parts[1])
        else:
            errors.append(f"line {n}: expected `ID TAG` or `TAG repo:tag`, got {line!r}")
    return wanted, untag, errors


def _docker_read(*args):
    result = sh(["docker", *args])
    if result.returncode != 0:
        raise ValueError(f"Docker inventory failed: {args[0]} (exit {result.returncode})")
    return result.stdout


def _plan_files(folder):
    root = pathlib.Path(folder)
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"missing or symlinked plan directory: {folder}")

    def fail(error):
        raise error

    for base, dirs, files in os.walk(root, onerror=fail):
        if any((pathlib.Path(base) / d).is_symlink() for d in dirs):
            raise ValueError("symlinked plan subtree")
        for name in files:
            if name.endswith(".md"):
                path = pathlib.Path(base) / name
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"unsafe plan: {path}")
                yield path


def _inventory(prefixes):
    rows = _docker_read("images", "--no-trunc", "--format", "{{json .}}")
    selected, all_tags, seen = [], {}, set()
    for line in rows.splitlines():
        row = json.loads(line)
        if (not isinstance(row, dict)
                or not all(isinstance(row.get(k), str) and row[k].strip()
                           for k in ("Repository", "Tag", "ID", "Size"))
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", row["ID"])):
            raise ValueError("incomplete Docker image row")
        repo, tag, iid = row["Repository"], row["Tag"], row["ID"]
        if "<none>" in (repo, tag):
            if any(repo.startswith(p) for p in prefixes):
                raise ValueError("untagged image in scope")
            continue
        ref = f"{repo}:{tag}"
        if ref in seen:
            raise ValueError("duplicate Docker tag")
        seen.add(ref)
        all_tags.setdefault(iid, set()).add(ref)
        if any(repo.startswith(p) for p in prefixes):
            selected.append(row)
    if not selected:
        raise ValueError("no images in requested scope")
    scoped = {}
    for row in selected:
        scoped.setdefault(row["ID"], set()).add(f'{row["Repository"]}:{row["Tag"]}')
    for iid, tags in scoped.items():
        actual = _docker_read("image", "inspect", iid, "--format",
                              "{{range .RepoTags}}{{println .}}{{end}}").split()
        if all_tags[iid] != tags or sorted(actual) != sorted(tags):
            raise ValueError("incomplete tags or external alias in inventory")
    return selected


def _container_images():
    containers = _docker_read("ps", "-aq", "--no-trunc").split()
    if not containers:
        return set()
    if any(not re.fullmatch(r"[0-9a-f]{64}", cid) for cid in containers):
        raise ValueError("invalid container ID")
    ids = _docker_read("container", "inspect", "--format", "{{.Image}}", *containers).split()
    if len(ids) != len(containers) or any(not re.fullmatch(r"sha256:[0-9a-f]{64}", iid) for iid in ids):
        raise ValueError("incomplete container inventory")
    return set(ids)


def _check_unused(iid):
    if _docker_read("ps", "-aq", "--filter", f"ancestor={iid}").strip():
        raise ValueError("container now uses candidate")


def cmd_retire(a):
    try:
        return _retire_checked(a)
    except (ValueError, OSError) as exc:
        print(f"retire stopped: {exc}", file=sys.stderr)
        return 2


def _retire_checked(a):
    """Manual qualified exact-ID deletion from a current reviewed plan-retire proposal.

    The caller-owned 0600 LIST alone is NOT authority. Only the matching
    LIST.proposal.json with exact owner code/plan hashes and current Docker
    newest2/other-tag/container negatives can reach image rm. No force/prune.
    Manual TAG-only untagging lacks a reviewed proposal and is refused.
    """
    problem = list_file_problem(a.list)
    if problem or not pathlib.Path(a.list).is_file():
        print(f"refused {a.list}: {problem or 'missing owned list'}", file=sys.stderr)
        return 2
    try:
        wanted, untag, errors = parse_retire_list(a.list)
    except (OSError, UnicodeError) as exc:
        print(f"refused {a.list}: cannot read list: {exc}", file=sys.stderr)
        return 2
    if errors:
        for e in errors:
            print(f"error {e}", file=sys.stderr)
        print("refused: nothing removed; fix the list", file=sys.stderr)
        return 2
    if untag:
        print("refused: TAG-only alias retirement has no qualified source-plan proposal; nothing removed",
              file=sys.stderr)
        return 2
    try:
        proposal, code_pins = _verified_retire_proposal(a.list)
    except ValueError as exc:
        print(f"refused direct retire: {exc}; nothing removed", file=sys.stderr)
        return 2
    if not wanted:
        print("refused direct retire: no candidate images in the verified proposal", file=sys.stderr)
        return 2
    # Reclassify with the SAME reviewed owner scope and current Docker state.
    # A candidate that became newest2, container-used or named by a fresh
    # release plan is never removed on the strength of a stale list.
    try:
        decisions = _retire_classification(
            prefixes=proposal["prefixes"], plans=proposal["plans"],
            toolchain_files=proposal["toolchain"], keep=proposal["keep"],
            code_pins=code_pins, verified=True, family=_recheck_family(proposal),
        )
    except (OSError, ValueError) as exc:
        print(f"refused direct retire: cannot recheck owner state ({exc})", file=sys.stderr)
        return 2
    eligible = {(im["id"], f'{im["repo"]}:{im["tag"]}')
                for decision, _why, im in decisions if decision == "RETIRE"}
    selected = [(iid, tag) for iid, tags in wanted.items() for tag in tags]
    if len(set(selected)) != len(selected) or any(pair not in eligible for pair in selected):
        print("refused direct retire: a candidate is no longer RETIRE-qualified; nothing removed",
              file=sys.stderr)
        return 2
    # Preflight the entire batch, including the last candidate, before any mutation.
    expected = {f'{im["repo"]}:{im["tag"]}': im["id"] for _, _, im in decisions}
    for iid, listed in wanted.items():
        aliases = {ref for ref, ident in expected.items() if ident == iid}
        if aliases != set(listed) or image_id(iid) != iid or any(image_id(t) != iid for t in listed):
            raise ValueError("candidate ID or alias set changed")
        _check_unused(iid)
    before = avail(DOCKER_FS)
    for iid, tag in selected:
        fresh, pins = _verified_retire_proposal(a.list)
        if fresh != proposal or pins != code_pins:
            raise ValueError("reviewed proof changed since inventory")
        rows = _inventory(proposal["prefixes"])
        observed = {f'{r["Repository"]}:{r["Tag"]}': r["ID"] for r in rows}
        if not observed or observed != expected:
            raise ValueError("image inventory changed before removal")
        if "family" in proposal and any(image_id(ref) != ident for ref, ident in expected.items()):
            raise ValueError("family tag moved before removal")
        _check_unused(iid)
        if image_id(tag) != iid:
            raise ValueError("candidate moved before removal")
        final_tags = _docker_read("image", "inspect", iid, "--format",
                                  "{{range .RepoTags}}{{println .}}{{end}}").split()
        if sorted(final_tags) != sorted(ref for ref, ident in expected.items() if ident == iid):
            raise ValueError("candidate aliases changed at final check")
        if sh(["docker", "image", "rm", tag]).returncode:
            return 1
        del expected[tag]
        print(f"removed tag {tag} at {iid}")
    print(f"/var {before} -> {avail(DOCKER_FS)} delta {avail(DOCKER_FS) - before}")
    return 0


REF_RE = re.compile(r"[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9._-]+|sha256:[0-9a-f]{12,64}|\b[0-9a-f]{12}\b")


def load_code_pin_coverage(path):
    """Owner-reviewed release-code pin coverage, bound to exact current source hashes.

    No code is executed. The owner audits and lists *all* code-backed
    image references in checked-in deployment/release monitors, including
    rollback and previous pins. The hashes bind that assertion to these exact
    source bytes; host-window cannot deduce arbitrary dynamically computed
    refs from Python, shell, Go, etc. An incomplete claim is not retirement
    authority. A separate project-specific source guard owns completeness.
    """
    if not path:
        raise ValueError("missing --pin-coverage: release code pins are UNKNOWN")
    problem = list_file_problem(path)
    if problem:
        raise ValueError(f"pin coverage {path}: {problem}")
    try:
        payload = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"cannot read pin coverage: {exc}") from exc
    if (not isinstance(payload, dict)
            or payload.get("format") != "host-window-code-pin-coverage-v1"
            or payload.get("reviewed_complete") is not True):
        raise ValueError("pin coverage needs v1 format and reviewed_complete=true")
    sources = payload.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("pin coverage must attest at least one current executable release source")
    root = pathlib.Path(path).parent.resolve()
    all_pins, checked = set(), set()
    for source in sources:
        if not isinstance(source, dict) or set(source) != {"path", "sha256", "pins"}:
            raise ValueError("each pin source needs exactly path, sha256 and pins")
        relative, digest, pinned = source["path"], source["sha256"], source["pins"]
        if (not isinstance(relative, str) or not relative or
                pathlib.PurePath(relative).is_absolute() or
                ".." in pathlib.PurePath(relative).parts):
            raise ValueError("pin source must be a regular file under the reviewed owner root")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"pin source {relative} needs exact SHA-256")
        if not isinstance(pinned, list) or not all(
            isinstance(ref, str) and REF_RE.fullmatch(ref) for ref in pinned
        ):
            raise ValueError(f"pin source {relative} has invalid image ref list")
        source_path = root / relative
        if source_path.resolve() != source_path or not source_path.is_file():
            raise ValueError(f"pin source {relative} is missing or a symlink")
        source_bytes = source_path.read_bytes()
        current = hashlib.sha256(source_bytes).hexdigest()
        if current != digest or relative in checked:
            raise ValueError(f"pin source {relative} is stale or duplicated: re-run owner source guard")
        # Conservative, language-independent backstop: if the declared
        # executable monitor contains any literal image-shaped tag/digest,
        # the owner must account for it. Dynamically constructed refs need
        # the project-specific guard and explicit reviewed pin list.
        try:
            literals = {ref for ref in REF_RE.findall(source_bytes.decode("utf-8"))
                        if ":" in ref}
        except UnicodeDecodeError as exc:
            raise ValueError(f"pin source {relative} is not UTF-8 text") from exc
        missing = literals - set(pinned)
        if missing:
            raise ValueError(
                f"pin source {relative} has undeclared code-backed refs: "
                + ", ".join(sorted(missing)[:5])
            )
        checked.add(relative)
        all_pins.update(pinned)
    return all_pins


# This directory is deliberately independent of --config and caller-owned proposals.
FAMILY_ROOT = pathlib.Path("/etc/host-window/families")


def _operator_family_bytes(name):
    path = FAMILY_ROOT / (name + ".json")
    for item in (*path.parents, path):
        info = item.lstat()
        kind = stat.S_ISREG if item == path else stat.S_ISDIR
        if not kind(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError("untrusted operator family path")
    return path.read_bytes()


def _unique_keys(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate family key")
    return dict(pairs)


def _family(name, prefixes, coverage, plans, toolchain):
    """Optional operator inventory for one project/name.

    /etc/host-window/families/project/name.json must be root-controlled.
    Its prefix must equal project-name. Include the base repository and all
    version repositories with that prefix in members as exact repo:tag to
    full ID pairs. current and previous are distinct member refs. Bind the
    canonical pin_coverage path and SHA256 plus ordered absolute plans and
    toolchain paths. Rotate this inventory after any tag or source change.
    No aliases, registries with ports, nested repos or partial inventories.
    Without --family the original per-repository policy applies.
    """
    if name is None:
        return None
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*", name):
        raise ValueError("family must be project/name")
    try:
        raw = _operator_family_bytes(name)
        data = json.loads(raw, object_pairs_hook=_unique_keys)
        digest = hashlib.sha256(pathlib.Path(coverage).read_bytes()).hexdigest() if coverage else None
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"cannot verify operator family: {exc}") from exc
    fields = {"format", "project", "family", "prefix", "pin_coverage", "pin_coverage_sha256", "plans",
              "toolchain", "current", "previous", "members"}
    project, family = name.split("/")
    if (not isinstance(data, dict) or set(data) != fields
            or data["format"] != "host-window-family-v1"
            or (data["project"], data["family"]) != (project, family)
            or not digest or data["pin_coverage_sha256"] != digest
            or data["pin_coverage"] != str(pathlib.Path(coverage).resolve())
            or not plans or data["plans"] != [str(pathlib.Path(p).resolve()) for p in plans]
            or data["toolchain"] != [str(pathlib.Path(p).resolve()) for p in toolchain]
            or prefixes != [data["prefix"]] or not isinstance(data["prefix"], str)
            or data["prefix"] != f"{project}-{family}"):
        raise ValueError("family scope or release coverage mismatch")
    members = data["members"]
    if (not isinstance(members, dict) or not all(
            (ref.startswith(data["prefix"] + ":") or ref.startswith(data["prefix"] + "-"))
            and re.fullmatch(r"[a-z0-9][a-z0-9._-]*:[A-Za-z0-9_][A-Za-z0-9._-]{0,127}", ref)
            and isinstance(iid, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", iid)
            for ref, iid in members.items())
            or len(set(members.values())) != len(members)
            or any(not isinstance(data[k], str) or data[k] not in members for k in ("current", "previous"))
            or data["current"] == data["previous"]):
        raise ValueError("expected distinct current, previous and exact family tags and IDs")
    return {"name": name, "sha256": hashlib.sha256(raw).hexdigest(), "members": members,
            "protected": [members[data[k]] for k in ("current", "previous")]}


def _recheck_family(proposal):
    if "family" not in proposal:
        return None
    saved = proposal["family"]
    if not isinstance(saved, dict) or not saved.get("name"):
        raise ValueError("invalid family binding")
    live = _family(saved["name"], proposal["prefixes"], proposal["pin_coverage"],
                   proposal["plans"], proposal["toolchain"])
    if live != saved:
        raise ValueError("operator family changed")
    return live


def classify(images, used, refs, toolchain, keep_newest=2, *, pin_coverage=False, family=None):
    """Stage rule 6. images: [{"id","repo","tag","created"}]; used: set of full IDs a container uses;
    refs: tags / IDs from open plans; toolchain: owner-reviewed pinned refs.
    RETIRE is available ONLY with a current reviewed release-source coverage
    proof. Otherwise unclaimed candidates are HOLD (not a deletion proposal).
    Returns [(decision, reason, image)]; nothing here removes anything."""
    by_repo = {}
    for im in images:
        by_repo.setdefault(family["name"] if family else im["repo"], []).append(im)
    out = []
    for repo, lst in by_repo.items():
        tagged = [x for x in lst if x["tag"] not in ("<none>", "")]
        ids = sorted({i["id"] for i in tagged}, key=lambda i: max(x["created"] for x in tagged if x["id"] == i),
                     reverse=True)
        newest = set(ids[:keep_newest])
        for im in sorted(lst, key=lambda x: x["created"], reverse=True):
            short = im["id"].split(":")[-1][:12]
            tag = f'{im["repo"]}:{im["tag"]}'
            why = []
            if family and im["id"] in family["protected"]:
                why.append("current-or-previous")
            if im["id"] in used:
                why.append("container")
            if im["id"] in newest:
                why.append(f"newest{keep_newest}")
            if tag in refs or short in refs or im["id"] in refs or f"sha256:{short}" in refs:
                why.append("open-plan")
            if (im["id"] in toolchain or tag in toolchain or short in toolchain
                    or f"sha256:{short}" in toolchain):
                why.append("toolchain")
            if why:
                out.append(("KEEP", ",".join(why), im))
            elif pin_coverage:
                out.append(("RETIRE", "superseded", im))
            else:
                out.append(("HOLD", "code-pin-coverage-unknown", im))
    return out


def _retire_classification(*, prefixes, plans, toolchain_files, keep, code_pins, verified, family=None):
    """Read-only current image+plan classifications at planning and deletion time."""
    images = []
    for r in _inventory(prefixes):
        created = _docker_read("image", "inspect", "-f", "{{.Created}}", r["ID"]).strip()
        stamp = datetime.datetime.fromisoformat(created.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("missing Docker creation time zone")
        images.append({"id": r["ID"], "repo": r["Repository"], "tag": r["Tag"],
                       "created": stamp.astimezone(datetime.timezone.utc).isoformat(timespec="microseconds"),
                       "size": r["Size"]})
    used = _container_images()
    refs = set()
    for d in plans:
        for p in _plan_files(d):
            refs.update(REF_RE.findall(p.read_text(encoding="utf-8")))
    toolchain = set(code_pins)
    for f in toolchain_files:
        for ln in open(f):
            ln = ln.split("#")[0].strip()
            if ln:
                toolchain.update(ln.split())
    if family:
        inventory = {f'{im["repo"]}:{im["tag"]}': im["id"] for im in images}
        if len(inventory) != len(images) or inventory != family["members"]:
            raise ValueError("family inventory incomplete or changed")
    return classify(images, used, refs, toolchain, keep, pin_coverage=verified, family=family)


RETIRE_PROPOSAL_FORMAT = "host-window-retire-proposal-v1"
RETIRE_PROPOSAL_MAX_AGE_SECONDS = 3600


def _retire_input_digest(plans, toolchain_files):
    """Bind candidate to all actually inspected plan and toolchain source bytes.

    A changed plan (even if it loses a rollback ref), renamed file or source
    guard refuses the old list rather than accidentally reclassifying an image.
    """
    entries = []
    for folder in plans:
        for file in sorted(_plan_files(folder)):
            entries.append([str(file.resolve()), hashlib.sha256(file.read_bytes()).hexdigest()])
    for filename in toolchain_files:
        file = pathlib.Path(filename)
        if not file.is_file() or file.is_symlink() or list_file_problem(file):
            raise ValueError(f"toolchain is not an owned regular file: {filename}")
        entries.append([str(file.resolve()), hashlib.sha256(file.read_bytes()).hexdigest()])
    return hashlib.sha256(json.dumps(entries, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def _proposal_path(list_path):
    return str(list_path) + ".proposal.json"


def _retire_proposal(list_path, pin_coverage, prefixes, plans, toolchain, keep, lines):
    if not isinstance(keep, int) or keep < 2:
        raise ValueError("retire requires newest2 or more; never plan current/rollback deletion")
    if not prefixes or any(not isinstance(prefix, str) or not prefix.strip() for prefix in prefixes):
        raise ValueError("retire needs explicit nonblank owner repository prefixes")
    original = pathlib.Path(pin_coverage)
    src = original.resolve()
    if list_file_problem(original) or not original.is_file() or original.is_symlink():
        raise ValueError("pin coverage is not a caller-owned regular file")
    return {
        "format": RETIRE_PROPOSAL_FORMAT,
        "created_at": utc(),
        "list_sha256": hashlib.sha256(lines.encode()).hexdigest(),
        "pin_coverage": str(src),
        "pin_coverage_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "source_input_sha256": _retire_input_digest(plans, toolchain),
        "prefixes": list(prefixes),
        "plans": list(plans),
        "toolchain": list(toolchain),
        "keep": keep,
    }


def _verified_retire_proposal(list_path):
    """Reject arbitrary caller-written lists before making any Docker call."""
    proof = pathlib.Path(_proposal_path(list_path))
    problem = list_file_problem(proof)
    if not proof.is_file() or problem:
        raise ValueError(f"missing or untrusted matching candidate proposal: {problem or proof}")
    try:
        candidate = json.loads(proof.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"invalid candidate proposal: {exc}") from exc
    expected = {"format", "created_at", "list_sha256", "pin_coverage", "pin_coverage_sha256",
                "source_input_sha256", "prefixes", "plans", "toolchain", "keep"}
    if isinstance(candidate, dict) and "family" in candidate:
        expected.add("family")
    if not isinstance(candidate, dict) or set(candidate) != expected or candidate.get("format") != RETIRE_PROPOSAL_FORMAT:
        raise ValueError("unrecognized candidate proposal version or shape")
    if (not isinstance(candidate["keep"], int) or candidate["keep"] < 2
            or not isinstance(candidate["prefixes"], list) or not candidate["prefixes"]
            or not all(isinstance(p, str) and p.strip() for p in candidate["prefixes"])
            or not isinstance(candidate["plans"], list)
            or not all(isinstance(p, str) and pathlib.Path(p).is_absolute() for p in candidate["plans"])
            or not isinstance(candidate["toolchain"], list)
            or not all(isinstance(p, str) and pathlib.Path(p).is_absolute() for p in candidate["toolchain"])):
        raise ValueError("incomplete or unsafe candidate scope")
    try:
        created = datetime.datetime.strptime(candidate["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid candidate timestamp") from exc
    age = (datetime.datetime.now(datetime.timezone.utc) - created).total_seconds()
    if age < -60 or age > RETIRE_PROPOSAL_MAX_AGE_SECONDS:
        raise ValueError("stale or future-dated retire proposal")
    if not isinstance(candidate["list_sha256"], str) or hashlib.sha256(pathlib.Path(list_path).read_bytes()).hexdigest() != candidate["list_sha256"]:
        raise ValueError("candidate list changed after planning")
    cov = candidate["pin_coverage"]
    if not isinstance(cov, str) or not pathlib.Path(cov).is_absolute() or list_file_problem(cov):
        raise ValueError("missing or untrusted release-code pin coverage")
    try:
        if hashlib.sha256(pathlib.Path(cov).read_bytes()).hexdigest() != candidate["pin_coverage_sha256"]:
            raise ValueError("reviewed release-code proof changed after planning")
        pins = load_code_pin_coverage(cov)
        if _retire_input_digest(candidate["plans"], candidate["toolchain"]) != candidate["source_input_sha256"]:
            raise ValueError("owner release plans or toolchain changed after planning")
    except OSError as exc:
        raise ValueError(f"missing/changed source proof: {exc}") from exc
    _recheck_family(candidate)
    return candidate, pins


def cmd_plan_retire(a):
    """Rule-6 proposal only. Without fresh code-pin proof: HOLD, never RETIRE or --write."""
    coverage_file = getattr(a, "pin_coverage", None)
    if a.write and not coverage_file:
        print("refused --write: code-backed release pin coverage UNKNOWN; supply reviewed --pin-coverage",
              file=sys.stderr)
        return 2
    if a.write and (a.keep < 2 or any(not p.strip() for p in a.prefix)):
        print("refused --write: repository prefixes and newest2 rollback floor required", file=sys.stderr)
        return 2
    if a.write and (list_file_problem(a.write) or list_file_problem(_proposal_path(a.write))):
        print("refused --write: untrusted list/proposal destination", file=sys.stderr)
        return 2
    code_pins = set()
    if coverage_file:
        try:
            code_pins = load_code_pin_coverage(coverage_file)
        except ValueError as exc:
            print(f"refused pin coverage: {exc}; no RETIRE proposed", file=sys.stderr)
            return 2
    else:
        print("HOLD: release monitor/code pin coverage UNKNOWN; no image is deletion-qualified",
              file=sys.stderr)
    try:
        initial_inputs = _retire_input_digest(a.plans, a.toolchain)
        family = _family(getattr(a, "family", None), a.prefix, coverage_file, a.plans, a.toolchain)
        if family and a.keep < 2:
            raise ValueError("family requires newest2 or more")
        res = _retire_classification(prefixes=a.prefix, plans=a.plans,
                                     toolchain_files=a.toolchain, keep=a.keep,
                                     code_pins=code_pins, verified=bool(coverage_file), family=family)
    except (ValueError, OSError) as exc:
        print(f"refused inventory: {exc}", file=sys.stderr)
        return 2
    lines = []
    for decision, why, im in res:
        print(f"{decision}\t{why}\t{im['id'].split(':')[-1][:12]}\t{im['repo']}:{im['tag']}\t{im['size']}\t{im['created'][:10]}")
        if decision == "RETIRE" and im["tag"] not in ("<none>", ""):
            lines.append(f"{im['id']} {im['repo']}:{im['tag']}")
    if a.write:
        # Source/script or reviewed manifest could change while Docker images
        # are scanned. Revalidate the exact proof immediately before emitting
        # a deletion-ready list, never just once at the beginning.
        try:
            if load_code_pin_coverage(coverage_file) != code_pins:
                raise ValueError("release-code pins changed during inventory")
        except ValueError as exc:
            print(f"refused --write: code-pin proof changed: {exc}", file=sys.stderr)
            return 2
        problem = list_file_problem(a.write)
        if problem:
            print(f"refused --write {a.write}: {problem}", file=sys.stderr)
            return 2
        content = ("# rule-6 proposal by host-window plan-retire; the owner confirms before retire\n"
                   + "\n".join(lines) + ("\n" if lines else ""))
        try:
            plans = [str(pathlib.Path(d).resolve()) for d in a.plans]
            toolchain_files = [str(pathlib.Path(d).resolve()) for d in a.toolchain]
            proof = _retire_proposal(a.write, coverage_file, a.prefix, plans, toolchain_files, a.keep, content)
            if initial_inputs != proof["source_input_sha256"]:
                raise ValueError("plan or toolchain changed during inventory")
            if family:
                proof["family"] = family
                _recheck_family(proof)
            if load_code_pin_coverage(coverage_file) != code_pins:
                raise ValueError("source proof changed immediately before writing")
        except (OSError, ValueError) as exc:
            print(f"refused --write: {exc}", file=sys.stderr)
            return 2
        fd = os.open(a.write, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(content)
        fd = os.open(_proposal_path(a.write), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(proof, f, indent=2, sort_keys=True)
            f.write("\n")
        print(f"# proposal bound to reviewed code, plans and {len(lines)} exact candidates: "
              f"{_proposal_path(a.write)}", file=sys.stderr)
    print(f"# {sum(1 for d, _, _ in res if d == 'RETIRE')} RETIRE, "
          f"{sum(1 for d, _, _ in res if d == 'HOLD')} HOLD of {len(res)}; "
          f"open plans scanned: {len(a.plans)}; code-pin coverage: "
          f"{'reviewed' if coverage_file else 'UNKNOWN'}",
          file=sys.stderr)
    return 0


def cmd_status(a):
    global RESV
    RESV = os.path.join(os.path.dirname(os.path.abspath(a.lock)), "reservations")
    r = sh(["bash", "-c", f"lsof -t {shlex.quote(a.lock)} 2>/dev/null | xargs -r ps -o pid=,etime=,args= -p"])
    print("heavy lock holder:", r.stdout.strip() or "free")
    res = reservations()
    free_now = avail(DOCKER_FS)
    for x in res:
        held = still_reserved(x, free_now)
        written = int(x.get("planned", 0)) - held if x.get("var_free_start") is not None else 0
        print(f"reservation: {x['class']} {x['project']} pid {x['pid']} planned {x['planned']} "
              f"written {written} still reserved {held} since {x['start']}")
    STATE_ = os.path.dirname(os.path.abspath(a.lock))
    globals()["STATE"] = STATE_
    w = priority_waiters(None)
    print("priority waiting:", ", ".join(w) if w else "none")
    reserved = sum(still_reserved(x, free_now) for x in res)
    print(f"/var {free_now} B free, floor {FLOOR}, still reserved {reserved}, "
          f"headroom {free_now - FLOOR - reserved} B; /data {avail(DATA_FS)} B free")
    try:
        print(open(a.queue).read())
    except OSError:
        print("no queue file")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None, help="host JSON (or $HOST_WINDOW_CONFIG)")
    ap.add_argument("--lock", default=None, help="heavy lock (default: <state_dir>/heavy-write.lock)")
    ap.add_argument("--queue", default=None)
    ap.add_argument("--admit", default=None, help="admission lock (default: beside --lock)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--project", required=True)
    r.add_argument("--next", help="mailbox of the next holder (QUEUE.md); omit to release silently")
    r.add_argument("--out", required=True, help="lab dir for logs, samples.tsv, receipt.json")
    r.add_argument("--floor", type=int, default=None)
    r.add_argument("--planned-bytes", type=int, default=0, help="expected peak write on the Docker filesystem (measure it: last window's start-min)")
    r.add_argument("--label", default="default", help="job kind (e.g. full-gate, receiving); the measured dip is learned per project+label")
    r.add_argument("--heavy", action="store_true", help="force the exclusive heavy class (needs a QUEUE.md grant)")
    r.add_argument("--grant", help="QUEUE.md row number this run consumes (required when the project has several open grants)")
    r.add_argument("--rollback", action="append", default=[], metavar="SRC=DST")
    r.add_argument("--phase", action="append", default=[], metavar="NAME=COMMAND")
    r.add_argument("--image", action="append", default=[], help="read-only image IDs for receipt (not exclusive)")
    r.add_argument("--write-image", action="append", default=[], metavar="REF",
                   help="exclusive mutable image output tag claim; repeat per produced image")
    r.add_argument("--release-review", help="absolute coordinator-signed source/build-only review JSON")
    r.add_argument("--release-signature", help="detached signature of exact review bytes")
    r.add_argument("--mail-root", default=None)
    pr = sub.add_parser("plan-retire", help="propose a rule-6 retire list (prints KEEP/RETIRE with reasons)")
    pr.add_argument("--family", help="operator-reviewed project/name under /etc/host-window/families")
    pr.add_argument("--prefix", action="append", required=True, help="image repository prefix owned by the project")
    pr.add_argument("--plans", action="append", default=[], help="open plan directory (e.g. @dev/active); repeat")
    pr.add_argument("--toolchain", action="append", default=[], help="additional protected image refs; NOT proof of complete release code pins")
    pr.add_argument("--pin-coverage", help="reviewed, SHA-bound release-code image pin manifest; required before RETIRE/--write")
    pr.add_argument("--keep", type=int, default=2, help="newest image IDs kept per repository (current + previous)")
    pr.add_argument("--write", help="write caller-owned 0600 ID TAG list AND SHA/source/plan-bound LIST.proposal.json; direct retire refuses without both")
    t = sub.add_parser("retire")
    t.add_argument("list", help="caller-owned LIST produced by reviewed plan-retire --write; matching LIST.proposal.json is mandatory; TAG-only/manual lists refused")
    sub.add_parser("status")
    a = ap.parse_args()
    load_config(a.config)
    a.lock = a.lock or LOCK
    a.queue = a.queue or QUEUE
    if a.cmd == "run":
        a.floor = FLOOR if a.floor is None else a.floor
        a.mail_root = a.mail_root or MAIL
    return {"run": cmd_run, "retire": cmd_retire, "status": cmd_status, "plan-retire": cmd_plan_retire}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
