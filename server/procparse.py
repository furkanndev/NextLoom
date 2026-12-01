"""Pure /proc, cgroup, event detection, and blackbox storage logic (stdlib only)."""

from __future__ import annotations

import json
import os
import posixpath
import re
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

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
        "nice": int(rest[16]),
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


THRESHOLDS: dict[str, int | float] = {
    "cpu_on": 85,
    "cpu_off": 70,
    "psi_cpu_on": 40,
    "io_on": 25,
    "io_off": 15,
    "psi_io_on": 30,
    "mem_avail_on": 8,
    "swapin_bps_on": 1_048_576,
    "start_after": 120,
    "end_after": 60,
    "merge_within": 300,
}

_KIND_NAMES = {
    "cpu": "İşlemci yükü",
    "io": "Disk darboğazı",
    "mem": "Bellek sıkışması",
    "temp": "Aşırı ısınma",
    "oom": "Bellek tükendi (OOM)",
}


@dataclass
class Sample:
    t: int
    cpu: float
    iowait: float
    psi_cpu: float | None
    psi_io: float | None
    mem_avail_pct: float
    swapin_bps: float
    temp: float | None
    temp_warn: float
    temp_bad: float


@dataclass
class Usage:
    cpu: dict[str, float] = field(default_factory=dict)
    io: dict[str, int] = field(default_factory=dict)
    mem: dict[str, int] = field(default_factory=dict)


def diagnose(kind: str, duration_s: int, culprits: list[dict]) -> str:
    """Build a human-readable Turkish diagnosis sentence for an event."""
    mins = max(1, round(duration_s / 60))
    head = f"{_KIND_NAMES.get(kind, kind)}, {mins} dk."
    if not culprits:
        return head
    top = culprits[0]
    if top["share"] >= 40:
        return f"{head} En büyük pay: {top['label']} %{int(top['share'])}."
    names = ", ".join(c["label"] for c in culprits[:3])
    return f"{head} Birden fazla servis: {names}."


def _build_culprits(usage_map: dict[str, float]) -> list[dict]:
    total = sum(v for v in usage_map.values() if v > 0)
    if total <= 0:
        return []
    ranked = sorted(((k, v) for k, v in usage_map.items() if v > 0), key=lambda x: x[1], reverse=True)[:5]
    return [{"label": label, "share": round(val / total * 100.0, 1)} for label, val in ranked]


def _kind_state(kind: str, s: Sample, th: dict) -> tuple[bool, bool, float]:
    if kind == "cpu":
        on = s.cpu >= th["cpu_on"] or (s.psi_cpu is not None and s.psi_cpu >= th["psi_cpu_on"])
        off = s.cpu < th["cpu_off"] and (s.psi_cpu is None or s.psi_cpu < th["psi_cpu_on"])
        return on, off, float(s.cpu)
    if kind == "io":
        on = s.iowait >= th["io_on"] or (s.psi_io is not None and s.psi_io >= th["psi_io_on"])
        off = s.iowait < th["io_off"] and (s.psi_io is None or s.psi_io < th["psi_io_on"])
        val = max(float(s.iowait), float(s.psi_io)) if s.psi_io is not None else float(s.iowait)
        return on, off, val
    if kind == "mem":
        on = s.mem_avail_pct < th["mem_avail_on"] or s.swapin_bps > th["swapin_bps_on"]
        return on, not on, float(round(100.0 - s.mem_avail_pct, 1))
    # temp
    on = s.temp is not None and s.temp >= s.temp_bad
    off = s.temp is None or s.temp < s.temp_warn
    return on, off, float(s.temp or 0.0)


