"""Anki bridge: card context extraction, gui_hooks, and safe note mutations."""

from .context import CardContextSnapshot, render_card_template, strip_html
from .mutations import NoteFieldPatch, NotePatchProposal, build_patch_diff, extract_anki_patch_blocks

__all__ = [
    "CardContextSnapshot",
    "NoteFieldPatch",
    "NotePatchProposal",
    "build_patch_diff",
    "extract_anki_patch_blocks",
    "render_card_template",
    "strip_html",
]
