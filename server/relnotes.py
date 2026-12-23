"""NextLoom - guncelleme oncesi surum notu.

Yeni imajin yapilandirmasi kayit defterinden okunur (imaj indirilmez, birkac KB): surum ve kaynak deposu
standart OCI etiketlerinden gelir. Notlar kaynak GitHub ise o surumun release sayfasindan alinir.
Etiket yoksa tahmin yurutulmez.
"""
import re
from urllib.parse import urlsplit

from yarl import URL

BODY_MAX = 1500
NOTES_TTL = 12 * 3600
MISS_TTL = 3600                 # not yoksa: imaj cogu zaman surum notundan once yayinlanir
UA = {"User-Agent": "NextLoom", "Accept": "application/vnd.github+json"}
ACCEPT = ", ".join(("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
                    "application/vnd.docker.distribution.manifest.v2+json", "application/vnd.oci.image.manifest.v1+json"))
BAD = ("unknown", "none", "null", "")
GH_RE = re.compile(r"^https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/.*)?$")
NUM_RE = re.compile(r"(\d+)(?:\.(\d+))?")


def version_of(labels: dict | None) -> str | None:
    labels = labels or {}
    for key in ("org.opencontainers.image.version", "org.label-schema.version", "build_version", "version"):
        val = str(labels.get(key) or "").strip()
        if key == "build_version":
            m = re.search(r"version:-\s*(\S+)", val)
            val = m.group(1) if m else ""
        if val.lower() not in BAD:
            return val[:48]
    return None


def source_repo(labels: dict | None) -> str | None:
    labels = labels or {}
    for key in ("org.opencontainers.image.source", "org.label-schema.vcs-url", "org.opencontainers.image.url"):
        m = GH_RE.match(str(labels.get(key) or "").strip())
        if m:
            return f"{m[1]}/{m[2]}"
    return None


def _num(v: str | None):
    if not v:
        return None
    v = re.sub(r"^(?:version-|release-|v)", "", v.strip(), flags=re.I)
    m = NUM_RE.match(v)
    return (int(m[1]), int(m[2] or 0)) if m else None


def is_major(old: str | None, new: str | None) -> bool:
    a, b = _num(old), _num(new)
    if not a or not b or a[0] >= 2000 or b[0] >= 2000:   # takvim surumu (2025.1) ya da bilinmeyen
        return False
    if a[0] == 0 and b[0] == 0:
        return b[1] > a[1]
    return b[0] > a[0]


def tag_candidates(version: str) -> list[str]:
    out = []
    for v in (version, re.sub(r"-ls\d+$", "", version)):
        bare = re.sub(r"^v", "", v)
        for t in ((v, "v" + bare) if not v.startswith("v") else (v, bare)):
            if t not in out:
                out.append(t)
    return out


async def _get(s, url: str, headers: dict, token: dict):
    """Kayit defteri GET'i: 401'de bearer jetonu alir; yonlendirmede yetki basligi yalnizca ayni adrese gider."""
    origin = urlsplit(url)[:2]
    for _ in range(4):
        hdr = dict(headers)
        if token.get("t") and urlsplit(url)[:2] == origin:
            hdr["Authorization"] = "Bearer " + token["t"]
        async with s.get(url, headers=hdr, allow_redirects=False) as r:
            if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                url = str(r.url.join(URL(r.headers["Location"])))
                continue
            if r.status == 401 and not token.get("t"):
                auth = r.headers.get("WWW-Authenticate", "")
                p = dict(re.findall(r'(\w+)="([^"]*)"', auth))
                realm = p.get("realm", "")
                if not auth.lower().startswith("bearer ") or urlsplit(realm).scheme not in ("https", origin[0]):
                    return None
                q = {k: p[k] for k in ("service", "scope") if p.get(k)}
                async with s.get(realm, params=q) as tr:
                    if tr.status != 200:
                        return None
                    tj = await tr.json(content_type=None)
                token["t"] = tj.get("token") or tj.get("access_token")
                if not token["t"]:
                    return None
                continue
            if r.status != 200:
                return None
            return await r.json(content_type=None)
    return None


async def remote_labels(s, reg: str, repo: str, tag: str, arch: str = "amd64", base: str | None = None) -> dict | None:
    """Etiketin (sunucu mimarisindeki) imaj yapilandirmasindaki Labels; bulunamazsa None."""
    base = base or f"https://{reg}"
    token: dict = {}
    m = await _get(s, f"{base}/v2/{repo}/manifests/{tag}", {"Accept": ACCEPT}, token)
    if m and "manifests" in m:
        pick = [x for x in m["manifests"] if (x.get("platform") or {}).get("architecture") == arch
                and (x.get("platform") or {}).get("os", "linux") == "linux"]
        if not pick:
            return None
        m = await _get(s, f"{base}/v2/{repo}/manifests/{pick[0]['digest']}", {"Accept": ACCEPT}, token)
    dig = ((m or {}).get("config") or {}).get("digest")
    if not dig:
        return None
    cfg = await _get(s, f"{base}/v2/{repo}/blobs/{dig}", {}, token)
    lab = ((cfg or {}).get("config") or {}).get("Labels")
    return lab if isinstance(lab, dict) else None


async def fetch_notes(s, owner_repo: str, version: str, api: str = "https://api.github.com") -> dict:
    page = f"https://github.com/{owner_repo}/releases"
    limited = False
    for tag in tag_candidates(version):
        async with s.get(f"{api}/repos/{owner_repo}/releases/tags/{tag}", headers=UA) as r:
            if r.status == 404:
                continue
            if r.status != 200:   # 403/429: saatlik sinir; baska etiket denemek hakki bosa harcar
                limited = True
                break
            j = await r.json(content_type=None)
        body = str(j.get("body") or "").strip()
        if len(body) > BODY_MAX:
            body = body[:BODY_MAX].rstrip() + "…"
        url = str(j.get("html_url") or "")
        return {"found": True, "title": str(j.get("name") or j.get("tag_name") or tag)[:120], "body": body,
                "url": url if url.startswith("https://github.com/") else page}
    return {"found": False, "title": "", "body": "", "url": page, "limited": limited}
