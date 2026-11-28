"""REST API endpoints for SkillDeck."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import ConfigStore
from app.core.importer import import_skill
from app.core.manager import (
    bulk_move_skills,
    create_skill,
    get_duplicate_groups,
    move_skill,
    resolve_duplicates,
)
from app.core.profiles import ProfileStore
from app.core.scanner import read_skill_detail, scan_sources


class ToggleRequest(BaseModel):
    source_id: str
    folder: str
    target_status: str = Field(pattern="^(active|archived)$")


class BulkItem(BaseModel):
    source_id: str
    folder: str


class BulkToggleRequest(BaseModel):
    items: List[BulkItem]
    target_status: str = Field(pattern="^(active|archived)$")


class CreateSkillRequest(BaseModel):
    source_id: str = "agents"
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=5, max_length=600)
    instructions: str = ""
    activate: bool = True


class ImportSkillRequest(BaseModel):
    source_id: str = "agents"
    import_type: str = Field(pattern="^(folder|zip|github)$")
    location: str = ""
    zip_base64: str = ""
    activate: bool = True
    dry_run: bool = True
    overwrite: bool = False


class AddSourceRequest(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    active_dir: str = Field(min_length=2, max_length=500)
    archive_dir: str = ""


class DuplicateResolutionItem(BaseModel):
    name: str
    keep_source_id: str
    keep_folder: str


class ResolveDuplicatesRequest(BaseModel):
    resolutions: Optional[List[DuplicateResolutionItem]] = None
    preferred_source_id: str = "agents"


class SettingsUpdateRequest(BaseModel):
    token_budget: Optional[int] = Field(default=None, ge=1000, le=500000)
    language: Optional[str] = Field(default=None, pattern="^(ar|en)$")
    theme: Optional[str] = Field(default=None, pattern="^(dark|light)$")


class SaveProfileRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = ""


class OpenPathRequest(BaseModel):
    path: str


def build_router(config_store: ConfigStore, profile_store: ProfileStore) -> APIRouter:
    router = APIRouter(prefix="/api")
    cache: Dict[str, Any] = {"skills": None}

    def get_skills(force_refresh: bool = False) -> List[Dict[str, Any]]:
        if force_refresh or cache["skills"] is None:
            sources = config_store.get_sources()
            cache["skills"] = scan_sources(sources)
        return cache["skills"]

    def invalidate_cache() -> None:
        cache["skills"] = None

    @router.get("/summary")
    def get_summary(refresh: bool = False) -> Dict[str, Any]:
        cfg = config_store.load()
        sources = config_store.get_sources()
        skills = get_skills(force_refresh=refresh)

        active_skills = [s for s in skills if s["status"] == "active"]
        archived_skills = [s for s in skills if s["status"] == "archived"]
        active_tokens = sum(s["tokens"] for s in active_skills)
        archived_tokens = sum(s["tokens"] for s in archived_skills)
        budget = int(cfg.get("token_budget", 20_000))
        duplicates = [s for s in active_skills if s["is_duplicate"]]

        category_counts: Dict[str, int] = {}
        source_counts: Dict[str, int] = {}
        for s in skills:
            cat = s["category"]
            category_counts[cat] = category_counts.get(cat, 0) + 1
            sid = s["source_id"]
            source_counts[sid] = source_counts.get(sid, 0) + 1

        return {
            "budget": budget,
            "active_tokens": active_tokens,
            "archived_tokens": archived_tokens,
            "budget_percent": round((active_tokens / budget) * 100, 1) if budget > 0 else 0,
            "active_count": len(active_skills),
            "archived_count": len(archived_skills),
            "total_count": len(skills),
            "duplicate_count": len(duplicates),
            "categories": category_counts,
            "sources": [
                {
                    "id": src.id,
                    "label": src.label,
                    "active_dir": src.active_dir,
                    "archive_dir": src.archive_dir,
                    "readonly": src.readonly,
                    "is_custom": src.is_custom,
                    "skill_count": source_counts.get(src.id, 0),
                }
                for src in sources
            ],
            "settings": {
                "token_budget": budget,
                "language": cfg.get("language", "ar"),
                "theme": cfg.get("theme", "dark"),
            },
        }

    @router.get("/skills")
    def list_skills(
        q: str = "",
        status: str = Query(default="all", pattern="^(all|active|archived|duplicates)$"),
        category: str = "all",
        source_id: str = "all",
        sort: str = Query(default="tokens_desc", pattern="^(tokens_desc|tokens_asc|name_asc|recent)$"),
        limit: int = Query(default=120, ge=1, le=5000),
        offset: int = Query(default=0, ge=0),
        refresh: bool = False,
    ) -> Dict[str, Any]:
        skills = get_skills(force_refresh=refresh)
        filtered = skills

        if status == "active":
            filtered = [s for s in filtered if s["status"] == "active"]
        elif status == "archived":
            filtered = [s for s in filtered if s["status"] == "archived"]
        elif status == "duplicates":
            filtered = [s for s in filtered if s["is_duplicate"]]

        if category != "all":
            filtered = [s for s in filtered if s["category"] == category]

        if source_id != "all":
            filtered = [s for s in filtered if s["source_id"] == source_id]

        query_str = q.strip().lower()
        if query_str:
            terms = query_str.split()
            filtered = [
                s
                for s in filtered
                if all(
                    (t in s["name"].lower())
                    or (t in s["folder"].lower())
                    or (t in s["description"].lower())
                    or (t in s["category"].lower())
                    for t in terms
                )
            ]

        if sort == "tokens_desc":
            filtered = sorted(filtered, key=lambda x: (-x["tokens"], x["name"].lower()))
        elif sort == "tokens_asc":
            filtered = sorted(filtered, key=lambda x: (x["tokens"], x["name"].lower()))
        elif sort == "name_asc":
            filtered = sorted(filtered, key=lambda x: x["name"].lower())
        elif sort == "recent":
            filtered = sorted(filtered, key=lambda x: (x["modified_at"], x["name"].lower()), reverse=True)

        total = len(filtered)
        page = filtered[offset : offset + limit]
        return {"total": total, "offset": offset, "limit": limit, "items": page}

    @router.get("/skills/detail")
    def get_skill_detail(source_id: str, status: str, folder: str) -> Dict[str, Any]:
        skills = get_skills()
        skill_id = f"{source_id}:{status}:{folder}"
        found = next((s for s in skills if s["id"] == skill_id), None)
        if not found:
            raise HTTPException(status_code=404, detail="Skill not found")
        return read_skill_detail(found)

    @router.post("/skills/toggle")
    def toggle_skill_endpoint(req: ToggleRequest) -> Dict[str, Any]:
        sources = config_store.get_sources()
        try:
            res = move_skill(sources, req.source_id, req.folder, req.target_status)
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        invalidate_cache()
        return res

    @router.post("/skills/bulk-toggle")
    def bulk_toggle_endpoint(req: BulkToggleRequest) -> Dict[str, Any]:
        sources = config_store.get_sources()
        pairs = [(item.source_id, item.folder) for item in req.items]
        res = bulk_move_skills(sources, pairs, req.target_status)
        invalidate_cache()
        return res

    @router.post("/skills/create")
    def create_skill_endpoint(req: CreateSkillRequest) -> Dict[str, Any]:
        sources = config_store.get_sources()
        try:
            res = create_skill(
                sources=sources,
                source_id=req.source_id,
                name=req.name,
                description=req.description,
                instructions=req.instructions,
                activate=req.activate,
            )
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        invalidate_cache()
        return res

    @router.post("/skills/import")
    def import_skill_endpoint(req: ImportSkillRequest) -> Dict[str, Any]:
        sources = config_store.get_sources()
        try:
            res = import_skill(
                sources=sources,
                source_id=req.source_id,
                import_type=req.import_type,
                location=req.location,
                zip_base64=req.zip_base64,
                activate=req.activate,
                dry_run=req.dry_run,
                overwrite=req.overwrite,
            )
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        if res.get("imported"):
            invalidate_cache()
        return res

    @router.post("/sources")
    def add_source_endpoint(req: AddSourceRequest) -> Dict[str, Any]:
        try:
            src = config_store.create_custom_source(
                label=req.label,
                active_dir=req.active_dir,
                archive_dir=req.archive_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        invalidate_cache()
        return {
            "id": src.id,
            "label": src.label,
            "active_dir": src.active_dir,
            "archive_dir": src.archive_dir,
            "readonly": src.readonly,
            "is_custom": True,
        }

    @router.delete("/sources/{source_id}")
    def remove_source_endpoint(source_id: str) -> Dict[str, Any]:
        removed = config_store.remove_custom_source(source_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Custom source not found")
        invalidate_cache()
        return {"deleted": True, "id": source_id}

    @router.get("/duplicates")
    def list_duplicates_endpoint() -> Dict[str, Any]:
        skills = get_skills()
        groups = get_duplicate_groups(skills)
        return {
            "group_count": len(groups),
            "savable_tokens": sum(int(g["savable_tokens"]) for g in groups),
            "groups": groups,
        }

    @router.post("/duplicates/resolve")
    def resolve_duplicates_endpoint(req: ResolveDuplicatesRequest) -> Dict[str, Any]:
        sources = config_store.get_sources()
        skills = get_skills()
        resolutions = [r.model_dump() for r in req.resolutions] if req.resolutions else None
        res = resolve_duplicates(
            sources=sources,
            skills=skills,
            resolutions=resolutions,
            preferred_source_id=req.preferred_source_id,
        )
        invalidate_cache()
        return res

    @router.post("/settings")
    def update_settings(req: SettingsUpdateRequest) -> Dict[str, Any]:
        updates = {k: v for k, v in req.model_dump().items() if v is not None}
        return config_store.save(updates)

    @router.get("/profiles")
    def list_profiles() -> List[Dict[str, Any]]:
        cfg = config_store.load()
        budget = int(cfg.get("token_budget", 20_000))
        skills = get_skills()
        return profile_store.list_profiles(all_skills=skills, budget=budget)

    @router.post("/profiles")
    def save_profile(req: SaveProfileRequest) -> Dict[str, Any]:
        sources = config_store.get_sources()
        try:
            return profile_store.save_current_as_profile(req.name, sources, req.description)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @router.post("/profiles/{profile_id}/apply")
    def apply_profile(profile_id: str) -> Dict[str, Any]:
        cfg = config_store.load()
        budget = int(cfg.get("token_budget", 20_000))
        sources = config_store.get_sources()
        try:
            res = profile_store.apply_profile(profile_id, sources, budget=budget)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        invalidate_cache()
        return res

    @router.delete("/profiles/{profile_id}")
    def delete_profile(profile_id: str) -> Dict[str, Any]:
        try:
            deleted = profile_store.delete_profile(profile_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not deleted:
            raise HTTPException(status_code=404, detail="Profile not found")
        return {"deleted": True}

    @router.post("/open-folder")
    def open_folder(req: OpenPathRequest) -> Dict[str, Any]:
        target = Path(req.path).resolve()
        if not target.exists():
            raise HTTPException(status_code=404, detail="Path does not exist")
        allowed_roots = []
        for src in config_store.get_sources():
            allowed_roots.append(Path(src.active_dir).resolve())
            allowed_roots.append(Path(src.archive_dir).resolve())
        if not any(target == r or r in target.parents for r in allowed_roots):
            raise HTTPException(status_code=403, detail="Path outside configured skill directories")

        folder = target if target.is_dir() else target.parent
        if sys.platform == "win32":
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
        return {"opened": str(folder)}

    return router
