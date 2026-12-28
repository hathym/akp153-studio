"""Elgato Stream Deck manifest.json parser, localization loader & asset path resolver."""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

CURRENT_ELGATO_OS = "windows" if IS_WINDOWS else ("mac" if IS_MACOS else "linux")


def get_current_target_triples() -> list[str]:
    """Return ordered Rust/OpenAction target triples for the current OS & CPU architecture."""
    mach = (platform.machine() or "").lower()
    if mach in ("arm64", "aarch64"):
        arch = "aarch64"
    elif mach in ("x86_64", "amd64", "x64"):
        arch = "x86_64"
    elif mach in ("i386", "i686", "x86"):
        arch = "i686"
    else:
        arch = mach or "x86_64"

    if IS_WINDOWS:
        triples = [f"{arch}-pc-windows-msvc", f"{arch}-pc-windows-gnu"]
        if arch == "aarch64":
            triples.append("x86_64-pc-windows-msvc")  # Windows ARM64 emulation fallback
        return triples
    if IS_MACOS:
        triples = [f"{arch}-apple-darwin"]
        if arch == "aarch64":
            triples.append("x86_64-apple-darwin")  # Rosetta 2 fallback
        return triples
    return [f"{arch}-unknown-linux-gnu", f"{arch}-unknown-linux-musl"]


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out

_ASSET_EXTENSIONS = (
    "@2x.png",
    ".png",
    ".svg",
    "@2x.svg",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
)


@dataclass
class PluginActionState:
    image: str = ""
    title: str = ""
    show_title: bool = True
    title_color: str = "#ffffff"
    title_alignment: str = "middle"
    font_size: int = 12


@dataclass
class PluginActionDef:
    uuid: str
    name: str
    tooltip: str = ""
    icon: str = ""
    states: list[PluginActionState] = field(default_factory=list)
    property_inspector_path: str = ""
    controllers: list[str] = field(default_factory=lambda: ["Keypad"])
    supported_in_multi_actions: bool = True
    user_title_enabled: bool = True
    disable_automatic_states: bool = False
    visible_in_actions_list: bool = True

    @property
    def supports_keypad(self) -> bool:
        if not self.controllers:
            return True
        return any(str(c).lower() == "keypad" for c in self.controllers)

    def to_dict(self, plugin_id: str, plugin_dir: Path) -> dict[str, Any]:
        icon_rel = _asset_url_rel(plugin_dir, self.icon)
        if not icon_rel and self.states:
            icon_rel = _asset_url_rel(plugin_dir, self.states[0].image)
        return {
            "uuid": self.uuid,
            "name": self.name,
            "tooltip": self.tooltip,
            "icon": self.icon,
            "icon_url": f"/plugins/{plugin_id}/{icon_rel}" if icon_rel else "",
            "property_inspector_path": self.property_inspector_path,
            "controllers": list(self.controllers),
            "supports_keypad": self.supports_keypad,
            "visible_in_actions_list": self.visible_in_actions_list,
            "user_title_enabled": self.user_title_enabled,
            "disable_automatic_states": self.disable_automatic_states,
            "states": [
                {
                    "image": st.image,
                    "title": st.title,
                    "show_title": st.show_title,
                    "title_color": st.title_color,
                    "title_alignment": st.title_alignment,
                }
                for st in self.states
            ],
        }


@dataclass
class PluginManifest:
    plugin_id: str  # Directory name, e.g. "com.example.counter.sdPlugin"
    uuid: str  # Logical plugin UUID, e.g. "com.example.counter"
    name: str
    description: str
    author: str
    version: str
    category: str
    icon: str
    sdk_version: int
    code_path: str  # Resolved relative path for current OS
    runtime_kind: str  # "nodejs" | "native" | "html" | "unsupported"
    nodejs_version: str
    property_inspector_path: str
    applications_to_monitor: dict[str, list[str]]
    os_platforms: list[str]
    actions: list[PluginActionDef]
    plugin_dir: Path
    warnings: list[str] = field(default_factory=list)

    def get_action(self, action_uuid: str) -> Optional[PluginActionDef]:
        for act in self.actions:
            if act.uuid == action_uuid:
                return act
        return None

    def get_monitored_apps_for_current_os(self) -> list[str]:
        raw = self.applications_to_monitor.get(CURRENT_ELGATO_OS) or []
        return [str(x).strip().lower() for x in raw if str(x).strip()]

    def to_summary_dict(self) -> dict[str, Any]:
        icon_rel = _asset_url_rel(self.plugin_dir, self.icon)
        return {
            "id": self.plugin_id,
            "uuid": self.uuid,
            "name": self.name,
            "description": self.description,
            "author": self.author,
            "version": self.version,
            "category": self.category or self.name,
            "icon_url": f"/plugins/{self.plugin_id}/{icon_rel}" if icon_rel else "",
            "sdk_version": self.sdk_version,
            "code_path": self.code_path,
            "runtime_kind": self.runtime_kind,
            "nodejs_version": self.nodejs_version,
            "os_platforms": list(self.os_platforms),
            "warnings": list(self.warnings),
            "actions": [a.to_dict(self.plugin_id, self.plugin_dir) for a in self.actions],
        }