class EventDetector:
    """Detect sustained resource bottlenecks and attribute culprits."""

    def __init__(self, thresholds: dict | None = None) -> None:
        self.th = dict(THRESHOLDS)
        if thresholds:
            self.update_thresholds(thresholds)
        self._states: dict[str, dict] = {
            k: {"above_since": None, "below_since": None, "active": None, "closing_since": None, "pending_usage": {}}
            for k in ("cpu", "io", "mem", "temp")
        }
        self._opened: list[dict] = []

    def update_thresholds(self, cfg: dict) -> None:
        """Update thresholds dynamically without resetting active incident states."""
        th = dict(THRESHOLDS)
        if "bb_cpu_on" in cfg:
            th["cpu_on"] = max(50, min(99, int(cfg["bb_cpu_on"])))
            th["cpu_off"] = min(70, th["cpu_on"] - 15)
        if "bb_io_on" in cfg:
            th["io_on"] = max(15, min(95, int(cfg["bb_io_on"])))
            th["io_off"] = min(15, th["io_on"] - 10)
        if "bb_mem_avail_on" in cfg:
            th["mem_avail_on"] = max(2, min(40, int(cfg["bb_mem_avail_on"])))
        if "bb_start_after" in cfg:
            th["start_after"] = max(30, min(600, int(cfg["bb_start_after"])))
        self.th = th

    def _add_usage(self, kind: str, acc: dict[str, float], u: Usage) -> None:
        if kind in ("cpu", "temp"):
            for label, v in u.cpu.items():
                acc[label] = acc.get(label, 0.0) + float(v)
        elif kind == "io":
            for label, v in u.io.items():
                acc[label] = acc.get(label, 0.0) + float(v)
        elif kind == "mem":
            for label, v in u.mem.items():
                fv = float(v)
                if fv > acc.get(label, 0.0):
                    acc[label] = fv

    def _accumulate(self, kind: str, active: dict, u: Usage, val: float) -> None:
        if val > active["peak"]:
            active["peak"] = val
        self._add_usage(kind, active["usage"], u)

    def _finalize(self, kind: str, active: dict, end_t: int) -> dict:
        culprits = _build_culprits(active["usage"])
        dur = max(0, end_t - active["start"])
        return {
            "kind": kind,
            "start": active["start"],
            "end": end_t,
            "peak": active["peak"],
            "culprits": culprits,
            "diagnosis": diagnose(kind, dur, culprits),
        }

    def feed(self, s: Sample, u: Usage) -> list[dict]:
        """Process one sample and return any events that finished closing."""
        closed: list[dict] = []
        th = self.th
        for kind, st in self._states.items():
            on, off, val = _kind_state(kind, s, th)
            active = st["active"]

            if active is None:
                if on:
                    if st["above_since"] is None:
                        st["above_since"] = s.t
                        st["pending_usage"] = {}
                    self._add_usage(kind, st["pending_usage"], u)
                    if s.t - st["above_since"] >= th["start_after"]:
                        active = {"start": st["above_since"], "peak": val, "usage": dict(st["pending_usage"]), "end": s.t}
                        st["pending_usage"] = {}
                        st["active"] = active
                        st["below_since"] = None
                        st["closing_since"] = None
                        self._opened.append(self._finalize(kind, active, s.t))
                else:
                    st["above_since"] = None
                    st["pending_usage"] = {}
                continue

            if st["closing_since"] is not None:
                if on:
                    st["closing_since"] = None
                    st["below_since"] = None
                    self._accumulate(kind, active, u, val)
                elif s.t - st["closing_since"] >= th["merge_within"]:
                    closed.append(self._finalize(kind, active, active["end"]))
                    st["active"] = None
                    st["above_since"] = None
                    st["below_since"] = None
                    st["closing_since"] = None
                    st["pending_usage"] = {}
                continue

            # Active and not yet closing
            self._accumulate(kind, active, u, val)
            if off:
                if st["below_since"] is None:
                    st["below_since"] = s.t
                if s.t - st["below_since"] >= th["end_after"]:
                    st["closing_since"] = s.t
                    active["end"] = s.t
            else:
                st["below_since"] = None

        return closed

    def pop_opened(self) -> list[dict]:
        """Return and clear events that newly opened since the last call."""
        out = list(self._opened)
        self._opened.clear()
        return out

    def open_events(self, now: int) -> list[dict]:
        """Return currently active (unclosed) events."""
        out: list[dict] = []
        for kind, st in self._states.items():
            active = st["active"]
            if active is not None:
                out.append(self._finalize(kind, active, now))
        return out


def _safe_chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


