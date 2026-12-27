"""Pluggable study and quiz mode definitions."""

from .schema import BUILTIN_MODES, StudyMode, load_modes

__all__ = ["BUILTIN_MODES", "StudyMode", "load_modes"]
