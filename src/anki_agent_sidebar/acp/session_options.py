"""ACP session model / thought-level option parsing, Magpie fallback, and per-agent persistence."""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .client import AcpClient

_THOUGHT_OPTION_IDS = frozenset(
    {
        "thought_level",
        "reasoning_effort",
        "effort",
        "thinking_level",
        "thinking_effort",
        "thinking",
    }
)


@dataclass(slots=True)
class SelectChoice:
    """One selectable item inside a model or thought-level dropdown."""

    value: str
    name: str
    description: str = ""
    group: str = ""

    def to_ui_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "value": self.value,
            "name": self.name,
        }
        if self.description:
            data["description"] = self.description
        if self.group:
            data["group"] = self.group
        return data


@dataclass(slots=True)
class OptionControl:
    """Normalized state for a single ACP selector (model or thought level)."""

    config_id: str
    name: str
    current_value: str
    choices: list[SelectChoice] = field(default_factory=list)
    source: str = "config_option"  # "config_option" | "legacy_model" | "magpie"

    def has_value(self, value: str) -> bool:
        return any(choice.value == value for choice in self.choices)

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "configId": self.config_id,
            "name": self.name,
            "currentValue": self.current_value,
            "source": self.source,
            "options": [choice.to_ui_dict() for choice in self.choices],
        }


@dataclass(slots=True)
class AgentSessionOptions:
    """Normalized model and thought-level selectors exposed by an ACP session."""

    model: OptionControl | None = None
    thought_level: OptionControl | None = None

    @property
    def current_model_id(self) -> str:
        return self.model.current_value if self.model is not None else ""

    @property
    def current_thought_level(self) -> str:
        return self.thought_level.current_value if self.thought_level is not None else ""

    @property
    def has_any_options(self) -> bool:
        has_models = self.model is not None and bool(self.model.choices)
        has_thought = self.thought_level is not None and bool(self.thought_level.choices)
        return has_models or has_thought

    def to_ui_dict(
        self,
        *,
        agent_id: str,
        loading: bool = False,
        updating: bool = False,
    ) -> dict[str, Any]:
        return {
            "agentId": agent_id,
            "loading": loading,
            "updating": updating,
            "model": self.model.to_ui_dict() if self.model and self.model.choices else None,
            "thoughtLevel": (
                self.thought_level.to_ui_dict()
                if self.thought_level and self.thought_level.choices
                else None
            ),
        }


def _parse_select_choices(raw_options: Any) -> list[SelectChoice]:
    """Parse flat or grouped ACP configOption.options arrays."""
    if not isinstance(raw_options, list):
        return []
    choices: list[SelectChoice] = []
    seen: set[str] = set()

    def _add(item: dict[str, Any], group_name: str = "") -> None:
        val = str(item.get("value", "")).strip()
        if not val or val in seen:
            return
        seen.add(val)
        label = str(item.get("name", "")).strip() or val
        desc = str(item.get("description", "")).strip()
        choices.append(SelectChoice(value=val, name=label, description=desc, group=group_name))

    for entry in raw_options:
        if not isinstance(entry, dict):
            continue
        nested = entry.get("options")
        if isinstance(nested, list):
            group_label = str(entry.get("name") or entry.get("group") or "").strip()
            for sub in nested:
                if isinstance(sub, dict):
                    _add(sub, group_name=group_label)
        else:
            _add(entry)
    return choices


def _ensure_current_choice(choices: list[SelectChoice], current_value: str) -> list[SelectChoice]:
    if not current_value or any(c.value == current_value for c in choices):
        return choices
    return [SelectChoice(value=current_value, name=current_value), *choices]


def _parse_config_options_list(raw_list: Any) -> tuple[OptionControl | None, OptionControl | None]:
    if not isinstance(raw_list, list):
        return (None, None)

    model_ctrl: OptionControl | None = None
    thought_ctrl: OptionControl | None = None

    for item in raw_list:
        if not isinstance(item, dict):
            continue
        opt_type = str(item.get("type", "select")).strip().lower()
        if opt_type and opt_type != "select":
            continue
        opt_id = str(item.get("id", "")).strip()
        if not opt_id:
            continue
        category = str(item.get("category", "")).strip().lower()
        opt_name = str(item.get("name", "")).strip() or opt_id
        current_val = str(item.get("currentValue", "")).strip()
        choices = _parse_select_choices(item.get("options"))
        if not choices and not current_val:
            continue

        is_model = category == "model" or opt_id.lower() == "model"
        is_thought = category == "thought_level" or opt_id.lower() in _THOUGHT_OPTION_IDS

        if is_model and model_ctrl is None:
            model_ctrl = OptionControl(
                config_id=opt_id,
                name=opt_name,
                current_value=current_val or (choices[0].value if choices else ""),
                choices=_ensure_current_choice(choices, current_val),
                source="config_option",
            )
        elif is_thought and thought_ctrl is None:
            thought_ctrl = OptionControl(
                config_id=opt_id,
                name=opt_name,
                current_value=current_val or (choices[0].value if choices else ""),
                choices=_ensure_current_choice(choices, current_val),
                source="config_option",
            )

    return (model_ctrl, thought_ctrl)


