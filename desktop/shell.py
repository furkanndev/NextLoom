"""NextLoom - Windows masaustu kabugu.

Sunucudaki web panelini bir pencerede acar ve yalnizca bu bilgisayara ozgu islemleri yapar:
Wake-on-LAN, Uzak Masaustu (RDP), ag surucusu baglama, Caddy sertifikasini kurma.
Sunucu kapaliysa yerel bir cevrimdisi sayfa gosterir.
"""
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import webview

import appver
import wol
from tray_win import WinTray
from wizard import Wizard, direct_error

APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
try:
    VERSION = (APP_DIR / "VERSION").read_text(encoding="utf-8").strip()
except OSError:
    VERSION = "?"
LABEL = appver.label(APP_DIR)   # "NextLoom v1.7.2 build 61"
_APPDATA = Path(os.environ.get("APPDATA", str(Path.home())))
CFG_DIR = _APPDATA / "NextLoom"
_OLD_DIR = _APPDATA / "HomelabPanel"   # eski ad: ayarlar bir kez tasinir
if _OLD_DIR.exists() and not CFG_DIR.exists():
    try:
        _OLD_DIR.rename(CFG_DIR)
    except OSError:
        pass
CFG_FILE = CFG_DIR / "config.json"
PROFILE_DEFAULTS = {"name": "Sunucu", "server_ip": "", "panel_port": 18000, "ssh_user": "", "mac": "", "drive": "T", "share": "NextLoom-Downloads", "ca_path": ""}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.\-]{0,100}[A-Za-z0-9])?$")
SAFE_RE = re.compile(r"^[A-Za-z0-9._\-]{0,40}$")
MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")


def clean_profile(d: dict) -> dict | None:
    """Arayuzden gelen sunucu bilgisini dogrular; komut satirina giren alanlar (host, kullanici, surucu, paylasim) kisitlidir."""
    p = {**PROFILE_DEFAULTS}
    try:
        p["name"] = str(d.get("name") or d.get("server_ip") or "Sunucu")[:40]
        p["server_ip"] = str(d.get("server_ip", "")).strip()
        p["panel_port"] = int(d.get("panel_port") or 18000)
    except (TypeError, ValueError):
        return None
    for k in ("ssh_user", "share"):
        v = str(d.get(k, PROFILE_DEFAULTS[k])).strip()
        if not SAFE_RE.match(v):
            return None
        p[k] = "NextLoom-Downloads" if (k == "share" and v == "Homelab-Downloads") else v   # eski paylaşım adı
    drive = str(d.get("drive", "T")).strip().strip(":").upper()[:1]
    p["drive"] = drive if drive.isalpha() else "T"
    mac = str(d.get("mac", "")).strip()
    if mac and not MAC_RE.match(mac):
        return None
    p["mac"] = mac
    ca = str(d.get("ca_path", "")).strip()
    p["ca_path"] = ca if re.match(r"^[A-Za-z0-9_./~\-]{0,200}$", ca) else ""
    if not HOST_RE.match(p["server_ip"]) or not 1 <= p["panel_port"] <= 65535:
        return None
    return p


def load_cfg() -> dict:
    """{'servers': [...], 'active': n}. Eski tek sunuculu config.json otomatik tasinir."""
    cfg = {"servers": [], "active": 0}
    try:
        raw = json.loads(CFG_FILE.read_text(encoding="utf-8"))
        if "servers" in raw:
            cfg["servers"] = [p for p in (clean_profile(x) for x in raw["servers"]) if p]
            cfg["active"] = int(raw.get("active", 0))
        elif raw.get("server_ip"):   # eski surum
            p = clean_profile({**raw, "name": raw.get("name") or raw["server_ip"]})
            cfg["servers"] = [p] if p else []
    except (OSError, ValueError, TypeError):
        CFG_DIR.mkdir(parents=True, exist_ok=True)
    if not 0 <= cfg["active"] < len(cfg["servers"]):
        cfg["active"] = 0
    return cfg


def save_cfg() -> None:
    CFG_DIR.mkdir(parents=True, exist_ok=True)
    CFG_FILE.write_text(json.dumps(CFG, indent=2), encoding="utf-8")


CFG = load_cfg()


