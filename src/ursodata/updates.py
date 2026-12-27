"""Is there a newer ursoDATA? Asks GitHub for the latest published release and compares it with the running version.

Nothing is installed and nothing about the user or their data is sent: it is one plain request for a public page.
The desktop app shows the answer (qt/update_bar.py)."""
from __future__ import annotations
import json, os, platform, re, sys, urllib.request
from dataclasses import dataclass
from pathlib import Path

REPO = "ursomics/ursoDATA"
API = f"https://api.github.com/repos/{REPO}/releases/latest"      # drafts and pre-releases are never returned here
PAGE = f"https://github.com/{REPO}/releases"
LATEST = PAGE + "/latest"


@dataclass
class Release:
    version: str           # "0.2.0"
    page: str              # release page (what's new)
    download: str = ""     # installer for this computer; "" when the release has none


def current_version() -> str:
    """Version of the running code: pyproject.toml when run from a source folder (pip -e), else the installed metadata."""
    try:
        pp = Path(__file__).resolve().parents[2] / "pyproject.toml"
        m = re.search(r'^version\s*=\s*"([^"]+)"', pp.read_text(encoding="utf-8"), re.M) if pp.exists() else None
        if m: return m.group(1)
    except Exception:
        pass
    try:
        import importlib.metadata as MD
        return MD.version("ursodata")
    except Exception:
        return ""


def _key(v):
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(v).strip())
    if not m: return None
    k = [int(x) for x in m.group(1).split(".")]
    while k and k[-1] == 0: k.pop()
    return k


def is_newer(new, old) -> bool:
    """0.1.10 is newer than 0.1.9. False when either is not a plain version number."""
    a, b = _key(new), _key(old)
    return a is not None and b is not None and a > b


def installer_suffix(system=None, machine=None, env=None, exe=None) -> str:
    """End of the release file name for this computer (names: packaging/release_notes.md), "" when none is built for it."""
    system = system or sys.platform; machine = (machine or platform.machine()).lower()
    env = os.environ if env is None else env; exe = str(exe or sys.executable)
    if system == "darwin": return "-mac-arm64.dmg" if machine in ("arm64", "aarch64") else "-mac-intel.dmg"
    if system.startswith("win"): return "-windows-setup.exe"
    if system.startswith("linux") and machine in ("x86_64", "amd64"):
        if env.get("APPIMAGE"): return "-linux-x86_64.AppImage"
        return "-linux-amd64.deb" if exe.startswith("/opt/ursodata/") else "-linux-x86_64.tar.gz"
    return ""


def latest_release(timeout=10) -> Release:
    """The newest published release. Raises OSError / ValueError when GitHub can't be reached or answers something else."""
    from .net import urlopen
    headers = {"User-Agent": "ursoDATA", "Accept": "application/vnd.github+json"}
    try:
        with urlopen(urllib.request.Request(API, headers=headers), timeout=timeout) as r:
            d = json.load(r)
        tag = str(d["tag_name"]); assets = [str(a.get("browser_download_url", "")) for a in d.get("assets", [])]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # GitHub's API allows 60 requests an hour per address, which a whole campus may share.
        # The normal web page has no such limit: it redirects to .../releases/tag/vX.Y.Z
        with urlopen(urllib.request.Request(LATEST, headers={"User-Agent": "ursoDATA"}), timeout=timeout) as r:
            url = r.geturl()
        tag, assets = url.rsplit("/", 1)[-1], []
    if _key(tag) is None: raise ValueError(f"unexpected release name: {tag[:60]}")
    version, suffix = tag.lstrip("v"), installer_suffix()
    # only ever offer files from ursoDATA's own releases
    own = [u for u in assets if u.lower().startswith(f"{PAGE}/download/".lower())]
    return Release(version, f"{PAGE}/tag/{tag}", next((u for u in own if suffix and u.endswith(suffix)), ""))
