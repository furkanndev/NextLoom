"""NextLoom - Iki yonlu Telegram bot komutlari, giris/SSH bildirimleri ve haftalik ozet."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import re
import time
from pathlib import Path

try:
    from aiohttp import ClientSession, ClientTimeout
except ImportError:  # Windows test ortaminda aiohttp olmayabilir
    ClientSession = ClientTimeout = None  # type: ignore[assignment]

_SSH_ACCEPT_RE = re.compile(r"Accepted\s+\S+\s+for\s+(\S+)\s+from\s+(\S+)")
_PROTECTED_REMOTE = {"caddy", "adguardhome", "tailscale"}


def is_authorized_telegram_msg(msg: dict, allowed_chat: str) -> bool:
    if not isinstance(msg, dict):
        return False
    want = str(allowed_chat or "").strip()
    if not want:
        return False
    chat_id = str((msg.get("chat") or {}).get("id", "")).strip()
    return bool(chat_id) and chat_id == want


def parse_bot_command(text: str) -> tuple[str, str]:
    s = str(text or "").strip()
    if not s.startswith("/"):
        return "", ""
    parts = s.split(None, 1)
    cmd = parts[0].split("@", 1)[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    return cmd, arg


def parse_ssh_login_lines(text: str) -> list[tuple[str, str, str]]:
    """Return [(line_key, user, ip), ...] for Accepted SSH login lines."""
    out: list[tuple[str, str, str]] = []
    for ln in (text or "").splitlines():
        m = _SSH_ACCEPT_RE.search(ln)
        if m:
            key = ln.strip()[:160]
            out.append((key, m.group(1), m.group(2)))
    return out


def register(app, core) -> None:
    import features as F

    DATA: Path = core.DATA
    known_ips_file = DATA / "known_login_ips.json"
    state_file = DATA / "notify_state.json"
    seen_ssh: set[str] = set()
    ssh_primed = False

    def _load_json(p: Path, default):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def _save_json(p: Path, d) -> None:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(p)

    def _notify_cfg() -> dict:
        try:
            return json.loads((DATA / "settings.json").read_text(encoding="utf-8")).get("notify") or {}
        except (OSError, ValueError):
            return {}

    async def notify_panel_login(ip: str, device: str) -> None:
        cfg = _notify_cfg()
        if not cfg.get("notify_login") or not cfg.get("kind"):
            return
        db = _load_json(known_ips_file, {})
        now = int(time.time())
        prev = db.get(ip, 0)
        db[ip] = now
        # 30 gunden eski kayitlari temizle
        db = {k: v for k, v in db.items() if now - int(v) < 30 * 86400}
        _save_json(known_ips_file, db)
        if not prev and hasattr(core, "notify_send"):
            await core.notify_send("Yeni panel girişi", f"Adres: {ip}\nCihaz: {device or '-'}", urgent=True)

    core.notify_panel_login = notify_panel_login

    async def _send_reply(session: ClientSession, token: str, chat_id: str, text: str) -> None:
        try:
            await session.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": text[:3900]})
        except Exception:  # noqa: BLE001
            pass

    async def _handle_cmd(cmd: str, arg: str) -> str:
        host = core.socket.gethostname()
        if cmd in ("/start", "/yardim", "/help"):
            return (
                f"{host} — NextLoom Komutları:\n"
                "/durum — CPU, RAM, sıcaklık, disk ve güç\n"
                "/uyarilar — Etkin uyarılar\n"
                "/servisler — Docker konteyner durumları\n"
                "/yedekle — Yeni yedek başlat\n"
                "/yeniden_baslat <ad> — Konteyneri yeniden başlat"
            )
        if cmd in ("/durum", "/status"):
            m = core.METRICS.latest or {}
            if not m:
                return f"{host}: Metrikler henüz toplanmadı."
            mem_pct = round(100 * m["mem_used"] / m["mem_total"], 1) if m.get("mem_total") else 0
            disk_pct = round(100 * m["disk_used"] / m["disk_total"], 1) if m.get("disk_total") else 0
            up_h = int((m.get("uptime") or 0) // 3600)
            parts = [
                f"🖥 {host} (çalışma: {up_h} sa)",
                f"CPU: %{m.get('cpu', 0)} · iowait: %{m.get('iowait', 0)}",
                f"RAM: {m.get('mem_used', 0)}/{m.get('mem_total', 0)} MB (%{mem_pct})",
                f"Disk: {m.get('disk_used', 0)}/{m.get('disk_total', 0)} GB (%{disk_pct})",
            ]
            if m.get("temp") is not None:
                parts.append(f"Sıcaklık: {m['temp']:.0f} °C")
            return "\n".join(parts)

        if cmd in ("/uyarilar", "/alerts"):
            alerts = await core.compute_alerts() if hasattr(core, "compute_alerts") else []
            if not alerts:
                return f"{host}: Etkin uyarı yok."
            return f"{host} Uyarıları ({len(alerts)}):\n" + "\n".join(f"• [{a['level']}] {a['title']}: {a.get('detail', '')}" for a in alerts[:15])

        if cmd in ("/servisler", "/services"):
            ps, _ = await core.docker_state()
            if not ps:
                return f"{host}: Docker konteyneri bulunamadı."
            lines = [f"• {c.get('Names')}: {c.get('State')} ({c.get('Status', '')})" for c in ps[:35]]
            return f"{host} Servisleri:\n" + "\n".join(lines)

        if cmd in ("/yedekle", "/backup"):
            if not hasattr(core, "trigger_backup"):
                return "Yedekleme modülü hazır değil."
            ok, msg = await core.trigger_backup("telegram")
            core.audit_sys("telegram.yedekle", msg)
            return msg

        if cmd in ("/yeniden_baslat", "/restart"):
            name = arg.strip()
            if not name or not await core.known_container(name):
                return "Geçerli bir konteyner adı belirtin (örn. /yeniden_baslat jellyfin)."
            if name in _PROTECTED_REMOTE:
                return f"Güvenlik: '{name}' Telegram üzerinden yeniden başlatılamaz."
            rc, out = await F.sh("docker", "restart", name, timeout=60, mut=True)
            core.audit_sys("telegram.servis_yeniden_baslat", f"{name}: rc={rc}")
            return f"{name} yeniden başlatıldı." if rc == 0 else f"Hata: {out.strip()[-180:]}"

        return "Bilinmeyen komut. Yardım için /yardim yazın."

    async def bot_poll_loop(app_):
        offset = 0

        async def loop():
            nonlocal offset
            await asyncio.sleep(15)
            while True:
                cfg = _notify_cfg()
                if cfg.get("kind") != "telegram" or not cfg.get("bot_enabled") or not cfg.get("token") or not cfg.get("chat"):
                    await asyncio.sleep(15)
                    continue
                tok = cfg["token"]
                chat = str(cfg["chat"]).strip()
                try:
                    async with ClientSession(timeout=ClientTimeout(total=35)) as s:
                        async with s.get(f"https://api.telegram.org/bot{tok}/getUpdates", params={"timeout": 25, "offset": offset}) as resp:
                            if resp.status != 200:
                                await asyncio.sleep(15)
                                continue
                            data = await resp.json(content_type=None)
                        for upd in data.get("result") or []:
                            uid = int(upd.get("update_id", 0))
                            if uid >= offset:
                                offset = uid + 1
                            msg = upd.get("message") or {}
                            if not is_authorized_telegram_msg(msg, chat):
                                continue
                            cmd, arg = parse_bot_command(msg.get("text") or "")
                            if not cmd:
                                continue
                            reply = await _handle_cmd(cmd, arg)
                            await _send_reply(s, tok, chat, reply)
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001
                    await asyncio.sleep(15)

        t = asyncio.create_task(loop())
        yield
        t.cancel()

    async def digest_and_ssh_loop(app_):
        async def loop():
            nonlocal ssh_primed
            await asyncio.sleep(20)
            while True:
                try:
                    cfg = _notify_cfg()
                    # SSH giris izleme
                    if cfg.get("notify_login") and cfg.get("kind"):
                        rc, out = await F.sh("journalctl", "-u", "ssh", "-u", "sshd", "--since", "-2 minutes", "-n", "50", "--no-pager", "-o", "short-unix", timeout=8)
                        if rc == 0:
                            found = parse_ssh_login_lines(out)
                            if not ssh_primed:
                                for k, _, _ in found:
                                    seen_ssh.add(k)
                                ssh_primed = True
                            else:
                                for k, user, ip in found:
                                    if k not in seen_ssh:
                                        seen_ssh.add(k)
                                        if len(seen_ssh) > 500:
                                            seen_ssh.clear()
                                            seen_ssh.add(k)
                                        if hasattr(core, "notify_send"):
                                            await core.notify_send("Yeni SSH girişi", f"Kullanıcı: {user}\nAdres: {ip}", urgent=True)
                    else:
                        ssh_primed = False

                    # Haftalik ozet
                    if cfg.get("weekly_enabled") and cfg.get("kind"):
                        now_dt = dt.datetime.now()
                        wday = int(cfg.get("weekly_day", 6))
                        whour = int(cfg.get("weekly_hour", 20))
                        wk_key = now_dt.strftime("%G-W%V")
                        st = _load_json(state_file, {})
                        if now_dt.weekday() == wday and now_dt.hour == whour and st.get("last_weekly") != wk_key:
                            m = core.METRICS.latest or {}
                            disk_pct = round(100 * m["disk_used"] / m["disk_total"], 1) if m.get("disk_total") else 0
                            up_d = int((m.get("uptime") or 0) // 86400)
                            fc = core.disk_forecast() if hasattr(core, "disk_forecast") else None
                            fc_line = f"Disk tahmini: ~{fc['days_left']} gün kaldı" if (fc and fc.get("days_left") is not None) else "Disk dolma riski yok"
                            alerts = await core.compute_alerts() if hasattr(core, "compute_alerts") else []
                            msg = (
                                f"📊 Haftalık Özet ({wk_key})\n"
                                f"Çalışma süresi: {up_d} gün\n"
                                f"Disk kullanımı: %{disk_pct} ({fc_line})\n"
                                f"Etkin uyarı sayısı: {len(alerts)}"
                            )
                            if hasattr(core, "notify_send"):
                                ok = await core.notify_send("Haftalık Sunucu Özeti", msg, urgent=True)
                                if ok:
                                    st["last_weekly"] = wk_key
                                    _save_json(state_file, st)
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001
                    pass
                await asyncio.sleep(45)

        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(bot_poll_loop)
    app.cleanup_ctx.append(digest_and_ssh_loop)
