"""OpenAction Marketplace catalog client & safe 1-click plugin downloader."""

from __future__ import annotations

import platform
import re
import sys
import threading
import time
import urllib.parse
from typing import Any, Optional

import httpx

OPENACTION_CATALOG_URL = "https://raw.githubusercontent.com/OpenActionAPI/plugins/main/catalogue.json"
OPENACTION_ICONS_BASE = "https://raw.githubusercontent.com/OpenActionAPI/plugins/main/icons"

_ALLOWED_DOWNLOAD_HOSTS = frozenset({
    "github.com",
    "raw.githubusercontent.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
})

_CACHE_LOCK = threading.Lock()
_CATALOG_CACHE: dict[str, Any] = {"fetched_at": 0.0, "entries": {}}
_CATALOG_TTL_SEC = 600.0  # 10 minutes

def _safe_http_url(url: str) -> str:
    s = str(url or "").strip()
    if not s:
        return ""
    try:
        parsed = urllib.parse.urlparse(s)
    except Exception:
        return ""
    return s if parsed.scheme in {"http", "https"} and parsed.netloc else ""


def _is_allowed_download_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (host in _ALLOWED_DOWNLOAD_HOSTS or host.endswith(".githubusercontent.com"))


def fetch_openaction_catalog(*, force_refresh: bool = False) -> dict[str, dict[str, Any]]:
    """Fetch and cache the official OpenActionAPI/plugins catalogue.json."""
    now = time.monotonic()
    with _CACHE_LOCK:
        if not force_refresh and _CATALOG_CACHE["entries"] and (now - _CATALOG_CACHE["fetched_at"]) < _CATALOG_TTL_SEC:
            return dict(_CATALOG_CACHE["entries"])

    resp = httpx.get(
        OPENACTION_CATALOG_URL,
        timeout=15.0,
        follow_redirects=True,
        headers={"User-Agent": "AKP153-Studio/1.0 (OpenAction Client)"},
    )
    resp.raise_for_status()
    raw = resp.json()
    if not isinstance(raw, dict):
        raise ValueError("Unexpected OpenAction catalogue format")

    entries: dict[str, dict[str, Any]] = {}
    for pid, meta in raw.items():
        if not isinstance(pid, str) or not isinstance(meta, dict):
            continue
        entries[pid] = {
            "id": pid,
            "name": str(meta.get("name") or pid).strip(),
            "author": str(meta.get("author") or "").strip(),
            "description": str(meta.get("description") or "").strip(),
            "repository": _safe_http_url(str(meta.get("repository") or "")),
            "download_url": _safe_http_url(str(meta.get("download_url") or "")),
            "flags": meta.get("flags") if isinstance(meta.get("flags"), dict) else {},
            "icon_url": f"{OPENACTION_ICONS_BASE}/{urllib.parse.quote(pid)}.png",
        }

    with _CACHE_LOCK:
        _CATALOG_CACHE["fetched_at"] = now
        _CATALOG_CACHE["entries"] = entries
    return dict(entries)


def search_openaction_catalog(
    query: str = "",
    *,
    installed_uuids: Optional[set[str]] = None,
    force_refresh: bool = False,
) -> list[dict[str, Any]]:
    entries = fetch_openaction_catalog(force_refresh=force_refresh)
    installed = installed_uuids or set()
    q = query.strip().lower()
    out: list[dict[str, Any]] = []
    for pid, item in entries.items():
        if q:
            hay = f"{pid} {item['name']} {item['author']} {item['description']}".lower()
            if q not in hay:
                continue
        row = dict(item)
        row["installed"] = pid in installed or f"{pid}.sdPlugin" in installed
        out.append(row)
    return out


def _score_release_asset(name: str, plugin_id: str) -> int:
    low = name.lower()
    if not (low.endswith(".streamdeckplugin") or low.endswith(".openactionplugin") or low.endswith(".zip")):
        return -1000
    score = 0
    if low.endswith(".streamdeckplugin") or low.endswith(".openactionplugin"):
        score += 100
    elif low.endswith(".sdplugin.zip"):
        score += 90
    elif low.endswith(".zip"):
        score += 50

    if plugin_id.lower() in low:
        score += 30

    # OS affinity (use token boundaries so words like 'macro' or 'window' don't match 'mac'/'win')
    is_win = sys.platform == "win32"
    is_mac = sys.platform == "darwin"
    is_lin = sys.platform.startswith("linux")

    mentions_win = bool(re.search(r"(?:^|[^a-z0-9])(windows|win64|win32|win)(?:$|[^a-z0-9])", low))
    mentions_mac = bool(re.search(r"(?:^|[^a-z0-9])(macos|darwin|mac|osx)(?:$|[^a-z0-9])", low))
    mentions_lin = bool(re.search(r"(?:^|[^a-z0-9])(linux|ubuntu|debian)(?:$|[^a-z0-9])", low))

    if is_win:
        if mentions_win:
            score += 40
        elif mentions_mac or mentions_lin:
            score -= 200
    elif is_mac:
        if mentions_mac:
            score += 40
        elif mentions_win or mentions_lin:
            score -= 200
    elif is_lin:
        if mentions_lin:
            score += 40
        elif mentions_win or mentions_mac:
            score -= 200

    # CPU architecture affinity
    machine = platform.machine().lower()
    is_arm64 = machine in {"arm64", "aarch64"}
    mentions_arm64 = bool(re.search(r"(?:^|[^a-z0-9])(arm64|aarch64)(?:$|[^a-z0-9])", low))
    mentions_x64 = bool(re.search(r"(?:^|[^a-z0-9])(x86_64|amd64|x64)(?:$|[^a-z0-9])", low))
    if is_arm64:
        if mentions_arm64:
            score += 20
        elif mentions_x64 and not mentions_arm64:
            score -= 20
    else:
        if mentions_x64:
            score += 20
        elif mentions_arm64 and not mentions_x64:
            score -= 20

    return score


