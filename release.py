"""Local release manager & GitHub Releases publisher for AKP153 Studio.

Builds standalone binaries locally via Nuitka (`build_exe.py`), packages them
for distribution, maintains a unified `SHA256SUMS.txt` across machines, and
creates or updates the matching GitHub Release via the `gh` CLI (no GitHub
Actions required).

Examples:
    # Build & publish Windows binary for v1.0.0 (creates GitHub release if missing)
    python release.py --version 1.0.0

    # Publish using an already-built dist/AKP153Studio.exe (skip Nuitka rebuild)
    python release.py --version 1.0.0 --skip-build

    # On Windows, also build Linux x64 inside WSL and publish both together
    python release.py --version 1.0.0 --wsl Ubuntu-20.04

    # On Linux or macOS, build & append that platform's binary to the same release
    python3 release.py --version 1.0.0

    # Build & package locally without uploading to GitHub
    python release.py --version 1.0.0 --build-only

    # Create as a Draft release first, then publish once all OS binaries are uploaded
    python release.py --version 1.0.0 --draft
    python release.py --version 1.0.0 --publish-only

    # Bump version (syncs backend/__init__.py & frontend/package.json) and release
    python release.py --bump patch
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from typing import Iterable

import build_exe

ROOT = Path(__file__).resolve().parent
BACKEND_INIT = ROOT / "backend" / "__init__.py"
PYPROJECT_TOML = ROOT / "pyproject.toml"
UV_LOCK = ROOT / "uv.lock"
FRONTEND_PKG = ROOT / "frontend" / "package.json"
UDEV_RULES = ROOT / "contrib" / "70-akp153-studio.rules"
LICENSE_FILE = ROOT / "LICENSE"
DIST_DIR = ROOT / "dist"
RELEASE_ROOT = DIST_DIR / "release"

APP_NAME = build_exe.APP_NAME
APP_PRODUCT = build_exe.APP_PRODUCT

SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?$")


# ---------------------------------------------------------------------------
# Version helpers
# ---------------------------------------------------------------------------


def read_current_version() -> str:
    text = BACKEND_INIT.read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
    if m:
        return normalize_version(m.group(1))
    return "1.0.0"


def normalize_version(raw: str) -> str:
    cleaned = raw.strip().lstrip("vV")
    if not SEMVER_RE.match(cleaned):
        raise ValueError(f"Invalid semantic version: {raw!r} (expected e.g. 1.0.0 or 1.2.3-rc.1)")
    return cleaned


def bump_version(current: str, part: str) -> str:
    m = SEMVER_RE.match(current.strip())
    if not m:
        raise ValueError(f"Cannot bump non-semver version: {current!r}")
    major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"Unknown bump level: {part!r}")


def sync_version_files(version: str) -> list[Path]:
    """Synchronize backend, pyproject.toml, uv.lock, frontend and npm lockfile versions."""
    updated: list[Path] = []

    if BACKEND_INIT.is_file():
        orig = BACKEND_INIT.read_text(encoding="utf-8")
        if re.search(r'__version__\s*=\s*["\'][^"\']+["\']', orig):
            new = re.sub(
                r'(__version__\s*=\s*["\'])([^"\']+)(["\'])',
                rf"\g<1>{version}\g<3>",
                orig,
                count=1,
            )
        else:
            new = orig.rstrip() + f'\n\n__version__ = "{version}"\n'
        if new != orig:
            BACKEND_INIT.write_text(new, encoding="utf-8")
            updated.append(BACKEND_INIT)

    if PYPROJECT_TOML.is_file():
        orig_py = PYPROJECT_TOML.read_text(encoding="utf-8")
        new_py = re.sub(
            r'(?m)^(version\s*=\s*")([^"]+)(")',
            rf"\g<1>{version}\g<3>",
            orig_py,
            count=1,
        )
        if new_py != orig_py:
            PYPROJECT_TOML.write_text(new_py, encoding="utf-8")
            updated.append(PYPROJECT_TOML)

    if UV_LOCK.is_file():
        orig_uv = UV_LOCK.read_text(encoding="utf-8")
        new_uv = re.sub(
            r'(name\s*=\s*"akp153-studio"\s*\nversion\s*=\s*")([^"]+)(")',
            rf"\g<1>{version}\g<3>",
            orig_uv,
            count=1,
        )
        if new_uv != orig_uv:
            UV_LOCK.write_text(new_uv, encoding="utf-8")
            updated.append(UV_LOCK)

    if FRONTEND_PKG.is_file():
        orig_pkg = FRONTEND_PKG.read_text(encoding="utf-8")
        data = json.loads(orig_pkg)
        if data.get("version") != version:
            new_pkg = re.sub(
                r'("version"\s*:\s*")([^"]+)(")',
                rf"\g<1>{version}\g<3>",
                orig_pkg,
                count=1,
            )
            if new_pkg != orig_pkg:
                FRONTEND_PKG.write_text(new_pkg, encoding="utf-8")
                updated.append(FRONTEND_PKG)

    lock = FRONTEND_PKG.with_name("package-lock.json")
    if lock.is_file():
        original = lock.read_text(encoding="utf-8")
        data = json.loads(original)
        if data.get("version") != version or data["packages"][""].get("version") != version:
            data["version"] = data["packages"][""]["version"] = version
            lock.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            updated.append(lock)

    return updated


# ---------------------------------------------------------------------------
# Platform & checksum helpers
# ---------------------------------------------------------------------------


def detect_platform_tag(sys_platform: str | None = None, machine: str | None = None) -> tuple[str, str]:
    """Return normalized (os_name, arch) e.g. ('windows', 'x64'), ('linux', 'x64'), ('macos', 'arm64')."""
    plat = (sys_platform or sys.platform).lower()
    raw_arch = (machine or platform.machine()).lower()

    if plat == "win32":
        os_name = "windows"
    elif plat == "darwin":
        os_name = "macos"
    elif plat.startswith("linux"):
        os_name = "linux"
    else:
        os_name = plat

    arch_map = {
        "amd64": "x64",
        "x86_64": "x64",
        "x64": "x64",
        "arm64": "arm64",
        "aarch64": "arm64",
        "i386": "x86",
        "i686": "x86",
        "x86": "x86",
    }
    arch = arch_map.get(raw_arch, raw_arch or "x64")
    return os_name, arch


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_checksums(text: str) -> dict[str, str]:
    """Parse standard sha256sum lines (`<hash>  <filename>`) into {filename: hash}."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, name = parts[0].lower(), parts[1].lstrip("*").strip()
        if len(digest) == 64 and all(c in "0123456789abcdef" for c in digest) and name:
            result[name] = digest
    return result


