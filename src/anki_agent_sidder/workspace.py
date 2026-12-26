"""Project workspace binding (default per-deck, user-overridable) and AGENTS.md layering."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .config import USER_FILES_DIR, WorkspaceBindingConfig


def sanitize_deck_slug(deck_name: str) -> str:
    """Convert an Anki deck name (e.g. 'Japanese::Core 2k') to a safe directory slug."""
    cleaned = deck_name.strip().replace("::", "__")
    cleaned = re.sub(r"[^\w\-.]+", "_", cleaned, flags=re.UNICODE).strip("._")
    return cleaned or "default_deck"


def iter_deck_hierarchy(deck_name: str) -> list[str]:
    """Return deck hierarchy from most specific to top-level parent."""
    parts = [part.strip() for part in deck_name.split("::") if part.strip()]
    if not parts:
        return []
    return ["::".join(parts[:i]) for i in range(len(parts), 0, -1)]


@dataclass(slots=True)
class ResolvedWorkspace:
    deck_name: str
    project_dir: Path
    source: str  # "explicit_binding" | "inherited_binding" | "deck_default" | "single_project" | "fallback"
    is_managed: bool
    global_agents_md_path: Path
    global_agents_md: str = ""
    project_agents_md_path: Path | None = None
    project_agents_md: str = ""


def resolve_global_agents_md_path(
    cfg: WorkspaceBindingConfig,
    *,
    user_files_dir: Path = USER_FILES_DIR,
) -> Path:
    if cfg.global_agents_md_path:
        return Path(cfg.global_agents_md_path).expanduser()
    return user_files_dir / "AGENTS.md"


def resolve_projects_root(
    cfg: WorkspaceBindingConfig,
    *,
    user_files_dir: Path = USER_FILES_DIR,
) -> Path:
    if cfg.default_projects_root:
        return Path(cfg.default_projects_root).expanduser()
    return user_files_dir / "projects"


def resolve_workspace_for_deck(
    deck_name: str,
    cfg: WorkspaceBindingConfig,
    *,
    user_files_dir: Path = USER_FILES_DIR,
    ensure_dir: bool = False,
) -> ResolvedWorkspace:
    """Resolve the bound project directory and AGENTS.md contents for a deck."""
    projects_root = resolve_projects_root(cfg, user_files_dir=user_files_dir)
    global_md_path = resolve_global_agents_md_path(cfg, user_files_dir=user_files_dir)

    project_dir: Path | None = None
    source = "fallback"
    is_managed = False

    if cfg.binding_strategy == "single_project":
        project_dir = projects_root
        source = "single_project"
        is_managed = not bool(cfg.default_projects_root)
    else:
        candidates = iter_deck_hierarchy(deck_name) if cfg.inherit_parent_deck_binding else ([deck_name] if deck_name else [])
        for idx, candidate in enumerate(candidates):
            mapped = cfg.deck_bindings.get(candidate)
            if mapped:
                project_dir = Path(mapped).expanduser()
                source = "explicit_binding" if idx == 0 else "inherited_binding"
                is_managed = False
                break

        if project_dir is None:
            if cfg.binding_strategy == "per_deck":
                project_dir = projects_root / sanitize_deck_slug(deck_name or "default")
                source = "deck_default"
                is_managed = True
            else:
                project_dir = projects_root
                source = "fallback"
                is_managed = True

    if ensure_dir and cfg.auto_create_deck_dir and is_managed:
        project_dir.mkdir(parents=True, exist_ok=True)

    global_md = _read_text_if_exists(global_md_path)
    project_md_path = project_dir / "AGENTS.md"
    project_md = _read_text_if_exists(project_md_path) if cfg.load_project_agents_md else ""

    return ResolvedWorkspace(
        deck_name=deck_name,
        project_dir=project_dir,
        source=source,
        is_managed=is_managed,
        global_agents_md_path=global_md_path,
        global_agents_md=global_md,
        project_agents_md_path=project_md_path if project_md else None,
        project_agents_md=project_md,
    )


def _read_text_if_exists(path: Path) -> str:
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return ""