_GH_REPO_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def _resolve_github_release_asset(repo_url: str, plugin_id: str) -> tuple[str, str]:
    m = _GH_REPO_RE.match(repo_url.strip())
    if not m:
        raise ValueError(f"Unsupported repository URL for automatic download: {repo_url}")
    owner, repo = m.group(1), m.group(2)
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "AKP153-Studio/1.0 (OpenAction Client)",
    }

    releases: list[dict[str, Any]] = []
    r_latest = httpx.get(f"https://api.github.com/repos/{owner}/{repo}/releases/latest", timeout=15.0, headers=headers)
    if r_latest.status_code == 200:
        rel = r_latest.json()
        if isinstance(rel, dict):
            releases.append(rel)
    if not releases:
        r_list = httpx.get(f"https://api.github.com/repos/{owner}/{repo}/releases?per_page=5", timeout=15.0, headers=headers)
        r_list.raise_for_status()
        data = r_list.json()
        if isinstance(data, list):
            releases.extend([x for x in data if isinstance(x, dict)])

    best: Optional[tuple[int, str, str]] = None
    for rel in releases:
        for asset in rel.get("assets") or []:
            if not isinstance(asset, dict):
                continue
            aname = str(asset.get("name") or "")
            aurl = str(asset.get("browser_download_url") or "")
            if not aname or not aurl:
                continue
            sc = _score_release_asset(aname, plugin_id)
            if sc < 0:
                continue
            if best is None or sc > best[0]:
                best = (sc, aname, aurl)
        if best is not None:
            break

    if best is None:
        raise ValueError("No compatible .streamDeckPlugin / .zip asset found in this plugin's GitHub releases")
    return (best[1], best[2])


def download_openaction_plugin(
    plugin_id: str,
    *,
    max_bytes: int = 100 * 1024 * 1024,
) -> tuple[str, bytes]:
    """Resolve and safely download a plugin archive from the official OpenAction catalog."""
    entries = fetch_openaction_catalog()
    entry = entries.get(plugin_id)
    if entry is None:
        raise ValueError(f"Plugin '{plugin_id}' was not found in the OpenAction catalog")

    dl_url = entry.get("download_url") or ""
    if dl_url:
        filename = urllib.parse.unquote(dl_url.split("/")[-1].split("?")[0]) or f"{plugin_id}.streamDeckPlugin"
    else:
        repo = entry.get("repository") or ""
        if not repo:
            raise ValueError(f"Plugin '{plugin_id}' has neither a download_url nor a GitHub repository")
        filename, dl_url = _resolve_github_release_asset(repo, plugin_id)

    if not _is_allowed_download_url(dl_url):
        raise ValueError("Blocked plugin download from non-GitHub host")

    headers = {"User-Agent": "AKP153-Studio/1.0 (OpenAction Client)"}
    current_url = dl_url
    max_redirects = 5
    chunks: list[bytes] = []
    total = 0

    for _ in range(max_redirects + 1):
        with httpx.stream(
            "GET",
            current_url,
            timeout=60.0,
            follow_redirects=False,
            headers=headers,
        ) as resp:
            if resp.status_code in {301, 302, 303, 307, 308}:
                loc = resp.headers.get("location") or ""
                if not loc:
                    raise ValueError("Redirect response missing Location header")
                next_url = urllib.parse.urljoin(current_url, loc)
                if not _is_allowed_download_url(next_url):
                    raise ValueError("Redirected plugin download to disallowed host")
                current_url = next_url
                continue
            resp.raise_for_status()
            if not _is_allowed_download_url(str(resp.url)):
                raise ValueError("Redirected plugin download to disallowed host")
            for chunk in resp.iter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("Plugin download exceeds 100 MB size limit")
                chunks.append(chunk)
            return (filename, b"".join(chunks))

    raise ValueError("Too many redirects while downloading plugin")
