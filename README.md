<div align="center">

# SkillDeck

**Open-source, cross-platform desktop manager for AI coding agent skills (`SKILL.md`) and token budgets.**

*مدير سطح مكتب مفتوح المصدر لمهارات وكلاء الذكاء الاصطناعي (`SKILL.md`) وميزانية التوكنات.*

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![Languages: EN / AR](https://img.shields.io/badge/Languages-English%20%7C%20%D8%A7%D9%84%D8%B9%D8%B1%D8%A8%D9%8A%D8%A9-22c55e.svg)](#العربية)

[English](#english) • [العربية](#العربية) • [Roadmap](ROADMAP.md) • [Contributing](CONTRIBUTING.md)

</div>

---

<a id="english"></a>
## Why SkillDeck?

Modern AI coding agents (**Antigravity, Claude Code, Codex, Cursor**, and any agent supporting the standard `SKILL.md` specification) load active skill descriptions into the system prompt. Once you install hundreds of skills, your prompt budget overflows and critical skills get silently dropped.

**SkillDeck** solves this with a fast, zero-Node.js desktop app that lets you inspect, budget, archive, import, deduplicate, and switch skill profiles in seconds — **without ever deleting your files**.

## Features

- **Live Token Budget Meter:** Tracks estimated prompt tokens against a customizable ceiling (default: `20,000` tokens) with safe/warning/danger indicators.
- **Safe Enable / Archive:** Moves skill folders cleanly between `skills/` and `skills_archive/` — never deletes files. Supports bulk enable/archive.
- **Automatic Multi-Agent Discovery + Custom Sources:** Auto-discovers `~/.agents/skills`, `~/.gemini/config/skills`, `~/.gemini/antigravity/skills`, `~/.claude/skills`, and `~/.cursor/skills`, plus lets you add/remove project-scoped custom directories directly from the UI.
- **Skill Importer with Safety Audit:** Import skills from a local folder, `.zip` archive (file upload or path), or GitHub repository URL. Automatically validates `SKILL.md`, blocks Zip-Slip attacks, and flags suspicious shell commands (`curl | sh`, encoded PowerShell, destructive commands, credential access, executables).
- **Rich Markdown Inspector:** Renders `SKILL.md` cleanly (headings, tables, lists, fenced code blocks, safe links) with a Rendered/Raw toggle, bundled files list, "Open Folder", and copyable usage examples.
- **Duplicate Resolver:** Detects skills active across multiple sources and lets you keep one copy while safely archiving redundant copies to reclaim tokens.
- **Profiles & Built-in Starter Presets:** Save your own skill setups or switch with built-in starter presets (*Full-Stack Web Dev, Office & Finance, AI & Automation, Minimal Lightweight, Clean Slate*).
- **Bilingual & Themed:** Native **Arabic (RTL)** and **English (LTR)** with **Dark** and **Light** themes.

## Screenshots

### Arabic (RTL) — Dark Theme
![SkillDeck Arabic Dark Theme](docs/screenshots/skilldeck-ar-dark.png)

### English (LTR) — Light Theme
![SkillDeck English Light Theme](docs/screenshots/skilldeck-en-light.png)

### Skill Inspector — Rich Markdown Preview & Usage Examples
![SkillDeck Skill Inspector](docs/screenshots/skilldeck-inspector.png)

## Quick Start

### 1. Run from source

```bash
git clone https://github.com/yasser-forge/skilldeck.git
cd skilldeck
pip install -r requirements.txt
python run.py
```

To open in your default browser instead of a native PyWebView desktop window:

```bash
python run.py --web
```

On Windows, you can also double-click `SkillDeck.bat`.

### 2. Install as a CLI package (optional)

```bash
pip install -e .
skilldeck
```

### 3. Build a standalone executable (optional)

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name SkillDeck --add-data "app/web;app/web" run.py
```

*(On macOS/Linux, replace `;` with `:` in `--add-data "app/web:app/web"`.)*

## Running Tests

```bash
pytest
```

## Architecture

- **Backend:** Python 3.10+, FastAPI, PyYAML, PyWebView
- **Frontend:** Vanilla ES Modules (`app/web/`), zero build step, zero Node.js runtime requirement
- **User Data:** Stored locally in `~/.skilldeck/` (`config.json`, `profiles.json`)

---

<a id="العربية"></a>
## ما هو SkillDeck؟

عند تثبيت عشرات أو مئات المهارات (`SKILL.md`) في وكلاء البرمجة بالذكاء الاصطناعي (**Antigravity، Claude Code، Codex، Cursor**)، يتضخم استهلاك التوكنات في بداية المحادثة ويبدأ الوكيل باستبعاد مهارات مهمة تلقائياً.

**SkillDeck** هو تطبيق سطح مكتب مفتوح المصدر وخفيف (يعمل بـ Python فقط دون الحاجة لـ Node.js) يتيح لك إدارة مهاراتك ومراقبة ميزانية التوكنات وتنظيمها بسهولة وأمان **دون حذف أي ملفات**.

### أبرز المزايا

- **عداد مباشر لميزانية التوكنات** مع شريط تقدم ملون وسقف قابل للتخصيص (الافتراضي `20,000` توكن).
- **تفعيل وأرشفة آمنة** بنقل المجلدات بين `skills/` و`skills_archive/` مع دعم التفعيل والأرشفة الجماعية.
- **استيراد المهارات مع فحص الأمان** من مجلد محلي أو ملف `.zip` أو رابط GitHub، مع التحقق من `SKILL.md` والتنبيه عند وجود أوامر مشبوهة.
- **إدارة المصادر المخصصة** لإضافة مجلدات مهارات خاصة بالمشاريع (مثل `.agents/skills`) أو إزالتها من الواجهة مباشرة.
- **عارض Markdown منسّق** داخل نافذة تفاصيل المهارة مع إمكانية التبديل بين العرض المنسّق والنص الخام ونسخ أمثلة الاستخدام.
- **حل التكرارات بضغطة زر** لكشف المهارات المفعّلة في أكثر من مصدر وأرشفة النسخ الزائدة لتوفير التوكنات.
- **أوضاع العمل (Profiles) + أوضاع جاهزة** للتبديل الفوري بين مجموعات المهارات حسب نوع المشروع.
- **واجهة ثنائية اللغة** عربية (`RTL`) وإنجليزية (`LTR`) مع الوضع الداكن والفاتح.

### التشغيل السريع

```bash
pip install -r requirements.txt
python run.py
```

أو للتشغيل عبر المتصفح:

```bash
python run.py --web
```

---

## License

Licensed under the **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)**. See [LICENSE](LICENSE) for details.

> **Dedication (الوقف والاحتساب):** This project is offered in the spirit of *Waqf* (a perpetual charitable endowment for the benefit of the developer community). Legally, it is governed solely by `GPL-3.0-or-later` with no additional restrictions.
>
> *يُحتسب هذا العمل وقفاً لله تعالى وصدقةً جارية لنفع المطورين والمنتفعين به؛ ويخضع قانونياً بالكامل لرخصة `GPL-3.0-or-later` دون أي قيود إضافية.*