def format_checksums(entries: dict[str, str]) -> str:
    return "".join(f"{entries[name]}  {name}\n" for name in sorted(entries))


def merge_checksums(existing_text: str, new_files: Iterable[Path]) -> str:
    merged = parse_checksums(existing_text)
    for path in new_files:
        if path.is_file() and path.name != "SHA256SUMS.txt":
            merged[path.name] = sha256_file(path)
    return format_checksums(merged)


# ---------------------------------------------------------------------------
# Packaging helpers per OS
# ---------------------------------------------------------------------------


def _linux_readme_text(version: str) -> str:
    return f"""AKP153 Studio v{version} (Linux)
=================================

1. Install USB HID udev rules (one-time, allows non-root access to /dev/hidraw*):

   sudo cp 70-akp153-studio.rules /etc/udev/rules.d/
   sudo udevadm control --reload-rules && sudo udevadm trigger

   Unplug and replug your Ajazz AKP153 / Mirabox deck if already connected.

2. Run AKP153 Studio:

   chmod +x ./AKP153Studio
   ./AKP153Studio

   Studio opens at http://127.0.0.1:8765 and places an icon in your system tray.
   Pass --help to see CLI flags (--port, --lan, --no-tray, --no-browser).

   User data is stored in ~/.config/akp153-studio (or ./data if you create a
   portable `data/` directory next to the executable).
"""


def package_windows(built_artifact: Path, version: str, arch: str, release_dir: Path) -> list[Path]:
    release_dir.mkdir(parents=True, exist_ok=True)
    if not built_artifact.is_file():
        raise FileNotFoundError(f"Expected Windows binary not found: {built_artifact}")
    dest = release_dir / f"{APP_NAME}-v{version}-windows-{arch}.exe"
    shutil.copy2(built_artifact, dest)
    return [dest]


def package_linux(built_artifact: Path, version: str, arch: str, release_dir: Path) -> list[Path]:
    release_dir.mkdir(parents=True, exist_ok=True)
    if not built_artifact.is_file():
        raise FileNotFoundError(f"Expected Linux binary not found: {built_artifact}")

    stem = f"{APP_NAME}-v{version}-linux-{arch}"
    archive_path = release_dir / f"{stem}.tar.gz"

    with tarfile.open(archive_path, "w:gz") as tf:
        # Add executable binary with 0755 permissions
        bin_info = tf.gettarinfo(str(built_artifact), arcname=f"{stem}/{APP_NAME}")
        bin_info.mode = 0o755
        with built_artifact.open("rb") as f:
            tf.addfile(bin_info, f)

        if UDEV_RULES.is_file():
            tf.add(str(UDEV_RULES), arcname=f"{stem}/{UDEV_RULES.name}")
        if LICENSE_FILE.is_file():
            tf.add(str(LICENSE_FILE), arcname=f"{stem}/LICENSE")

        readme_bytes = _linux_readme_text(version).encode("utf-8")
        readme_info = tarfile.TarInfo(name=f"{stem}/README-Linux.txt")
        readme_info.size = len(readme_bytes)
        readme_info.mode = 0o644
        import io

        tf.addfile(readme_info, io.BytesIO(readme_bytes))

    return [archive_path]


