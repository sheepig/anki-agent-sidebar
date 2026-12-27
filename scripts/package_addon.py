#!/usr/bin/env python3
"""Validate manifest/config and build a reproducible .ankiaddon archive."""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ADDON_SRC = REPO_ROOT / "src" / "anki_agent_sidebar"
DEFAULT_OUT = REPO_ROOT / "dist" / "anki_agent_sidebar.ankiaddon"

EXCLUDED_DIRS = {"__pycache__", "user_files", ".pytest_cache", ".mypy_cache"}
EXCLUDED_FILES = {"meta.json", ".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def validate_addon_dir(addon_dir: Path) -> dict[str, object]:
    manifest_path = addon_dir / "manifest.json"
    config_path = addon_dir / "config.json"
    init_path = addon_dir / "__init__.py"

    for required in (manifest_path, config_path, init_path):
        if not required.is_file():
            raise ValueError(f"Missing required add-on file: {required}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json must contain a JSON object")
    for key in ("package", "name"):
        if not manifest.get(key):
            raise ValueError(f"manifest.json missing required key: {key}")

    min_ver = manifest.get("min_point_version")
    if min_ver is not None and (not isinstance(min_ver, int) or min_ver < 231000):
        raise ValueError("manifest.json min_point_version must be an int >= 231000 (YYMMDD)")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("config.json must contain a JSON object")

    return manifest


def iter_package_files(addon_dir: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(addon_dir.rglob("*")):
        rel_parts = path.relative_to(addon_dir).parts
        if any(part in EXCLUDED_DIRS for part in rel_parts):
            continue
        if path.is_dir():
            continue
        if path.name in EXCLUDED_FILES or path.suffix in EXCLUDED_SUFFIXES:
            continue
        files.append(path)
    return files


def build_ankiaddon(addon_dir: Path, output_path: Path) -> Path:
    validate_addon_dir(addon_dir)
    files = iter_package_files(addon_dir)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in files:
            arcname = file_path.relative_to(addon_dir).as_posix()
            zf.write(file_path, arcname)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and build .ankiaddon package.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check-only", action="store_true", help="Validate metadata without writing archive.")
    args = parser.parse_args()

    manifest = validate_addon_dir(ADDON_SRC)
    if args.check_only:
        print(f"OK: {manifest['package']} ({manifest.get('human_version', 'dev')})")
        return 0

    built = build_ankiaddon(ADDON_SRC, args.output)
    print(f"Built {built}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
