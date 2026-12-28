"""Private Live Deck preferences and one-way integration token storage."""

import hashlib
import json
import re
import secrets
from pathlib import Path

from .config_store import _write

SOURCES = ("mcp", "webhook")
SCOPES = ("notifications", "progress", "choices")
DEFAULT_SCOPES = {
    "mcp": ["notifications", "progress"],
    "webhook": list(SCOPES),
}


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class LiveSettings:
    def __init__(self, path: Path):
        self.path = path
        self.problem = ""
        self.tokens = {}
        self.presets = {}
        self.walkthrough = False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError
            for source, record in data.get("tokens", {}).items():
                if (source not in SOURCES or not isinstance(record, dict)
                        or not re.fullmatch(r"[a-f0-9]{64}", record.get("digest", ""))
                        or not isinstance(record.get("scopes"), list)
                        or any(scope not in SCOPES for scope in record["scopes"])):
                    raise ValueError
                self.tokens[source] = record
            self.presets = data.get("presets", {})
            if not isinstance(self.presets, dict):
                raise ValueError
            self.walkthrough = data.get("walkthrough") is True
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError):
            self.tokens = {}
            self.presets = {}
            self.problem = "Live Deck preferences could not be read. Saving changes will create a fresh preferences file."

    def save(self, *, tokens=None, presets=None, walkthrough=None):
        data = {
            "tokens": self.tokens if tokens is None else tokens,
            "presets": self.presets if presets is None else presets,
            "walkthrough": self.walkthrough if walkthrough is None else walkthrough,
        }
        try:
            _write(self.path, json.dumps(data, ensure_ascii=False).encode())
        except OSError:
            raise RuntimeError("Could not save Live Deck preferences. Check access to Studio’s data folder.") from None
        self.tokens = data["tokens"]
        self.presets = data["presets"]
        self.walkthrough = data["walkthrough"]
        self.problem = ""

    def access(self, source, enable):
        if source not in SOURCES:
            raise ValueError("Unknown integration")
        tokens = self.tokens.copy()
        if enable:
            token = secrets.token_urlsafe(32)
            tokens[source] = {
                "digest": digest(token),
                "scopes": tokens.get(source, {}).get("scopes", DEFAULT_SCOPES[source]),
            }
        else:
            token = None
            tokens.pop(source, None)
        self.save(tokens=tokens)
        return token

    def permissions(self, source, scopes):
        if source not in SOURCES or source not in self.tokens:
            raise ValueError("Create an integration token first")
        if not isinstance(scopes, list) or any(scope not in SCOPES for scope in scopes):
            raise ValueError("Unknown integration permission")
        self.save(tokens={**self.tokens, source: {
            **self.tokens[source], "scopes": [scope for scope in SCOPES if scope in scopes],
        }})
