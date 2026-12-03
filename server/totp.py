"""NextLoom - Iki Faktorlu Dogrulama (2FA / TOTP, RFC 6238, saf Python)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import time
from pathlib import Path
from urllib.parse import quote

try:
    from aiohttp import web
except ImportError:  # Windows test ortaminda aiohttp olmayabilir
    web = None  # type: ignore[assignment]

import qr as QR

_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_CODE_RE = re.compile(r"^\d{6}$")


def generate_secret(nbytes: int = 20) -> str:
    return base64.b32encode(secrets.token_bytes(nbytes)).decode("ascii").rstrip("=")


def _b32decode_padded(secret_b32: str) -> bytes:
    clean = re.sub(r"\s+", "", secret_b32.strip().upper())
    pad = (-len(clean)) % 8
    return base64.b32decode(clean + ("=" * pad), casefold=True)


def hotp_code(secret_b32: str, counter: int, digits: int = 6) -> str:
    key = _b32decode_padded(secret_b32)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code_int).zfill(digits)


def verify_totp_code(
    secret_b32: str,
    code: str,
    *,
    now: float | None = None,
    step: int = 30,
    window: int = 1,
    last_step: int | None = None,
) -> tuple[bool, int | None]:
    clean = re.sub(r"[\s-]+", "", str(code or ""))
    if not _CODE_RE.match(clean):
        return False, None
    t = time.time() if now is None else float(now)
    cur_step = int(t // step)
    for delta in range(-window, window + 1):
        cand_step = cur_step + delta
        if cand_step < 0:
            continue
        if last_step is not None and cand_step <= last_step:
            continue
        expected = hotp_code(secret_b32, cand_step)
        if hmac.compare_digest(clean, expected):
            return True, cand_step
    return False, None


def otpauth_uri(secret_b32: str, account: str, issuer: str = "NextLoom") -> str:
    lbl = f"{quote(issuer)}:{quote(account)}"
    return f"otpauth://totp/{lbl}?secret={secret_b32}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"


def generate_recovery_codes(count: int = 8) -> list[str]:
    out = []
    for _ in range(count):
        raw = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        out.append(raw[:4] + "-" + raw[4:])
    return out


def _norm_recovery(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(code or "").upper())


def hash_recovery_code(code: str, salt_hex: str) -> str:
    norm = _norm_recovery(code)
    return hashlib.sha256(bytes.fromhex(salt_hex) + norm.encode("utf-8")).hexdigest()


def consume_recovery_code(hashes: list[str], salt_hex: str, code: str) -> tuple[bool, list[str]]:
    norm = _norm_recovery(code)
    if len(norm) < 6:
        return False, list(hashes)
    cand = hashlib.sha256(bytes.fromhex(salt_hex) + norm.encode("utf-8")).hexdigest()
    for idx, h in enumerate(hashes):
        if hmac.compare_digest(cand, h):
            return True, hashes[:idx] + hashes[idx + 1:]
    return False, list(hashes)


def register(app, core) -> None:
    import features as F

    r = app.router
    totp_file: Path = core.DATA / "totp.json"
    pending: dict[str, tuple[str, float]] = {}

    def load_rec() -> dict:
        try:
            d = json.loads(totp_file.read_text(encoding="utf-8"))
            if isinstance(d, dict) and d.get("enabled") and d.get("secret"):
                return d
        except (OSError, ValueError):
            pass
        return {"enabled": False}

    def save_rec(d: dict) -> None:
        core.DATA.mkdir(parents=True, exist_ok=True)
        tmp = totp_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(totp_file)

    def is_enabled() -> bool:
        return bool(load_rec().get("enabled"))

    def verify_code(code: str) -> tuple[bool, str]:
        rec = load_rec()
        if not rec.get("enabled"):
            return True, ""
        ok, step_used = verify_totp_code(rec["secret"], code, last_step=rec.get("last_step"))
        if ok:
            rec["last_step"] = step_used
            save_rec(rec)
            return True, "totp"
        hashes = rec.get("recovery_hashes") or []
        salt = rec.get("salt") or ""
        if salt and hashes:
            matched, rem = consume_recovery_code(hashes, salt, code)
            if matched:
                rec["recovery_hashes"] = rem
                save_rec(rec)
                return True, "recovery"
        return False, ""

    core.totp_enabled = is_enabled
    core.totp_verify = verify_code

    async def api_status(request):
        rec = load_rec()
        return web.json_response({
            "enabled": bool(rec.get("enabled")),
            "recovery_left": len(rec.get("recovery_hashes") or []) if rec.get("enabled") else 0,
        })

    async def api_setup(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        if is_enabled():
            return F.bad("2FA zaten etkin; önce mevcut 2FA'yı devre dışı bırakın.", 409)
        secret = generate_secret()
        acct = core.socket.gethostname()
        uri = otpauth_uri(secret, acct, "NextLoom")
        sess_key = request.cookies.get("hl_session") or "default"
        pending[sess_key] = (secret, time.time() + 600)
        return web.json_response({
            "secret": secret,
            "uri": uri,
            "qr_uri": QR.make_svg_data_uri(uri, scale=5, quiet=3, label="NextLoom 2FA QR"),
        })

    async def api_enable(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        sess_key = request.cookies.get("hl_session") or "default"
        secret, exp = pending.get(sess_key, ("", 0.0))
        if not secret or exp < time.time():
            pending.pop(sess_key, None)
            return F.bad("Kurulum süresi doldu; yeniden QR oluşturun.")
        ok, step_used = verify_totp_code(secret, str(b.get("code", "")))
        if not ok:
            return F.bad("Doğrulama kodu geçersiz. Cihazınızın saatini kontrol edin.", 400)
        pending.pop(sess_key, None)
        codes = generate_recovery_codes(8)
        salt = secrets.token_hex(16)
        save_rec({
            "enabled": True,
            "secret": secret,
            "last_step": step_used,
            "salt": salt,
            "recovery_hashes": [hash_recovery_code(c, salt) for c in codes],
            "created": int(time.time()),
        })
        core.audit(request, "ayar.2fa_etkin", "TOTP kuruldu")
        return web.json_response({"ok": True, "recovery_codes": codes})

    async def api_disable(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        if not is_enabled():
            return web.json_response({"ok": True})
        ok, kind = verify_code(str(b.get("code", "")))
        if not ok:
            return F.bad("Geçerli bir 2FA kodu veya kurtarma kodu girin.", 401)
        try:
            totp_file.unlink(missing_ok=True)
        except OSError:
            save_rec({"enabled": False})
        core.audit(request, "ayar.2fa_kapali", f"yöntem={kind}")
        return web.json_response({"ok": True})

    async def api_regen_recovery(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        if not is_enabled():
            return F.bad("2FA etkin değil.", 400)
        ok, _ = verify_code(str(b.get("code", "")))
        if not ok:
            return F.bad("Geçerli bir 2FA kodu girin.", 401)
        rec = load_rec()
        codes = generate_recovery_codes(8)
        salt = secrets.token_hex(16)
        rec["salt"] = salt
        rec["recovery_hashes"] = [hash_recovery_code(c, salt) for c in codes]
        save_rec(rec)
        core.audit(request, "ayar.2fa_kurtarma", "kurtarma kodları yenilendi")
        return web.json_response({"ok": True, "recovery_codes": codes})

    r.add_get("/api/settings/2fa", api_status)
    r.add_post("/api/settings/2fa/setup", api_setup)
    r.add_post("/api/settings/2fa/enable", api_enable)
    r.add_post("/api/settings/2fa/disable", api_disable)
    r.add_post("/api/settings/2fa/recovery", api_regen_recovery)