def _parse_legacy_models(raw_models: Any) -> OptionControl | None:
    if not isinstance(raw_models, dict):
        return None
    current_id = str(raw_models.get("currentModelId", "")).strip()
    raw_available = raw_models.get("availableModels")
    choices: list[SelectChoice] = []
    seen: set[str] = set()
    if isinstance(raw_available, list):
        for item in raw_available:
            if not isinstance(item, dict):
                continue
            mid = str(item.get("modelId") or item.get("id") or item.get("value") or "").strip()
            if not mid or mid in seen:
                continue
            seen.add(mid)
            name = str(item.get("name", "")).strip() or mid
            desc = str(item.get("description", "")).strip()
            choices.append(SelectChoice(value=mid, name=name, description=desc))

    if not choices and not current_id:
        return None
    return OptionControl(
        config_id="model",
        name="Model",
        current_value=current_id or choices[0].value,
        choices=_ensure_current_choice(choices, current_id),
        source="legacy_model",
    )


def parse_session_options(payload: dict[str, Any] | None) -> AgentSessionOptions:
    """Extract normalized model & thought-level options from an ACP session payload."""
    if not isinstance(payload, dict):
        return AgentSessionOptions()

    model_ctrl, thought_ctrl = _parse_config_options_list(payload.get("configOptions"))
    if model_ctrl is None:
        model_ctrl = _parse_legacy_models(payload.get("models"))
    return AgentSessionOptions(model=model_ctrl, thought_level=thought_ctrl)


def merge_session_options_update(
    current: AgentSessionOptions | None,
    update_payload: dict[str, Any] | None,
) -> AgentSessionOptions:
    """Merge an ACP config_option_update / current_model_update / set_config_option response."""
    base = current or AgentSessionOptions()
    if not isinstance(update_payload, dict):
        return base

    if isinstance(update_payload.get("configOptions"), list):
        model_ctrl, thought_ctrl = _parse_config_options_list(update_payload.get("configOptions"))
        # Preserve legacy model list if the configOptions update does not carry a model selector.
        if model_ctrl is None and base.model is not None and base.model.source != "config_option":
            model_ctrl = base.model
        return AgentSessionOptions(model=model_ctrl, thought_level=thought_ctrl)

    if isinstance(update_payload.get("models"), dict):
        legacy_model = _parse_legacy_models(update_payload.get("models"))
        return AgentSessionOptions(model=legacy_model or base.model, thought_level=base.thought_level)

    model_id = str(update_payload.get("modelId", "")).strip()
    if model_id and base.model is not None:
        updated_model = OptionControl(
            config_id=base.model.config_id,
            name=base.model.name,
            current_value=model_id,
            choices=_ensure_current_choice(list(base.model.choices), model_id),
            source=base.model.source,
        )
        return AgentSessionOptions(model=updated_model, thought_level=base.thought_level)

    return base


def fetch_magpie_models(host: str, port: int, *, timeout: float = 1.5) -> OptionControl | None:
    """Best-effort fallback to read available models from a running local Magpie gateway."""
    url = f"http://{host}:{port}/v1/models"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return None

    items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        items = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return None

    choices: list[SelectChoice] = []
    seen: set[str] = set()
    for item in items:
        if isinstance(item, str):
            mid = item.strip()
            name = mid
        elif isinstance(item, dict):
            mid = str(item.get("id") or item.get("modelId") or item.get("name") or "").strip()
            name = str(item.get("display_name") or item.get("name") or mid).strip()
        else:
            continue
        if not mid or mid in seen:
            continue
        seen.add(mid)
        choices.append(SelectChoice(value=mid, name=name))

    if not choices:
        return None
    return OptionControl(
        config_id="model",
        name="Model",
        current_value=choices[0].value,
        choices=choices,
        source="magpie",
    )


async def apply_session_option(
    client: AcpClient,
    session_id: str,
    options: AgentSessionOptions,
    *,
    kind: str,
    value: str,
) -> tuple[AgentSessionOptions, str | None]:
    """Apply a model or thought_level change on a live ACP session; returns (updated, error)."""
    cleaned = value.strip()
    if not cleaned:
        return (options, None)

    control = options.model if kind == "model" else options.thought_level
    if control is None:
        return (options, None)

    try:
        if kind == "model" and control.source == "legacy_model":
            resp = await client.set_model(session_id, cleaned)
            updated = merge_session_options_update(options, resp)
            if updated.model is not None and updated.model.current_value != cleaned:
                updated = merge_session_options_update(updated, {"modelId": cleaned})
            return (updated, None)

        if kind == "model" and control.source == "magpie":
            # Try standard ACP config option first, then legacy session/set_model.
            try:
                resp = await client.set_config_option(session_id, control.config_id, cleaned)
                updated = merge_session_options_update(options, resp)
                if updated.model is not None:
                    updated = merge_session_options_update(updated, {"modelId": cleaned})
                return (updated, None)
            except Exception:
                resp = await client.set_model(session_id, cleaned)
                updated = merge_session_options_update(options, resp)
                if updated.model is not None:
                    updated = merge_session_options_update(updated, {"modelId": cleaned})
                return (updated, None)

        resp = await client.set_config_option(session_id, control.config_id, cleaned)
        updated = merge_session_options_update(options, resp)
        if kind == "model" and updated.model is not None and not isinstance(resp.get("configOptions"), list):
            updated = merge_session_options_update(updated, {"modelId": cleaned})
        elif (
            kind == "thought_level"
            and updated.thought_level is not None
            and not isinstance(resp.get("configOptions"), list)
        ):
            updated = AgentSessionOptions(
                model=updated.model,
                thought_level=OptionControl(
                    config_id=updated.thought_level.config_id,
                    name=updated.thought_level.name,
                    current_value=cleaned,
                    choices=_ensure_current_choice(list(updated.thought_level.choices), cleaned),
                    source=updated.thought_level.source,
                ),
            )
        return (updated, None)
    except Exception as exc:
        return (options, str(exc))


