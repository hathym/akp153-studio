"""Elgato Stream Deck (.streamDeckPlugin / .sdPlugin) host & runtime package for AKP153 Studio."""

from .installer import PluginInstaller
from .manager import PluginManager
from .manifest import PluginActionDef, PluginActionState, PluginManifest, load_plugin_manifest, resolve_plugin_asset
from .runtime import detect_node_runtime
from .svg_render import decode_plugin_image, has_svg_renderer

__all__ = [
    "PluginActionDef",
    "PluginActionState",
    "PluginInstaller",
    "PluginManager",
    "PluginManifest",
    "decode_plugin_image",
    "detect_node_runtime",
    "has_svg_renderer",
    "load_plugin_manifest",
    "resolve_plugin_asset",
]
