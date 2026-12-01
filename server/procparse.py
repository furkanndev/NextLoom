"""Pure /proc, cgroup, event detection, and blackbox storage logic (stdlib only)."""

from __future__ import annotations

import re

_DOCKER_RE = re.compile(r"(?:docker-|/docker/)([0-9a-f]{64})(?:\.scope|/|$)")
_AVG10_RE = re.compile(r"\bavg10=([0-9]+(?:\.[0-9]+)?)")
_RBYTES_RE = re.compile(r"\brbytes=(\d+)")
_WBYTES_RE = re.compile(r"\bwbytes=(\d+)")

PROTECTED_NAMES: tuple[str, ...] = (
    "systemd",
    "sshd",
    "dockerd",
    "containerd",
    "containerd-shim",
    "containerd-shim-runc-v2",
    "dbus-daemon",
    "systemd-journald",
    "init",
)


def parse_stat(text: str) -> dict:
    """Parse /proc/<pid>/stat handling spaces and parentheses in comm."""
    lpar = text.index("(")
    rpar = text.rindex(")")
    pid = int(text[:lpar].strip())
    comm = text[lpar + 1 : rpar]
    rest = text[rpar + 1 :].split()
    return {
        "pid": pid,
        "comm": comm,
        "state": rest[0],
        "ppid": int(rest[1]),
        "utime": int(rest[11]),
        "stime": int(rest[12]),
        "starttime": int(rest[19]),
    }


def parse_status(text: str) -> dict:
    """Parse Uid, Threads, and VmRSS (kB) from /proc/<pid>/status."""
    uid = 0
    rss_kb = 0
    threads = 1
    for line in text.splitlines():
        if line.startswith("Uid:"):
            parts = line.split()
            if len(parts) >= 2:
                uid = int(parts[1])
        elif line.startswith("VmRSS:"):
            parts = line.split()
            if len(parts) >= 2:
                rss_kb = int(parts[1])
        elif line.startswith("Threads:"):
            parts = line.split()
            if len(parts) >= 2:
                threads = int(parts[1])
    return {"uid": uid, "rss_kb": rss_kb, "threads": threads}


def classify_cgroup(text: str) -> tuple[str, str]:
    """Classify a /proc/<pid>/cgroup string into (kind, key)."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ("system", "system")

    chosen = None
    for ln in lines:
        if ln.startswith("0::"):
            chosen = ln
            break
    if chosen is None:
        for ln in lines:
            if ":name=systemd:" in ln:
                chosen = ln
                break
    if chosen is None:
        chosen = lines[0]

    parts = chosen.split(":", 2)
    path = parts[2] if len(parts) == 3 else chosen

    m = _DOCKER_RE.search(path)
    if m:
        return ("docker", m.group(1))
    if "user.slice" in path:
        return ("session", "session")
    for seg in reversed(path.split("/")):
        if seg.endswith(".service"):
            return ("service", seg)
    return ("system", "system")


def parse_io_stat(text: str) -> tuple[int, int]:
    """Sum rbytes and wbytes across all devices in cgroup io.stat."""
    rbytes = 0
    wbytes = 0
    for line in text.splitlines():
        rm = _RBYTES_RE.search(line)
        if rm:
            rbytes += int(rm.group(1))
        wm = _WBYTES_RE.search(line)
        if wm:
            wbytes += int(wm.group(1))
    return (rbytes, wbytes)


def parse_psi(text: str) -> float | None:
    """Return 'some avg10' from /proc/pressure/* or None if unavailable."""
    for line in text.splitlines():
        if line.startswith("some "):
            m = _AVG10_RE.search(line)
            if m:
                return float(m.group(1))
    return None


def parse_vmstat_swap(text: str) -> tuple[int, int]:
    """Return (pswpin, pswpout) page counts from /proc/vmstat."""
    pswpin = 0
    pswpout = 0
    for line in text.splitlines():
        if line.startswith("pswpin "):
            pswpin = int(line.split()[1])
        elif line.startswith("pswpout "):
            pswpout = int(line.split()[1])
    return (pswpin, pswpout)


def cpu_percent(prev_ticks: int, cur_ticks: int, dt: float, hz: int = 100) -> float:
    """Compute CPU percentage from tick delta over dt seconds."""
    if dt <= 0 or hz <= 0 or cur_ticks < prev_ticks:
        return 0.0
    return ((cur_ticks - prev_ticks) / hz) / dt * 100.0


def is_protected(
    pid: int,
    name: str,
    kind: str,
    key: str,
    panel_pids: set[int],
    kthread: bool,
) -> bool:
    """Return True if terminating this process should be blocked."""
    if pid == 1 or kthread or pid in panel_pids:
        return True
    if key == "nextloom.service":
        return True
    if name in PROTECTED_NAMES or name.startswith("systemd"):
        return True
    return False
