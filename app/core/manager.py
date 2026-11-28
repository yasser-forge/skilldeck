"""Safe skill activation, archiving, bulk actions, and creation."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Dict, List, Tuple

from app.config import SkillSource

SAFE_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}$")


def validate_folder_name(folder: str) -> str:
    folder = folder.strip()
    if not folder or "/" in folder or "\\" in folder or ".." in folder or not SAFE_SLUG_RE.match(folder):
        raise ValueError(f"Invalid skill folder name: '{folder}'")
    return folder


def _find_source(sources: List[SkillSource], source_id: str) -> SkillSource:
    for src in sources:
        if src.id == source_id:
            if src.readonly:
                raise PermissionError(f"Source '{source_id}' is read-only.")
            return src
    raise KeyError(f"Unknown source_id: '{source_id}'")


def move_skill(
    sources: List[SkillSource],
    source_id: str,
    folder: str,
    target_status: str,
) -> Dict[str, str]:
    """Safely move a skill folder between active_dir and archive_dir (never deletes)."""
    if target_status not in ("active", "archived"):
        raise ValueError("target_status must be 'active' or 'archived'")

    folder = validate_folder_name(folder)
    src = _find_source(sources, source_id)

    active_root = Path(src.active_dir)
    archive_root = Path(src.archive_dir)

    if target_status == "active":
        from_path = archive_root / folder
        to_root = active_root
    else:
        from_path = active_root / folder
        to_root = archive_root

    to_path = to_root / folder

    if not from_path.exists():
        if to_path.exists():
            return {"folder": folder, "status": target_status, "result": "already_in_target"}
        raise FileNotFoundError(f"Skill folder not found: {from_path}")

    if to_path.exists():
        raise FileExistsError(f"Target already exists: {to_path}")

    to_root.mkdir(parents=True, exist_ok=True)
    shutil.move(str(from_path), str(to_path))
    return {"folder": folder, "status": target_status, "result": "moved", "path": str(to_path)}


def bulk_move_skills(
    sources: List[SkillSource],
    items: List[Tuple[str, str]],
    target_status: str,
) -> Dict[str, object]:
    moved = 0
    skipped = 0
    errors: List[str] = []

    for source_id, folder in items:
        try:
            res = move_skill(sources, source_id, folder, target_status)
            if res["result"] == "moved":
                moved += 1
            else:
                skipped += 1
        except Exception as exc:
            errors.append(f"{source_id}/{folder}: {exc}")

    return {"moved": moved, "skipped": skipped, "errors": errors}


def create_skill(
    sources: List[SkillSource],
    source_id: str,
    name: str,
    description: str,
    instructions: str,
    activate: bool = True,
) -> Dict[str, str]:
    """Create a new standard SKILL.md directory in the selected source."""
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip().lower()).strip("-")
    slug = validate_folder_name(slug)
    src = _find_source(sources, source_id)

    target_root = Path(src.active_dir if activate else src.archive_dir)
    skill_dir = target_root / slug
    if skill_dir.exists():
        raise FileExistsError(f"Skill '{slug}' already exists in {target_root}")

    skill_dir.mkdir(parents=True, exist_ok=False)
    clean_desc = description.strip().replace("\n", " ")
    body = instructions.strip() or (
        f"# {name.strip()}\n\n"
        "## When to Use\n"
        f"- {clean_desc}\n\n"
        "## Instructions\n"
        "1. Add your step-by-step guidance here.\n"
    )
    yaml_content = (
        "---\n"
        f"name: {slug}\n"
        f"description: {clean_desc}\n"
        "---\n\n"
        f"{body}\n"
    )
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text(yaml_content, encoding="utf-8")
    return {
        "folder": slug,
        "source_id": source_id,
        "status": "active" if activate else "archived",
        "path": str(skill_dir),
    }


def get_duplicate_groups(skills: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """Group active duplicate skills by lowercase name and compute savable tokens."""
    grouped: Dict[str, List[Dict[str, object]]] = {}
    for s in skills:
        if s.get("status") != "active" or not s.get("is_duplicate"):
            continue
        key = str(s.get("name", "")).lower()
        grouped.setdefault(key, []).append(s)

    groups: List[Dict[str, object]] = []
    for _, instances in sorted(grouped.items(), key=lambda kv: (-sum(int(i["tokens"]) for i in kv[1]), kv[0])):
        if len(instances) < 2:
            continue
        sorted_inst = sorted(instances, key=lambda i: (0 if i["source_id"] == "agents" else 1, str(i["source_id"])))
        tokens_list = [int(i["tokens"]) for i in sorted_inst]
        groups.append(
            {
                "name": str(sorted_inst[0]["name"]),
                "count": len(sorted_inst),
                "total_tokens": sum(tokens_list),
                "savable_tokens": sum(tokens_list) - min(tokens_list),
                "instances": [
                    {
                        "source_id": i["source_id"],
                        "source_label": i["source_label"],
                        "folder": i["folder"],
                        "path": i["path"],
                        "tokens": i["tokens"],
                        "modified_at": i["modified_at"],
                        "readonly": i["readonly"],
                    }
                    for i in sorted_inst
                ],
            }
        )
    return groups


def resolve_duplicates(
    sources: List[SkillSource],
    skills: List[Dict[str, object]],
    resolutions: List[Dict[str, str]] | None = None,
    preferred_source_id: str = "agents",
) -> Dict[str, object]:
    """Archive redundant copies of active duplicate skills, keeping one per group."""
    groups = get_duplicate_groups(skills)
    keep_map: Dict[str, Tuple[str, str]] = {}

    if resolutions:
        for r in resolutions:
            keep_map[r["name"].lower()] = (r["keep_source_id"], r["keep_folder"])
    else:
        for g in groups:
            insts = g["instances"]  # type: ignore[assignment]
            preferred = next((i for i in insts if i["source_id"] == preferred_source_id), insts[0])
            keep_map[str(g["name"]).lower()] = (str(preferred["source_id"]), str(preferred["folder"]))

    archived = 0
    saved_tokens = 0
    errors: List[str] = []

    for g in groups:
        name_key = str(g["name"]).lower()
        if name_key not in keep_map:
            continue
        keep_src, keep_folder = keep_map[name_key]
        for inst in g["instances"]:  # type: ignore[attr-defined]
            if inst["source_id"] == keep_src and inst["folder"] == keep_folder:
                continue
            if inst["readonly"]:
                continue
            try:
                res = move_skill(sources, str(inst["source_id"]), str(inst["folder"]), "archived")
                if res["result"] == "moved":
                    archived += 1
                    saved_tokens += int(inst["tokens"])
            except Exception as exc:
                errors.append(f"{inst['source_id']}/{inst['folder']}: {exc}")

    return {"archived": archived, "saved_tokens": saved_tokens, "errors": errors}
