"""Study and quiz mode schema, built-in presets, and user_files loader."""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..i18n import get_builtin_mode_l10n


def sanitize_mode_id(mode_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]+", "_", mode_id.strip()).strip("_-")
    return cleaned


_AUTO_MODE_ID_RE = re.compile(r"^mode_(\d+)(?:_[0-9a-f]+)?$")


def generate_unique_mode_id(existing_ids: Iterable[str]) -> str:
    """Generate a monotonically incrementing, collision-resistant internal mode ID."""
    existing_set = set(existing_ids)
    max_seq = 0
    for mode_id in existing_set:
        match = _AUTO_MODE_ID_RE.match(mode_id)
        if match:
            max_seq = max(max_seq, int(match.group(1)))

    next_seq = max_seq + 1
    while True:
        candidate = f"mode_{next_seq:04d}_{secrets.token_hex(3)}"
        if candidate not in existing_set:
            return candidate
        next_seq += 1


@dataclass(slots=True)
class QuickAction:
    """A quick-action button with display label and optional {{field}} prompt template."""

    label: str
    prompt: str = ""

    def effective_prompt(self) -> str:
        return self.prompt if self.prompt.strip() else self.label

    def to_storage_dict(self) -> dict[str, str]:
        return {"label": self.label, "prompt": self.effective_prompt()}

    def to_ui_dict(self) -> dict[str, str]:
        return {"label": self.label, "prompt": self.effective_prompt()}


def parse_quick_actions(raw: Any) -> list[QuickAction]:
    """Normalize quick actions from list[QuickAction | dict | str] or newline text."""
    if raw is None:
        return []
    items: list[Any]
    if isinstance(raw, str):
        items = [line.strip() for line in raw.splitlines() if line.strip()]
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        return []

    result: list[QuickAction] = []
    for item in items:
        if isinstance(item, QuickAction):
            label = item.label.strip()
            prompt = item.prompt.strip() or label
            if label:
                result.append(QuickAction(label=label, prompt=prompt))
        elif isinstance(item, dict):
            label = str(item.get("label", item.get("name", ""))).strip()
            prompt = str(item.get("prompt", item.get("content", ""))).strip()
            if not label and prompt:
                label = prompt[:24]
            if label:
                result.append(QuickAction(label=label, prompt=prompt or label))
        else:
            text = str(item).strip()
            if text:
                result.append(QuickAction(label=text, prompt=text))
    return result


@dataclass(slots=True)
class StudyMode:
    id: str
    name: str
    description: str
    output_format: str  # "markdown" | "quiz_card" | "note_patch" | "freeform"
    allowed_tools: list[str] = field(default_factory=list)
    quick_actions: list[QuickAction] = field(default_factory=list)
    source: str = "builtin"

    def to_storage_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "output_format": self.output_format,
            "allowed_tools": list(self.allowed_tools),
            "quick_actions": [qa.to_storage_dict() for qa in parse_quick_actions(self.quick_actions)],
        }

    def to_ui_dict(self, *, lang: str | None = None) -> dict[str, Any]:
        name = self.name
        description = self.description
        quick_actions = parse_quick_actions(self.quick_actions)
        if lang and self.source == "builtin":
            l10n = get_builtin_mode_l10n(self.id, lang)
            if l10n:
                name = str(l10n.get("name", name))
                description = str(l10n.get("description", description))
                if l10n.get("quick_actions"):
                    quick_actions = parse_quick_actions(l10n["quick_actions"])

        is_builtin = self.id in BUILTIN_MODE_IDS
        return {
            "id": self.id,
            "name": name,
            "description": description,
            "outputFormat": self.output_format,
            "allowedTools": list(self.allowed_tools),
            "quickActions": [qa.to_ui_dict() for qa in quick_actions],
            "source": self.source,
            "isBuiltin": is_builtin,
            "isCustomized": is_builtin and self.source != "builtin",
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, source: str = "custom") -> StudyMode:
        mode_id = str(data.get("id", "")).strip()
        if not mode_id:
            raise ValueError("StudyMode requires a non-empty 'id'")
        output_format = str(data.get("output_format", "markdown"))
        if output_format not in {"markdown", "quiz_card", "note_patch", "freeform"}:
            output_format = "markdown"

        return cls(
            id=mode_id,
            name=str(data.get("name", mode_id)),
            description=str(data.get("description", "")),
            output_format=output_format,
            allowed_tools=[str(t) for t in (data.get("allowed_tools") or [])],
            quick_actions=parse_quick_actions(data.get("quick_actions")),
            source=source,
        )


