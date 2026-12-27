#!/usr/bin/env python3
"""Validate Anki Agent Sidebar mode JSON files against the add-on's StudyMode schema."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

VALID_OUTPUT_FORMATS = {"markdown", "quiz_card", "note_patch", "freeform"}
VALID_TOOLS = {
    "get_current_card",
    "search_notes",
    "propose_note_patch",
    "propose_new_card",
    "add_tags",
}


def sanitize_mode_id(mode_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_\-]+", "_", mode_id.strip()).strip("_-")


def check_template_braces(text: str, field_label: str, warnings: list[str]) -> None:
    if text.count("{{") != text.count("}}"):
        warnings.append(f"{field_label}: unbalanced '{{{{' / '}}}}' template braces")
    elif re.search(r"\{\{\s*\}\}", text):
        warnings.append(f"{field_label}: contains empty '{{{{}}}}' placeholder")


def validate_mode_file(path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not path.is_file():
        return ([f"File not found: {path}"], [])

    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return ([f"Invalid JSON: {exc}"], [])

    if not isinstance(raw, dict):
        return (["Top-level JSON value must be an object"], [])

    mode_id = str(raw.get("id", "")).strip()
    if not mode_id:
        errors.append("Missing required non-empty string field 'id'")
    else:
        safe_id = sanitize_mode_id(mode_id)
        if not safe_id or safe_id != mode_id:
            errors.append(
                f"Invalid 'id' {mode_id!r}: use only ASCII letters, digits, '_' and '-' (e.g. {safe_id!r})"
            )
        elif path.stem != mode_id:
            warnings.append(f"Filename '{path.name}' does not match id '{mode_id}.json'")

    if not isinstance(raw.get("name"), str) or not raw["name"].strip():
        errors.append("Missing required non-empty string field 'name'")

    output_format = raw.get("output_format")
    if output_format is not None and output_format not in VALID_OUTPUT_FORMATS:
        errors.append(
            f"Invalid 'output_format': {output_format!r} (expected one of {sorted(VALID_OUTPUT_FORMATS)})"
        )

    allowed_tools = raw.get("allowed_tools")
    if allowed_tools is not None:
        if not isinstance(allowed_tools, list) or not all(isinstance(t, str) for t in allowed_tools):
            errors.append("'allowed_tools' must be a list of strings")
        else:
            unknown_tools = [t for t in allowed_tools if t not in VALID_TOOLS]
            if unknown_tools:
                warnings.append(f"Unknown tool names in 'allowed_tools': {unknown_tools}")

    quick_actions = raw.get("quick_actions")
    if quick_actions is not None:
        if not isinstance(quick_actions, list):
            errors.append("'quick_actions' must be a list")
        else:
            for idx, item in enumerate(quick_actions):
                if isinstance(item, str):
                    if not item.strip():
                        errors.append(f"quick_actions[{idx}] is an empty string")
                    else:
                        check_template_braces(item, f"quick_actions[{idx}]", warnings)
                elif isinstance(item, dict):
                    label = str(item.get("label", "")).strip()
                    prompt = str(item.get("prompt", "")).strip()
                    if not label:
                        errors.append(f"quick_actions[{idx}] missing non-empty 'label'")
                    if prompt:
                        check_template_braces(prompt, f"quick_actions[{idx}].prompt", warnings)
                else:
                    errors.append(f"quick_actions[{idx}] must be an object or string")

    return (errors, warnings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate Anki Agent Sidebar user_files/modes/*.json files."
    )
    parser.add_argument("files", nargs="+", type=Path, help="Mode JSON file(s) to validate.")
    args = parser.parse_args(argv)

    has_error = False
    for file_path in args.files:
        errors, warnings = validate_mode_file(file_path)
        for warning in warnings:
            print(f"WARN  {file_path}: {warning}")
        for error in errors:
            print(f"ERROR {file_path}: {error}")
        if errors:
            has_error = True
        else:
            print(f"OK    {file_path}")

    return 1 if has_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
