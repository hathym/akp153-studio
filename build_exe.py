"""Build standalone AKP153 Studio binaries for Windows, Linux, and macOS via Nuitka.

Usage:
    python build_exe.py                  # Full build for current OS (frontend + Nuitka)
    python build_exe.py --skip-frontend  # Skip npm build if static/ is already up to date
    python build_exe.py --console        # Keep console window for diagnostics
    python build_exe.py --standalone     # Build folder distribution instead of --onefile (Win/Linux)
    python build_exe.py --version 1.0.0  # Override embedded app version
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"
STATIC_DIR = ROOT / "static"
BUILD_DIR = ROOT / "build"

APP_NAME = "AKP153Studio"
APP_PRODUCT = "AKP153 Studio"
MACOS_BUNDLE_ID = "com.akp153studio.app"

try:
    from backend import __version__ as APP_VERSION
except Exception:
    APP_VERSION = "1.0.0"

EXCLUDED_MODULES = [
    "tkinter",
    "unittest",
    "pydoc",
    "doctest",
    "test",
    "lib2to3",
    "xmlrpc",
    "pdb",
    "pytest",
    "IPython",
    "matplotlib",
    "numpy",
    "scipy",
    "pandas",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "gi",
    "wx",
    "qtpy",
    "cefpython3",
]


def _abs_no_symlink(p: Path | str) -> Path:
    """Return an absolute Path WITHOUT resolving symlinks (preserves venv `bin/python`!)."""
    return Path(os.path.abspath(os.fspath(p)))


def _default_venv_python() -> Path:
    if sys.platform == "win32":
        candidates = [
            ROOT / ".venv-build" / "Scripts" / "python.exe",
            ROOT / ".venv" / "Scripts" / "python.exe",
        ]
    else:
        candidates = [
            ROOT / ".venv-build" / "bin" / "python",
            ROOT / ".venv-build" / "bin" / "python3",
            ROOT / ".venv" / "bin" / "python",
            ROOT / ".venv" / "bin" / "python3",
        ]
    for cand in candidates:
        if cand.is_file():
            return _abs_no_symlink(cand)
    return _abs_no_symlink(sys.executable)


def _resolve_build_python(explicit: str) -> Path:
    if explicit:
        return _abs_no_symlink(explicit)
    return _default_venv_python()


def _has_module(py_exe: Path, module_name: str) -> bool:
    if _abs_no_symlink(py_exe) == _abs_no_symlink(sys.executable):
        return importlib.util.find_spec(module_name) is not None
    proc = subprocess.run(
        [
            str(py_exe),
            "-c",
            f"import importlib.util, sys; sys.exit(0 if importlib.util.find_spec({module_name!r}) else 1)",
        ],
        capture_output=True,
    )
    return proc.returncode == 0


def _build_frontend() -> None:
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise RuntimeError("npm was not found in PATH. Build frontend manually or pass --skip-frontend.")
    if not (FRONTEND_DIR / "node_modules").is_dir():
        print("[1/3] Installing frontend dependencies (npm ci)...", flush=True)
        subprocess.run([npm, "ci"], cwd=str(FRONTEND_DIR), check=True)
    print("[1/3] Building React frontend into static/...", flush=True)
    subprocess.run([npm, "run", "build"], cwd=str(FRONTEND_DIR), check=True)


def _generate_icon(py_exe: Path) -> Path:
    if sys.platform == "win32":
        icon_path = BUILD_DIR / "akp153_studio.ico"
        code = (
            "from pathlib import Path; "
            "from backend.tray import save_app_icon_ico; "
            f"save_app_icon_ico(Path({str(icon_path)!r}))"
        )
    elif sys.platform == "darwin":
        icon_path = BUILD_DIR / "akp153_studio.icns"
        code = (
            "from pathlib import Path; "
            "from backend.tray import save_app_icon_icns; "
            f"save_app_icon_icns(Path({str(icon_path)!r}))"
        )
    else:
        icon_path = BUILD_DIR / "akp153_studio.png"
        code = (
            "from pathlib import Path; "
            "from backend.tray import save_app_icon_png; "
            f"save_app_icon_png(Path({str(icon_path)!r}), size=256)"
        )

    print(f"[2/3] Generating app icon at {icon_path}...", flush=True)
    subprocess.run([str(py_exe), "-c", code], cwd=str(ROOT), check=True)
    return icon_path


def _check_platform_toolchain(py_exe: Path) -> dict[str, str] | None:
    env: dict[str, str] | None = None
    if sys.platform.startswith("linux"):
        venv_bin = str(py_exe.parent)
        path_with_venv = f"{venv_bin}{os.pathsep}{os.environ.get('PATH', '')}"
        missing: list[str] = []
        if not (shutil.which("gcc", path=path_with_venv) or shutil.which("clang", path=path_with_venv)):
            missing.append("gcc (or clang)")
        if not shutil.which("patchelf", path=path_with_venv):
            missing.append("patchelf")
        if missing:
            raise RuntimeError(
                f"Missing required Linux build tools: {', '.join(missing)}.\n"
                "Install them on Debian/Ubuntu with:\n"
                "  sudo apt-get update && sudo apt-get install -y build-essential patchelf\n"
                "Or install patchelf into your build venv via: pip install patchelf"
            )
        env = dict(os.environ)
        env["PATH"] = path_with_venv
    elif sys.platform == "darwin":
        if not shutil.which("clang"):
            raise RuntimeError(
                "Xcode Command Line Tools (clang) are required on macOS.\n"
                "Install them with: xcode-select --install"
            )
    return env


def _normalize_ver_quad(version: str) -> str:
    clean = version.lstrip("vV").split("-", 1)[0].split("+", 1)[0]
    parts = [p if p.isdigit() else "0" for p in clean.split(".")]
    return ".".join((parts + ["0", "0", "0", "0"])[:4])


def _build_nuitka(
    *,
    py_exe: Path,
    icon_path: Path,
    output_dir: Path,
    version: str,
    standalone_only: bool,
    show_console: bool,
    keep_build: bool,
) -> Path:
    if not _has_module(py_exe, "nuitka"):
        raise RuntimeError(
            f"Nuitka is not installed in {py_exe}. Install it with:\n"
            "  uv sync --group build\n"
            f'  (or "{py_exe}" -m pip install -r requirements.txt nuitka ordered-set zstandard)'
        )
    if not STATIC_DIR.is_dir() or not (STATIC_DIR / "index.html").is_file():
        raise RuntimeError("static/index.html is missing. Run without --skip-frontend first.")

    build_env = _check_platform_toolchain(py_exe)
    output_dir.mkdir(parents=True, exist_ok=True)
    clean_version = version.lstrip("vV")
    ver_quad = _normalize_ver_quad(clean_version)

    cmd: list[str] = [
        str(py_exe),
        "-m",
        "nuitka",
        f"--output-dir={output_dir}",
        f"--include-data-dir={STATIC_DIR}=static",
        "--include-package=backend",
        "--include-package=uvicorn.loops",
        "--include-package=uvicorn.protocols",
        "--include-package=uvicorn.lifespan",
        "--include-package=uvicorn.logging",
        "--include-package=websockets",
        "--assume-yes-for-downloads",
    ]

    if sys.platform == "win32":
        mode_flag = "--standalone" if standalone_only else "--onefile"
        cmd.extend(
            [
                mode_flag,
                f"--output-filename={APP_NAME}.exe",
                f"--windows-console-mode={'force' if show_console else 'disable'}",
                f"--windows-icon-from-ico={icon_path}",
                f"--company-name={APP_PRODUCT}",
                f"--product-name={APP_PRODUCT}",
                f"--file-version={ver_quad}",
                f"--product-version={ver_quad}",
                "--file-description=AKP153 Studio — Desktop Controller for Ajazz AKP153",
                "--include-module=pystray._win32",
                "--include-package=pycaw",
                "--include-package=comtypes",
                "--include-package=pythonnet",
                "--include-package=clr_loader",
                "--include-module=clr",
                "--include-package-data=clr_loader",
                "--include-package-data=pythonnet",
                "--msvc=latest",
            ]
        )
        if not standalone_only:
            # Cache unpacked payload across launches so cold startup is fast after first run.
            cmd.append(f"--onefile-tempdir-spec={{CACHE_DIR}}/{APP_NAME}/v{clean_version}")
        if _has_module(py_exe, "winrt"):
            cmd.append("--include-package=winrt")
        expected_out = output_dir / "run.dist" / f"{APP_NAME}.exe" if standalone_only else output_dir / f"{APP_NAME}.exe"
        target_label = f"{APP_NAME}.exe ({mode_flag})"

    elif sys.platform.startswith("linux"):
        mode_flag = "--standalone" if standalone_only else "--onefile"
        cmd.extend(
            [
                mode_flag,
                f"--output-filename={APP_NAME}",
                "--include-module=pystray._xorg",
            ]
        )
        if _has_module(py_exe, "Xlib"):
            cmd.append("--include-package=Xlib")
        if not standalone_only:
            cmd.append(f"--onefile-tempdir-spec={{CACHE_DIR}}/{APP_NAME}/v{clean_version}")
        expected_out = output_dir / "run.dist" / APP_NAME if standalone_only else output_dir / APP_NAME
        target_label = f"{APP_NAME} ({mode_flag}, Linux {platform.machine()})"

    elif sys.platform == "darwin":
        cmd.extend(
            [
                "--standalone",
                "--macos-create-app-bundle",
                f"--output-folder-name={APP_PRODUCT}",
                f"--output-filename={APP_NAME}",
                f"--macos-app-name={APP_PRODUCT}",
                f"--macos-app-version={clean_version}",
                f"--macos-app-icon={icon_path}",
                f"--macos-signed-app-name={MACOS_BUNDLE_ID}",
                "--include-module=pystray._darwin",
            ]
        )
        # Avoid Nuitka auto-downloading an x86_64 ccache binary that breaks arm64-only xcrun on modern macOS.
        if not shutil.which("ccache"):
            cmd.append("--disable-ccache")
        if not show_console:
            cmd.append("--macos-app-mode=gui")
        if _has_module(py_exe, "objc"):
            cmd.append("--include-package=objc")
        expected_out = output_dir / f"{APP_PRODUCT}.app"
        target_label = f"{APP_PRODUCT}.app (macOS {platform.machine()})"

    else:
        raise RuntimeError(f"Unsupported platform: {sys.platform}")

    for mod in EXCLUDED_MODULES:
        cmd.append(f"--nofollow-import-to={mod}")

    if not keep_build:
        cmd.append("--remove-output")

    cmd.append(str(ROOT / "run.py"))

    print(f"[3/3] Compiling {target_label} with Nuitka using {py_exe}...", flush=True)
    subprocess.run(cmd, cwd=str(ROOT), env=build_env, check=True)

    # Fallback if an older Nuitka version named the macOS bundle run.app
    if sys.platform == "darwin" and not expected_out.exists():
        legacy_app = output_dir / "run.app"
        if legacy_app.is_dir():
            legacy_app.rename(expected_out)

    return expected_out


def build_binary(
    *,
    python_path: str = "",
    version: str = APP_VERSION,
    output_dir: Path | str = "dist",
    skip_frontend: bool = False,
    standalone_only: bool = False,
    show_console: bool = False,
    keep_build: bool = False,
) -> Path:
    py_exe = _resolve_build_python(python_path)
    if not skip_frontend:
        _build_frontend()

    icon_path = _generate_icon(py_exe)
    out_dir = Path(output_dir)
    if not out_dir.is_absolute():
        out_dir = (ROOT / out_dir).resolve()

    return _build_nuitka(
        py_exe=py_exe,
        icon_path=icon_path,
        output_dir=out_dir,
        version=version,
        standalone_only=standalone_only,
        show_console=show_console,
        keep_build=keep_build,
    )


def _path_size_mb(path: Path) -> float:
    if path.is_file():
        return path.stat().st_size / (1024 * 1024)
    if path.is_dir():
        total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
        return total / (1024 * 1024)
    return 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description="Build standalone AKP153 Studio binary with Nuitka")
    parser.add_argument("--python", default="", help="Python interpreter with dependencies + Nuitka installed")
    parser.add_argument("--version", default=APP_VERSION, help=f"Release version (default: {APP_VERSION})")
    parser.add_argument("--output-dir", default="dist", help="Output directory (default: dist)")
    parser.add_argument("--skip-frontend", action="store_true", help="Skip npm frontend build")
    parser.add_argument(
        "--standalone",
        action="store_true",
        help="Build --standalone folder instead of --onefile (Windows/Linux; macOS always builds .app)",
    )
    parser.add_argument("--console", action="store_true", help="Enable console window (useful for debugging)")
    parser.add_argument("--keep-build", action="store_true", help="Keep Nuitka intermediate build folders")
    args = parser.parse_args()

    artifact = build_binary(
        python_path=args.python,
        version=args.version,
        output_dir=args.output_dir,
        skip_frontend=args.skip_frontend,
        standalone_only=args.standalone,
        show_console=args.console,
        keep_build=args.keep_build,
    )

    if artifact.exists():
        print(f"\nBuild complete: {artifact} ({_path_size_mb(artifact):.1f} MB)", flush=True)
    else:
        print(f"\nBuild finished. Expected output path: {artifact}", flush=True)


if __name__ == "__main__":
    main()
