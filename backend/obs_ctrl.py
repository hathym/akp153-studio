"""Native OBS Studio WebSocket v5 client (zero extra dependencies — uses stdlib + websockets)."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import threading
import time
import uuid
from typing import Any, Callable, Optional

import websockets


def _compute_obs_auth(password: str, salt: str, challenge: str) -> str:
    secret_hash = hashlib.sha256((password + salt).encode("utf-8")).digest()
    secret_b64 = base64.b64encode(secret_hash).decode("ascii")
    auth_hash = hashlib.sha256((secret_b64 + challenge).encode("utf-8")).digest()
    return base64.b64encode(auth_hash).decode("ascii")


async def _obs_session_requests(
    host: str,
    port: int,
    password: str,
    requests: list[tuple[str, dict[str, Any]]],
    timeout: float = 4.0,
) -> list[dict[str, Any]]:
    uri = f"ws://{host}:{port}"
    async with websockets.connect(uri, open_timeout=timeout, close_timeout=2.0) as ws:
        hello_raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
        hello = json.loads(hello_raw)
        if hello.get("op") != 0:
            raise RuntimeError("Unexpected OBS WebSocket handshake")

        identify_d: dict[str, Any] = {"rpcVersion": 1, "eventSubscriptions": 0}
        auth_info = (hello.get("d") or {}).get("authentication")
        if auth_info:
            if not password:
                raise RuntimeError("OBS WebSocket requires a password (configure it in Studio Settings)")
            identify_d["authentication"] = _compute_obs_auth(
                password, auth_info["salt"], auth_info["challenge"]
            )

        await ws.send(json.dumps({"op": 1, "d": identify_d}))
        ident_raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
        ident = json.loads(ident_raw)
        if ident.get("op") != 2:
            raise RuntimeError("OBS WebSocket authentication failed")

        responses: list[dict[str, Any]] = []
        for req_type, req_data in requests:
            rid = uuid.uuid4().hex[:10]
            payload = {
                "op": 6,
                "d": {
                    "requestType": req_type,
                    "requestId": rid,
                    "requestData": req_data,
                },
            }
            await ws.send(json.dumps(payload))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
                if msg.get("op") == 7 and (msg.get("d") or {}).get("requestId") == rid:
                    d = msg["d"]
                    status = d.get("requestStatus") or {}
                    if not status.get("result"):
                        raise RuntimeError(status.get("comment") or f"OBS error on {req_type}")
                    responses.append(d.get("responseData") or {})
                    break
        return responses


def run_obs_requests(
    obs_cfg: dict[str, Any],
    requests: list[tuple[str, dict[str, Any]]],
) -> list[dict[str, Any]]:
    host = str(obs_cfg.get("host") or "127.0.0.1").strip() or "127.0.0.1"
    port = int(obs_cfg.get("port") or 4455)
    password = str(obs_cfg.get("password") or "")
    return asyncio.run(_obs_session_requests(host, port, password, requests))


def get_obs_info(obs_cfg: dict[str, Any]) -> dict[str, Any]:
    """Query OBS version, scenes, inputs, and live stream/record status."""
    res = run_obs_requests(
        obs_cfg,
        [
            ("GetVersion", {}),
            ("GetSceneList", {}),
            ("GetInputList", {}),
            ("GetRecordStatus", {}),
            ("GetStreamStatus", {}),
        ],
    )
    ver, scenes_res, inputs_res, rec, strm = res
    scenes = [s.get("sceneName", "") for s in (scenes_res.get("scenes") or []) if s.get("sceneName")]
    inputs = [i.get("inputName", "") for i in (inputs_res.get("inputs") or []) if i.get("inputName")]
    return {
        "connected": True,
        "obs_version": ver.get("obsVersion", ""),
        "ws_version": ver.get("obsWebSocketVersion", ""),
        "current_scene": scenes_res.get("currentProgramSceneName", ""),
        "scenes": list(reversed(scenes)),
        "inputs": inputs,
        "recording": bool(rec.get("outputActive")),
        "streaming": bool(strm.get("outputActive")),
    }


def execute_obs_action(
    obs_cfg: dict[str, Any],
    params: dict[str, Any],
    *,
    tally_monitor: Optional["ObsTallyMonitor"] = None,
) -> str:
    cmd = str(params.get("command") or "toggle_record").strip().lower()

    if cmd == "toggle_record":
        res = run_obs_requests(obs_cfg, [("ToggleRecord", {})])[0]
        active = bool(res.get("outputActive"))
        if tally_monitor is not None:
            tally_monitor.set_recording(active)
        return "OBS Recording ON" if active else "OBS Recording OFF"

    if cmd == "toggle_stream":
        res = run_obs_requests(obs_cfg, [("ToggleStream", {})])[0]
        active = bool(res.get("outputActive"))
        if tally_monitor is not None:
            tally_monitor.set_streaming(active)
        return "OBS Stream LIVE" if active else "OBS Stream STOPPED"

    if cmd == "toggle_vcam":
        res = run_obs_requests(obs_cfg, [("ToggleVirtualCam", {})])[0]
        return "OBS Virtual Cam ON" if res.get("outputActive") else "OBS Virtual Cam OFF"

    if cmd == "set_scene":
        scene = str(params.get("scene") or "").strip()
        if not scene:
            raise ValueError("Specify an OBS Scene name")
        run_obs_requests(obs_cfg, [("SetCurrentProgramScene", {"sceneName": scene})])
        if tally_monitor is not None:
            tally_monitor.set_current_scene(scene)
        return f"OBS Scene -> {scene}"

    if cmd == "toggle_source":
        scene = str(params.get("scene") or "").strip()
        source = str(params.get("source") or "").strip()
        if not scene or not source:
            raise ValueError("Specify both OBS Scene and Source names")
        item_res = run_obs_requests(
            obs_cfg, [("GetSceneItemId", {"sceneName": scene, "sourceName": source})]
        )[0]
        item_id = int(item_res["sceneItemId"])
        en_res = run_obs_requests(
            obs_cfg, [("GetSceneItemEnabled", {"sceneName": scene, "sceneItemId": item_id})]
        )[0]
        nxt = not bool(en_res.get("sceneItemEnabled"))
        run_obs_requests(
            obs_cfg,
            [("SetSceneItemEnabled", {"sceneName": scene, "sceneItemId": item_id, "sceneItemEnabled": nxt})],
        )
        return f"OBS {source}: {'SHOWN' if nxt else 'HIDDEN'}"

    if cmd == "toggle_mute":
        inp = str(params.get("input") or "").strip()
        if not inp:
            raise ValueError("Specify an OBS Audio Input name")
        res = run_obs_requests(obs_cfg, [("ToggleInputMute", {"inputName": inp})])[0]
        is_muted = bool(res.get("inputMuted"))
        if tally_monitor is not None:
            tally_monitor.set_input_muted(inp, is_muted)
        return f"OBS {inp}: {'MUTED' if is_muted else 'UNMUTED'}"

    if cmd == "create_chapter":
        raw_name = str(params.get("chapter_name") or "").strip()
        next_num = (int(tally_monitor.get_state().get("chapter_count") or 0) + 1) if tally_monitor is not None else 1
        chapter_name = raw_name.replace("{n}", str(next_num)) if "{n}" in raw_name else raw_name
        req_data: dict[str, Any] = {"chapterName": chapter_name} if chapter_name else {}
        run_obs_requests(obs_cfg, [("CreateRecordChapter", req_data)])
        if tally_monitor is not None:
            count = tally_monitor.increment_chapter()
            return f"OBS Chapter #{count}: {chapter_name}" if chapter_name else f"OBS Chapter #{count} added"
        return f"OBS Chapter added: {chapter_name}" if chapter_name else "OBS Chapter marker added"

    if cmd == "toggle_studio_mode":
        cur = run_obs_requests(obs_cfg, [("GetStudioModeEnabled", {})])[0]
        nxt = not bool(cur.get("studioModeEnabled"))
        run_obs_requests(obs_cfg, [("SetStudioModeEnabled", {"studioModeEnabled": nxt})])
        return f"OBS Studio Mode: {'ON' if nxt else 'OFF'}"

    if cmd == "trigger_transition":
        run_obs_requests(obs_cfg, [("TriggerStudioModeTransition", {})])
        return "OBS Triggered Transition"

    if cmd == "screenshot":
        scene = str(params.get("scene") or "").strip()
        if not scene:
            sc = run_obs_requests(obs_cfg, [("GetCurrentProgramScene", {})])[0]
            scene = sc.get("currentProgramSceneName", "")
        import datetime
        from pathlib import Path

        out_dir = Path.home() / "Pictures"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"obs_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        run_obs_requests(
            obs_cfg,
            [("SaveSourceScreenshot", {"sourceName": scene, "imageFormat": "png", "imageFilePath": str(out_file)})],
        )
        return f"OBS Screenshot saved: {out_file.name}"

    raise ValueError(f"Unknown OBS command: {cmd}")


class ObsTallyMonitor:
    """Background OBS WebSocket v5 event subscriber for real-time tally feedback on LCD keys."""

    def __init__(
        self,
        get_obs_cfg: Callable[[], dict[str, Any]],
        on_change: Callable[[], None],
    ) -> None:
        self._get_obs_cfg = get_obs_cfg
        self._on_change = on_change
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._record_started = None
        self._record_seconds = 0.0
        self._state: dict[str, Any] = {
            "connected": False,
            "recording": False,
            "streaming": False,
            "current_scene": "",
            "muted_inputs": [],
            "known_audio_inputs": [],
            "chapter_count": 0,
        }
        self._thread: Optional[threading.Thread] = None

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "connected": self._state["connected"],
                "recording": self._state["recording"],
                "streaming": self._state["streaming"],
                "current_scene": self._state["current_scene"],
                "muted_inputs": list(self._state["muted_inputs"]),
                "known_audio_inputs": list(self._state["known_audio_inputs"]),
                "chapter_count": int(self._state["chapter_count"]),
            }

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_thread, name="akp153-obs-tally", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _notify(self) -> None:
        try:
            self._on_change()
        except Exception:
            pass

    def _update(self, **kwargs: Any) -> None:
        changed = False
        with self._lock:
            for k, v in kwargs.items():
                if self._state.get(k) != v:
                    self._state[k] = v
                    changed = True
        if changed:
            self._notify()

    def recording_seconds(self) -> float:
        with self._lock:
            return self._record_seconds + (time.monotonic() - self._record_started
                                           if self._record_started is not None else 0)

    def set_recording(self, active: bool, duration_ms=None, paused=False) -> None:
        with self._lock:
            now = time.monotonic()
            if paused:
                if duration_ms is not None:
                    self._record_seconds = max(0, duration_ms / 1000)
                elif self._record_started is not None:
                    self._record_seconds += now - self._record_started
                self._record_started = None
            elif not active:
                self._record_seconds = 0.0
                self._record_started = None
            else:
                if duration_ms is not None:
                    self._record_seconds = max(0, duration_ms / 1000)
                elif self._record_started is not None:
                    self._record_seconds += now - self._record_started
                self._record_started = now
        if active or paused:
            self._update(recording=True)
        else:
            self._update(recording=False, chapter_count=0)

    def set_streaming(self, active: bool) -> None:
        self._update(streaming=bool(active))

    def set_current_scene(self, scene: str) -> None:
        self._update(current_scene=str(scene or ""))

    def set_input_muted(self, input_name: str, is_muted: bool) -> None:
        iname = str(input_name or "").strip()
        if not iname:
            return
        changed = False
        with self._lock:
            muted = set(self._state["muted_inputs"])
            known = set(self._state["known_audio_inputs"])
            known.add(iname)
            if is_muted:
                muted.add(iname)
            else:
                muted.discard(iname)
            new_muted = sorted(muted)
            new_known = sorted(known)
            if self._state["muted_inputs"] != new_muted:
                self._state["muted_inputs"] = new_muted
                changed = True
            if self._state["known_audio_inputs"] != new_known:
                self._state["known_audio_inputs"] = new_known
                changed = True
        if changed:
            self._notify()

    def increment_chapter(self) -> int:
        with self._lock:
            self._state["chapter_count"] = int(self._state.get("chapter_count") or 0) + 1
            count = self._state["chapter_count"]
        self._notify()
        return count

    def _remove_input(self, input_name: str) -> None:
        iname = str(input_name or "").strip()
        if not iname:
            return
        changed = False
        with self._lock:
            muted = set(self._state["muted_inputs"])
            known = set(self._state["known_audio_inputs"])
            if iname in muted:
                muted.discard(iname)
                self._state["muted_inputs"] = sorted(muted)
                changed = True
            if iname in known:
                known.discard(iname)
                self._state["known_audio_inputs"] = sorted(known)
                changed = True
        if changed:
            self._notify()

    def _rename_input(self, old_name: str, new_name: str) -> None:
        old_n = str(old_name or "").strip()
        new_n = str(new_name or "").strip()
        if not old_n or not new_n or old_n == new_n:
            return
        changed = False
        with self._lock:
            muted = set(self._state["muted_inputs"])
            known = set(self._state["known_audio_inputs"])
            if old_n in muted:
                muted.discard(old_n)
                muted.add(new_n)
                self._state["muted_inputs"] = sorted(muted)
                changed = True
            if old_n in known:
                known.discard(old_n)
                known.add(new_n)
                self._state["known_audio_inputs"] = sorted(known)
                changed = True
        if changed:
            self._notify()

    def _prune_inputs(self, valid_names: set[str]) -> None:
        changed = False
        with self._lock:
            new_muted = sorted(n for n in self._state["muted_inputs"] if n in valid_names)
            new_known = sorted(n for n in self._state["known_audio_inputs"] if n in valid_names)
            if self._state["muted_inputs"] != new_muted:
                self._state["muted_inputs"] = new_muted
                changed = True
            if self._state["known_audio_inputs"] != new_known:
                self._state["known_audio_inputs"] = new_known
                changed = True
        if changed:
            self._notify()

    def _run_thread(self) -> None:
        while not self._stop.is_set():
            cfg = self._get_obs_cfg() or {}
            if not cfg.get("tally_enabled"):
                self._update(connected=False)
                self._stop.wait(2.5)
                continue
            try:
                asyncio.run(self._listen_session(cfg))
            except Exception:
                self._update(connected=False)
            self._stop.wait(4.0)

    async def _listen_session(self, cfg: dict[str, Any]) -> None:
        host = str(cfg.get("host") or "127.0.0.1").strip() or "127.0.0.1"
        port = int(cfg.get("port") or 4455)
        password = str(cfg.get("password") or "")
        uri = f"ws://{host}:{port}"

        async with websockets.connect(uri, open_timeout=3.0, close_timeout=2.0) as ws:
            hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=4.0))
            if hello.get("op") != 0:
                return
            # Subscribe to Scenes (4) + Inputs (8) + Outputs (64)
            ident_d: dict[str, Any] = {"rpcVersion": 1, "eventSubscriptions": 4 | 8 | 64}
            auth = (hello.get("d") or {}).get("authentication")
            if auth:
                if not password:
                    return
                ident_d["authentication"] = _compute_obs_auth(password, auth["salt"], auth["challenge"])
            await ws.send(json.dumps({"op": 1, "d": ident_d}))
            ident = json.loads(await asyncio.wait_for(ws.recv(), timeout=4.0))
            if ident.get("op") != 2:
                return

            # Query initial status including all inputs to sync pre-existing mute states
            for rid, rtype in [
                ("init_rec", "GetRecordStatus"),
                ("init_strm", "GetStreamStatus"),
                ("init_scn", "GetCurrentProgramScene"),
                ("init_inputs", "GetInputList"),
            ]:
                await ws.send(json.dumps({"op": 6, "d": {"requestType": rtype, "requestId": rid}}))

            self._update(connected=True)
            pending_mute_reqs: dict[str, str] = {}
            mute_req_seq = 0

            async def _query_input_mute(iname: str) -> None:
                nonlocal mute_req_seq
                mute_req_seq += 1
                rid = f"init_mute_{mute_req_seq}"
                pending_mute_reqs[rid] = iname
                await ws.send(
                    json.dumps(
                        {
                            "op": 6,
                            "d": {
                                "requestType": "GetInputMute",
                                "requestId": rid,
                                "requestData": {"inputName": iname},
                            },
                        }
                    )
                )

            conn_sig = (
                str(cfg.get("host") or "127.0.0.1").strip(),
                int(cfg.get("port") or 4455),
                str(cfg.get("password") or ""),
            )
            while not self._stop.is_set():
                cur_cfg = self._get_obs_cfg() or {}
                if not cur_cfg.get("tally_enabled"):
                    break
                cur_sig = (
                    str(cur_cfg.get("host") or "127.0.0.1").strip(),
                    int(cur_cfg.get("port") or 4455),
                    str(cur_cfg.get("password") or ""),
                )
                if cur_sig != conn_sig:
                    break
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                except asyncio.TimeoutError:
                    continue
                msg = json.loads(raw)
                op = msg.get("op")
                d = msg.get("d") or {}
                if op == 7:
                    rid = str(d.get("requestId") or "")
                    status_ok = bool((d.get("requestStatus") or {}).get("result"))
                    rd = d.get("responseData") or {}
                    if rid == "init_rec" and status_ok:
                        self.set_recording(bool(rd.get("outputActive")), rd.get("outputDuration"), rd.get("outputPaused"))
                    elif rid == "init_strm" and status_ok:
                        self.set_streaming(bool(rd.get("outputActive")))
                    elif rid == "init_scn" and status_ok:
                        self.set_current_scene(str(rd.get("currentProgramSceneName") or ""))
                    elif rid == "init_inputs" and status_ok:
                        names = [
                            str(item.get("inputName") or "")
                            for item in (rd.get("inputs") or [])
                            if item.get("inputName")
                        ]
                        self._prune_inputs(set(names))
                        for iname in names:
                            await _query_input_mute(iname)
                    elif rid in pending_mute_reqs:
                        iname = pending_mute_reqs.pop(rid)
                        if status_ok:
                            self.set_input_muted(iname, bool(rd.get("inputMuted")))
                elif op == 5:
                    et = d.get("eventType")
                    ed = d.get("eventData") or {}
                    if et == "RecordStateChanged":
                        self.set_recording(bool(ed.get("outputActive")), paused=ed.get("outputState") == "OBS_WEBSOCKET_OUTPUT_PAUSED")
                    elif et == "StreamStateChanged":
                        self.set_streaming(bool(ed.get("outputActive")))
                    elif et == "CurrentProgramSceneChanged":
                        self.set_current_scene(str(ed.get("sceneName") or ""))
                    elif et == "InputMuteStateChanged":
                        self.set_input_muted(str(ed.get("inputName") or ""), bool(ed.get("inputMuted")))
                    elif et == "InputCreated":
                        iname = str(ed.get("inputName") or "")
                        if iname:
                            await _query_input_mute(iname)
                    elif et == "InputRemoved":
                        self._remove_input(str(ed.get("inputName") or ""))
                    elif et == "InputNameChanged":
                        self._rename_input(str(ed.get("oldInputName") or ""), str(ed.get("inputName") or ""))