class BlackboxStore:
    """Append-only JSONL store for blackbox events and hourly summaries."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self._events_path = self.root / "events.jsonl"
        self._hourly_path = self.root / "hourly.jsonl"
        self._disk_path = self.root / "disk.jsonl"

    def _ensure_dir(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        _safe_chmod(self.root, 0o700)

    def _append(self, path: Path, rec: dict) -> None:
        self._ensure_dir()
        line = json.dumps(rec, ensure_ascii=False) + "\n"
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
        _safe_chmod(path, 0o600)

    def _read_jsonl(self, path: Path) -> list[dict]:
        if not path.exists():
            return []
        out: list[dict] = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        obj = json.loads(s)
                        if isinstance(obj, dict):
                            out.append(obj)
                    except ValueError:
                        continue
        except OSError:
            return []
        return out

    def append_event(self, ev: dict) -> None:
        self._append(self._events_path, ev)

    def append_hourly(self, rec: dict) -> None:
        self._append(self._hourly_path, rec)

    def append_disk(self, rec: dict) -> None:
        self._append(self._disk_path, rec)

    def disk_samples(self, since: int) -> list[dict]:
        items = [r for r in self._read_jsonl(self._disk_path) if r.get("t", 0) >= since]
        items.sort(key=lambda r: r.get("t", 0))
        return items

    def events(self, since: int) -> list[dict]:
        items = [e for e in self._read_jsonl(self._events_path) if e.get("end", e.get("start", 0)) >= since]
        items.sort(key=lambda e: (e.get("start", 0), e.get("end", 0)), reverse=True)
        return items

    def hourly(self, start: int, end: int) -> list[dict]:
        items = [r for r in self._read_jsonl(self._hourly_path) if start <= r.get("t", 0) <= end]
        items.sort(key=lambda r: r.get("t", 0))
        return items

    def _prune_file(self, path: Path, cutoff: int, time_key: str) -> None:
        if not path.exists():
            return
        kept = [r for r in self._read_jsonl(path) if r.get(time_key, 0) >= cutoff]
        tmp = path.with_suffix(".jsonl.tmp")
        self._ensure_dir()
        with open(tmp, "w", encoding="utf-8") as f:
            for r in kept:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        _safe_chmod(tmp, 0o600)
        os.replace(tmp, path)

    def prune(self, now: int, keep_days: int = 30) -> None:
        cutoff = int(now) - keep_days * 86400
        disk_cutoff = int(now) - max(keep_days, 7) * 86400
        self._prune_file(self._events_path, cutoff, "end")
        self._prune_file(self._hourly_path, cutoff, "t")
        self._prune_file(self._disk_path, disk_cutoff, "t")


class Ring:
    """In-memory ring buffer of recent process/group snapshots."""

    def __init__(self, maxlen: int = 720) -> None:
        self._buf: deque[dict] = deque(maxlen=maxlen)

    def push(self, t: int, procs: list[dict], groups: list[dict]) -> None:
        self._buf.append({"t": int(t), "procs": procs, "groups": groups})

    def at(self, t: int) -> dict | None:
        best = None
        best_diff = 11
        for item in self._buf:
            diff = abs(item["t"] - t)
            if diff < best_diff:
                best_diff = diff
                best = item
        return best


_OOM_KILLED_RE = re.compile(r"^(\d+(?:\.\d+)?)\s+.*?(?:Out of memory:\s+)?Killed process\s+(\d+)\s+\((.+?)\)\s+total-vm:")
_TIMER_UNIT_RE = re.compile(r"^[a-zA-Z0-9_][a-zA-Z0-9_.@-]*\.timer$")
_VIRTUAL_PREFIXES = ("/proc", "/sys", "/dev", "/run")
_CRON_MACROS = {"@reboot", "@yearly", "@annually", "@monthly", "@weekly", "@daily", "@midnight", "@hourly"}


def parse_oom_lines(text: str) -> list[dict]:
    """Parse kernel OOM kill lines from 'journalctl -k -o short-unix'."""
    out: list[dict] = []
    seen: list[tuple[int, int, str]] = []
    for line in text.splitlines():
        m = _OOM_KILLED_RE.search(line)
        if not m:
            continue
        ts = int(float(m.group(1)))
        pid = int(m.group(2))
        comm = m.group(3)
        if any(p == pid and c == comm and abs(t - ts) <= 5 for t, p, c in seen):
            continue
        seen.append((ts, pid, comm))
        out.append(
            {
                "kind": "oom",
                "ts": ts,
                "start": ts,
                "end": ts,
                "pid": pid,
                "comm": comm,
                "peak": 100.0,
                "culprits": [{"label": f"{comm} (PID {pid})", "share": 100.0}],
                "diagnosis": f"Bellek tükendi (OOM): {comm} (PID {pid}) çekirdek tarafından sonlandırıldı.",
            }
        )
    return out


def estimate_disk_full(
    samples: list[dict],
    total_gb: float,
    avail_gb: float | None = None,
    min_span_s: int = 21600,
) -> dict | None:
    """Estimate days until disk full using centered OLS over up to 7 days."""
    if total_gb <= 0:
        return None
    pts = sorted(
        ((int(s["t"]), float(s["used_gb"])) for s in samples if "t" in s and "used_gb" in s),
        key=lambda x: x[0],
    )
    if not pts:
        return None
    t_max = pts[-1][0]
    window = [(t, u) for t, u in pts if t >= t_max - 7 * 86400]
    if len(window) < 6:
        return None
    t_min = window[0][0]
    if t_max - t_min < min_span_s:
        return None

    xs = [(t - t_min) / 86400.0 for t, _ in window]
    ys = [u for _, u in window]
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 0:
        return None
    gb_per_day = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den

    latest_used = ys[-1]
    free_gb = avail_gb if avail_gb is not None else max(0.0, total_gb - latest_used)
    days_left = None
    if gb_per_day > 0.05 and free_gb >= 0:
        est = free_gb / gb_per_day
        if est <= 90.0:
            days_left = round(est, 1)

    return {
        "days_left": days_left,
        "gb_per_day": round(gb_per_day, 2),
        "used_gb": round(latest_used, 1),
        "total_gb": round(total_gb, 1),
        "avail_gb": round(free_gb, 1),
    }


def safe_browse_dir(path: str) -> str | None:
    """Validate and normalize an absolute POSIX directory path for du inspection."""
    if not isinstance(path, str) or not path or "\x00" in path or not path.startswith("/"):
        return None
    norm = posixpath.normpath(path)
    if not norm.startswith("/"):
        return None
    for vp in _VIRTUAL_PREFIXES:
        if norm == vp or norm.startswith(vp + "/"):
            return None
    return norm


def parse_du_bytes(text: str, root: str) -> list[dict]:
    """Parse 'du -x -B1 --max-depth=1' output into sorted child entries."""
    norm_root = root.rstrip("/") or "/"
    out: list[dict] = []
    for line in text.splitlines():
        if "\t" not in line:
            continue
        sz_s, path = line.split("\t", 1)
        sz_s = sz_s.strip()
        if not sz_s.isdigit():
            continue
        p = path.strip()
        if (p.rstrip("/") or "/") == norm_root:
            continue
        out.append({"path": p, "name": posixpath.basename(p.rstrip("/")) or p, "bytes": int(sz_s)})
    out.sort(key=lambda x: x["bytes"], reverse=True)
    return out


def validate_timer_unit(unit: str) -> bool:
    """Return True if unit is a safe, non-template systemd .timer name."""
    if not isinstance(unit, str) or ".." in unit or unit.endswith("@.timer"):
        return False
    return bool(_TIMER_UNIT_RE.match(unit))


def _usec_to_sec(v) -> int | None:
    if not isinstance(v, (int, float)) or v <= 0:
        return None
    return int(v // 1_000_000) if v > 10_000_000_000_000 else int(v)


def parse_systemd_timers(timers_json: str, unit_files_json: str = "[]") -> list[dict]:
    """Merge systemd list-timers JSON and list-unit-files JSON."""
    try:
        timers = json.loads(timers_json or "[]")
    except ValueError:
        timers = []
    try:
        files = json.loads(unit_files_json or "[]")
    except ValueError:
        files = []

    states: dict[str, str] = {}
    for f in files:
        if isinstance(f, dict) and f.get("unit_file"):
            states[f["unit_file"]] = str(f.get("state") or "unknown")

    by_unit: dict[str, dict] = {}
    for t in timers:
        if not isinstance(t, dict) or not t.get("unit"):
            continue
        u = t["unit"]
        by_unit[u] = {
            "unit": u,
            "activates": t.get("activates") or "",
            "next": _usec_to_sec(t.get("next")),
            "last": _usec_to_sec(t.get("last")),
            "state": states.get(u, "active"),
        }

    for u, st in states.items():
        if u not in by_unit:
            by_unit[u] = {
                "unit": u,
                "activates": u[:-6] + ".service" if u.endswith(".timer") else "",
                "next": None,
                "last": None,
                "state": st,
            }

    return sorted(by_unit.values(), key=lambda x: x["unit"])


def parse_crontab_lines(text: str, source: str = "kullanıcı", has_user_col: bool = False) -> list[dict]:
    """Parse user crontab or /etc/cron.d entries into display records."""
    rows: list[dict] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", line):
            continue
        parts = line.split()
        if parts[0].lower() in _CRON_MACROS:
            sched_len = 1
        elif len(parts) >= (7 if has_user_col else 6):
            sched_len = 5
        else:
            continue

        min_parts = sched_len + (2 if has_user_col else 1)
        if len(parts) < min_parts:
            continue
        schedule = " ".join(parts[:sched_len])
        if has_user_col:
            user = parts[sched_len]
            cmd = " ".join(parts[sched_len + 1 :])
        else:
            user = source
            cmd = " ".join(parts[sched_len:])
        rows.append({"schedule": schedule, "user": user, "cmd": cmd, "source": source})
    return rows
