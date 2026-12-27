#!/usr/bin/env python3
"""Create or remove a symlink from this repo's add-on folder into Anki's addons21 directory."""

from __future__ import annotations

import argparse
import os
import platform
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ADDON_SRC = REPO_ROOT / "src" / "anki_agent_sidebar"
PACKAGE_NAME = "anki_agent_sidebar"


def default_addons21_dir() -> Path:
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "Anki2" / "addons21"
    if system == "Windows":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "Anki2" / "addons21"
        return Path.home() / "AppData" / "Roaming" / "Anki2" / "addons21"
    return Path.home() / ".local" / "share" / "Anki2" / "addons21"


def main() -> int:
    parser = argparse.ArgumentParser(description="Symlink anki_agent_sidebar into Anki addons21.")
    parser.add_argument("--addons-dir", type=Path, default=default_addons21_dir())
    parser.add_argument("--unlink", action="store_true", help="Remove existing symlink.")
    parser.add_argument("--dry-run", action="store_true", help="Print actions without changing disk.")
    args = parser.parse_args()

    target = args.addons_dir / PACKAGE_NAME

    if args.unlink:
        if target.is_symlink():
            print(f"Removing symlink: {target}")
            if not args.dry_run:
                target.unlink()
        else:
            print(f"No symlink found at: {target}")
        return 0

    if not ADDON_SRC.is_dir():
        raise SystemExit(f"Add-on source directory missing: {ADDON_SRC}")

    if target.exists() or target.is_symlink():
        if target.is_symlink() and target.resolve() == ADDON_SRC.resolve():
            print(f"Already linked: {target} -> {ADDON_SRC}")
            return 0
        raise SystemExit(f"Target already exists and is not this symlink: {target}")

    print(f"Linking: {target} -> {ADDON_SRC}")
    if not args.dry_run:
        args.addons_dir.mkdir(parents=True, exist_ok=True)
        target.symlink_to(ADDON_SRC, target_is_directory=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