def resolve_plugin_asset(plugin_dir: Path, raw_ref: str) -> Optional[Path]:
    """Resolve an Elgato manifest relative asset path (with or without extension) safely inside plugin_dir."""
    ref = str(raw_ref or "").strip().replace("\\", "/").lstrip("/")
    if not ref:
        return None
    root = plugin_dir.resolve()
    if ".." in Path(ref).parts:
        return None

    candidates: list[str] = [ref]
    p_ref = Path(ref)
    if p_ref.suffix.lower() not in {".png", ".svg", ".jpg", ".jpeg", ".webp", ".gif", ".html", ".htm", ".js", ".css"}:
        for ext in _ASSET_EXTENSIONS:
            candidates.append(f"{ref}{ext}")
    else:
        # Also check @2x sibling for PNG/SVG if original missing
        stem_no_ext = ref[: -len(p_ref.suffix)]
        candidates.insert(0, f"{stem_no_ext}@2x{p_ref.suffix}")

    for rel in candidates:
        try:
            target = (root / rel).resolve()
            target.relative_to(root)
        except ValueError:
            continue
        if target.is_file():
            return target
    return None


def _asset_url_rel(plugin_dir: Path, raw_ref: str) -> str:
    fp = resolve_plugin_asset(plugin_dir, raw_ref)
    if fp is None:
        return ""
    try:
        return fp.resolve().relative_to(plugin_dir.resolve()).as_posix()
    except ValueError:
        return ""


def _load_localization(plugin_dir: Path, locale: str = "en") -> dict[str, Any]:
    for name in (f"{locale}.json", "en.json"):
        p = plugin_dir / name
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
    return {}


