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
      [--rollback src=dst ...] --phase name=command [...] [--image ref ...]
  host-window retire LIST     # "ID TAG" lines: exact ID, tag still on it, one tag, no container; no force, no prune
  host-window plan-retire --prefix <repo prefix> --plans <open plan dir> [--toolchain list] [--write list]
                              # rule-6 proposal: KEEP (container, newest2, open-plan, toolchain) or RETIRE
  host-window status          # heavy holder, reservations, headroom and queue
"""
import argparse, datetime, pathlib, fcntl, hashlib, json, os, re, shlex, signal, subprocess, sys, threading, time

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


EXIT_BUSY, EXIT_NO_GRANT, EXIT_FLOOR = 75, 76, 3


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


def next_in_queue(queue, exclude=()):
    """Mailbox of the first queue line marked queued or granted for a project not in ``exclude``; None when none."""
    try:
        lines = open(queue).read().splitlines()
    except OSError:
        return None
    for ln in lines:
        m = re.match(r"\s*\d+[a-z]?\.\s+([a-z0-9-]+):\s*(\w+)", ln)
        if m and m.group(1) not in exclude and m.group(2).lower() in ("queued", "granted"):
            return m.group(1)
    return None


def granted(queue, project):
    """An open queue line (not DONE) that names the project."""
    try:
        lines = open(queue).read().splitlines()
    except OSError:
        return None
    for ln in lines:
        m = re.match(r"\s*\d+[a-z]?\.\s+([a-z0-9-]+):\s*(.*)", ln)
        if m and m.group(1) == project and not m.group(2).startswith("DONE"):
            return ln.strip()
    return None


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


def cmd_run(a):
    global RESV, STATE
    STATE = os.path.dirname(os.path.abspath(a.lock))
    RESV = os.path.join(STATE, "reservations")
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
    line = "light (no queue grant needed)" if light else granted(a.queue, a.project)
    if not line:
        print(f"host-window: no open grant for '{a.project}' in {a.queue}; ask the coordinator", file=sys.stderr)
        return EXIT_NO_GRANT
    # Admission is atomic: check the shared budget and register under one short lock.
    os.makedirs(RESV, exist_ok=True)
    afd = os.open(a.admit or os.path.join(STATE, "admission.lock"), os.O_RDWR | os.O_CREAT, 0o664)
    fcntl.flock(afd, fcntl.LOCK_EX)
    fd = None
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
            return EXIT_FLOOR
        resv_path = os.path.join(RESV, f"{a.project}-{os.getpid()}.json")
        json.dump({"project": a.project, "pid": os.getpid(), "planned": a.planned_bytes,
                   "class": "light" if light else "heavy", "start": utc(),
                   "var_free_start": avail(DOCKER_FS)}, open(resv_path, "w"))
    finally:
        fcntl.flock(afd, fcntl.LOCK_UN)
        os.close(afd)
    phases = []
    for p in a.phase:
        name, _, cmd = p.partition("=")
        if not name or not cmd:
            print(f"host-window: bad --phase {p!r} (use name=command)", file=sys.stderr)
            return 2
        phases.append((name.strip(), cmd.strip()))
    rec = {"tool": "host-window", "label": a.label, "declared_bytes": declared, "class": "light" if light else "heavy", "reserved_by_others": others,
           "project": a.project, "grant": line, "out": out,
           "floor_var": a.floor, "planned_bytes": a.planned_bytes, "start": utc(),
           "phases": [], "rollback": [], "images": {}, "result": None}
    current = {"proc": None}
    sampler = Sampler(a.floor)

    def breach(s):
        p = current["proc"]
        if p and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    sampler.on_breach = breach
    first = sampler.take()
    rc = 0
    if first[1] - a.planned_bytes < a.floor:
        rec["result"] = f"PREFLIGHT_BELOW_FLOOR /var {first[1]} - planned {a.planned_bytes} < {a.floor}"
        rc = EXIT_FLOOR
    else:
        sampler.start()
        for spec in a.rollback:
            src, _, dst = spec.partition("=")
            sid = image_id(src)
            if not sid:
                rec["rollback"].append({"src": src, "dst": dst, "error": "source missing"})
                continue
            if not image_id(dst):
                sh(["docker", "tag", src, dst])
            rec["rollback"].append({"src": src, "dst": dst, "id": image_id(dst)})
        for name, cmd in phases:
            ph = {"name": name, "cmd": cmd, "start": utc(), "var_start": avail(DOCKER_FS)}
            with os.fdopen(os.open(os.path.join(out, f"{name}.log"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as log:
                current["proc"] = subprocess.Popen(cmd, shell=True, stdout=log, stderr=subprocess.STDOUT,
                                                   start_new_session=True, preexec_fn=lambda: os.umask(caller_umask))
                prc = current["proc"].wait()
            ph.update(end=utc(), var_end=avail(DOCKER_FS), rc=prc)
            rec["phases"].append(ph)
            if sampler.breach:
                rec["result"] = f"ABORTED_FLOOR in {name}: /var {sampler.breach[1]} < {a.floor}"
                rc = EXIT_FLOOR
                break
            if prc != 0:
                rec["result"] = f"FAILED phase {name} rc={prc}"
                rc = prc if 0 < prc < 256 else 1
                break
        sampler.stop_ev.set()
        sampler.join(timeout=5)
        sampler.take()
    for ref in a.image:
        rec["images"][ref] = image_id(ref)
    rec["var"], rec["data"] = sampler.summary(1), sampler.summary(2)
    rec["samples"] = len(sampler.samples)
    sampler.look_for_others()
    rec["concurrent_writers"] = sorted(sampler.others)
    rec["end"] = utc()
    rec["result"] = rec["result"] or "OK"
    with os.fdopen(os.open(os.path.join(out, "samples.tsv"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        for t, v, d in sampler.samples:
            f.write(f"{int(t)}\t{v}\t{d}\n")
    rpath = os.path.join(out, "receipt.json")
    with os.fdopen(os.open(rpath, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(rec, f, indent=2)
    digest = hashlib.sha256(open(rpath, "rb").read()).hexdigest()
    try:
        os.unlink(resv_path)
    except OSError:
        pass
    fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)
    released = utc()
    dip = (rec["var"].get("start") or 0) - (rec["var"].get("min") or 0)
    # A dip is learned only from a run that had /var to itself: another writer's bytes are not this job's.
    if rec["phases"] and dip > 0 and not sampler.others:
        with open(os.path.join(STATE, "dips.tsv"), "a") as f:
            f.write(f"{released}\t{a.project}\t{a.label}\t{dip}\n")
    if light:
        with open(os.path.join(STATE, "light-log.tsv"), "a") as f:
            f.write(f"{released}\t{a.project}\t{a.planned_bytes}\t{rec['var'].get('start')}\t"
                    f"{rec['var'].get('min')}\t{rec['var'].get('end')}\t{rec['result']}\t{rpath}\n")
    if a.next and not light:
        body = (f"from: {a.project}\nto: {a.next}, {COORD}\nkind: handoff\npriority: urgent\n\n"
                f"{a.project} RELEASES heavy-write.lock at {released} (host-window; flock -n free). "
                f"Next holder per QUEUE.md: {a.next}.\n\n"
                f"Result: {rec['result']}\n"
                f"/var start {rec['var'].get('start')} B, min {rec['var'].get('min')} B, end {rec['var'].get('end')} B; "
                f"floor {a.floor}.\n/data start {rec['data'].get('start')} B, min {rec['data'].get('min')} B, "
                f"end {rec['data'].get('end')} B.\n"
                f"Phases: " + ", ".join(f"{p['name']} rc={p['rc']}" for p in rec["phases"]) + "\n"
                f"Receipt: {rpath} sha256 {digest}\n")
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M")
        boxes = [a.next, COORD]
        if a.next == COORD:
            # The standing `--next <coordinator>` used to leave the next holder waiting until the coordinator read
            # its mail. Tell the first open queue line of another project directly; the coordinator gets the copy.
            nxt = next_in_queue(a.queue, exclude={a.project, COORD})
            if nxt:
                boxes.insert(0, nxt)
                body = body.replace(f"Next holder per QUEUE.md: {a.next}.", f"Next holder per QUEUE.md: {nxt} (first open line).")
        for box in dict.fromkeys(boxes):
            d = os.path.join(a.mail_root, box, "inbox")
            if os.path.isdir(d):
                p = os.path.join(d, f"{stamp}-{a.project}-window-released.md")
                if not os.path.exists(p):
                    with open(p, "w") as f:
                        f.write(body)
                    os.chmod(p, 0o664)
    print(json.dumps({"result": rec["result"], "receipt": rpath, "sha256": digest,
                      "var": rec["var"], "released": released}))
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
    for n, raw in enumerate(open(path), 1):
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


def cmd_retire(a):
    """Rule 6 removal by exact ID: every tag of the ID is listed and still points at it, no containers;
    no -f, no prune. An image with a tag that is not in the list is skipped. `TAG repo:tag` lines drop one tag
    from an image that keeps another tag; they never remove an image. The list must be the caller's own file,
    and a malformed line stops the run before anything is removed."""
    problem = list_file_problem(a.list)
    if problem:
        print(f"refused {a.list}: {problem}", file=sys.stderr)
        return 2
    wanted, untag, errors = parse_retire_list(a.list)
    if errors:
        for e in errors:
            print(f"error {e}", file=sys.stderr)
        print("refused: nothing removed; fix the list", file=sys.stderr)
        return 2
    rc = 0
    before = avail(DOCKER_FS)
    for tag in untag:
        full = image_id(tag)
        if not full:
            print(f"skip TAG {tag}: no such tag")
            continue
        tags = sh(["docker", "image", "inspect", full, "--format", "{{range .RepoTags}}{{println .}}{{end}}"]).stdout.split()
        if len(tags) < 2:
            print(f"skip TAG {tag}: the image's last tag; list it as `ID TAG` to remove the image")
            continue
        r = sh(["docker", "image", "rm", tag])
        rc = rc or (1 if r.returncode != 0 else 0)
        print(f"{'failed' if r.returncode else 'untagged'} {tag} {full.split(':')[-1][:12]}")
    for iid, listed in wanted.items():
        full = image_id(iid)
        moved = [t for t in listed if image_id(t) != full]
        if not full or moved:
            print(f"skip {' '.join(listed)}: {', '.join(moved) or iid} no longer at {iid}")
            continue
        tags = sh(["docker", "image", "inspect", full, "--format", "{{range .RepoTags}}{{println .}}{{end}}"]).stdout.split()
        extra = [t for t in tags if t not in listed]
        ctr = sh(["docker", "ps", "-aq", "--filter", f"ancestor={full}"]).stdout.split()
        if extra or ctr:
            print(f"skip {iid}: unlisted tags {extra} containers={len(ctr)}")
            continue
        failed = False
        for tag in listed:
            r = sh(["docker", "image", "rm", tag])
            failed = failed or r.returncode != 0
        state = "failed" if failed else ("tag-only" if image_id(full) else "removed")
        rc = rc or (1 if failed else 0)
        print(f"{state} {' '.join(listed)} {iid}")
    print(f"/var {before} -> {avail(DOCKER_FS)} delta {avail(DOCKER_FS) - before}")
    return rc


REF_RE = re.compile(r"[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9._-]+|sha256:[0-9a-f]{12,64}|\b[0-9a-f]{12}\b")


def classify(images, used, refs, toolchain, keep_newest=2):
    """Stage rule 6. images: [{"id","repo","tag","created"}]; used: set of full IDs a container uses;
    refs: set of tags / short IDs named by open plans; toolchain: set of digests or refs pinned by the project.
    Returns [(decision, reason, image)] with decision KEEP or RETIRE; nothing here removes anything."""
    by_repo = {}
    for im in images:
        by_repo.setdefault(im["repo"], []).append(im)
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
            if im["id"] in used:
                why.append("container")
            if im["id"] in newest:
                why.append(f"newest{keep_newest}")
            if tag in refs or short in refs or im["id"] in refs or f"sha256:{short}" in refs:
                why.append("open-plan")
            if im["id"] in toolchain or tag in toolchain or short in toolchain:
                why.append("toolchain")
            out.append(("KEEP" if why else "RETIRE", ",".join(why) or "superseded", im))
    return out


def cmd_plan_retire(a):
    """Propose a rule-6 retire list for the owner to confirm; writes `ID TAG` lines for `retire`."""
    rows = sh(["docker", "images", "--no-trunc", "--format", "{{json .}}"]).stdout.splitlines()
    images = []
    for ln in rows:
        r = json.loads(ln)
        if not any(r["Repository"].startswith(p) for p in a.prefix):
            continue
        created = sh(["docker", "image", "inspect", "-f", "{{.Created}}", r["ID"]]).stdout.strip()
        images.append({"id": r["ID"], "repo": r["Repository"], "tag": r["Tag"], "created": created, "size": r["Size"]})
    used = set(sh(["bash", "-c", "docker ps -aq | xargs -r docker inspect --format '{{.Image}}'"]).stdout.split())
    refs = set()
    for d in a.plans:
        for p in pathlib.Path(d).rglob("*.md"):
            try:
                refs.update(REF_RE.findall(p.read_text(errors="ignore")))
            except OSError:
                pass
    toolchain = set()
    for f in a.toolchain:
        for ln in open(f):
            ln = ln.split("#")[0].strip()
            if ln:
                toolchain.update(ln.split())
    res = classify(images, used, refs, toolchain, a.keep)
    lines = []
    for decision, why, im in res:
        print(f"{decision}\t{why}\t{im['id'].split(':')[-1][:12]}\t{im['repo']}:{im['tag']}\t{im['size']}\t{im['created'][:10]}")
        if decision == "RETIRE" and im["tag"] not in ("<none>", ""):
            lines.append(f"{im['id']} {im['repo']}:{im['tag']}")
    if a.write:
        problem = list_file_problem(a.write)
        if problem:
            print(f"refused --write {a.write}: {problem}", file=sys.stderr)
            return 2
        fd = os.open(a.write, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("# rule-6 proposal by host-window plan-retire; the owner confirms before retire\n")
            f.write("\n".join(lines) + ("\n" if lines else ""))
    print(f"# {sum(1 for d, _, _ in res if d == 'RETIRE')} RETIRE of {len(res)}; open plans scanned: {len(a.plans)}",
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
    r.add_argument("--rollback", action="append", default=[], metavar="SRC=DST")
    r.add_argument("--phase", action="append", default=[], metavar="NAME=COMMAND")
    r.add_argument("--image", action="append", default=[], help="image refs whose IDs go into the receipt")
    r.add_argument("--mail-root", default=None)
    pr = sub.add_parser("plan-retire", help="propose a rule-6 retire list (prints KEEP/RETIRE with reasons)")
    pr.add_argument("--prefix", action="append", required=True, help="image repository prefix owned by the project")
    pr.add_argument("--plans", action="append", default=[], help="open plan directory (e.g. @dev/active); repeat")
    pr.add_argument("--toolchain", action="append", default=[], help="checked-in toolchain list (digests/refs)")
    pr.add_argument("--keep", type=int, default=2, help="newest image IDs kept per repository (current + previous)")
    pr.add_argument("--write", help="write the RETIRE lines as an `ID TAG` list for retire (your own file, mode 0600)")
    t = sub.add_parser("retire")
    t.add_argument("list", help="your own file (not group/world-writable): `ID TAG` lines, `TAG repo:tag` to untag")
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
