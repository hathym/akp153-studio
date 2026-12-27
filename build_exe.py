"""Build a standalone, cached single-file Windows executable for AKP153 Studio via Nuitka.

Usage:
    py -3.13 build_exe.py                  # Full build (frontend + Nuitka --onefile)
    py -3.13 build_exe.py --skip-frontend  # Skip npm build if static/ is already up to date
    py -3.13 build_exe.py --console        # Keep console window for diagnostics
    py -3.13 build_exe.py --standalone     # Build folder distribution instead of --onefile
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"
STATIC_DIR = ROOT / "static"
BUILD_DIR = ROOT / "build"
DEFAULT_VENV_PY = ROOT / ".venv-build" / "Scripts" / "python.exe"

APP_NAME = "AKP153Studio"
APP_PRODUCT = "AKP153 Studio"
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


def _resolve_build_python(explicit: str) -> Path:
    if explicit:
        return Path(explicit).resolve()
    if DEFAULT_VENV_PY.is_file():
        return DEFAULT_VENV_PY
    return Path(sys.executable).resolve()


def _has_module(py_exe: Path, module_name: str) -> bool:
    if py_exe.resolve() == Path(sys.executable).resolve():
        return importlib.util.find_spec(module_name) is not None
    proc = subprocess.run(
        [str(py_exe), "-c", f"import importlib.util, sys; sys.exit(0 if importlib.util.find_spec({module_name!r}) else 1)"],
        capture_output=True,
    )
    return proc.returncode == 0


def _build_frontend() -> None:
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise RuntimeError("npm was not found in PATH. Build frontend manually or pass --skip-frontend.")
    print("[1/3] Building React frontend into static/...", flush=True)
    subprocess.run([npm, "run", "build"], cwd=str(FRONTEND_DIR), check=True)


def _generate_icon(py_exe: Path) -> Path:
    ico_path = BUILD_DIR / "akp153_studio.ico"
    print(f"[2/3] Generating app icon at {ico_path}...", flush=True)
    subprocess.run(
        [
            str(py_exe),
            "-c",
            (
                "from pathlib import Path; "
                "from backend.tray import save_app_icon_ico; "
                f"save_app_icon_ico(Path({str(ico_path)!r}))"
            ),
        ],
        cwd=str(ROOT),
        check=True,
    )
    return ico_path


def _build_nuitka(
    *,
    py_exe: Path,
    ico_path: Path,
    output_dir: Path,
    version: str,
    standalone_only: bool,
    show_console: bool,
    keep_build: bool,
) -> Path:
    if not _has_module(py_exe, "nuitka"):
        raise RuntimeError(
            f"Nuitka is not installed in {py_exe}. Install it with:\n"
            f'  "{py_exe}" -m pip install -r requirements.txt nuitka ordered-set zstandard'
        )
    if not STATIC_DIR.is_dir() or not (STATIC_DIR / "index.html").is_file():
        raise RuntimeError("static/index.html is missing. Run without --skip-frontend first.")

    output_dir.mkdir(parents=True, exist_ok=True)
    mode_flag = "--standalone" if standalone_only else "--onefile"

    ver_parts = (version.split(".") + ["0", "0", "0", "0"])[:4]
    ver_quad = ".".join(ver_parts)

    cmd: list[str] = [
        str(py_exe),
        "-m",
        "nuitka",
        mode_flag,
        f"--output-dir={output_dir}",
        f"--output-filename={APP_NAME}.exe",
        f"--windows-console-mode={'force' if show_console else 'disable'}",
        f"--windows-icon-from-ico={ico_path}",
        f"--company-name={APP_PRODUCT}",
        f"--product-name={APP_PRODUCT}",
        f"--file-version={ver_quad}",
        f"--product-version={ver_quad}",
        "--file-description=AKP153 Studio — Desktop Controller for Ajazz AKP153",
        f"--include-data-dir={STATIC_DIR}=static",
        "--include-package=backend",
        "--include-package=uvicorn.loops",
        "--include-package=uvicorn.protocols",
        "--include-package=uvicorn.lifespan",
        "--include-package=uvicorn.logging",
        "--include-module=pystray._win32",
        "--include-package=pycaw",
        "--include-package=comtypes",
        "--include-package=pythonnet",
        "--include-package=clr_loader",
        "--include-module=clr",
        "--include-package-data=clr_loader",
        "--include-package-data=pythonnet",
        "--msvc=latest",
        "--assume-yes-for-downloads",
    ]

    if not standalone_only:
        # Cache unpacked payload across launches so cold startup is fast after first run.
        cmd.append(f"--onefile-tempdir-spec={{CACHE_DIR}}/{APP_NAME}/v{version}")

    if _has_module(py_exe, "winrt"):
        cmd.append("--include-package=winrt")

    for mod in EXCLUDED_MODULES:
        cmd.append(f"--nofollow-import-to={mod}")

    if not keep_build:
        cmd.append("--remove-output")

    cmd.append(str(ROOT / "run.py"))

    print(f"[3/3] Compiling {APP_NAME}.exe with Nuitka ({mode_flag}) using {py_exe}...", flush=True)
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    if standalone_only:
        return output_dir / "run.dist" / f"{APP_NAME}.exe"
    return output_dir / f"{APP_NAME}.exe"


def main() -> None:
    parser = argparse.ArgumentParser(description="Build standalone AKP153Studio.exe with Nuitka")
    parser.add_argument("--python", default="", help="Python interpreter with dependencies + Nuitka installed")
    parser.add_argument("--version", default=APP_VERSION, help=f"Release version (default: {APP_VERSION})")
    parser.add_argument("--output-dir", default="dist", help="Output directory (default: dist)")
    parser.add_argument("--skip-frontend", action="store_true", help="Skip npm frontend build")
    parser.add_argument("--standalone", action="store_true", help="Build --standalone folder instead of --onefile")
    parser.add_argument("--console", action="store_true", help="Enable console window (useful for debugging)")
    parser.add_argument("--keep-build", action="store_true", help="Keep Nuitka intermediate build folders")
    args = parser.parse_args()

    py_exe = _resolve_build_python(args.python)
    if not args.skip_frontend:
        _build_frontend()

    ico_path = _generate_icon(py_exe)
    exe_path = _build_nuitka(
        py_exe=py_exe,
        ico_path=ico_path,
        output_dir=(ROOT / args.output_dir).resolve(),
        version=args.version,
        standalone_only=args.standalone,
        show_console=args.console,
        keep_build=args.keep_build,
    )

    if exe_path.is_file():
        size_mb = exe_path.stat().st_size / (1024 * 1024)
        print(f"\nBuild complete: {exe_path} ({size_mb:.1f} MB)", flush=True)
    else:
        print(f"\nBuild finished. Expected output path: {exe_path}", flush=True)


if __name__ == "__main__":
    main()