def _resolve_entry_point(
    raw: dict[str, Any],
    plugin_dir: Path,
    *,
    allow_linux_node_compat: bool = True,
) -> tuple[str, str, str, list[str]]:
    """Return (code_path_rel, runtime_kind, nodejs_version, warnings)."""
    warnings: list[str] = []
    candidates: list[Any] = []

    # 1. OpenAction `CodePaths` target-triple map (highest priority for exact OS+arch match)
    code_paths_map = raw.get("CodePaths")
    if isinstance(code_paths_map, dict):
        lower_map = {str(k).strip().lower(): v for k, v in code_paths_map.items() if v}
        for triple in get_current_target_triples():
            if triple in lower_map:
                candidates.append(lower_map[triple])

    # 2. Platform-specific CodePathWin / CodePathMac / CodePathLin -> generic CodePath
    if IS_WINDOWS:
        candidates.extend([raw.get("CodePathWin"), raw.get("CodePath")])
    elif IS_MACOS:
        candidates.extend([raw.get("CodePathMac"), raw.get("CodePath")])
    else:
        candidates.extend([raw.get("CodePathLin"), raw.get("CodePath")])

    root = plugin_dir.resolve()
    code_rel = ""
    fallback_rel = ""
    for cand in candidates:
        s = str(cand or "").strip().replace("\\", "/").lstrip("/")
        if not s:
            continue
        if not fallback_rel:
            fallback_rel = s
        try:
            cand_target = (root / s).resolve()
            cand_target.relative_to(root)
            if cand_target.is_file():
                code_rel = s
                break
        except ValueError:
            continue
    if not code_rel:
        code_rel = fallback_rel

    nodejs_cfg = raw.get("Nodejs")
    nodejs_ver = ""
    if isinstance(nodejs_cfg, dict):
        nodejs_ver = str(nodejs_cfg.get("Version") or "").strip()

    os_list_raw = raw.get("OS")
    os_platforms: list[str] = []
    if isinstance(os_list_raw, list):
        for item in os_list_raw:
            if isinstance(item, dict) and item.get("Platform"):
                plat = str(item["Platform"]).strip().lower()
                if plat in {"macos", "darwin", "osx"}:
                    plat = "mac"
                elif plat in {"ubuntu", "debian", "fedora", "arch"}:
                    plat = "linux"
                elif plat in {"win", "win32", "win64"}:
                    plat = "windows"
                os_platforms.append(plat)

    if not code_rel:
        warnings.append("Manifest does not declare a CodePath entry point.")
        return ("", "unsupported", nodejs_ver, warnings)

    # Verify CodePath stays inside plugin directory
    try:
        target = (root / code_rel).resolve()
        target.relative_to(root)
    except ValueError:
        warnings.append("Manifest CodePath attempts directory traversal outside plugin folder.")
        return ("", "unsupported", nodejs_ver, warnings)

    ext = target.suffix.lower()
    if ext in {".js", ".mjs", ".cjs"} or (nodejs_ver and ext not in {".exe", ".bin", ".sh", ".py", ".app", ""}):
        runtime_kind = "nodejs"
    elif ext in {".html", ".htm"}:
        runtime_kind = "html"
        warnings.append("Legacy HTML plugin: requires Studio UI open (not supported as headless backend).")
    else:
        runtime_kind = "native"

    if not target.is_file():
        warnings.append(f"Entry point file not found: {code_rel}")
        return (code_rel, "unsupported", nodejs_ver, warnings)

    if os_platforms and CURRENT_ELGATO_OS not in os_platforms:
        if IS_LINUX and runtime_kind == "nodejs" and allow_linux_node_compat:
            warnings.append("Manifest targets Windows/macOS, running via Linux Node.js compatibility mode.")
        else:
            warnings.append(f"Plugin does not declare support for {CURRENT_ELGATO_OS} ({', '.join(os_platforms)}).")
            if runtime_kind == "native":
                return (code_rel, "unsupported", nodejs_ver, warnings)

    return (code_rel, runtime_kind, nodejs_ver, warnings)