async def restore_saved_preferences(
    client: AcpClient,
    session_id: str,
    options: AgentSessionOptions,
    saved_prefs: dict[str, str],
) -> AgentSessionOptions:
    """Best-effort restore of last-used model and thought_level on a newly created session."""
    current = options
    saved_model = str(saved_prefs.get("model", "")).strip()
    if (
        saved_model
        and current.model is not None
        and current.model.has_value(saved_model)
        and current.model.current_value != saved_model
    ):
        updated, err = await apply_session_option(
            client,
            session_id,
            current,
            kind="model",
            value=saved_model,
        )
        if err is None:
            current = updated

    saved_thought = str(saved_prefs.get("thoughtLevel", "")).strip()
    if (
        saved_thought
        and current.thought_level is not None
        and current.thought_level.has_value(saved_thought)
        and current.thought_level.current_value != saved_thought
    ):
        updated, err = await apply_session_option(
            client,
            session_id,
            current,
            kind="thought_level",
            value=saved_thought,
        )
        if err is None:
            current = updated

    return current


_SELECTION_KEYS = ("lastAgentId", "lastModeId")


class AgentPreferencesStore:
    """Persists last-selected agent/mode and per-agent options in agent_preferences.json."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def _read_doc(self) -> dict[str, Any]:
        if not self._path.is_file():
            return {}
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(raw, dict):
            return {}
        doc: dict[str, Any] = {}
        for key in _SELECTION_KEYS:
            val = raw.get(key)
            if isinstance(val, str):
                cleaned_val = val.strip()
                if cleaned_val:
                    doc[key] = cleaned_val
        for agent_id, mapping in raw.items():
            if agent_id in _SELECTION_KEYS or not isinstance(mapping, dict):
                continue
            cleaned: dict[str, str] = {}
            for key in ("model", "thoughtLevel"):
                val = str(mapping.get(key, "")).strip()
                if val:
                    cleaned[key] = val
            if cleaned:
                doc[str(agent_id)] = cleaned
        return doc

    def _write_doc(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_last_agent_id(self) -> str:
        val = self._read_doc().get("lastAgentId")
        return val if isinstance(val, str) else ""

    def set_last_agent_id(self, agent_id: str) -> str:
        cleaned = agent_id.strip()
        doc = self._read_doc()
        if cleaned:
            doc["lastAgentId"] = cleaned
        else:
            doc.pop("lastAgentId", None)
        self._write_doc(doc)
        return cleaned

    def get_last_mode_id(self) -> str:
        val = self._read_doc().get("lastModeId")
        return val if isinstance(val, str) else ""

    def set_last_mode_id(self, mode_id: str) -> str:
        cleaned = mode_id.strip()
        doc = self._read_doc()
        if cleaned:
            doc["lastModeId"] = cleaned
        else:
            doc.pop("lastModeId", None)
        self._write_doc(doc)
        return cleaned

    def get_for_agent(self, agent_id: str) -> dict[str, str]:
        if not agent_id or agent_id in _SELECTION_KEYS:
            return {}
        entry = self._read_doc().get(agent_id)
        return dict(entry) if isinstance(entry, dict) else {}

    def set_preference(
        self,
        agent_id: str,
        *,
        model: str | None = None,
        thought_level: str | None = None,
    ) -> dict[str, str]:
        if not agent_id or agent_id in _SELECTION_KEYS:
            return {}
        doc = self._read_doc()
        existing = doc.get(agent_id)
        entry = dict(existing) if isinstance(existing, dict) else {}
        if model is not None:
            cleaned = model.strip()
            if cleaned:
                entry["model"] = cleaned
            else:
                entry.pop("model", None)
        if thought_level is not None:
            cleaned = thought_level.strip()
            if cleaned:
                entry["thoughtLevel"] = cleaned
            else:
                entry.pop("thoughtLevel", None)
        if entry:
            doc[agent_id] = entry
        else:
            doc.pop(agent_id, None)
        self._write_doc(doc)
        return entry
