"""Skill importer (local folder, .zip archive, GitHub URL) with safety auditing."""

from __future__ import annotations

import base64
import io
import re
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.config import SkillSource
from app.core.manager import _find_source, validate_folder_name
from app.core.scanner import FRONTMATTER_RE, parse_frontmatter_fast
from app.core.tokenizer import estimate_skill_prompt_tokens

MAX_ZIP_BYTES = 25 * 1024 * 1024  # 25 MB uncompressed cap
SCANNABLE_EXTS = {".md", ".txt", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd", ".py", ".js", ".ts", ".mjs", ".cjs"}
BINARY_SUSPECT_EXTS = {".exe", ".dll", ".msi", ".scr", ".com", ".vbs"}

SAFETY_RULES: List[Tuple[str, str, re.Pattern[str]]] = [
    (
        "high",
        "Remote script piped directly to shell (curl/wget | sh)",
        re.compile(r"(?:curl|wget)\s+[^\n|]{3,200}\|\s*(?:ba|z|da|k)?sh\b", re.I),
    ),
    (
        "high",
        "PowerShell Invoke-Expression (IEX) download/exec",
        re.compile(r"\b(?:iex|invoke-expression)\s*\(?\s*(?:irm|invoke-restmethod|invoke-webrequest|new-object\s+net\.webclient)", re.I),
    ),
    (
        "high",
        "Encoded PowerShell command (-EncodedCommand)",
        re.compile(r"powershell(?:\.exe)?\s+[^\n]{0,120}-e(?:nc(?:odedcommand)?)?\s+[A-Za-z0-9+/=]{20,}", re.I),
    ),
    (
        "high",
        "Base64 decode piped to shell execution",
        re.compile(r"base64\s+(?:-d|--decode)[^\n|]{0,80}\|\s*(?:ba|z)?sh\b", re.I),
    ),
    (
        "high",
        "Destructive recursive filesystem deletion",
        re.compile(r"(?:rm\s+-rf\s+[/~]|Remove-Item\s+[^\n]{0,80}-Recurse[^\n]{0,80}-Force|del\s+/f\s+/s\s+/q\s+[A-Za-z]:\\)", re.I),
    ),
    (
        "warning",
        "References sensitive credentials or SSH keys",
        re.compile(r"(?:~\/\.ssh|id_rsa|id_ed25519|AWS_SECRET_ACCESS_KEY|\.aws/credentials)", re.I),
    ),
    (
        "warning",
        "Dynamic code evaluation (eval / exec)",
        re.compile(r"\b(?:eval|exec)\s*\(\s*(?:atob|base64|decode|urllib|requests|fetch)", re.I),
    ),
]


def audit_skill_directory(skill_dir: Path) -> Dict[str, Any]:
    """Validate SKILL.md and scan files for suspicious shell/script patterns."""
    skill_md = skill_dir / "SKILL.md"
    has_skill_md = skill_md.is_file()
    findings: List[Dict[str, str]] = []
    files: List[str] = []

    if not has_skill_md:
        findings.append(
            {
                "severity": "high",
                "file": "SKILL.md",
                "rule": "Missing required SKILL.md file",
                "snippet": "",
            }
        )

    name = ""
    desc = ""
    has_frontmatter = False
    if has_skill_md:
        try:
            raw_head = skill_md.read_text(encoding="utf-8", errors="replace")[:4096]
            has_frontmatter = bool(FRONTMATTER_RE.match(raw_head))
        except OSError:
            pass
        name, desc = parse_frontmatter_fast(skill_md)
        if not has_frontmatter:
            findings.append(
                {
                    "severity": "warning",
                    "file": "SKILL.md",
                    "rule": "SKILL.md is missing YAML frontmatter (name / description)",
                    "snippet": "",
                }
            )

    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skill_dir).as_posix()
        files.append(rel)

        ext = path.suffix.lower()
        if ext in BINARY_SUSPECT_EXTS:
            findings.append(
                {
                    "severity": "high",
                    "file": rel,
                    "rule": f"Contains executable binary file ({ext})",
                    "snippet": rel,
                }
            )
            continue

        if ext in SCANNABLE_EXTS and path.stat().st_size <= 512 * 1024:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for severity, rule_desc, pattern in SAFETY_RULES:
                match = pattern.search(text)
                if match:
                    findings.append(
                        {
                            "severity": severity,
                            "file": rel,
                            "rule": rule_desc,
                            "snippet": match.group(0)[:140],
                        }
                    )

    display_name = name or skill_dir.name
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", display_name.strip().lower()).strip("-") or "imported-skill"
    try:
        slug = validate_folder_name(slug)
    except ValueError:
        slug = "imported-skill"

    tokens = estimate_skill_prompt_tokens(display_name, str(skill_md), desc)

    if any(f["severity"] == "high" for f in findings):
        risk_level = "high"
    elif any(f["severity"] == "warning" for f in findings):
        risk_level = "warning"
    else:
        risk_level = "safe"

    return {
        "valid": has_skill_md,
        "name": display_name,
        "folder_slug": slug,
        "description": desc,
        "tokens": tokens,
        "files": files[:40],
        "file_count": len(files),
        "risk_level": risk_level,
        "findings": findings,
    }