def load_plugin_manifest(
    plugin_dir: Path,
    *,
    locale: str = "en",
    allow_linux_node_compat: bool = True,
) -> PluginManifest:
    """Parse and validate a `.sdPlugin/manifest.json` directory."""
    manifest_path = plugin_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"manifest.json not found in {plugin_dir}")

    raw_bytes = manifest_path.read_bytes()
    if raw_bytes.startswith(b"ELGATO"):
        raise ValueError(
            "This .streamDeckPlugin archive is DRM-encrypted by the Elgato Marketplace and can only be unpacked by official Elgato Stream Deck software. "
            "Use an unencrypted .streamDeckPlugin from the plugin author's GitHub or OpenAction catalog, or install it in Stream Deck first and use 'Scan Local Plugins'."
        )

    raw_text: Optional[str] = None
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            raw_text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if raw_text is None:
        raise ValueError("manifest.json could not be decoded as text")

    raw = json.loads(raw_text)
    if not isinstance(raw, dict):
        raise ValueError("manifest.json must contain a JSON object")

    # OpenAction platform override manifests (e.g. manifest.windows.json, manifest.linux.json, manifest.mac.json)
    os_patch_names = [f"manifest.{CURRENT_ELGATO_OS}.json"]
    if IS_MACOS:
        os_patch_names.append("manifest.macos.json")
    for patch_name in os_patch_names:
        patch_path = plugin_dir / patch_name
        if patch_path.is_file():
            try:
                patch_obj = json.loads(patch_path.read_text(encoding="utf-8-sig"))
                if isinstance(patch_obj, dict):
                    raw = _deep_merge(raw, patch_obj)
            except Exception:
                pass

    loc = _load_localization(plugin_dir, locale=locale)

    plugin_id = plugin_dir.name
    default_uuid = plugin_id[:-9] if plugin_id.endswith(".sdPlugin") else plugin_id
    plugin_uuid = str(raw.get("UUID") or default_uuid).strip() or default_uuid

    name = str(loc.get("Name") or raw.get("Name") or default_uuid).strip()
    description = str(loc.get("Description") or raw.get("Description") or "").strip()
    author = str(raw.get("Author") or "").strip()
    version = str(raw.get("Version") or "1.0.0").strip()
    category = str(loc.get("Category") or raw.get("Category") or name).strip()
    icon = str(raw.get("Icon") or "").strip()
    try:
        sdk_version = int(raw.get("SDKVersion") or 2)
    except (TypeError, ValueError):
        sdk_version = 2

    plugin_pi = str(raw.get("PropertyInspectorPath") or "").strip().replace("\\", "/").lstrip("/")

    apps_raw = raw.get("ApplicationsToMonitor")
    apps_to_monitor: dict[str, list[str]] = {}
    if isinstance(apps_raw, dict):
        for plat, lst in apps_raw.items():
            if isinstance(lst, list):
                apps_to_monitor[str(plat).strip().lower()] = [str(x).strip() for x in lst if str(x).strip()]

    os_platforms: list[str] = []
    if isinstance(raw.get("OS"), list):
        for item in raw["OS"]:
            if isinstance(item, dict) and item.get("Platform"):
                plat = str(item["Platform"]).strip().lower()
                if plat in ("macos", "darwin"):
                    plat = "mac"
                elif plat in ("ubuntu", "debian", "fedora"):
                    plat = "linux"
                os_platforms.append(plat)

    code_rel, runtime_kind, nodejs_ver, warnings = _resolve_entry_point(
        raw, plugin_dir, allow_linux_node_compat=allow_linux_node_compat
    )

    actions: list[PluginActionDef] = []
    raw_actions = raw.get("Actions")
    if isinstance(raw_actions, list):
        for ra in raw_actions:
            if not isinstance(ra, dict):
                continue
            auuid = str(ra.get("UUID") or "").strip()
            if not auuid:
                continue
            aloc = loc.get(auuid) if isinstance(loc.get(auuid), dict) else {}
            aname = str(aloc.get("Name") or ra.get("Name") or auuid.split(".")[-1]).strip()
            atooltip = str(aloc.get("Tooltip") or ra.get("Tooltip") or "").strip()
            aicon = str(ra.get("Icon") or icon).strip()
            api = str(ra.get("PropertyInspectorPath") or plugin_pi).strip().replace("\\", "/").lstrip("/")
            controllers = [str(c) for c in (ra.get("Controllers") or ["Keypad"]) if c]

            states: list[PluginActionState] = []
            raw_states = ra.get("States")
            loc_states = aloc.get("States") if isinstance(aloc.get("States"), list) else []
            if isinstance(raw_states, list):
                for idx, rs in enumerate(raw_states):
                    if not isinstance(rs, dict):
                        continue
                    ls = loc_states[idx] if idx < len(loc_states) and isinstance(loc_states[idx], dict) else {}
                    show_title_raw = rs.get("ShowTitle")
                    show_title = True if show_title_raw is None else bool(show_title_raw)
                    try:
                        fsize = int(rs.get("FontSize") or 12)
                    except (TypeError, ValueError):
                        fsize = 12
                    states.append(
                        PluginActionState(
                            image=str(rs.get("Image") or aicon).strip(),
                            title=str(ls.get("Title") or rs.get("Title") or "").strip(),
                            show_title=show_title,
                            title_color=str(rs.get("TitleColor") or "#ffffff").strip(),
                            title_alignment=str(rs.get("TitleAlignment") or "middle").strip().lower(),
                            font_size=fsize,
                        )
                    )
            if not states:
                states.append(PluginActionState(image=aicon))

            actions.append(
                PluginActionDef(
                    uuid=auuid,
                    name=aname,
                    tooltip=atooltip,
                    icon=aicon,
                    states=states,
                    property_inspector_path=api,
                    controllers=controllers,
                    supported_in_multi_actions=bool(ra.get("SupportedInMultiActions", True)),
                    user_title_enabled=bool(ra.get("UserTitleEnabled", True)),
                    disable_automatic_states=bool(ra.get("DisableAutomaticStates", False)),
                    visible_in_actions_list=bool(ra.get("VisibleInActionsList", True)),
                )
            )

    return PluginManifest(
        plugin_id=plugin_id,
        uuid=plugin_uuid,
        name=name,
        description=description,
        author=author,
        version=version,
        category=category,
        icon=icon,
        sdk_version=sdk_version,
        code_path=code_rel,
        runtime_kind=runtime_kind,
        nodejs_version=nodejs_ver,
        property_inspector_path=plugin_pi,
        applications_to_monitor=apps_to_monitor,
        os_platforms=os_platforms,
        actions=actions,
        plugin_dir=plugin_dir.resolve(),
        warnings=warnings,
    )
