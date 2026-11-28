"""Saved skill profiles and built-in starter presets for one-click context switching."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from app.config import DEFAULT_BUDGET, SkillSource, get_app_data_dir
from app.core.manager import move_skill
from app.core.scanner import scan_sources

STARTER_DEFS: List[Dict[str, Any]] = [
    {
        "id": "starter-fullstack",
        "name": "Full-Stack Web Dev",
        "name_ar": "تطوير الويب الشامل",
        "description": "Frontend, Backend, Databases & Testing skills within budget",
        "description_ar": "مهارات الواجهات والباك-إند وقواعد البيانات والاختبار ضمن الميزانية",
        "categories": {"frontend_ui", "backend_db", "testing_quality"},
        "budget_ratio": 0.80,
    },
    {
        "id": "starter-office-finance",
        "name": "Office & Finance",
        "name_ar": "الأوفيس والمالية",
        "description": "Excel, PDF, DOCX, financial auditing & Windows ops skills",
        "description_ar": "مهارات إكسل وPDF والمراجعة المالية وأدوات ويندوز",
        "categories": {"office_finance", "windows_ops"},
        "budget_ratio": 0.80,
    },
    {
        "id": "starter-ai-automation",
        "name": "AI & Automation",
        "name_ar": "الذكاء الاصطناعي والأتمتة",
        "description": "AI agents, LLMs, Obsidian, research & SaaS automation skills",
        "description_ar": "مهارات الوكلاء الذكيين والبحث والأتمتة",
        "categories": {"ai_agents", "automation_saas"},
        "budget_ratio": 0.80,
    },
    {
        "id": "starter-minimal",
        "name": "Minimal Lightweight",
        "name_ar": "وضع خفيف (أقل توكنات)",
        "description": "Keep only the lightest essential skills under 35% of budget",
        "description_ar": "الإبقاء على أخف المهارات الأساسية تحت 35% من الميزانية",
        "categories": {"testing_quality", "windows_ops", "general"},
        "budget_ratio": 0.35,
        "sort_lightest": True,
    },
    {
        "id": "starter-clean-slate",
        "name": "Clean Slate (Archive All)",
        "name_ar": "بداية نظيفة (أرشفة الكل)",
        "description": "Safely archive all active skills to start from 0 tokens",
        "description_ar": "أرشفة جميع المهارات المفعّلة بأمان للبدء من 0 توكن",
        "categories": set(),
        "budget_ratio": 0.0,
    },
]


def _select_starter_skills(
    starter: Dict[str, Any],
    all_skills: List[Dict[str, Any]],
    budget: int,
) -> Tuple[List[Dict[str, str]], int]:
    categories: Set[str] = starter["categories"]
    if not categories:
        return [], 0

    cap = max(1000, int(budget * float(starter.get("budget_ratio", 0.8))))
    candidates = [
        s
        for s in all_skills
        if not s["readonly"] and s["category"] in categories
    ]
    if starter.get("sort_lightest"):
        candidates.sort(key=lambda s: (s["tokens"], s["name"].lower()))
    else:
        candidates.sort(key=lambda s: (0 if s["status"] == "active" else 1, s["tokens"], s["name"].lower()))

    selected: List[Dict[str, str]] = []
    seen_names: Set[str] = set()
    used_tokens = 0
    for s in candidates:
        name_key = s["name"].lower()
        if name_key in seen_names:
            continue
        if used_tokens + s["tokens"] > cap and selected:
            continue
        seen_names.add(name_key)
        selected.append({"source_id": s["source_id"], "folder": s["folder"]})
        used_tokens += int(s["tokens"])
    return selected, used_tokens


class ProfileStore:
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = data_dir or get_app_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "profiles.json"

    def list_profiles(
        self,
        all_skills: Optional[List[Dict[str, Any]]] = None,
        budget: int = DEFAULT_BUDGET,
    ) -> List[Dict[str, Any]]:
        user_profiles: List[Dict[str, Any]] = []
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    for p in data:
                        p_copy = dict(p)
                        p_copy["builtin"] = False
                        user_profiles.append(p_copy)
            except (OSError, json.JSONDecodeError):
                pass

        if all_skills is None:
            return user_profiles

        starters: List[Dict[str, Any]] = []
        for sdef in STARTER_DEFS:
            items, est_tokens = _select_starter_skills(sdef, all_skills, budget)
            starters.append(
                {
                    "id": sdef["id"],
                    "name": sdef["name"],
                    "name_ar": sdef["name_ar"],
                    "description": sdef["description"],
                    "description_ar": sdef["description_ar"],
                    "skills": items,
                    "skill_count": len(items),
                    "estimated_tokens": est_tokens,
                    "updated_at": "Built-in",
                    "builtin": True,
                }
            )
        return user_profiles + starters

    def _save_all(self, profiles: List[Dict[str, Any]]) -> None:
        clean = [{k: v for k, v in p.items() if k != "builtin"} for p in profiles if not p.get("builtin")]
        self.path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")

    def save_current_as_profile(
        self,
        name: str,
        sources: List[SkillSource],
        description: str = "",
    ) -> Dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Profile name is required")
        profile_id = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF_-]+", "-", clean_name.lower()).strip("-") or "profile"
        if profile_id.startswith("starter-"):
            profile_id = f"user-{profile_id}"

        skills = scan_sources(sources)
        active_items = [
            {"source_id": s["source_id"], "folder": s["folder"]}
            for s in skills
            if s["status"] == "active" and not s["readonly"]
        ]
        total_tokens = sum(s["tokens"] for s in skills if s["status"] == "active")

        profile = {
            "id": profile_id,
            "name": clean_name,
            "description": description.strip(),
            "skills": active_items,
            "skill_count": len(active_items),
            "estimated_tokens": total_tokens,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "builtin": False,
        }

        profiles = [p for p in self.list_profiles() if p.get("id") != profile_id]
        profiles.insert(0, profile)
        self._save_all(profiles)
        return profile

    def delete_profile(self, profile_id: str) -> bool:
        if any(s["id"] == profile_id for s in STARTER_DEFS):
            raise ValueError("Built-in starter profiles cannot be deleted.")
        profiles = self.list_profiles()
        new_profiles = [p for p in profiles if p.get("id") != profile_id]
        if len(new_profiles) == len(profiles):
            return False
        self._save_all(new_profiles)
        return True

    def apply_profile(
        self,
        profile_id: str,
        sources: List[SkillSource],
        budget: int = DEFAULT_BUDGET,
    ) -> Dict[str, Any]:
        current_skills = scan_sources(sources)
        profiles = self.list_profiles(all_skills=current_skills, budget=budget)
        target = next((p for p in profiles if p.get("id") == profile_id), None)
        if not target:
            raise KeyError(f"Profile not found: {profile_id}")

        wanted = {(item["source_id"], item["folder"]) for item in target.get("skills", [])}

        activated = 0
        archived = 0
        errors: List[str] = []

        for s in current_skills:
            if s["readonly"]:
                continue
            key = (s["source_id"], s["folder"])
            if key in wanted and s["status"] == "archived":
                try:
                    move_skill(sources, s["source_id"], s["folder"], "active")
                    activated += 1
                except Exception as exc:
                    errors.append(str(exc))
            elif key not in wanted and s["status"] == "active":
                try:
                    move_skill(sources, s["source_id"], s["folder"], "archived")
                    archived += 1
                except Exception as exc:
                    errors.append(str(exc))

        return {
            "profile": target["name"],
            "activated": activated,
            "archived": archived,
            "errors": errors,
        }