def _ensure_appimagetool(arch: str) -> Path:
    """Return path to `appimagetool`, downloading the official binary to build/tools/ if absent."""
    existing = shutil.which("appimagetool")
    if existing:
        return Path(existing)

    appimage_arch = "x86_64" if arch == "x64" else ("aarch64" if arch == "arm64" else arch)
    tools_dir = ROOT / "build" / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    tool_path = tools_dir / f"appimagetool-{appimage_arch}.AppImage"
    if not tool_path.is_file():
        url = f"https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-{appimage_arch}.AppImage"
        print(f"==> Downloading appimagetool ({appimage_arch}) from GitHub...", flush=True)
        tmp_path = tool_path.with_suffix(".AppImage.tmp")
        try:
            urllib.request.urlretrieve(url, tmp_path)
            head = tmp_path.read_bytes()[:4]
            if head != b"\x7fELF":
                raise RuntimeError("Downloaded appimagetool is not a valid ELF binary")
            expected_sha = os.environ.get("AKP153_APPIMAGETOOL_SHA256", "").strip().lower()
            if expected_sha:
                actual_sha = sha256_file(tmp_path).lower()
                if actual_sha != expected_sha:
                    raise RuntimeError(
                        f"appimagetool SHA-256 mismatch: expected {expected_sha}, got {actual_sha}"
                    )
            tmp_path.chmod(0o755)
            tmp_path.replace(tool_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
    return tool_path


def build_linux_appdir(
    built_artifact: Path,
    appdir: Path,
    icon_png: Path,
) -> Path:
    """Assemble a standard Linux AppDir from a Nuitka --standalone folder or single binary."""
    if appdir.exists():
        shutil.rmtree(appdir)
    app_lib = appdir / "usr" / "lib" / "akp153-studio"
    app_bin = appdir / "usr" / "bin"
    app_icons = appdir / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    app_share = appdir / "usr" / "share" / "akp153-studio"
    for d in (app_lib, app_bin, app_icons, app_share):
        d.mkdir(parents=True, exist_ok=True)

    # Support either Nuitka --standalone dist folder (`run.dist/AKP153Studio`) or a single executable.
    if built_artifact.is_dir():
        dist_root = built_artifact
        bin_name = APP_NAME
    elif built_artifact.parent.name.endswith(".dist"):
        dist_root = built_artifact.parent
        bin_name = built_artifact.name
    else:
        dist_root = None
        bin_name = built_artifact.name

    if dist_root is not None:
        shutil.copytree(dist_root, app_lib, dirs_exist_ok=True)
    else:
        shutil.copy2(built_artifact, app_lib / bin_name)

    target_bin = app_lib / bin_name
    if not target_bin.is_file():
        raise FileNotFoundError(f"Expected Linux executable inside AppDir: {target_bin}")
    target_bin.chmod(0o755)

    # Relative symlink usr/bin/AKP153Studio -> ../lib/akp153-studio/AKP153Studio
    bin_link = app_bin / APP_NAME
    if bin_link.exists() or bin_link.is_symlink():
        bin_link.unlink()
    os.symlink(f"../lib/akp153-studio/{bin_name}", bin_link)

    # AppRun entrypoint
    apprun = appdir / "AppRun"
    apprun.write_text(
        "#!/bin/sh\n"
        'HERE="$(dirname "$(readlink -f "$0")")"\n'
        f'exec "$HERE/usr/lib/akp153-studio/{bin_name}" "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    apprun.chmod(0o755)

    # Desktop entry
    desktop = appdir / "akp153-studio.desktop"
    desktop.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=AKP153 Studio\n"
        "Comment=Open-source desktop controller for Ajazz AKP153 macro decks\n"
        f"Exec={APP_NAME}\n"
        "Icon=akp153-studio\n"
        "Categories=Utility;\n"
        "Terminal=false\n"
        f"StartupWMClass={APP_NAME}\n",
        encoding="utf-8",
        newline="\n",
    )

    # App icon (root, .DirIcon, and hicolor theme)
    if not icon_png.is_file():
        from backend.tray import save_app_icon_png

        save_app_icon_png(icon_png, size=256)
    shutil.copy2(icon_png, appdir / "akp153-studio.png")
    shutil.copy2(icon_png, appdir / ".DirIcon")
    shutil.copy2(icon_png, app_icons / "akp153-studio.png")

    if UDEV_RULES.is_file():
        shutil.copy2(UDEV_RULES, app_share / UDEV_RULES.name)
    if LICENSE_FILE.is_file():
        shutil.copy2(LICENSE_FILE, app_share / "LICENSE")

    return appdir


def package_linux_appimage(
    built_artifact: Path,
    version: str,
    arch: str,
    release_dir: Path,
) -> list[Path]:
    release_dir.mkdir(parents=True, exist_ok=True)
    appimage_arch = "x86_64" if arch == "x64" else ("aarch64" if arch == "arm64" else arch)
    out_path = release_dir / f"{APP_NAME}-{version}-{appimage_arch}.AppImage"
    if out_path.exists():
        out_path.unlink()

    tool = _ensure_appimagetool(arch)
    icon_png = ROOT / "build" / "akp153_studio.png"

    with tempfile.TemporaryDirectory(prefix="akp153-appdir-") as tmp:
        appdir = build_linux_appdir(built_artifact, Path(tmp) / "AKP153Studio.AppDir", icon_png)
        env = dict(os.environ)
        env["ARCH"] = appimage_arch
        cmd = [str(tool)]
        if tool.name.endswith(".AppImage"):
            cmd.append("--appimage-extract-and-run")
        cmd.extend(["--no-appstream", str(appdir), str(out_path)])
        print(f"==> Packaging Linux AppImage: {out_path.name}...", flush=True)
        subprocess.run(cmd, env=env, check=True)

    out_path.chmod(0o755)
    return [out_path]


def package_macos(
    built_app: Path,
    version: str,
    arch: str,
    release_dir: Path,
    *,
    prefer_zip: bool = False,
) -> list[Path]:
    release_dir.mkdir(parents=True, exist_ok=True)
    if not built_app.is_dir():
        raise FileNotFoundError(f"Expected macOS app bundle not found: {built_app}")

    stem = f"{APP_NAME}-v{version}-macos-{arch}"
    outputs: list[Path] = []

    if not prefer_zip and shutil.which("hdiutil"):
        dmg_path = release_dir / f"{stem}.dmg"
        if dmg_path.exists():
            dmg_path.unlink()
        with tempfile.TemporaryDirectory(prefix="akp153-dmg-") as tmp:
            stage = Path(tmp)
            app_copy = stage / built_app.name
            subprocess.run(["ditto", str(built_app), str(app_copy)], check=True)
            os.symlink("/Applications", stage / "Applications")
            subprocess.run(
                [
                    "hdiutil",
                    "create",
                    "-volname",
                    APP_PRODUCT,
                    "-srcfolder",
                    str(stage),
                    "-ov",
                    "-format",
                    "UDZO",
                    str(dmg_path),
                ],
                check=True,
            )
        outputs.append(dmg_path)
    else:
        zip_path = release_dir / f"{stem}.zip"
        if zip_path.exists():
            zip_path.unlink()
        if shutil.which("ditto"):
            subprocess.run(["ditto", "-c", "-k", "--keepParent", str(built_app), str(zip_path)], check=True)
        else:
            shutil.make_archive(str(zip_path.with_suffix("")), "zip", root_dir=str(built_app.parent), base_dir=built_app.name)
        outputs.append(zip_path)

    return outputs


def expected_built_artifact(os_name: str, dist_dir: Path = DIST_DIR, *, standalone: bool = False) -> Path:
    if os_name == "windows":
        return dist_dir / "run.dist" / f"{APP_NAME}.exe" if standalone else dist_dir / f"{APP_NAME}.exe"
    if os_name == "linux":
        return dist_dir / "run.dist" / APP_NAME if standalone else dist_dir / APP_NAME
    if os_name == "macos":
        return dist_dir / f"{APP_PRODUCT}.app"
    raise RuntimeError(f"Unsupported OS: {os_name}")


def package_current_platform(
    built_artifact: Path,
    version: str,
    release_dir: Path,
    *,
    macos_zip: bool = False,
    linux_appimage: bool = False,
) -> list[Path]:
    os_name, arch = detect_platform_tag()
    if os_name == "windows":
        return package_windows(built_artifact, version, arch, release_dir)
    if os_name == "linux":
        if linux_appimage:
            return package_linux_appimage(built_artifact, version, arch, release_dir)
        return package_linux(built_artifact, version, arch, release_dir)
    if os_name == "macos":
        return package_macos(built_artifact, version, arch, release_dir, prefer_zip=macos_zip)
    raise RuntimeError(f"Unsupported OS for packaging: {os_name}")


# ---------------------------------------------------------------------------
# Optional WSL Linux build bridge (when running on Windows)
# ---------------------------------------------------------------------------


def _windows_path_to_wsl(path: Path) -> str:
    resolved = path.resolve()
    drive = resolved.drive.rstrip(":").lower()
    rel = resolved.as_posix().split(":", 1)[-1]
    return f"/mnt/{drive}{rel}"


def build_linux_via_wsl(
    *,
    distro: str,
    wsl_python: str,
    version: str,
    release_dir: Path,
    skip_build: bool = False,
) -> list[Path]:
    if sys.platform != "win32":
        raise RuntimeError("--wsl is only supported when running on Windows.")
    if not shutil.which("wsl"):
        raise RuntimeError("`wsl` command was not found on this machine.")

    wsl_root = _windows_path_to_wsl(ROOT)
    wsl_dist = _windows_path_to_wsl(DIST_DIR / "linux-wsl")
    wsl_release = _windows_path_to_wsl(release_dir)

    py_detect = (
        f"PY={shlex.quote(wsl_python)}"
        if wsl_python
        else (
            'for c in ".venv-linux-build/bin/python" ".venv-build/bin/python" "$HOME/.venvs/akp153-build/bin/python" python3.13 python3.12 python3; do '
            'if command -v "$c" >/dev/null 2>&1 || [ -x "$c" ]; then PY="$c"; break; fi; done'
        )
    )

    flags = [
        "--version",
        version,
        "--build-only",
        "--skip-frontend",
        "--skip-tests",
        "--dist-dir",
        wsl_dist,
        "--release-dir",
        wsl_release,
    ]
    if skip_build:
        flags.append("--skip-build")

    quoted_flags = " ".join(shlex.quote(f) for f in flags)
    bash_cmd = (
        f"set -e; cd {shlex.quote(wsl_root)}; {py_detect}; "
        'echo "[WSL] Using Python: $PY ($($PY --version 2>&1))"; '
        f'"$PY" release.py {quoted_flags}'
    )

    cmd = ["wsl"]
    if distro and distro != "default":
        cmd.extend(["-d", distro])
    cmd.extend(["--", "bash", "-lc", bash_cmd])

    print(f"\n==> Building Linux binary inside WSL ({distro or 'default'})...", flush=True)
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(
            "WSL Linux build failed.\n"
            "One-time setup inside WSL (Ubuntu/Debian):\n"
            "  sudo apt-get update && sudo apt-get install -y build-essential patchelf\n"
            "  # Ensure Python 3.12+ venv with requirements + Nuitka:\n"
            "  UV_PROJECT_ENVIRONMENT=.venv-linux-build uv sync --group build\n"
            "Then re-run with: python release.py --version "
            f"{version} --wsl {distro or 'Ubuntu-20.04'}"
        )

    linux_archives = sorted(release_dir.glob(f"{APP_NAME}-v{version}-linux-*.tar.gz"))
    if not linux_archives:
        raise RuntimeError(f"WSL build exited cleanly but no Linux archive was found in {release_dir}")
    return linux_archives


# ---------------------------------------------------------------------------
# GitHub Releases (`gh` CLI) helpers
# ---------------------------------------------------------------------------


def _require_gh() -> str:
    gh = shutil.which("gh")
    if not gh:
        raise RuntimeError(
            "GitHub CLI (`gh`) was not found in PATH.\n"
            "Install it from https://cli.github.com/ and run `gh auth login`."
        )
    auth = subprocess.run([gh, "auth", "status"], capture_output=True, text=True)
    if auth.returncode != 0:
        raise RuntimeError(f"GitHub CLI is not authenticated. Run `gh auth login`.\n{auth.stderr.strip()}")
    return gh


def _gh_release_exists(gh: str, tag: str, repo: str = "") -> bool:
    cmd = [gh, "release", "view", tag]
    if repo:
        cmd.extend(["--repo", repo])
    return subprocess.run(cmd, capture_output=True).returncode == 0


def _gh_download_existing_checksums(gh: str, tag: str, repo: str = "") -> str:
    with tempfile.TemporaryDirectory(prefix="akp153-sums-") as tmp:
        cmd = [gh, "release", "download", tag, "--pattern", "SHA256SUMS.txt", "--dir", tmp]
        if repo:
            cmd.extend(["--repo", repo])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        sums_file = Path(tmp) / "SHA256SUMS.txt"
        if proc.returncode == 0 and sums_file.is_file():
            return sums_file.read_text(encoding="utf-8")
    return ""


def default_release_notes(version: str) -> str:
    changes = ""
    if version == "1.8.2":
        changes = """### UI & theme polish

- Upgrade `@mercuryui/ui` to `0.3.2`.
- Align dark-theme (`.mx-ink`) selectors and semantic surface/text CSS tokens across the Python code editor, Live Deck controls, segmented toggles, and plugin manager cards.
- Add the AKP153 Studio launch showcase video to the documentation site.

"""
    elif version == "1.8.1":
        changes = """### Live Deck usability

- Configure local MCP and webhooks in **Settings → Live Deck**. Copy setup snippets for Codex, Claude Code, VS Code or other Streamable HTTP clients.
- Run separate checks for authentication, initialization, tool discovery and notification delivery. Manage independent persistent tokens with rotation, revocation and permissions.
- Try notifications, webhook responses, animated progress and agent approvals in the built-in simulators. Reopen the guided practice from Settings at any time.
- Preview all 18 Canvas tiles, customize panel layout and animation, and save or duplicate dashboard presets. Generate a draft with your configured AI provider and start it when you are ready.
- Selected tabs use solid fills throughout the Studio interface.

"""
    elif version == "1.8.0":
        changes = """### Live Deck

- Queue actionable notifications from Python or local webhooks.
- Connect MCP agents for progress displays and interactive questions.
- Run a multi-key Deck Canvas with animated backgrounds and AI-generated dashboards.

"""
    elif version == "1.7.3":
        changes = """### Security hardening & plugin safety

- **Local API & CSRF protection:** Block DNS rebinding (`Host` validation), enforce same-origin `Origin`/`Sec-Fetch-Site` checks on state-changing endpoints, fail closed on localhost detection, and validate OBS host/port inputs.
- **Secret & import safety:** Prevent saved LLM API keys from being sent to modified base URLs during connection tests, strip `Authorization`/`X-API-Key` headers during config redaction, write owner-only (`0600`) config permissions on POSIX, and mark Python widgets in imported profiles as untrusted until saved.
- **Plugin sandbox hardening:** Restrict plugin WebSocket origins and reject unauthorized plugin UUID registrations, add `nosniff` and `frame-ancestors 'self'` CSP headers to Property Inspector assets, and block path-traversal plugin IDs.
- **Reliability fixes:** Preserve OBS recording elapsed time and chapters while paused, keep `-`/`+` keys intact in hotkey combos (`Ctrl+-`, `Ctrl++`), bypass system proxies for localhost startup probes, and improve plugin catalog/OS detection.

"""
    elif version == "1.7.2":
        changes = """### Faster Python code editor & reliable autosave

- Buffer keystrokes locally inside the Python code editor and flush on blur, navigation, or Test Run so typing stays responsive without redundant slot writes.
- Keep new code edits intact while an earlier autosave request is still completing.
- Reduce line-number gutter and syntax-highlighting overhead for smoother editing on longer scripts.

"""
    elif version == "1.7.1":
        changes = """### Python widget reliability & resizable inspector

- Fix Python Live Widgets running concurrently without cross-talk or stdout corruption, re-rendering immediately on completion (including button widget layers).
- Re-run the latest code when edited mid-execution, clear stale cache when emptied, and surface script errors cleanly in the console and tile state.
- Add a resizable slot inspector divider (drag or use arrow keys, double-click/Enter to reset) with responsive deck scaling.
- Polish Python code editor alignment, selection rendering, narrow-width toolbar, and clipboard copy fallback.

"""
    elif version == "1.7.0":
        changes = """### Live widgets on action buttons

- Add up to eight layers to any key without changing its tap, toggle or hold actions.
- Choose badges, subtitles, bars, rings, history graphs or full tiles.
- Display OBS recording time, audio status, Studio variables and existing widget sources.
- Adjust placement, refresh intervals and threshold colors with live previews.

"""
    elif version == "1.6.0":
        changes = """### Find keys across your deck

- Open Find keys from the toolbar, command palette or Ctrl+Shift+F.
- Search titles, shortcuts, action types and folder paths across profiles.
- Filter by long press, two-state keys, folders or shortcuts.
- Jump directly to a key in the editor without triggering its action.

"""
    elif version == "1.5.0":
        changes = """### First run and diagnostics

- Try a simulated deck and choose a starter profile in the setup wizard.
- Rescan USB devices, check integration health and download a local diagnostic summary.
- Opt in to daily GitHub release notifications or check manually from Settings.
- Includes the 1.4.1 rendering and USB reliability fixes.

"""
    elif version == "1.4.1":
        changes = """### Rendering and USB reliability

- Reuse decoded static icons and limit animations to 32 display-sized frames per icon.
- Skip identical preview messages and reuse recent device scans.
- Retry USB enumeration after a temporary failure and report connection errors to Studio.

"""
    elif version == "1.4.0":
        changes = """### Variables, conditional actions and weekly schedules

- Store local variables, display them on keys and use them in Type Text actions.
- Choose between two actions with If / Else or add variable comparisons to multi-action steps.
- Schedule weekly profile switches and manage values under Profiles > Automation.
- Try Score counter and Session status from the Action Library.

"""
    elif version == "1.3.0":
        changes = """### Community profiles and plugin updates

- Browse four offline layouts in Profiles > Community, search by control or author and preview all 18 positions. Add an inactive copy without changing the active deck.
- Refresh the gallery from the project repository on demand.
- In Settings > Plugins, check an installed plugin against its OpenAction package. Review the version before installing.
- Updates verify the downloaded archive against the preview and retain Studio preferences and global plugin settings.

"""
    elif version == "1.2.0":
        changes = """### Automation and profile sharing

- Reorder multi-action steps, configure actions in full, add waits and choose how to handle failures.
- Run steps conditionally using live OBS recording and streaming status.
- Trigger visible keys with Windows global shortcuts or desktop shortcut commands on Linux and macOS.
- Share a single profile with its custom icons and a plugin list. Import adds an inactive copy.

"""
    elif version == "1.1.1":
        changes = """### Reliability improvements

- Studio keeps five local configuration backups. Restore one under Settings > Appearance.
- Startup preserves damaged configurations and tries the newest usable backup.
- Invalid imports leave the current deck intact.
- Key edits wait for earlier saves and stay tied to their original profile, page and folder.
- Failed key saves offer Retry and Discard.

"""
    return f"""## AKP153 Studio v{version}

Open-source desktop controller and web studio for **Ajazz AKP153 / AKP153E / AKP153R** and **Mirabox HSV293**-family LCD macro decks.

{changes}### Downloads & Quick Start

- **Windows (`AKP153Studio-v{version}-windows-x64.exe`):**
  Close the official *Stream Dock AJAZZ* software and double-click the `.exe`. No Python installation required.
- **Linux (`AKP153Studio-v{version}-linux-x64.tar.gz`):**
  Extract the archive, install the bundled `70-akp153-studio.rules` to `/etc/udev/rules.d/` (then reload udev and replug the deck), and run `./AKP153Studio`.
- **macOS (`AKP153Studio-v{version}-macos-*.dmg`):**
  Open the `.dmg`, drag **AKP153 Studio.app** into **Applications**, and grant **Input Monitoring** (plus **Accessibility** for hotkeys) in *System Settings → Privacy & Security*.

### Verification

Checksums for all uploaded binaries are listed in `SHA256SUMS.txt`.
"""


def publish_to_github(
    *,
    version: str,
    assets: list[Path],
    draft: bool = False,
    prerelease: bool = False,
    publish_draft: bool = False,
    notes_file: Path | None = None,
    generate_notes: bool = True,
    target_branch: str = "",
    repo: str = "",
) -> None:
    gh = _require_gh()
    tag = f"v{version}"
    exists = _gh_release_exists(gh, tag, repo=repo)

    # Merge with any existing SHA256SUMS.txt on the release so multi-OS uploads stay unified.
    existing_sums = _gh_download_existing_checksums(gh, tag, repo=repo) if exists else ""
    sums_path = assets[0].parent / "SHA256SUMS.txt" if assets else (RELEASE_ROOT / tag / "SHA256SUMS.txt")
    sums_path.parent.mkdir(parents=True, exist_ok=True)
    if assets:
        merged_text = merge_checksums(existing_sums, assets)
        sums_path.write_text(merged_text, encoding="utf-8")

    upload_files = list(assets)
    if sums_path.is_file() and sums_path not in upload_files:
        upload_files.append(sums_path)

    repo_args = ["--repo", repo] if repo else []

    if not exists:
        if not upload_files:
            raise RuntimeError(f"Release {tag} does not exist yet and no assets were provided to create it.")
        print(f"\n==> Creating GitHub Release {tag} and uploading {len(upload_files)} file(s)...", flush=True)
        cmd = [
            gh,
            "release",
            "create",
            tag,
            *(str(p) for p in upload_files),
            "--title",
            f"{APP_PRODUCT} {tag}",
            *repo_args,
        ]
        if notes_file is not None:
            cmd.extend(["--notes-file", str(notes_file)])
        else:
            cmd.extend(["--notes", default_release_notes(version)])
            if generate_notes:
                cmd.append("--generate-notes")
        if draft:
            cmd.append("--draft")
        if prerelease:
            cmd.append("--prerelease")
        if target_branch:
            cmd.extend(["--target", target_branch])
        subprocess.run(cmd, cwd=str(ROOT), check=True)
    else:
        if upload_files:
            print(f"\n==> Uploading {len(upload_files)} file(s) to existing GitHub Release {tag}...", flush=True)
            cmd = [gh, "release", "upload", tag, *(str(p) for p in upload_files), "--clobber", *repo_args]
            subprocess.run(cmd, cwd=str(ROOT), check=True)

        if publish_draft:
            print(f"==> Marking GitHub Release {tag} as published (draft=false)...", flush=True)
            subprocess.run([gh, "release", "edit", tag, "--draft=false", *repo_args], cwd=str(ROOT), check=True)

    view = subprocess.run([gh, "release", "view", tag, "--json", "url,isDraft,assets", *repo_args], capture_output=True, text=True)
    if view.returncode == 0:
        info = json.loads(view.stdout)
        status = "DRAFT" if info.get("isDraft") else "PUBLISHED"
        print(f"\nGitHub Release [{status}]: {info.get('url')}", flush=True)
        for asset in info.get("assets", []):
            size_mb = asset.get("size", 0) / (1024 * 1024)
            print(f"  - {asset.get('name')} ({size_mb:.1f} MB)", flush=True)


def show_status(version: str, repo: str = "") -> None:
    tag = f"v{version}"
    os_name, arch = detect_platform_tag()
    release_dir = RELEASE_ROOT / tag
    print(f"Current version : {version} (tag {tag})")
    print(f"Host platform   : {os_name}-{arch}")
    print(f"Local artifacts : {release_dir}")
    if release_dir.is_dir():
        for p in sorted(release_dir.iterdir()):
            if p.is_file():
                print(f"  - {p.name} ({p.stat().st_size / (1024 * 1024):.1f} MB)")
    else:
        print("  (none)")

    gh = shutil.which("gh")
    if not gh:
        print("GitHub Release  : `gh` CLI not installed")
        return
    cmd = [gh, "release", "view", tag, "--json", "url,isDraft,isPrerelease,assets"]
    if repo:
        cmd.extend(["--repo", repo])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"GitHub Release  : {tag} does not exist yet")
        return
    info = json.loads(proc.stdout)
    state = "DRAFT" if info.get("isDraft") else ("PRERELEASE" if info.get("isPrerelease") else "PUBLISHED")
    print(f"GitHub Release  : {info.get('url')} [{state}]")
    for asset in info.get("assets", []):
        print(f"  - {asset.get('name')} ({asset.get('size', 0) / (1024 * 1024):.1f} MB)")