BUILTIN_MODES: tuple[StudyMode, ...] = (
    StudyMode(
        id="tutor",
        name="伴学答疑",
        description="提供渐进式引导、核心概念拆解与易混点对比辨析。",
        output_format="markdown",
        allowed_tools=["get_current_card", "search_notes", "propose_note_patch"],
        quick_actions=parse_quick_actions(["给一个提示", "拆解核心概念", "对比易混点"]),
    ),
    StudyMode(
        id="quiz_mcq",
        name="变式选择题",
        description="基于当前卡片与同牌组概念生成交互式单选/多选题并自动解析。",
        output_format="quiz_card",
        allowed_tools=["get_current_card", "search_notes"],
        quick_actions=parse_quick_actions(["出一道变式题", "提高难度再出一题", "总结错因"]),
    ),
    StudyMode(
        id="quiz_cloze_rewrite",
        name="场景改写填空",
        description="在新语境中生成填空或改写题，避免机械背诵原卡句式。",
        output_format="quiz_card",
        allowed_tools=["get_current_card", "search_notes", "propose_new_card"],
        quick_actions=parse_quick_actions(["生成场景填空", "转为新 Cloze 卡片提案"]),
    ),
    StudyMode(
        id="quiz_feynman",
        name="费曼输出自测",
        description="用自己的话复述知识点，由 Agent 诊断盲区并建议 Anki 评分。",
        output_format="markdown",
        allowed_tools=["get_current_card", "propose_note_patch"],
        quick_actions=parse_quick_actions(["批改我的复述", "指出遗漏关键点"]),
    ),
    StudyMode(
        id="note_enrich",
        name="笔记补充与重构",
        description="为当前卡片补充助记、例句、反例、标签或拆分新卡，以 Diff 预览确认后写入。",
        output_format="note_patch",
        allowed_tools=["get_current_card", "search_notes", "propose_note_patch", "propose_new_card", "add_tags"],
        quick_actions=parse_quick_actions(["补充记忆口诀与例句", "建议标签", "拆分为原子卡片"]),
    ),
    StudyMode(
        id="custom_free",
        name="自由全量模式",
        description="向 Agent 开放当前卡片字段、统计信息、复习历史与媒体引用，自由定制学习与笔记工作流。",
        output_format="freeform",
        allowed_tools=[
            "get_current_card",
            "search_notes",
            "propose_note_patch",
            "propose_new_card",
            "add_tags",
        ],
        quick_actions=parse_quick_actions(["诊断这张卡的遗忘原因", "按我的规则重写卡片", "关联同牌组相似卡片"]),
    ),
)


BUILTIN_MODE_IDS: frozenset[str] = frozenset(m.id for m in BUILTIN_MODES)


def save_mode_to_dir(mode: StudyMode, custom_modes_dir: Path) -> Path:
    """Persist a custom or overridden built-in mode as a JSON file in user_files/modes/."""
    safe_id = sanitize_mode_id(mode.id)
    if not safe_id:
        raise ValueError("Invalid mode id")
    custom_modes_dir.mkdir(parents=True, exist_ok=True)
    target = custom_modes_dir / f"{safe_id}.json"
    payload = mode.to_storage_dict()
    payload["id"] = safe_id
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def delete_mode_file(mode_id: str, custom_modes_dir: Path) -> bool:
    """Delete a saved custom mode or built-in override JSON file from user_files/modes/."""
    if not custom_modes_dir.is_dir():
        return False
    removed = False
    safe_id = sanitize_mode_id(mode_id)
    direct = custom_modes_dir / f"{safe_id}.json"
    if safe_id and direct.is_file():
        direct.unlink()
        removed = True

    for json_file in list(custom_modes_dir.glob("*.json")):
        try:
            raw = json.loads(json_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and str(raw.get("id", "")).strip() == mode_id:
                json_file.unlink()
                removed = True
        except Exception:
            continue
    return removed


def load_modes(
    *,
    custom_modes_dir: Path | None = None,
    config_custom_modes: list[dict[str, Any]] | None = None,
) -> list[StudyMode]:
    """Load built-in modes merged with config overrides and user_files/modes/*.json."""
    by_id: dict[str, StudyMode] = {mode.id: mode for mode in BUILTIN_MODES}

    for raw in config_custom_modes or []:
        if not isinstance(raw, dict):
            continue
        try:
            mode = StudyMode.from_dict(raw, source="config")
            by_id[mode.id] = mode
        except ValueError:
            continue

    if custom_modes_dir is not None and custom_modes_dir.is_dir():
        for json_file in sorted(custom_modes_dir.glob("*.json")):
            try:
                raw = json.loads(json_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    mode = StudyMode.from_dict(raw, source=f"file:{json_file.name}")
                    by_id[mode.id] = mode
            except Exception:
                continue

    return list(by_id.values())