def cur() -> dict | None:
    return CFG["servers"][CFG["active"]] if CFG["servers"] else None


def base_url() -> str | None:
    p = cur()
    return f"https://{p['server_ip']}:{p['panel_port']}" if p else None


def probe() -> str:
    """'ok' | 'cert' (sertifika guvenilir degil) | 'offline' | 'none' (henuz sunucu eklenmemis)"""
    p = cur()
    if not p:
        return "none"
    try:
        ctx = ssl.create_default_context()
        conn = http.client.HTTPSConnection(p["server_ip"], p["panel_port"], timeout=3, context=ctx)
        conn.request("GET", "/api/ping")
        ok = conn.getresponse().status == 200
        conn.close()
        return "ok" if ok else "offline"
    except ssl.SSLCertVerificationError:
        return "cert"
    except ssl.SSLError as e:
        return "cert" if "CERTIFICATE" in str(e).upper() else "offline"
    except OSError:
        return "offline"


def bundle_file():
    found = sorted(APP_DIR.glob("nextloom-*.run"))
    return found[-1] if found else None


class Api:
    """Arayuze acilan yerel islemler. Sunucu bilgisi yalnizca dogrulanmis profillerden gelir."""

    # ---------- kurulum sihirbazi (wizard.html) ----------
    _wiz = None

    def _w(self) -> Wizard:
        if self._wiz is None:
            self._wiz = Wizard(CFG_DIR, bundle_file())
        return self._wiz

    def open_wizard(self):
        window.load_url((APP_DIR / "wizard.html").as_uri())
        return True

    def close_wizard(self):
        window.load_url(base_url() if probe() == "ok" else (APP_DIR / "offline.html").as_uri())
        return True

    def wiz_state(self):
        return self._w().state()

    def wiz_reset(self):
        return self._w().reset()

    def wiz_connect_start(self, host, user):
        return self._w().connect_start(host, user)

    def wiz_connect_check(self):
        return self._w().connect_check()

    def wiz_forget_host_key(self):
        return self._w().forget_host_key()

    def wiz_start(self, step, params=None):
        return self._w().start(step, params)

    def wiz_status(self, step):
        return self._w().status(step)

    def wiz_skip(self, step):
        self._w().mark(step)
        return self._w().state()

    def wiz_ip_info(self):
        return self._w().ip_info()

    def wiz_ip_apply(self, ip, prefix, gateway, dns):
        return self._w().ip_apply(ip, prefix, gateway, dns)

    def wiz_set_password(self, password):
        return self._w().set_panel_password(password)

    def wiz_password_status(self):
        return self._w().password_status()

    def wiz_services_status(self):
        return self._w().services_status()

    def wiz_services_start(self, req):
        return self._w().services_start(req)

    def wiz_pick_backup(self):
        try:
            kind = getattr(webview, "FileDialog", None)
            kind = kind.OPEN if kind else webview.OPEN_DIALOG
            found = window.create_file_dialog(kind)
        except Exception as e:   # noqa: BLE001
            return {"ok": False, "error": "Dosya penceresi açılamadı: " + str(e)[:120]}
        if not found:
            return {"ok": False, "error": ""}
        return self._w().upload_backup(found if isinstance(found, str) else found[0])

    def wiz_projects(self):
        return self._w().projects()

    def wiz_project_add(self):
        try:
            kind = getattr(webview, "FileDialog", None)
            kind = kind.FOLDER if kind else webview.FOLDER_DIALOG
            found = window.create_file_dialog(kind)
        except Exception as e:   # noqa: BLE001
            return {"ok": False, "error": "Klasör penceresi açılamadı: " + str(e)[:120]}
        if not found:
            return {"ok": False, "error": ""}
        return self._w().project_add(found if isinstance(found, str) else found[0])

    def wiz_project_remove(self, path):
        return self._w().project_remove(path)

    def wiz_project_port(self, path, port):
        return self._w().project_port(path, port)

    def wiz_project_send(self, path):
        return self._w().project_send(path)

    def wiz_upload_progress(self):
        return self._w().upload_progress()

    def wiz_lid_status(self):
        return self._w().lid_status()

    def wiz_lid_set(self, on):
        return self._w().lid_set(on)

    def wiz_depo_status(self):
        return self._w().depo_status()

    def wiz_depo_attach(self, uuid):
        return self._w().depo_attach(uuid)

    def wiz_direct_status(self):
        return self._w().direct_status()

    def wiz_direct_check(self, ip, pc, lan):
        return direct_error(str(ip).strip(), str(pc).strip(), str(lan).strip())

    def wiz_direct_set(self, on, ip="", pc=""):
        return self._w().direct_set(on, ip, pc)

    def wiz_direct_pc(self, ip):
        return self._w().direct_pc(ip)

    def wiz_direct_both(self, ip, pc):
        return self._w().direct_both(ip, pc)

    def wiz_direct_mount(self):
        p = cur() or PROFILE_DEFAULTS
        return self._w().direct_mount(p["drive"], p["share"])

    def wiz_cable_status(self):
        return self._w().cable_status()

    def wiz_cable_share(self, again=False):
        return self._w().cable_share(bool(again))

    def wiz_cable_find(self):
        return self._w().cable_find()

    def wiz_cable_fix(self, user):
        return self._w().cable_fix(user)

    def wiz_cable_unshare(self):
        return self._w().cable_unshare()

    def wiz_wifi_scan(self, card=""):
        return self._w().wifi_scan(card)

    def wiz_wifi_join(self, ssid_hex, security, password="", use_saved=False, hidden=False, card=""):
        return self._w().wifi_join(ssid_hex, security, password, use_saved, hidden, card)

    def wiz_plan(self):
        return self._w().restore_plan()

    def wiz_firewall_rules(self):
        return self._w().firewall_rules()

    def wiz_verify(self):
        return self._w().verify()

    def wiz_finish(self):
        """Sertifikayi bu bilgisayara ekler, sunucuyu listeye kaydeder ve paneli acar."""
        w = self._w()
        if not w.target:
            return {"ok": False, "error": "Önce Bağlan adımını tamamlayın."}
        if not w.password_status()["set"]:
            return {"ok": False, "error": "Önce panel parolasını belirleyin."}
        cert = w.root_cert()
        warning = ""
        if cert["ok"]:
            tmp = Path(tempfile.mkdtemp(prefix="nlcert_")) / "root.crt"
            tmp.write_text(cert["pem"], encoding="ascii")
            add = subprocess.run(["certutil", "-user", "-addstore", "-f", "Root", str(tmp)], capture_output=True, creationflags=NO_WINDOW)   # cikti OEM kod sayfasinda
            warning = "" if add.returncode == 0 else "Windows sertifikayı eklemedi."
        else:
            warning = cert["error"]
        r = self.add_server({"name": w.target.host, "server_ip": w.target.host, "ssh_user": w.target.user, "mac": w.wired_mac()})   # bos MAC kayitli olani silmez
        if not r["ok"]:
            return r
        if probe() == "ok":
            window.load_url(base_url())
            return {"ok": True}
        return {"ok": False, "error": warning or "Panele henüz ulaşılamıyor; birkaç saniye sonra tekrar deneyin."}

    def app_version(self):
        return VERSION

    def status(self):
        return probe()

    def servers(self):
        return {"active": CFG["active"], "servers": [{"name": p["name"], "server_ip": p["server_ip"], "panel_port": p["panel_port"], "mac": bool(p["mac"])} for p in CFG["servers"]]}

    def go(self):
        u = base_url()
        if u:
            window.load_url(u)
        return bool(u)

    def switch(self, index):
        try:
            index = int(index)
        except (TypeError, ValueError):
            return False
        if not 0 <= index < len(CFG["servers"]):
            return False
        CFG["active"] = index
        save_cfg()
        window.load_url(base_url() if probe() == "ok" else (APP_DIR / "offline.html").as_uri())
        return True

    def add_server(self, data):
        p = clean_profile(data or {})
        if not p:
            return {"ok": False, "error": "Bilgiler geçersiz (adres, port ve MAC biçimini kontrol edin)."}
        for i, q in enumerate(CFG["servers"]):
            if q["server_ip"] == p["server_ip"] and q["panel_port"] == p["panel_port"]:
                CFG["servers"][i] = {**q, **{k: v for k, v in p.items() if v not in ("", None)}}
                CFG["active"] = i
                save_cfg()
                return {"ok": True}
        CFG["servers"].append(p)
        CFG["active"] = len(CFG["servers"]) - 1
        save_cfg()
        return {"ok": True}

    def switch_server(self, url):
        """Web panelinin 'Sunucular' sayfasindan: adresi listede varsa gecer, yoksa ekler."""
        u = urlparse(str(url))
        if u.scheme != "https" or not u.hostname:
            return False
        r = self.add_server({"name": u.hostname, "server_ip": u.hostname, "panel_port": u.port or 443})
        if r["ok"]:
            window.load_url(base_url() if probe() == "ok" else (APP_DIR / "offline.html").as_uri())
        return r["ok"]

    def remove_server(self, index):
        try:
            index = int(index)
            CFG["servers"].pop(index)
        except (TypeError, ValueError, IndexError):
            return False
        CFG["active"] = 0
        save_cfg()
        return True

    def wake(self):
        """False: MAC kayitli degil. Paket hicbir karttan cikamazsa hata verir."""
        p = cur()
        if not p or not p["mac"]:
            return False
        if not wol.send(p["mac"], p["server_ip"]):
            raise RuntimeError("Uyandırma paketi gönderilemedi.")
        return True

    def rdp(self):
        p = cur()
        if p:
            subprocess.Popen(["mstsc.exe", f"/v:{p['server_ip']}"])
        return bool(p)

    def mount(self):
        p = cur()
        if not p or not p["ssh_user"]:
            return False
        # Parola konsolda sorulur; hicbir yere kaydedilmez.
        return self._w().mount(p["server_ip"], p["drive"], p["share"], p["ssh_user"])

    def bundle_info(self):
        """Exe'ye gomulu sunucu kurulum dosyasi (nextloom-<surum>.run) var mi?"""
        f = bundle_file()
        return {"name": f.name, "size": f.stat().st_size} if f else None

    def save_bundle(self):
        """Gomulu kurulum dosyasini kullanicinin sectigi yere kaydeder."""
        f = bundle_file()
        if not f:
            return {"ok": False, "error": "Bu uygulamada gömülü kurulum dosyası yok."}
        try:
            kind = getattr(webview, "FileDialog", None)
            kind = kind.SAVE if kind else webview.SAVE_DIALOG
            dest = window.create_file_dialog(kind, save_filename=f.name)
        except Exception as e:   # noqa: BLE001
            return {"ok": False, "error": "Kaydetme penceresi açılamadı: " + str(e)[:120]}
        if not dest:
            return {"ok": False, "error": ""}
        dest = dest if isinstance(dest, str) else dest[0]
        try:
            Path(dest).write_bytes(f.read_bytes())
        except OSError as e:
            return {"ok": False, "error": "Dosya yazılamadı: " + str(e)[:120]}
        return {"ok": True, "path": str(dest), "name": Path(dest).name}

    def install_cert(self):
        """Caddy dahili CA sertifikasini SSH ile alir, parmak izini gosterir ve mevcut kullanici deposuna ekler."""
        p = cur()
        if not p or not p["ssh_user"] or not p["ca_path"]:
            return {"ok": False, "error": "Bu sunucu için SSH kullanıcısı ve sertifika yolu tanımlı değil."}
        tmp = Path(tempfile.mkdtemp(prefix="hlcert_")) / "root.crt"
        r = subprocess.run(["scp", "-o", "BatchMode=yes", f"{p['ssh_user']}@{p['server_ip']}:{p['ca_path']}", str(tmp)],
                           capture_output=True, text=True, creationflags=NO_WINDOW)
        if r.returncode != 0 or not tmp.exists():
            return {"ok": False, "error": "Sertifika SSH ile alınamadı: " + (r.stderr or "").strip()[:200]}
        fp = subprocess.run(["certutil", "-hashfile", str(tmp), "SHA256"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout.splitlines()
        add = subprocess.run(["certutil", "-user", "-addstore", "-f", "Root", str(tmp)], capture_output=True, text=True, creationflags=NO_WINDOW)
        return {"ok": add.returncode == 0, "sha256": fp[1].strip() if len(fp) > 1 else "", "error": "" if add.returncode == 0 else "Windows sertifikayı kabul etmedi."}


window = None
tray = None
exiting = False
tray_notified_once = False


def show_window():
    if not window:
        return
    try:
        window.show()
        window.restore()
    except Exception:
        pass


def on_loaded():
    """Kayitli sunucu panelleri disindaki bir adrese gidilirse aktif panele doner (yerel API baska sayfaya acilmaz)."""
    try:
        url = window.get_current_url() or ""
    except Exception:
        return
    if url.startswith("file:") or url.startswith("about:"):
        return
    allowed = {f"{p['server_ip']}:{p['panel_port']}" for p in CFG["servers"]}
    if urlparse(url).netloc not in allowed and base_url():
        window.load_url(base_url())


def main():
    global window, tray, exiting
    api = Api()
    state = probe()
    start = base_url() if state == "ok" else (APP_DIR / "offline.html").as_uri()
    window = webview.create_window(LABEL, start, js_api=api, width=1280, height=820,
                                   min_size=(900, 600), background_color="#0f141c")
    window.events.loaded += on_loaded

    def quit_app():
        global exiting
        exiting = True
        if tray:
            tray.stop()
        try:
            window.destroy()
        except Exception:
            pass

    def tray_wake(name):
        try:
            text = f"{name} için uyandırma paketi gönderildi." if api.wake() else f"{name} için MAC adresi kayıtlı değil."
        except RuntimeError as e:
            text = str(e)
        if tray:
            tray.notify("Wake-on-LAN", text)

    def build_tray_menu():
        p = cur()
        srvs = [
            {
                "label": f"{s['name']} ({s['server_ip']})",
                "checked": idx == CFG["active"],
                "action": (lambda i=idx: (api.switch(i), show_window())),
            }
            for idx, s in enumerate(CFG["servers"])
        ]
        items = [{"label": "Paneli Aç", "action": show_window}]
        if srvs:
            items.append({"label": "Sunucu Değiştir", "submenu": srvs})
        items.append("-")
        if p and p.get("mac"):
            items.append({"label": "Sunucuyu Uyandır (WoL)", "action": lambda: tray_wake(p["name"])})
        if p:
            items.append({"label": "Uzak Masaüstü (RDP)", "action": api.rdp})
            if p.get("ssh_user"):
                items.append({"label": "Ağ Sürücüsünü Bağla", "action": api.mount})
        items.append({"label": "Kurulum Sihirbazı", "action": lambda: (show_window(), api.open_wizard())})   # sunucu acikken de ulasilir
        items.extend(["-", {"label": "Çıkış", "action": quit_app}])
        return items

    ico = APP_DIR / "icon.ico"
    if not ico.is_file():
        ico = Path(__file__).resolve().parent / "icon.ico"
    tray = WinTray(ico, LABEL, build_tray_menu, show_window)
    tray.start()

    def on_closing():
        global tray_notified_once
        if exiting or not tray or not tray.hwnd:
            return True
        try:
            window.hide()
            if not tray_notified_once:
                tray_notified_once = True
                tray.notify("NextLoom", "Arka planda sistem tepsisinde çalışmaya devam ediyor.")
            return False
        except Exception:
            return True

    window.events.closing += on_closing

    def health_monitor():
        last = state
        while not exiting:
            time.sleep(20)
            if exiting:
                break
            p = cur()
            if not p:
                continue
            now_st = probe()
            if now_st != last:
                if now_st == "ok" and last == "offline":
                    if tray:
                        tray.notify("Sunucu Çevrimiçi", f"{p['name']} ({p['server_ip']}) erişilebilir.")
                    try:
                        u = window.get_current_url() or ""
                        if "offline.html" in u and base_url():
                            window.load_url(base_url())
                    except Exception:
                        pass
                elif now_st == "offline" and last == "ok":
                    if tray:
                        tray.notify("Bağlantı Kesildi", f"{p['name']} ({p['server_ip']}) yanıt vermiyor.")
                last = now_st

    threading.Thread(target=health_monitor, daemon=True).start()

    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.start(gui="edgechromium", storage_path=str(CFG_DIR / "webview"), private_mode=False)
    exiting = True
    if tray:
        tray.stop()


if __name__ == "__main__":
    main()
