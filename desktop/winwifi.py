"""Windows'ta kayitli Wi-Fi aglari (wlanapi). netsh ciktisi Windows diline gore degistigi icin kullanilmaz.

Parola yalnizca kullanici sihirbazda "kayitli parolayi kullan" deyip baglanirken okunur; dosyaya ya da arayuze verilmez.
"""
import ctypes
import sys
import xml.etree.ElementTree as ET

PLAINTEXT = 4   # WLAN_PROFILE_GET_PLAINTEXT_KEY


def parse(xml: str) -> tuple[str, str | None]:
    """Profil XML'inden (ag adinin hex'i, acik parola ya da None)."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return "", None
    text = lambda path: root.findtext("/".join("{*}" + p for p in path.split("/"))) or ""   # noqa: E731
    ssid = text("SSIDConfig/SSID/hex").lower() or text("SSIDConfig/SSID/name").encode().hex()
    key = "MSM/security/sharedKey/"
    return ssid, (text(key + "keyMaterial") or None) if text(key + "protected") == "false" else None


class _Guid(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_ubyte * 16)]


class _Interface(ctypes.Structure):
    _fields_ = [("guid", _Guid), ("description", ctypes.c_wchar * 256), ("state", ctypes.c_uint)]


class _Profile(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar * 256), ("flags", ctypes.c_uint)]


def _items(pointer, kind):
    """WLAN listeleri: iki DWORD (adet, dizin), sonra kayitlar."""
    count = ctypes.cast(pointer, ctypes.POINTER(ctypes.c_uint))[0]
    return (kind * count).from_address(pointer.value + 8)


def _profiles(flags: int = 0):
    if sys.platform != "win32":
        return
    try:
        api = ctypes.WinDLL("wlanapi")
    except OSError:
        return
    api.WlanFreeMemory.argtypes = [ctypes.c_void_p]
    handle, version = ctypes.c_void_p(), ctypes.c_uint()
    if api.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)):
        return
    try:
        cards = ctypes.c_void_p()
        if api.WlanEnumInterfaces(handle, None, ctypes.byref(cards)):
            return
        try:
            for card in _items(cards, _Interface):
                names = ctypes.c_void_p()
                if api.WlanGetProfileList(handle, ctypes.byref(card.guid), None, ctypes.byref(names)):
                    continue
                try:
                    for p in _items(names, _Profile):
                        xml, want = ctypes.c_void_p(), ctypes.c_uint(flags)
                        if api.WlanGetProfile(handle, ctypes.byref(card.guid), p.name, None, ctypes.byref(xml), ctypes.byref(want), None) == 0:
                            try:
                                yield ctypes.wstring_at(xml.value)
                            finally:
                                api.WlanFreeMemory(xml)
                finally:
                    api.WlanFreeMemory(names)
        finally:
            api.WlanFreeMemory(cards)
    finally:
        api.WlanCloseHandle(handle, None)


def saved() -> set[str]:
    """Bu bilgisayarda kayitli aglarin hex adlari (parola okunmaz)."""
    return {parse(x)[0] for x in _profiles()} - {""}


def password(ssid_hex: str) -> str | None:
    """Agin kayitli parolasi; Windows vermezse None."""
    for xml in _profiles(PLAINTEXT):
        ssid, key = parse(xml)
        if ssid == ssid_hex.lower() and key:
            return key
    return None
