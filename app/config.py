"""Cross-platform configuration and skill source discovery for SkillDeck."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Dict, Any


@dataclass
class SkillSource:
    id: str
    label: str
    active_dir: str
    archive_dir: str
    readonly: bool = False
    is_custom: bool = False


DEFAULT_BUDGET = 20_000


def get_app_data_dir() -> Path:
    data_dir = Path.home() / ".skilldeck"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def discover_default_sources(home: Path | None = None) -> List[SkillSource]:
    """Discover standard AI agent skill directories for the current user."""
    base = home or Path.home()
    candidates = [
        SkillSource(
            id="agents",
            label="Shared Agents (~/.agents/skills)",
            active_dir=str(base / ".agents" / "skills"),
            archive_dir=str(base / ".agents" / "skills_archive"),
        ),
        SkillSource(
            id="gemini",
            label="Gemini / Antigravity (~/.gemini/config/skills)",
            active_dir=str(base / ".gemini" / "config" / "skills"),
            archive_dir=str(base / ".gemini" / "config" / "skills_archive"),
        ),
        SkillSource(
            id="antigravity",
            label="Antigravity (~/.gemini/antigravity/skills)",
            active_dir=str(base / ".gemini" / "antigravity" / "skills"),
            archive_dir=str(base / ".gemini" / "antigravity" / "skills_archive"),
        ),
        SkillSource(
            id="claude",
            label="Claude Code (~/.claude/skills)",
            active_dir=str(base / ".claude" / "skills"),
            archive_dir=str(base / ".claude" / "skills_archive"),
        ),
        SkillSource(
            id="cursor",
            label="Cursor (~/.cursor/skills)",
            active_dir=str(base / ".cursor" / "skills"),
            archive_dir=str(base / ".cursor" / "skills_archive"),
        ),
    ]

    discovered: List[SkillSource] = []
    for src in candidates:
        if Path(src.active_dir).exists() or Path(src.archive_dir).exists():
            discovered.append(src)

    # Always keep at least the shared ~/.agents/skills source available
    if not discovered:
        discovered.append(candidates[0])
    return discovered


class ConfigStore:
    """Manages persistent user settings in ~/.skilldeck/config.json."""

    def __init__(self, data_dir: Path | None = None, home: Path | None = None):
        self.data_dir = data_dir or get_app_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "config.json"
        self.home = home or Path.home()

    def load(self) -> Dict[str, Any]:
        default_data: Dict[str, Any] = {
            "token_budget": DEFAULT_BUDGET,
            "language": "ar",
            "theme": "dark",
            "custom_sources": [],
        }
        if not self.config_path.exists():
            return default_data
        try:
            stored = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                default_data.update(stored)
        except (OSError, json.JSONDecodeError):
            pass
        return default_data

    def save(self, data: Dict[str, Any]) -> Dict[str, Any]:
        current = self.load()
        current.update(data)
        self.config_path.write_text(
            json.dumps(current, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return current

    def get_sources(self) -> List[SkillSource]:
        cfg = self.load()
        sources = discover_default_sources(self.home)
        existing_ids = {s.id for s in sources}
        for raw in cfg.get("custom_sources", []):
            try:
                raw_copy = dict(raw)
                raw_copy["is_custom"] = True
                src = SkillSource(**raw_copy)
                if src.id not in existing_ids:
                    sources.append(src)
                    existing_ids.add(src.id)
            except TypeError:
                continue
        return sources

    def add_custom_source(self, source: SkillSource) -> List[SkillSource]:
        cfg = self.load()
        custom = cfg.get("custom_sources", [])
        custom = [s for s in custom if s.get("id") != source.id]
        source.is_custom = True
        custom.append(asdict(source))
        cfg["custom_sources"] = custom
        self.save(cfg)
        return self.get_sources()

    def create_custom_source(
        self,
        label: str,
        active_dir: str,
        archive_dir: str = "",
    ) -> SkillSource:
        clean_label = label.strip()
        if not clean_label:
            raise ValueError("Source label is required.")
        active_path = Path(active_dir.strip()).expanduser()
        if not active_path.is_absolute():
            raise ValueError("Active directory must be an absolute path.")
        active_resolved = active_path.resolve()

        if archive_dir.strip():
            archive_path = Path(archive_dir.strip()).expanduser()
            if not archive_path.is_absolute():
                raise ValueError("Archive directory must be an absolute path.")
            archive_resolved = archive_path.resolve()
        else:
            archive_resolved = active_resolved.parent / f"{active_resolved.name}_archive"

        if active_resolved == archive_resolved:
            raise ValueError("Active directory and archive directory must be different.")

        existing = self.get_sources()
        existing_ids = {s.id for s in existing}
        existing_dirs = {Path(s.active_dir).resolve() for s in existing}
        if active_resolved in existing_dirs:
            raise FileExistsError(f"A source for '{active_resolved}' is already configured.")

        base_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", clean_label.lower()).strip("-") or "custom"
        source_id = f"custom-{base_slug[:28]}"
        suffix = 2
        while source_id in existing_ids:
            source_id = f"custom-{base_slug[:24]}-{suffix}"
            suffix += 1

        src = SkillSource(
            id=source_id,
            label=clean_label,
            active_dir=str(active_resolved),
            archive_dir=str(archive_resolved),
            readonly=False,
            is_custom=True,
        )
        self.add_custom_source(src)
        return src

    def remove_custom_source(self, source_id: str) -> bool:
        cfg = self.load()
        custom = cfg.get("custom_sources", [])
        new_custom = [s for s in custom if s.get("id") != source_id]
        if len(new_custom) == len(custom):
            return False
        cfg["custom_sources"] = new_custom
        self.save(cfg)
        return True
