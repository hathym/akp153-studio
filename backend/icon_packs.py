"""Icon Pack discovery & .sdIconPack importer (compatible with Stream Dock AJAZZ & Elgato packs)."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any, Optional

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}

OFFICIAL_AJAZZ_ICON_DIRS = [
    Path(r"C:\Program Files (x86)\Stream Dock AJAZZ Global\icons"),
    Path(r"C:\Program Files\Stream Dock AJAZZ Global\icons"),
]


class IconPackManager:
    """Discovers local & installed .sdIconPack folders and imports zipped .sdIconPack archives."""

    def __init__(self, packs_dir: Path) -> None:
        self.packs_dir = packs_dir
        self.packs_dir.mkdir(parents=True, exist_ok=True)

    def _candidate_pack_dirs(self) -> list[tuple[Path, str]]:
        found: list[tuple[Path, str]] = []
        seen_ids: set[str] = set()

        def scan(root: Path, source: str) -> None:
            if not root.is_dir():
                return
            for entry in sorted(root.iterdir()):
                if entry.is_dir():
                    pid = entry.name
                    if pid not in seen_ids:
                        seen_ids.add(pid)
                        found.append((entry, source))

        scan(self.packs_dir, "studio")
        for official in OFFICIAL_AJAZZ_ICON_DIRS:
            scan(official, "ajazz")
        return found

    def list_packs(self) -> list[dict[str, Any]]:
        packs: list[dict[str, Any]] = []
        for pdir, source in self._candidate_pack_dirs():
            manifest_path = pdir / "manifest.json"
            manifest: dict[str, Any] = {}
            if manifest_path.is_file():
                try:
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
                except Exception:
                    pass

            icons_sub = pdir / "icons" if (pdir / "icons").is_dir() else pdir
            icons_json_path = pdir / "icons.json"
            items: list[dict[str, str]] = []

            if icons_json_path.is_file():
                try:
                    raw_list = json.loads(icons_json_path.read_text(encoding="utf-8-sig"))
                    if isinstance(raw_list, list):
                        icons_root = icons_sub.resolve()
                        for entry in raw_list:
                            rel = str(entry.get("path") or "").replace("\\", "/").lstrip("/")
                            if not rel:
                                continue
                            fp = (icons_sub / rel).resolve()
                            try:
                                fp.relative_to(icons_root)
                            except ValueError:
                                continue
                            if fp.is_file() and fp.suffix.lower() in IMAGE_EXTS:
                                clean_name = Path(str(entry.get("name") or rel)).stem
                                items.append({
                                    "ref": f"pack:{pdir.name}/{rel}",
                                    "name": clean_name,
                                    "url": f"/icon-packs/{pdir.name}/{rel}",
                                })
                except Exception:
                    pass

            if not items:
                for fp in sorted(icons_sub.rglob("*")):
                    if fp.is_file() and fp.suffix.lower() in IMAGE_EXTS:
                        rel = fp.relative_to(icons_sub).as_posix()
                        items.append({
                            "ref": f"pack:{pdir.name}/{rel}",
                            "name": fp.stem,
                            "url": f"/icon-packs/{pdir.name}/{rel}",
                        })

            if items:
                packs.append({
                    "id": pdir.name,
                    "name": manifest.get("Name") or pdir.name.replace(".sdIconPack", ""),
                    "author": manifest.get("Author") or "",
                    "source": source,
                    "count": len(items),
                    "icons": items,
                })
        return packs

    def resolve_icon_ref(self, ref: str) -> Optional[Path]:
        """Resolve `pack:<pack_id>/<rel_path>` to a safe verified file Path."""
        if not ref.startswith("pack:"):
            return None
        rest = ref[5:]
        if "/" not in rest:
            return None
        pack_id, rel = rest.split("/", 1)
        return self.resolve_pack_file(pack_id, rel)

    def resolve_pack_file(self, pack_id: str, rel_path: str) -> Optional[Path]:
        for pdir, _src in self._candidate_pack_dirs():
            if pdir.name == pack_id:
                icons_sub = (pdir / "icons" if (pdir / "icons").is_dir() else pdir).resolve()
                target = (icons_sub / rel_path).resolve()
                try:
                    target.relative_to(icons_sub)
                except ValueError:
                    return None
                if target.is_file() and target.suffix.lower() in IMAGE_EXTS:
                    return target
        return None

    def import_zip(self, filename: str, raw_bytes: bytes) -> dict[str, Any]:
        """Extract an uploaded .sdIconPack / .zip archive into data/icon_packs/."""
        import io

        stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(filename).stem).strip("_") or "imported_pack"
        pack_id = stem if stem.endswith(".sdIconPack") else f"{stem}.sdIconPack"
        dest = self.packs_dir / pack_id
        counter = 1
        while dest.exists():
            dest = self.packs_dir / f"{stem}_{counter}.sdIconPack"
            counter += 1
        dest.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            names = zf.namelist()
            # Handle archives that wrap everything in a single top-level directory
            top_dirs = {n.split("/")[0] for n in names if "/" in n}
            strip_prefix = f"{next(iter(top_dirs))}/" if len(top_dirs) == 1 and all(
                n.startswith(f"{next(iter(top_dirs))}/") for n in names if n
            ) else ""

            total_uncompressed = 0
            max_member_bytes = 20 * 1024 * 1024
            max_uncompressed = 100 * 1024 * 1024  # 100 MB zip-bomb guard
            dest_root = dest.resolve()
            for member in zf.infolist():
                if member.is_dir():
                    continue
                if member.file_size > max_member_bytes:
                    raise ValueError("Archive contains a file larger than 20 MB")
                rel = member.filename[len(strip_prefix):] if strip_prefix and member.filename.startswith(strip_prefix) else member.filename
                if not rel or ".." in Path(rel).parts:
                    continue
                out_path = (dest / rel).resolve()
                try:
                    out_path.relative_to(dest_root)
                except ValueError:
                    continue
                out_path.parent.mkdir(parents=True, exist_ok=True)
                member_bytes = 0
                with zf.open(member, "r") as src_stream, out_path.open("wb") as dst_stream:
                    while True:
                        chunk = src_stream.read(65536)
                        if not chunk:
                            break
                        member_bytes += len(chunk)
                        total_uncompressed += len(chunk)
                        if member_bytes > max_member_bytes:
                            raise ValueError("Archive contains a file larger than 20 MB")
                        if total_uncompressed > max_uncompressed:
                            raise ValueError("Archive exceeds 100 MB uncompressed size limit")
                        dst_stream.write(chunk)

        packs = self.list_packs()
        created = next((p for p in packs if p["id"] == dest.name), {"id": dest.name, "name": dest.name, "count": 0})
        return created