def _safe_extract_zip(zf: zipfile.ZipFile, dest: Path) -> None:
    """Extract a zip file safely while preventing Zip-Slip and zip bombs."""
    dest_resolved = dest.resolve()
    total_size = 0
    for info in zf.infolist():
        if info.is_dir():
            continue
        total_size += info.file_size
        if total_size > MAX_ZIP_BYTES:
            raise ValueError("Archive exceeds maximum allowed uncompressed size (25 MB).")
        target = (dest_resolved / info.filename).resolve()
        if dest_resolved not in target.parents and target != dest_resolved:
            raise ValueError(f"Unsafe path detected inside archive: {info.filename}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info, "r") as src_f, target.open("wb") as out_f:
            shutil.copyfileobj(src_f, out_f)


def _locate_skill_dir(root: Path, subpath: str = "") -> Path:
    """Locate the directory containing SKILL.md inside an extracted archive or folder."""
    search_root = root
    if subpath:
        clean_sub = subpath.strip("/\\")
        # GitHub archives wrap contents in a single top-level repo-branch/ folder
        children = [c for c in root.iterdir() if c.is_dir()]
        if len(children) == 1 and (children[0] / clean_sub).is_dir():
            search_root = children[0] / clean_sub
        elif (root / clean_sub).is_dir():
            search_root = root / clean_sub
        else:
            raise FileNotFoundError(f"Subpath '{clean_sub}' not found in repository archive.")

    if (search_root / "SKILL.md").is_file():
        return search_root

    # Unwrap single nested root directory (common in GitHub and user .zip exports)
    dirs = [c for c in search_root.iterdir() if c.is_dir() and not c.name.startswith(".")]
    if len(dirs) == 1 and (dirs[0] / "SKILL.md").is_file():
        return dirs[0]

    # Search shallowly (depth <= 2) for a single SKILL.md
    candidates = [p.parent for p in search_root.rglob("SKILL.md") if len(p.relative_to(search_root).parts) <= 3]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        rel_list = ", ".join(str(c.relative_to(search_root).as_posix()) for c in candidates[:5])
        raise ValueError(
            f"Multiple skills found ({len(candidates)}). Specify a subfolder URL (e.g. /tree/main/<folder>). Found: {rel_list}"
        )

    # Return unwrapped folder so audit reports missing SKILL.md cleanly
    return dirs[0] if len(dirs) == 1 else search_root


def parse_github_url(url: str) -> Tuple[str, str, Optional[str], str]:
    """Parse a GitHub repo or tree URL into (owner, repo, branch_or_None, subpath)."""
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or parsed.netloc.lower() not in ("github.com", "www.github.com"):
        raise ValueError("URL must be a valid https://github.com/owner/repo link.")

    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        raise ValueError("GitHub URL must include owner and repository name.")

    owner = parts[0]
    repo = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    branch: Optional[str] = None
    subpath = ""

    if len(parts) >= 4 and parts[2] in ("tree", "blob"):
        branch = parts[3]
        sub_parts = parts[4:]
        if parts[2] == "blob" and sub_parts and sub_parts[-1].lower() == "skill.md":
            sub_parts = sub_parts[:-1]
        subpath = "/".join(sub_parts)

    return owner, repo, branch, subpath


def _download_github_zip(url: str, dest: Path) -> Tuple[Path, str]:
    owner, repo, branch, subpath = parse_github_url(url)
    branches_to_try = [branch] if branch else ["main", "master"]
    last_err: Optional[Exception] = None

    for br in branches_to_try:
        zip_url = f"https://github.com/{owner}/{repo}/archive/refs/heads/{urllib.parse.quote(br)}.zip"
        req = urllib.request.Request(zip_url, headers={"User-Agent": "SkillDeck-Importer/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read(MAX_ZIP_BYTES + 1)
                if len(raw) > MAX_ZIP_BYTES:
                    raise ValueError("GitHub archive exceeds maximum allowed size (25 MB).")
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                _safe_extract_zip(zf, dest)
            return dest, subpath
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code == 404 and not branch:
                continue
            raise ValueError(f"Failed to download GitHub repository (HTTP {exc.code}).") from exc
        except urllib.error.URLError as exc:
            raise ValueError(f"Network error downloading from GitHub: {exc.reason}") from exc

    raise ValueError(f"Could not download repository branch from GitHub: {last_err}")


def import_skill(
    sources: List[SkillSource],
    source_id: str,
    import_type: str,
    location: str = "",
    zip_base64: str = "",
    activate: bool = True,
    dry_run: bool = True,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Inspect (dry_run=True) or import (dry_run=False) a skill from folder, zip, or GitHub."""
    src = _find_source(sources, source_id)

    with tempfile.TemporaryDirectory(prefix="skilldeck_import_") as tmp:
        tmp_path = Path(tmp)
        subpath = ""

        if import_type == "folder":
            folder_path = Path(location.strip()).expanduser().resolve()
            if not folder_path.exists() or not folder_path.is_dir():
                raise FileNotFoundError(f"Local folder not found: {folder_path}")
            skill_dir = _locate_skill_dir(folder_path)

        elif import_type == "zip":
            extract_dir = tmp_path / "unzipped"
            extract_dir.mkdir(parents=True, exist_ok=True)
            if zip_base64:
                try:
                    raw_bytes = base64.b64decode(zip_base64, validate=True)
                except Exception as exc:
                    raise ValueError("Invalid base64 zip payload.") from exc
                if len(raw_bytes) > MAX_ZIP_BYTES:
                    raise ValueError("Uploaded .zip exceeds maximum size (25 MB).")
                try:
                    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                        _safe_extract_zip(zf, extract_dir)
                except zipfile.BadZipFile as exc:
                    raise ValueError("Uploaded file is not a valid .zip archive.") from exc
            else:
                zip_path = Path(location.strip()).expanduser().resolve()
                if not zip_path.is_file():
                    raise FileNotFoundError(f"Zip file not found: {zip_path}")
                try:
                    with zipfile.ZipFile(zip_path) as zf:
                        _safe_extract_zip(zf, extract_dir)
                except zipfile.BadZipFile as exc:
                    raise ValueError("Selected file is not a valid .zip archive.") from exc
            skill_dir = _locate_skill_dir(extract_dir)

        elif import_type == "github":
            extract_dir = tmp_path / "github"
            extract_dir.mkdir(parents=True, exist_ok=True)
            _, subpath = _download_github_zip(location, extract_dir)
            skill_dir = _locate_skill_dir(extract_dir, subpath=subpath)

        else:
            raise ValueError("import_type must be 'folder', 'zip', or 'github'")

        audit = audit_skill_directory(skill_dir)
        slug = audit["folder_slug"]
        target_root = Path(src.active_dir if activate else src.archive_dir)
        dest_dir = target_root / slug
        already_exists = dest_dir.exists()

        result: Dict[str, Any] = {
            "dry_run": dry_run,
            "imported": False,
            "source_id": source_id,
            "status": "active" if activate else "archived",
            "already_exists": already_exists,
            "target_path": str(dest_dir),
            **audit,
        }

        if dry_run:
            return result

        if not audit["valid"]:
            raise ValueError("Cannot import: directory does not contain a valid SKILL.md.")

        if already_exists and not overwrite:
            raise FileExistsError(f"Skill '{slug}' already exists in {target_root}. Enable overwrite to replace it.")

        target_root.mkdir(parents=True, exist_ok=True)
        if already_exists and overwrite:
            shutil.rmtree(dest_dir)

        shutil.copytree(
            skill_dir,
            dest_dir,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".DS_Store", "node_modules"),
        )
        result["imported"] = True
        return result
