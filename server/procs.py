"""Live process collector, blackbox sampler loop, and HTTP endpoints."""

from __future__ import annotations

import asyncio
import datetime
import os
import signal
import sys
import time
from pathlib import Path

try:
    import pwd
except ImportError:
    pwd = None

try:
    from aiohttp import web
except ImportError:
    web = None

import features as F
from procparse import (
    BlackboxStore,
    EventDetector,
    Ring,
    Sample,
    Usage,
    classify_cgroup,
    cpu_percent,
    estimate_disk_full,
    is_protected,
    parse_io_stat,
    parse_oom_lines,
    parse_psi,
    parse_stat,
    parse_status,
    parse_vmstat_swap,
)


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _read_cmdline(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    if not raw:
        return ""
    return raw.replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()[:300]


def _cgroup_rel_path(cg_text: str) -> str | None:
    for line in cg_text.splitlines():
        ln = line.strip()
        if ln.startswith("0::"):
            return ln.split(":", 2)[2].lstrip("/")
    return None


def _top_n(d: dict[str, float | int], n: int = 5) -> list[dict]:
    ranked = sorted(((k, v) for k, v in d.items() if v > 0), key=lambda x: x[1], reverse=True)[:n]
    return [{"label": k, "value": round(v, 2) if isinstance(v, float) else v} for k, v in ranked]


class Collector:
    """Samples /proc and cgroup v2 counters and feeds EventDetector + BlackboxStore."""

    def __init__(
        self,
        proc_root: Path = Path("/proc"),
        cg_root: Path = Path("/sys/fs/cgroup"),
        store: BlackboxStore | None = None,
        hz: int | None = None,
        panel_pids: set[int] | None = None,
    ) -> None:
        self.proc_root = Path(proc_root)
        self.cg_root = Path(cg_root)
        self.store = store
        if hz is not None:
            self.hz = hz
        elif hasattr(os, "sysconf"):
            try:
                self.hz = os.sysconf("SC_CLK_TCK")
            except (ValueError, OSError):
                self.hz = 100
        else:
            self.hz = 100
        self._panel_pids = panel_pids if panel_pids is not None else {os.getpid(), os.getppid()}
        self.names: dict[str, str] = {}
        self.ring = Ring(720)
        self.detector = EventDetector()

        self._prev_procs: dict[tuple[int, int], int] = {}
        self._prev_io: dict[str, tuple[int, int]] = {}
        self._prev_swap: tuple[int, int] | None = None
        self._prev_t: float | None = None
        self._cur_hour: int | None = None
        self._last_prune: int = 0

        self._hour_cpu: dict[str, float] = {}
        self._hour_mem: dict[str, int] = {}
        self._hour_io: dict[str, int] = {}

        self._last_procs: list[dict] = []
        self._last_cpu_map: dict[tuple[int, int], float] = {}
        self._last_groups: list[dict] = []
        self._uid_cache: dict[int, str] = {}
        self._seen_ooms: list[tuple[int, int, str]] = []
        if self.store is not None:
            cutoff = int(time.time()) - 86400
            for ev in self.store.events(cutoff):
                if ev.get("kind") == "oom" and "pid" in ev and "comm" in ev:
                    self._seen_ooms.append((int(ev.get("start", 0)), int(ev["pid"]), str(ev["comm"])))

    def _uid_name(self, uid: int) -> str:
        if uid in self._uid_cache:
            return self._uid_cache[uid]
        name = str(uid)
        if pwd is not None:
            try:
                name = pwd.getpwuid(uid).pw_name
            except KeyError:
                pass
        self._uid_cache[uid] = name
        return name

    def _group_label(self, kind: str, key: str) -> str:
        if kind == "docker":
            return f"{self.names.get(key) or key[:12]} (Docker)"
        if kind == "service":
            return key
        if kind == "session":
            return "Kullanıcı oturumu"
        return "Sistem"

    def _iter_pids(self) -> list[int]:
        pids: list[int] = []
        try:
            for entry in self.proc_root.iterdir():
                if entry.name.isdigit():
                    pids.append(int(entry.name))
        except OSError:
            pass
        return pids

    def _read_proc_entry(self, pid: int) -> dict | None:
        pdir = self.proc_root / str(pid)
        stat_txt = _read_text(pdir / "stat")
        status_txt = _read_text(pdir / "status")
        cg_txt = _read_text(pdir / "cgroup")
        if stat_txt is None or status_txt is None or cg_txt is None:
            return None
        try:
            st = parse_stat(stat_txt)
            su = parse_status(status_txt)
        except (ValueError, IndexError):
            return None
        kind, key = classify_cgroup(cg_txt)
        label = self._group_label(kind, key)
        kthread = st["ppid"] == 2 or (st["ppid"] == 0 and pid != 1)
        return {
            "pid": pid,
            "starttime": st["starttime"],
            "name": st["comm"],
            "uid": su["uid"],
            "user": self._uid_name(su["uid"]),
            "rss": su["rss_kb"] * 1024,
            "threads": su["threads"],
            "ppid": st["ppid"],
            "state": st["state"],
            "ticks": st["utime"] + st["stime"],
            "nice": st["nice"],
            "kind": kind,
            "key": key,
            "label": label,
            "kthread": kthread,
            "protected": is_protected(pid, st["comm"], kind, key, self._panel_pids, kthread),
            "cg_rel": _cgroup_rel_path(cg_txt),
        }

    def sample_once(self, now: float, metrics: dict, th: dict) -> None:
        if th:
            self.detector.update_thresholds(th)
        dt = (now - self._prev_t) if self._prev_t is not None else 0.0
        cur_procs: dict[tuple[int, int], int] = {}
        cpu_map: dict[tuple[int, int], float] = {}
        procs_out: list[dict] = []

        grp_meta: dict[str, tuple[str, str]] = {}
        grp_cpu: dict[str, float] = {}
        grp_rss: dict[str, int] = {}
        grp_cg_paths: dict[str, set[str]] = {}
        usage_cpu: dict[str, float] = {}

        for pid in self._iter_pids():
            info = self._read_proc_entry(pid)
            if info is None:
                continue
            pkey = (pid, info["starttime"])
            ticks = info["ticks"]
            cur_procs[pkey] = ticks
            prev_ticks = self._prev_procs.get(pkey)
            if prev_ticks is not None and dt > 0:
                pct = round(cpu_percent(prev_ticks, ticks, dt, self.hz), 1)
                cpu_s = max(0, ticks - prev_ticks) / self.hz
            else:
                pct = 0.0
                cpu_s = 0.0
            cpu_map[pkey] = pct

            label = info["label"]
            grp_meta[label] = (info["kind"], info["key"])
            grp_cpu[label] = grp_cpu.get(label, 0.0) + pct
            grp_rss[label] = grp_rss.get(label, 0) + info["rss"]
            if info["cg_rel"]:
                grp_cg_paths.setdefault(label, set()).add(info["cg_rel"])
            usage_cpu[label] = usage_cpu.get(label, 0.0) + cpu_s
            self._hour_cpu[label] = self._hour_cpu.get(label, 0.0) + cpu_s

            procs_out.append(
                {
                    "pid": pid,
                    "starttime": info["starttime"],
                    "name": info["name"],
                    "uid": info["uid"],
                    "user": info["user"],
                    "cpu": pct,
                    "rss": info["rss"],
                    "ppid": info["ppid"],
                    "state": info["state"],
                    "kind": info["kind"],
                    "key": info["key"],
                    "label": label,
                    "protected": info["protected"],
                    "kthread": info["kthread"],
                }
            )

        for label, rss_val in grp_rss.items():
            if rss_val > self._hour_mem.get(label, 0):
                self._hour_mem[label] = rss_val

        cur_io: dict[str, tuple[int, int]] = {}
        usage_io: dict[str, int] = {}
        groups_out: list[dict] = []
        for label, (kind, key) in grp_meta.items():
            r_tot = 0
            w_tot = 0
            has_io = False
            for rel in grp_cg_paths.get(label, ()):
                io_txt = _read_text(self.cg_root / rel / "io.stat")
                if io_txt is not None:
                    has_io = True
                    r, w = parse_io_stat(io_txt)
                    r_tot += r
                    w_tot += w
            read_bps: int | None = None
            write_bps: int | None = None
            if has_io:
                cur_io[label] = (r_tot, w_tot)
                prev_rw = self._prev_io.get(label)
                if prev_rw is not None and dt > 0:
                    dr = max(0, r_tot - prev_rw[0])
                    dw = max(0, w_tot - prev_rw[1])
                    read_bps = int(dr / dt)
                    write_bps = int(dw / dt)
                    delta = dr + dw
                    usage_io[label] = delta
                    self._hour_io[label] = self._hour_io.get(label, 0) + delta
                else:
                    read_bps = 0
                    write_bps = 0

            groups_out.append(
                {
                    "label": label,
                    "kind": kind,
                    "key": key,
                    "cpu": round(grp_cpu.get(label, 0.0), 1),
                    "rss": grp_rss.get(label, 0),
                    "read_bps": read_bps,
                    "write_bps": write_bps,
                }
            )

        cur_hour = int(now // 3600) * 3600
        if self._cur_hour is not None and cur_hour != self._cur_hour and self.store is not None:
            self.store.append_hourly(
                {
                    "t": self._cur_hour,
                    "cpu": _top_n(self._hour_cpu, 5),
                    "mem": _top_n(self._hour_mem, 5),
                    "io": _top_n(self._hour_io, 5),
                }
            )
            disk_info = _root_disk_gb(metrics)
            if disk_info is not None:
                used_gb, total_gb, avail_gb = disk_info
                self.store.append_disk({"t": self._cur_hour, "used_gb": used_gb, "total_gb": total_gb, "avail_gb": avail_gb})
            self._hour_cpu.clear()
            self._hour_mem.clear()
            self._hour_io.clear()
            if int(now) - self._last_prune >= 86400:
                keep_days = int(th.get("bb_keep_days", 30)) if th else 30
                self.store.prune(int(now), keep_days=keep_days)
                self._last_prune = int(now)
        self._cur_hour = cur_hour

        psi_cpu = parse_psi(_read_text(self.proc_root / "pressure" / "cpu") or "")
        psi_io = parse_psi(_read_text(self.proc_root / "pressure" / "io") or "")
        vmstat_txt = _read_text(self.proc_root / "vmstat") or ""
        cur_swap = parse_vmstat_swap(vmstat_txt)
        swapin_bps = 0.0
        if self._prev_swap is not None and dt > 0:
            swapin_bps = max(0, cur_swap[0] - self._prev_swap[0]) * 4096 / dt
        self._prev_swap = cur_swap

        mem_total = metrics.get("mem_total") or 0
        mem_used = metrics.get("mem_used") or 0
        mem_avail_pct = (100.0 - 100.0 * mem_used / mem_total) if mem_total > 0 else 100.0

        sample = Sample(
            t=int(now),
            cpu=float(metrics.get("cpu") or 0.0),
            iowait=float(metrics.get("iowait") or 0.0),
            psi_cpu=psi_cpu,
            psi_io=psi_io,
            mem_avail_pct=mem_avail_pct,
            swapin_bps=swapin_bps,
            temp=metrics.get("temp"),
            temp_warn=float(th.get("temp_warn", 75.0)),
            temp_bad=float(th.get("temp_bad", 85.0)),
        )
        usage = Usage(cpu=usage_cpu, io=usage_io, mem=dict(grp_rss))
        closed = self.detector.feed(sample, usage)
        if self.store is not None:
            for ev in closed:
                self.store.append_event(ev)

        top_procs = sorted(procs_out, key=lambda p: p["cpu"], reverse=True)[:5]
        top_groups = sorted(
            groups_out,
            key=lambda g: ((g["read_bps"] or 0) + (g["write_bps"] or 0), g["cpu"]),
            reverse=True,
        )[:3]
        self.ring.push(int(now), top_procs, top_groups)

        self._prev_procs = cur_procs
        self._prev_io = cur_io
        self._prev_t = now
        self._last_procs = procs_out
        self._last_cpu_map = cpu_map
        self._last_groups = groups_out

    def full_list(self) -> list[dict]:
        out: list[dict] = []
        for pid in self._iter_pids():
            info = self._read_proc_entry(pid)
            if info is None:
                continue
            pkey = (pid, info["starttime"])
            cmd = _read_cmdline(self.proc_root / str(pid) / "cmdline")
            kthread = info["kthread"] or (cmd == "" and info["ppid"] == 2)
            out.append(
                {
                    "pid": pid,
                    "starttime": info["starttime"],
                    "name": info["name"],
                    "uid": info["uid"],
                    "user": info["user"],
                    "cpu": self._last_cpu_map.get(pkey, 0.0),
                    "rss": info["rss"],
                    "ppid": info["ppid"],
                    "state": info["state"],
                    "kind": info["kind"],
                    "key": info["key"],
                    "label": info["label"],
                    "container": self.names.get(info["key"]) if info["kind"] == "docker" else None,   # Genel Bakis: "Servisi durdur"
                    "protected": is_protected(pid, info["name"], info["kind"], info["key"], self._panel_pids, kthread),
                    "kthread": kthread,
                    "cmd": cmd,
                }
            )
        return out

    def proc_detail(self, pid: int) -> dict | None:
        info = self._read_proc_entry(pid)
        if info is None:
            return None
        cmd = _read_cmdline(self.proc_root / str(pid) / "cmdline")
        uptime_s = None
        up_txt = _read_text(self.proc_root / "uptime")
        if up_txt:
            try:
                sys_up = float(up_txt.split()[0])
                uptime_s = max(0, int(sys_up - info["starttime"] / self.hz))
            except (ValueError, IndexError):
                pass
        ports: list[int] | None = None
        fd_dir = self.proc_root / str(pid) / "fd"
        try:
            inodes: set[str] = set()
            for fd in fd_dir.iterdir():
                try:
                    target = os.readlink(fd)
                    if target.startswith("socket:[") and target.endswith("]"):
                        inodes.add(target[8:-1])
                except OSError:
                    continue
            if inodes:
                ports = self._listening_ports(inodes)
            else:
                ports = []
        except OSError:
            ports = None

        return {
            "pid": pid,
            "starttime": info["starttime"],
            "name": info["name"],
            "user": info["user"],
            "kind": info["kind"],
            "key": info["key"],
            "label": info["label"],
            "protected": info["protected"],
            "kthread": info["kthread"],
            "state": info["state"],          # "Z": kapanmis, ust islemin toplamasini bekliyor
            "cmd": cmd,
            "threads": info["threads"],
            "nice": info["nice"],
            "uptime_s": uptime_s,
            "ports": ports,
            "rss": info["rss"],
            "cpu": self._last_cpu_map.get((pid, info["starttime"]), 0.0),
        }

    def _listening_ports(self, inodes: set[str]) -> list[int]:
        found: set[int] = set()
        for fname in ("tcp", "tcp6"):
            txt = _read_text(self.proc_root / "net" / fname)
            if not txt:
                continue
            for line in txt.splitlines()[1:]:
                parts = line.split()
                if len(parts) < 10:
                    continue
                if parts[3] == "0A" and parts[9] in inodes:
                    try:
                        found.add(int(parts[1].split(":")[1], 16))
                    except (ValueError, IndexError):
                        pass
        return sorted(found)

    def groups(self) -> list[dict]:
        return list(self._last_groups)

    def ingest_oom_text(self, text: str) -> list[dict]:
        """Parse kernel OOM lines, deduplicate against seen OOMs, and persist new events."""
        added: list[dict] = []
        for ev in parse_oom_lines(text):
            ts, pid, comm = ev["start"], ev["pid"], ev["comm"]
            if any(p == pid and c == comm and abs(t - ts) <= 5 for t, p, c in self._seen_ooms):
                continue
            self._seen_ooms.append((ts, pid, comm))
            if len(self._seen_ooms) > 200:
                self._seen_ooms = self._seen_ooms[-200:]
            rec = {k: v for k, v in ev.items() if k != "ts"}
            if self.store is not None:
                self.store.append_event(rec)
            added.append(rec)
        return added

    def disk_forecast(self, metrics: dict | None = None) -> dict | None:
        if self.store is None:
            return None
        since = int(time.time()) - 7 * 86400
        samples = self.store.disk_samples(since)
        disk_info = _root_disk_gb(metrics or {})
        if disk_info is not None:
            _, total_gb, avail_gb = disk_info
        elif samples:
            last = samples[-1]
            total_gb = float(last.get("total_gb", 0))
            avail_gb = last.get("avail_gb")
        else:
            return None
        return estimate_disk_full(samples, total_gb=total_gb, avail_gb=avail_gb)


def _root_disk_gb(metrics: dict) -> tuple[float, float, float] | None:
    if hasattr(os, "statvfs"):
        try:
            st = os.statvfs("/")
            total_gb = round(st.f_blocks * st.f_frsize / 1e9, 2)
            avail_gb = round(st.f_bavail * st.f_frsize / 1e9, 2)
            used_gb = round((st.f_blocks - st.f_bfree) * st.f_frsize / 1e9, 2)
            if total_gb > 0:
                return (used_gb, total_gb, avail_gb)
        except OSError:
            pass
    tot = float(metrics.get("disk_total") or 0)
    used = float(metrics.get("disk_used") or 0)
    if tot > 0:
        return (used, tot, max(0.0, tot - used))
    return None


def check_signal(
    proc_root: Path,
    pid: int,
    starttime: int,
    panel_pids: set[int],
    protected_msg: str = "Bu işlem korumalı; sonlandırılamaz.",
) -> str | None:
    """Validate that pid still has the expected starttime and is not protected."""
    if pid < 1:
        return "Geçersiz PID."
    pdir = Path(proc_root) / str(pid)
    stat_txt = _read_text(pdir / "stat")
    cg_txt = _read_text(pdir / "cgroup")
    if stat_txt is None or cg_txt is None:
        return "İşlem artık yok ya da değişti."
    try:
        st = parse_stat(stat_txt)
    except (ValueError, IndexError):
        return "İşlem artık yok ya da değişti."
    if st["starttime"] != starttime:
        return "İşlem artık yok ya da değişti."
    kind, key = classify_cgroup(cg_txt)
    kthread = st["ppid"] == 2 or (st["ppid"] == 0 and pid != 1)
    if is_protected(pid, st["comm"], kind, key, panel_pids, kthread):
        return protected_msg
    return None


def register(app, core) -> None:
    store = BlackboxStore(core.DATA / "blackbox")
    collector = Collector(store=store)
    app["procs_collector"] = collector
    core.disk_forecast = lambda: collector.disk_forecast(core.METRICS.latest if hasattr(core, "METRICS") else {})

    async def refresh_docker_names() -> None:
        rc, out = await F.sh("docker", "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}", timeout=5)
        if rc == 0:
            names: dict[str, str] = {}
            for line in out.splitlines():
                parts = line.strip().split(None, 1)
                if len(parts) == 2:
                    names[parts[0]] = parts[1]
            collector.names = names

    _notify_titles = {
        "cpu": "Slowdown: CPU",
        "io": "Slowdown: Disk",
        "mem": "Slowdown: Memory",
        "temp": "Slowdown: Temperature",
        "oom": "Out of Memory (OOM)",
    }
    notify_cooldowns: dict[str, float] = {}
    bg_tasks: set[asyncio.Task] = set()

    def fire_notify(kind: str, text: str) -> None:
        fn = getattr(core, "notify_send", None)
        if not fn or not text:
            return
        now_t = time.time()
        cd = 60 if kind == "oom" else 1800
        if now_t - notify_cooldowns.get(kind, 0.0) < cd:
            return
        notify_cooldowns[kind] = now_t
        title = _notify_titles.get(kind, f"Slowdown: {kind}")

        async def _send():
            try:
                await fn(title, text)
            except Exception:
                pass

        t = asyncio.create_task(_send())
        bg_tasks.add(t)
        t.add_done_callback(bg_tasks.discard)

    async def poll_oom() -> tuple[bool, list[dict]]:
        rc, out = await F.sh("journalctl", "-k", "--since", "-5 minutes", "-n", "500", "--no-pager", "-o", "short-unix", timeout=8)
        if rc != 0:
            rc, out = await F.sh("journalctl", "-k", "--since", "-5 minutes", "-n", "500", "--no-pager", "-o", "short-unix", sudo=True, timeout=8)
        if rc != 0:
            return False, []
        return True, collector.ingest_oom_text(out)

    async def procs_loop(a):
        warned_slow = False
        interval = 5
        last_names = 0.0
        last_oom = 0.0
        oom_backoff = 60

        async def loop():
            nonlocal warned_slow, interval, last_names, last_oom, oom_backoff
            while True:
                now = time.time()
                if now - last_names >= 60:
                    try:
                        await refresh_docker_names()
                    except Exception:
                        pass
                    last_names = now
                if now - last_oom >= oom_backoff:
                    try:
                        ok, new_ooms = await poll_oom()
                        oom_backoff = 60 if ok else 600
                        for ev in new_ooms:
                            fire_notify("oom", ev.get("diagnosis", ""))
                    except Exception:
                        oom_backoff = 600
                    last_oom = now
                t0 = time.perf_counter()
                try:
                    metrics = core.METRICS.latest if hasattr(core, "METRICS") else {}
                    th = core.thresholds() if hasattr(core, "thresholds") else {}
                    collector.sample_once(now, metrics, th)
                    for ev in collector.detector.pop_opened():
                        fire_notify(ev["kind"], ev.get("diagnosis", ""))
                except Exception as e:
                    print("procs:", e, file=sys.stderr)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                if elapsed_ms > 250.0 and interval == 5:
                    interval = 10
                    if not warned_slow:
                        warned_slow = True
                        print(f"procs: sample took {elapsed_ms:.0f}ms (>250ms), slowing interval to 10s", file=sys.stderr)
                await asyncio.sleep(interval)

        a["procs_task"] = asyncio.create_task(loop())
        yield
        a["procs_task"].cancel()
        for t in list(bg_tasks):
            t.cancel()

    app.cleanup_ctx.append(procs_loop)

    async def api_procs(request):
        return web.json_response({"procs": collector.full_list()})

    async def api_proc_groups(request):
        return web.json_response({"groups": collector.groups()})

    async def api_proc_detail(request):
        try:
            pid = int(request.match_info["pid"])
        except ValueError:
            return F.bad("Geçersiz PID.")
        d = collector.proc_detail(pid)
        if d is None:
            return F.bad("İşlem bulunamadı.", 404)
        return web.json_response(d)

    async def api_bb_at(request):
        try:
            t = int(float(request.query.get("t", "0")))
        except ValueError:
            return F.bad("Geçersiz zaman.")
        return web.json_response({"snapshot": collector.ring.at(t)})

    async def api_bb_events(request):
        now = int(time.time())
        try:
            since = int(float(request.query.get("since", str(now - 30 * 86400))))
        except ValueError:
            return F.bad("Geçersiz zaman.")
        return web.json_response(
            {
                "events": store.events(since),
                "open": collector.detector.open_events(now),
            }
        )

    async def api_bb_hourly(request):
        day = request.query.get("day", "")
        try:
            dt_obj = datetime.datetime.strptime(day, "%Y-%m-%d")
        except ValueError:
            return F.bad("Geçersiz tarih (YYYY-MM-DD).")
        start = int(dt_obj.timestamp())
        end = start + 86399
        return web.json_response({"day": day, "hours": store.hourly(start, end)})

    async def api_bb_disk_forecast(request):
        return web.json_response({"forecast": core.disk_forecast()})

    async def api_proc_signal(request):
        try:
            pid = int(request.match_info["pid"])
        except ValueError:
            return F.bad("Geçersiz PID.")
        if pid < 1:
            return F.bad("Geçersiz PID.")
        try:
            body = await request.json()
        except Exception:
            return F.bad("Geçersiz istek gövdesi.")
        sig = body.get("sig")
        if sig not in ("term", "kill"):
            return F.bad("Geçersiz sinyal.")
        raw_st = body.get("starttime")
        if isinstance(raw_st, bool):
            return F.bad("Geçersiz starttime.")
        try:
            starttime = int(raw_st)
        except (TypeError, ValueError):
            return F.bad("Geçersiz starttime.")
        await F.reauth(core, request, body.get("password", ""))

        err = check_signal(collector.proc_root, pid, starttime, collector._panel_pids)
        if err:
            return F.bad(err)

        pdir = collector.proc_root / str(pid)
        stat_txt = _read_text(pdir / "stat")
        status_txt = _read_text(pdir / "status")
        name = parse_stat(stat_txt)["comm"] if stat_txt else str(pid)
        uid = parse_status(status_txt)["uid"] if status_txt else -1

        signum = signal.SIGTERM if sig == "term" else signal.SIGKILL
        if hasattr(os, "getuid") and uid == os.getuid():
            try:
                os.kill(pid, signum)
            except ProcessLookupError:
                return F.bad("İşlem artık yok ya da değişti.")
            except PermissionError:
                return F.bad("Bu işlemi sonlandırmak için yetki yok.", 403)
        else:
            flag = "-TERM" if sig == "term" else "-KILL"
            rc, _ = await F.sh("kill", flag, str(pid), sudo=True, mut=True)
            if rc != 0:
                return F.bad("Bu işlemi sonlandırmak için yetki yok (parolasız sudo kurulu değil).", 403)

        core.audit(request, "islem.sonlandir", f"{pid} {name} {sig}")
        return web.json_response({"ok": True})

    async def api_proc_nice(request):
        try:
            pid = int(request.match_info["pid"])
        except ValueError:
            return F.bad("Geçersiz PID.")
        if pid < 1:
            return F.bad("Geçersiz PID.")
        try:
            body = await request.json()
        except Exception:
            return F.bad("Geçersiz istek gövdesi.")
        raw_nice = body.get("nice")
        if isinstance(raw_nice, bool):
            return F.bad("Geçersiz öncelik değeri.")
        try:
            nice_val = int(raw_nice)
        except (TypeError, ValueError):
            return F.bad("Geçersiz öncelik değeri.")
        if not 0 <= nice_val <= 19:
            return F.bad("Öncelik değeri 0 ile 19 arasında olmalıdır.")
        raw_st = body.get("starttime")
        if isinstance(raw_st, bool):
            return F.bad("Geçersiz starttime.")
        try:
            starttime = int(raw_st)
        except (TypeError, ValueError):
            return F.bad("Geçersiz starttime.")
        await F.reauth(core, request, body.get("password", ""))

        err = check_signal(
            collector.proc_root,
            pid,
            starttime,
            collector._panel_pids,
            protected_msg="Bu işlem korumalı; önceliği değiştirilemez.",
        )
        if err:
            return F.bad(err)

        pdir = collector.proc_root / str(pid)
        stat_txt = _read_text(pdir / "stat")
        status_txt = _read_text(pdir / "status")
        st_parsed = parse_stat(stat_txt) if stat_txt else {"comm": str(pid), "nice": 0}
        name = st_parsed["comm"]
        cur_nice = st_parsed["nice"]
        uid = parse_status(status_txt)["uid"] if status_txt else -1

        tids: list[int] = []
        task_dir = pdir / "task"
        try:
            for entry in task_dir.iterdir():
                if entry.name.isdigit():
                    tids.append(int(entry.name))
        except OSError:
            pass
        if not tids:
            tids = [pid]

        done = False
        if hasattr(os, "getuid") and hasattr(os, "setpriority") and uid == os.getuid() and nice_val >= cur_nice:
            try:
                for tid in tids:
                    os.setpriority(os.PRIO_PROCESS, tid, nice_val)
                done = True
            except ProcessLookupError:
                return F.bad("İşlem artık yok ya da değişti.")
            except PermissionError:
                done = False

        if not done:
            rc, _ = await F.sh("renice", "-n", str(nice_val), "-p", *[str(t) for t in tids], sudo=True, mut=True)
            if rc != 0:
                return F.bad("Öncelik değiştirme yetkisi yok (parolasız sudo kurulu değil).", 403)

        core.audit(request, "islem.oncelik", f"{pid} {name} nice={nice_val}")
        return web.json_response({"ok": True, "nice": nice_val})

    r = app.router
    r.add_get("/api/procs", api_procs)
    r.add_get("/api/procs/groups", api_proc_groups)
    r.add_get("/api/procs/{pid}", api_proc_detail)
    r.add_post("/api/procs/{pid}/signal", api_proc_signal)
    r.add_post("/api/procs/{pid}/nice", api_proc_nice)
    r.add_get("/api/blackbox/at", api_bb_at)
    r.add_get("/api/blackbox/events", api_bb_events)
    r.add_get("/api/blackbox/hourly", api_bb_hourly)
    r.add_get("/api/blackbox/disk-forecast", api_bb_disk_forecast)