# ---------------------------------------------------------------------------
# Main CLI
# ---------------------------------------------------------------------------


def _run_tests(py_exe: Path) -> None:
    print("==> Running unit & security tests...", flush=True)
    subprocess.run([str(py_exe), "-m", "unittest", "discover", "-s", "tests"], cwd=str(ROOT), check=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Local build, packaging, and GitHub Releases publisher for AKP153 Studio",
    )
    parser.add_argument("--version", default="", help="Release version (e.g. 1.0.0; defaults to backend/__init__.py)")
    parser.add_argument("--bump", choices=["patch", "minor", "major"], help="Bump version and sync version files")
    parser.add_argument("--sync-version", action="store_true", help="Write --version into backend/__init__.py & frontend/package.json")
    parser.add_argument("--status", action="store_true", help="Show local & GitHub release status for the version and exit")

    # Build options
    parser.add_argument("--python", default="", help="Python interpreter for tests and Nuitka build")
    parser.add_argument("--dist-dir", default=str(DIST_DIR), help="Directory for raw Nuitka output (default: dist)")
    parser.add_argument("--release-dir", default="", help="Directory for packaged release files (default: dist/release/v<version>)")
    parser.add_argument("--skip-tests", action="store_true", help="Skip unit tests before building")
    parser.add_argument("--skip-frontend", action="store_true", help="Skip frontend npm build")
    parser.add_argument("--skip-build", action="store_true", help="Reuse existing binary in dist/ instead of recompiling")
    parser.add_argument("--console", action="store_true", help="Build with console window enabled")
    parser.add_argument("--macos-zip", action="store_true", help="Package macOS .app as .zip instead of .dmg")
    parser.add_argument(
        "--linux-appimage",
        action="store_true",
        help="On Linux, build a self-contained .AppImage (uses Nuitka --standalone + appimagetool)",
    )

    # Optional WSL Linux cross-host build from Windows
    parser.add_argument(
        "--wsl",
        nargs="?",
        const="default",
        default="",
        metavar="DISTRO",
        help="On Windows, also build Linux binary inside WSL (optional distro name, e.g. Ubuntu-20.04)",
    )
    parser.add_argument("--wsl-python", default="", help="Python executable path inside WSL for Linux builds")

    # Publish options
    parser.add_argument("--build-only", action="store_true", help="Build and package locally without uploading to GitHub")
    parser.add_argument("--publish-only", action="store_true", help="Publish existing draft release (and any --extra-asset files)")
    parser.add_argument("--draft", action="store_true", help="Create GitHub Release as a draft")
    parser.add_argument("--prerelease", action="store_true", help="Mark GitHub Release as a prerelease")
    parser.add_argument("--publish", action="store_true", help="Promote an existing draft GitHub Release to published")
    parser.add_argument("--notes-file", default="", help="Custom Markdown release notes file")
    parser.add_argument("--no-generate-notes", action="store_true", help="Do not append GitHub auto-generated PR/commit notes")
    parser.add_argument("--target", default="", help="Git branch or commit SHA for the release tag (default: repo default branch)")
    parser.add_argument("--repo", default="", help="Override GitHub repository (OWNER/REPO)")
    parser.add_argument(
        "--extra-asset",
        action="append",
        default=[],
        help="Additional prebuilt asset file to include & upload (can be passed multiple times)",
    )

    args = parser.parse_args()

    # Resolve version
    current = read_current_version()
    if args.bump:
        version = bump_version(current, args.bump)
        updated = sync_version_files(version)
        print(f"Bumped version: {current} -> {version}", flush=True)
        for p in updated:
            print(f"  Updated {p.relative_to(ROOT)}", flush=True)
    elif args.version:
        version = normalize_version(args.version)
        if args.sync_version:
            updated = sync_version_files(version)
            for p in updated:
                print(f"  Updated {p.relative_to(ROOT)}", flush=True)
    else:
        version = current

    if args.status:
        show_status(version, repo=args.repo)
        return

    tag = f"v{version}"
    dist_dir = Path(args.dist_dir).resolve()
    release_dir = Path(args.release_dir).resolve() if args.release_dir else (RELEASE_ROOT / tag)
    py_exe = build_exe._resolve_build_python(args.python)

    if args.publish_only:
        extra = [Path(p).resolve() for p in args.extra_asset]
        for p in extra:
            if not p.is_file():
                raise FileNotFoundError(f"Extra asset not found: {p}")
        publish_to_github(
            version=version,
            assets=extra,
            draft=args.draft,
            prerelease=args.prerelease,
            publish_draft=True if not args.draft else False,
            notes_file=Path(args.notes_file).resolve() if args.notes_file else None,
            generate_notes=not args.no_generate_notes,
            target_branch=args.target,
            repo=args.repo,
        )
        return

    if not args.build_only:
        _require_gh()

    if not args.skip_tests:
        _run_tests(py_exe)

    os_name, arch = detect_platform_tag()
    use_standalone = bool(args.linux_appimage and os_name == "linux")
    if args.skip_build:
        built_artifact = expected_built_artifact(os_name, dist_dir=dist_dir, standalone=use_standalone)
        if not built_artifact.exists():
            raise FileNotFoundError(
                f"--skip-build was passed, but expected artifact does not exist: {built_artifact}"
            )
        print(f"==> Reusing existing build artifact: {built_artifact}", flush=True)
    else:
        print(f"==> Building {APP_PRODUCT} v{version} for {os_name}-{arch}...", flush=True)
        built_artifact = build_exe.build_binary(
            python_path=str(py_exe),
            version=version,
            output_dir=dist_dir,
            skip_frontend=args.skip_frontend,
            standalone_only=use_standalone,
            show_console=args.console,
        )

    packaged = package_current_platform(
        built_artifact,
        version,
        release_dir,
        macos_zip=args.macos_zip,
        linux_appimage=args.linux_appimage,
    )

    if args.wsl:
        packaged.extend(
            build_linux_via_wsl(
                distro=args.wsl,
                wsl_python=args.wsl_python,
                version=version,
                release_dir=release_dir,
                skip_build=args.skip_build,
            )
        )

    for extra_raw in args.extra_asset:
        src = Path(extra_raw).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Extra asset not found: {src}")
        dest = release_dir / src.name
        if src != dest:
            shutil.copy2(src, dest)
        packaged.append(dest)

    # Deduplicate while preserving order
    unique_assets: list[Path] = []
    seen: set[Path] = set()
    for p in packaged:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            unique_assets.append(rp)

    sums_path = release_dir / "SHA256SUMS.txt"
    existing_local = sums_path.read_text(encoding="utf-8") if sums_path.is_file() else ""
    sums_path.write_text(merge_checksums(existing_local, unique_assets), encoding="utf-8")

    print(f"\nPackaged release artifacts in {release_dir}:", flush=True)
    for asset in unique_assets:
        print(f"  - {asset.name} ({asset.stat().st_size / (1024 * 1024):.1f} MB)", flush=True)
    print(f"  - {sums_path.name}", flush=True)

    if args.build_only:
        return

    publish_to_github(
        version=version,
        assets=unique_assets,
        draft=args.draft,
        prerelease=args.prerelease,
        publish_draft=args.publish,
        notes_file=Path(args.notes_file).resolve() if args.notes_file else None,
        generate_notes=not args.no_generate_notes,
        target_branch=args.target,
        repo=args.repo,
    )


if __name__ == "__main__":
    main()
