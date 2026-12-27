"""Node.js runtime detection & supervised subprocess runner for Elgato Stream Deck plugins."""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Optional

from ..paths import get_launch_executable, is_frozen
from .manifest import PluginManifest

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WINDOWS else 0


def _probe_node_executable(exe: str) -> Optional[dict[str, Any]]:
    try:
        proc = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            timeout=3.0,
            creationflags=_NO_WINDOW,
        )
        if proc.returncode != 0:
            return None
        ver = (proc.stdout or proc.stderr or "").strip()
        m = re.match(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", ver)
        if not m:
            return None
        return {
            "available": True,
            "executable": exe,
            "version": ver.lstrip("v"),
            "major": int(m.group(1)),
        }
    except Exception:
        return None


def detect_node_runtime(data_dir: Optional[Path] = None) -> dict[str, Any]:
    """Locate managed portable or system Node.js runtime and report version metadata."""
    candidates: list[tuple[str, bool]] = []

    if data_dir is not None:
        rt_dir = data_dir / "runtimes" / "node"
        if IS_WINDOWS:
            candidates.append((str(rt_dir / "node.exe"), True))
        else:
            candidates.append((str(rt_dir / "bin" / "node"), True))
            candidates.append((str(rt_dir / "node"), True))

    which_node = shutil.which("node")
    if which_node:
        candidates.append((which_node, False))

    if IS_WINDOWS:
        for p in (
            r"C:\Program Files\nodejs\node.exe",
            r"C:\Program Files (x86)\nodejs\node.exe",
        ):
            candidates.append((p, False))
    elif IS_MACOS:
        for p in ("/opt/homebrew/bin/node", "/usr/local/bin/node"):
            candidates.append((p, False))
    else:
        for p in ("/usr/bin/node", "/usr/local/bin/node"):
            candidates.append((p, False))

    seen: set[str] = set()
    for exe, managed in candidates:
        norm = os.path.normcase(os.path.abspath(exe)) if os.path.exists(exe) else exe
        if norm in seen:
            continue
        seen.add(norm)
        if not Path(exe).is_file():
            continue
        info = _probe_node_executable(exe)
        if info is not None:
            info["managed"] = managed
            return info

    return {
        "available": False,
        "executable": "",
        "version": "",
        "major": 0,
        "managed": False,
    }


class PluginProcess:
    """Supervises one Elgato plugin subprocess with log capture & crash-loop protection."""

    def __init__(
        self,
        manifest: PluginManifest,
        *,
        on_status_change: Callable[[str], None],
        on_exit: Callable[[str, int], None],
    ) -> None:
        self.manifest = manifest
        self._on_status_change = on_status_change
        self._on_exit = on_exit

        self._lock = threading.RLock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self.status: str = "stopped"
        self.last_error: str = ""
        self.pid: Optional[int] = None
        self.logs: deque[dict[str, str]] = deque(maxlen=250)
        self._crash_times: deque[float] = deque(maxlen=10)
        self._stopping = False

    def append_log(self, stream: str, message: str) -> None:
        text = str(message).rstrip()
        if not text:
            return
        with self._lock:
            self.logs.append({
                "ts": time.strftime("%H:%M:%S"),
                "stream": stream,
                "message": text[:1000],
            })

    def get_logs(self) -> list[dict[str, str]]:
        with self._lock:
            return list(self.logs)

    def _set_status(self, status: str, error: str = "") -> None:
        with self._lock:
            self.status = status
            if error or status in ("running", "stopped"):
                self.last_error = error
        self._on_status_change(self.manifest.plugin_id)

    def mark_registered(self) -> None:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                self.status = "running"
                self.last_error = ""
        self._on_status_change(self.manifest.plugin_id)

    def is_alive(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def start(self, *, port: int, info_json: str, node_info: dict[str, Any]) -> bool:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return True
            self._stopping = False

            kind = self.manifest.runtime_kind
            if kind == "unsupported":
                self._set_status("unsupported", "; ".join(self.manifest.warnings) or "Unsupported plugin on this OS")
                return False
            if kind == "html":
                self._set_status("unsupported", "Legacy HTML plugins are not supported as background processes")
                return False

            entry = (self.manifest.plugin_dir / self.manifest.code_path).resolve()
            if not entry.is_file():
                self._set_status("error", f"Entry point missing: {self.manifest.code_path}")
                return False

            sdk_args = [
                "-port",
                str(port),
                "-pluginUUID",
                self.manifest.uuid,
                "-registerEvent",
                "registerPlugin",
                "-info",
                info_json,
            ]

            if kind == "nodejs":
                if not node_info.get("available") or not node_info.get("executable"):
                    self._set_status(
                        "error",
                        f"Node.js runtime required (manifest requests Node {self.manifest.nodejs_version or '20+'}).",
                    )
                    return False
                cmd = [str(node_info["executable"]), str(entry), *sdk_args]
            elif entry.suffix.lower() == ".py":
                if is_frozen():
                    cmd = [str(get_launch_executable()), "--run-script", str(entry), *sdk_args]
                else:
                    cmd = [sys.executable, str(entry), *sdk_args]
            else:
                cmd = [str(entry), *sdk_args]

            popen_kwargs: dict[str, Any] = {
                "cwd": str(self.manifest.plugin_dir),
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "bufsize": 1,
            }
            if IS_WINDOWS:
                popen_kwargs["creationflags"] = _NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            else:
                popen_kwargs["start_new_session"] = True

            try:
                proc = subprocess.Popen(cmd, **popen_kwargs)
            except Exception as exc:
                self._set_status("error", f"Failed to launch plugin: {exc}")
                self.append_log("stderr", f"Launch error: {exc}")
                return False

            self._proc = proc
            self.pid = proc.pid
            self.append_log("system", f"Started PID {proc.pid} ({kind})")
            self._set_status("starting", "")

            threading.Thread(target=self._pump_stream, args=(proc.stdout, "stdout"), daemon=True).start()
            threading.Thread(target=self._pump_stream, args=(proc.stderr, "stderr"), daemon=True).start()
            threading.Thread(target=self._watch_exit, args=(proc,), daemon=True).start()
            return True

    def _pump_stream(self, stream: Any, name: str) -> None:
        if stream is None:
            return
        try:
            for line in stream:
                self.append_log(name, line)
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def _watch_exit(self, proc: subprocess.Popen[str]) -> None:
        code = proc.wait()
        with self._lock:
            if self._proc is not proc:
                return
            self._proc = None
            self.pid = None
            stopping = self._stopping

        if stopping:
            self.append_log("system", f"Stopped cleanly (exit {code})")
            self._set_status("stopped", "")
            return

        now = time.monotonic()
        self._crash_times.append(now)
        recent = [t for t in self._crash_times if now - t <= 60.0]
        self.append_log("stderr", f"Process exited unexpectedly with code {code}")

        if len(recent) >= 3:
            self._set_status("crashed", f"Crashed {len(recent)} times in 60s (last exit {code})")
        else:
            self._set_status("error", f"Exited with code {code}")
        self._on_exit(self.manifest.plugin_id, code)

    def can_auto_restart(self) -> bool:
        now = time.monotonic()
        recent = [t for t in self._crash_times if now - t <= 60.0]
        return len(recent) < 3

    def reset_crash_history(self) -> None:
        with self._lock:
            self._crash_times.clear()

    def stop(self) -> None:
        with self._lock:
            self._stopping = True
            proc = self._proc
        if proc is None:
            self._set_status("stopped", "")
            return

        pid = proc.pid
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    if IS_WINDOWS:
                        subprocess.run(
                            ["taskkill", "/PID", str(pid), "/T", "/F"],
                            capture_output=True,
                            timeout=4.0,
                            creationflags=_NO_WINDOW,
                        )
                    else:
                        try:
                            os.killpg(os.getpgid(pid), signal.SIGKILL)
                        except Exception:
                            proc.kill()
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        finally:
            with self._lock:
                if self._proc is proc:
                    self._proc = None
                    self.pid = None
            self._set_status("stopped", "")
