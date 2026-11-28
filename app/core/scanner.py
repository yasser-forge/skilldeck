"""Fast skill directory scanner, frontmatter parser, categorizer, and detail reader."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from app.config import SkillSource
from app.core.tokenizer import estimate_skill_prompt_tokens

FRONTMATTER_RE = re.compile(r"^---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", re.DOTALL)

CATEGORY_RULES: List[Tuple[str, re.Pattern[str]]] = [
    ("office_finance", re.compile(r"(excel|xlsx|docx|pdf|pptx|financial|accounting|audit|invoice|erp|pos|business|legal|contract|trading|crypto|stripe|billing)", re.I)),
    ("windows_ops", re.compile(r"(powershell|windows|shell|bash|linux|tmux|cli|terminal|docker|k8s|kubernetes|terraform|devops|aws|azure|gcp|cloud|vercel|cloudflare|github|git-)", re.I)),
    ("ai_agents", re.compile(r"(^ai-|agent|llm|claude|gemini|openai|mcp|rag|prompt|hugging|langchain|langgraph|ml-|data-scien|research|obsidian|defuddle|knap|canvas|improve-system)", re.I)),
    ("frontend_ui", re.compile(r"(react|next|vue|angular|svelte|tailwind|shadcn|ui-|ux-|frontend|web-|design|css|html|threejs|figma|stageshow|motion|a11y)", re.I)),
    ("backend_db", re.compile(r"(python|fastapi|django|flask|node|typescript|javascript|java-|rust|golang|^go-|sql|postgres|sqlite|database|prisma|graphql|api-|backend|microservices)", re.I)),
    ("mobile_desktop", re.compile(r"(flutter|dart|android|ios|swift|expo|react-native|mobile|electron|desktop)", re.I)),
    ("testing_quality", re.compile(r"(test|tdd|debug|review|refactor|verification|plan|spec|architect|clean-code|playwright|webapp-testing|lint|performance)", re.I)),
    ("security", re.compile(r"(security|pentest|vuln|hack|reverse-engineer|forensics|auth|oauth|compliance|skill-audit|red-team|burp|malware)", re.I)),
    ("marketing_growth", re.compile(r"(seo|marketing|copywrit|sales|growth|social|linkedin|youtube|email|newsletter|pricing|analytics|cro|funnel|lead)", re.I)),
    ("automation_saas", re.compile(r"(-automation$|^n8n|zapier|apify|scrape|slack|discord|notion|jira|odoo|shopify|wordpress|hubspot|airtable)", re.I)),
]


def categorize_skill(name: str, description: str) -> str:
    haystack = f"{name} {description[:180]}"
    for cat_id, pattern in CATEGORY_RULES:
        if pattern.search(haystack):
            return cat_id
    return "general"


def parse_frontmatter_fast(skill_md: Path) -> Tuple[str, str]:
    """Read only the first 4KB of SKILL.md to extract YAML name & description quickly."""
    try:
        with skill_md.open("r", encoding="utf-8", errors="replace") as f:
            head = f.read(4096)
    except OSError:
        return "", ""

    match = FRONTMATTER_RE.match(head)
    if match:
        raw_yaml = match.group(1)
        try:
            data = yaml.safe_load(raw_yaml)
            if isinstance(data, dict):
                name = str(data.get("name") or "").strip()
                desc = str(data.get("description") or "").strip()
                if name or desc:
                    return name, desc
        except yaml.YAMLError:
            # Lightweight fallback for unquoted colons in YAML descriptions
            name_m = re.search(r"^name:\s*(.+)$", raw_yaml, re.M)
            desc_m = re.search(r"^description:\s*(.+)$", raw_yaml, re.M)
            name = name_m.group(1).strip().strip("\"'") if name_m else ""
            desc = desc_m.group(1).strip().strip("\"'") if desc_m else ""
            return name, desc

    # Fallback: extract first heading or non-empty line
    for line in head.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("---"):
            return "", stripped.lstrip("# ").strip()[:240]
    return "", ""


def extract_usage_examples(name: str, description: str, content: str) -> List[str]:
    """Extract practical usage examples from SKILL.md or synthesize helpful starter prompts."""
    examples: List[str] = []

    # 1. Look for fenced blocks or bullet items under Example / Usage / When to use headings
    section_re = re.compile(
        r"^#{1,3}\s+(?:Examples?|Usage|Quick\s*Start|When\s+to\s+Use|Prompts?)\b[^\n]*\n(.*?)(?=^#{1,3}\s+|\Z)",
        re.I | re.M | re.S,
    )
    for m in section_re.finditer(content):
        block = m.group(1).strip()
        # Extract code blocks or bullet lines
        code_blocks = re.findall(r"```(?:\w+)?\r?\n(.*?)```", block, re.S)
        for cb in code_blocks[:2]:
            snippet = cb.strip()
            if snippet and len(snippet) <= 400:
                examples.append(snippet)
        if not examples:
            bullets = [
                line.lstrip("-*• ").strip()
                for line in block.splitlines()
                if re.match(r"^\s*[-*•]\s+\S+", line)
            ]
            for b in bullets[:3]:
                if len(b) >= 12:
                    examples.append(b[:260])
        if len(examples) >= 3:
            break

    # 2. Always include a ready-to-paste prompt example
    short_desc = (description.split(".")[0].strip() if description else f"tasks related to {name}")[:140]
    starter_prompt = f"Use the `{name}` skill to help me with: {short_desc}"
    if starter_prompt not in examples:
        examples.insert(0, starter_prompt)

    return examples[:4]


def scan_sources(sources: List[SkillSource]) -> List[Dict[str, Any]]:
    """Scan all configured active and archived skill directories."""
    skills: List[Dict[str, Any]] = []
    active_name_sources: Dict[str, List[str]] = defaultdict(list)

    for src in sources:
        dirs_to_scan = [
            ("active", Path(src.active_dir)),
            ("archived", Path(src.archive_dir)),
        ]
        for status, root in dirs_to_scan:
            if not root.exists() or not root.is_dir():
                continue
            try:
                entries = list(root.iterdir())
            except OSError:
                continue

            for entry in entries:
                if not entry.is_dir() or entry.name.startswith("."):
                    continue
                skill_md = entry / "SKILL.md"
                has_skill_md = skill_md.is_file()
                name, desc = parse_frontmatter_fast(skill_md) if has_skill_md else ("", "")
                display_name = name or entry.name
                tokens = estimate_skill_prompt_tokens(
                    display_name,
                    str(skill_md if has_skill_md else entry),
                    desc,
                )
                try:
                    mtime = datetime.fromtimestamp(entry.stat().st_mtime).strftime("%Y-%m-%d")
                except OSError:
                    mtime = ""

                skill_obj: Dict[str, Any] = {
                    "id": f"{src.id}:{status}:{entry.name}",
                    "folder": entry.name,
                    "name": display_name,
                    "description": desc,
                    "source_id": src.id,
                    "source_label": src.label,
                    "readonly": src.readonly,
                    "status": status,
                    "path": str(entry),
                    "skill_md_path": str(skill_md) if has_skill_md else "",
                    "has_skill_md": has_skill_md,
                    "tokens": tokens,
                    "category": categorize_skill(display_name, desc),
                    "modified_at": mtime,
                    "is_duplicate": False,
                    "duplicate_sources": [],
                }
                skills.append(skill_obj)
                if status == "active":
                    active_name_sources[display_name.lower()].append(src.id)

    # Mark duplicates across active sources
    for s in skills:
        if s["status"] == "active":
            dup_list = active_name_sources.get(s["name"].lower(), [])
            if len(dup_list) > 1:
                s["is_duplicate"] = True
                s["duplicate_sources"] = sorted(set(dup_list))

    skills.sort(key=lambda x: (0 if x["status"] == "active" else 1, -x["tokens"], x["name"].lower()))
    return skills


def read_skill_detail(skill: Dict[str, Any]) -> Dict[str, Any]:
    """Load full SKILL.md content, supporting files, and usage examples for one skill."""
    detail = dict(skill)
    skill_dir = Path(skill["path"])
    skill_md = Path(skill["skill_md_path"]) if skill["skill_md_path"] else skill_dir / "SKILL.md"

    content = ""
    if skill_md.is_file():
        try:
            content = skill_md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            content = ""

    # Strip frontmatter for clean body preview
    body = FRONTMATTER_RE.sub("", content, count=1).strip() if content else ""
    extra_files: List[str] = []
    if skill_dir.is_dir():
        try:
            for item in sorted(skill_dir.iterdir(), key=lambda p: p.name.lower()):
                if item.name != "SKILL.md":
                    extra_files.append(item.name + ("/" if item.is_dir() else ""))
        except OSError:
            pass

    detail["content"] = body[:25_000]
    detail["examples"] = extract_usage_examples(skill["name"], skill["description"], body)
    detail["files"] = extra_files[:30]
    return detail
