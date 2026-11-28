# SkillDeck Roadmap & Project Context

> **Vision:** An open-source, cross-platform desktop manager for AI coding agent skills (`SKILL.md`) and token budgets — built to solve skill bloat and context budget overflows across Antigravity, Codex, Claude Code, Cursor, and any standard `SKILL.md`-based agent.
>
> **License:** GNU General Public License v3.0 or later (`GPL-3.0-or-later`)
> **Languages:** Arabic (RTL) & English (LTR)
> **Stack:** Python 3.12 + FastAPI + PyWebView + Vanilla ES Modules (zero Node.js runtime requirement)

---

## Completed — Phase 1 (MVP)

- [x] Cross-platform automatic discovery of standard skill directories (`~/.agents/skills`, `~/.gemini/config/skills`, `~/.gemini/antigravity/skills`, `~/.claude/skills`, `~/.cursor/skills`) with zero hardcoded user paths.
- [x] Fast skill scanner & YAML frontmatter parser (`app/core/scanner.py`) with in-memory caching (scans ~1,850 skills in ~2s).
- [x] Prompt token budget estimator (`app/core/tokenizer.py`) with live progress bar and customizable ceiling (default: `20,000` tokens).
- [x] Safe Enable / Archive operations (`app/core/manager.py`) moving folders between `skills/` and `skills_archive/` without ever deleting files, plus bulk enable/archive and duplicate detection.
- [x] Skill Inspector drawer with `SKILL.md` preview, bundled files list, "Open Folder", and copyable usage examples.
- [x] Built-in New Skill creator generating standard `SKILL.md` folders.
- [x] Profiles / Presets (`app/core/profiles.py`) to save and switch active skill sets in one click.
- [x] Bilingual UI (`AR` RTL / `EN` LTR) with Dark & Light themes.
- [x] Automated `pytest` suite (`tests/test_skilldeck.py` — 5/5 passing) and Windows launcher (`SkillDeck.bat`).

---

## Completed — Phase 2 (Polish & GitHub Open-Source Release)

- [x] **Import Skills:** Import a skill from a local folder, `.zip` archive, or GitHub repository URL with a safety audit (`app/core/importer.py`: verifies valid `SKILL.md`, blocks Zip-Slip, and flags suspicious shell commands/binaries).
- [x] **Custom Source Folders UI:** Add/remove custom skill directories (including project-scoped `.agents/skills`) directly from the UI (`POST /api/sources`, `DELETE /api/sources/{id}`).
- [x] **Rich Markdown Rendering:** Render `SKILL.md` cleanly in the Inspector drawer (`app/web/markdown.js`: headings, tables, lists, fenced code blocks, safe links) with a Rendered/Raw toggle.
- [x] **Built-in Starter Profiles & Duplicate Resolver:** 5 built-in starter presets + one-click Duplicate Resolver (`GET /api/duplicates`, `POST /api/duplicates/resolve`) showing recoverable tokens.
- [x] **GitHub Release Preparation:**
  - [x] Bilingual `README.md` (English + Arabic).
  - [x] `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, and GitHub Issue/PR templates (`.github/`).
  - [x] Packaging via `pyproject.toml` + PyInstaller standalone build instructions.
  - [x] Local Git repository initialized with clean commit under `GPL-3.0-or-later` (ready to push to GitHub remote).

---

## ملخص سريع للمحادثات القادمة (Quick Context — Arabic)

- المشروع يهدف لحل مشكلة تضخم استهلاك التوكنات عند وجود مئات أو آلاف المهارات (`Skills`) واستبعاد المهارات المهمة تلقائياً.
- صُمّم منذ البداية ليكون **مفتوح المصدر على GitHub** تحت رخصة **GNU GPLv3**، ويدعم العربية (`RTL`) والإنجليزية (`LTR`)، ويعمل على Windows/macOS/Linux بـ Python فقط دون تعقيد.
- المرحلة الأولى (MVP) مكتملة ومختبرة؛ الخطوة التالية هي تنفيذ **المرحلة 2** ثم تهيئة المستودع ونشره على GitHub.
