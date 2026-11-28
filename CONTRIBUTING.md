# Contributing to SkillDeck

Thank you for your interest in contributing to **SkillDeck**! Every bug report, feature suggestion, translation improvement, and pull request is welcome.

## Development Setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/yasser-forge/skilldeck.git
   cd skilldeck
   ```
2. Create a virtual environment (recommended) and install dependencies:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate

   pip install -e ".[dev]"
   ```
3. Run SkillDeck locally:
   ```bash
   python run.py --web
   ```
4. Run the test suite:
   ```bash
   pytest
   ```

## Guidelines

- **Zero Node.js runtime requirement:** Keep `app/web/` in clean Vanilla ES Modules + CSS without requiring npm/webpack to run the app.
- **Never delete user skills:** All archive/deduplication actions must safely move folders to `skills_archive/` rather than deleting them.
- **Bilingual UI:** Whenever adding UI labels or messages, add both `ar` (Arabic RTL) and `en` (English LTR) entries in `app/web/i18n.js`.
- **Tests:** Add or update automated tests in `tests/test_skilldeck.py` for any new backend logic or API endpoints. All tests must use isolated `tmp_path` fixtures and never touch the user's real home directory.

## Pull Request Checklist

- [ ] `pytest` passes cleanly with zero failures.
- [ ] Both Arabic (`RTL`) and English (`LTR`) UI strings are updated if UI changed.
- [ ] Both Dark and Light themes look clean and readable.
- [ ] Code follows the project's license (`GPL-3.0-or-later`).
