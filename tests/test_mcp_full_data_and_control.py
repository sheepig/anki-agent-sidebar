"""Comprehensive tests for full Anki MCP data access, study history, reviewer flipping, and card control."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki.collection import Collection
from anki.scheduler.v3 import CardAnswer

from anki_agent_sidebar.addon import AddonController
from anki_agent_sidebar.anki_bridge.context import extract_snapshot_from_anki_card, strip_html
from anki_agent_sidebar.mcp.server import AnkiMcpServer
from anki_agent_sidebar.mcp_handlers import execute_anki_mcp_tool


class _FakeAddonManager:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = dict(config or {})

    def addonFromModule(self, module_name: str) -> str:
        return "anki_agent_sidebar"

    def getConfig(self, module_name: str) -> dict[str, Any]:
        return json.loads(json.dumps(self.config))

    def writeConfig(self, module_name: str, cfg: dict[str, Any]) -> None:
        self.config = json.loads(json.dumps(cfg))


class _RecordingDock:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def push_event(self, event_type: str, payload: dict[str, Any]) -> None:
        self.events.append((event_type, payload))

    def close(self) -> None:
        pass


class _FakeReviewer:
    def __init__(self, card: Any) -> None:
        self.card = card
        self.state = "question"
        self.replayed = 0
        self.answered_calls: list[tuple[int, int]] = []
        self.buried_cards: list[int] = []
        self.suspended_cards: list[int] = []

    def _showAnswer(self) -> None:
        self.state = "answer"

    def _answerCard(self, ease: int) -> None:
        assert self.state == "answer"
        self.answered_calls.append((int(self.card.id), int(ease)))
        self.state = "question"

    def replayAudio(self) -> None:
        self.replayed += 1

    def onBuryCard(self) -> None:
        self.buried_cards.append(int(self.card.id))

    def onSuspendCard(self) -> None:
        self.suspended_cards.append(int(self.card.id))


def _call_tool(server: AnkiMcpServer, name: str, arguments: dict[str, Any] | None = None) -> tuple[dict[str, Any], bool]:
    resp = server.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        }
    )
    assert resp is not None and "result" in resp
    res = resp["result"]
    return (json.loads(res["content"][0]["text"]), bool(res["isError"]))


def _answer_via_scheduler(col: Collection, card_id: int, rating: Any) -> None:
    card = col.get_card(card_id)
    col.decks.select(card.did)
    queued = col.sched.get_queued_cards(fetch_limit=20)
    matched = next((q for q in queued.cards if int(q.card.id) == int(card_id)), None)
    assert matched is not None
    card.start_timer()
    ans = col.sched.build_answer(card=card, states=matched.states, rating=rating)
    col.sched.answer_card(ans)


def test_strip_html_skips_style_and_script() -> None:
    raw = (
        "<style>.card { font-size: 20px; color: red; }</style>"
        "<div>考点：正当防卫</div>"
        "<script>console.log('ignore me');</script>"
        "<p>构成要件</p>"
    )
    assert strip_html(raw) == "考点：正当防卫\n构成要件"


def test_full_read_tools_and_study_history(tmp_path: Path) -> None:
    col = Collection(str(tmp_path / "collection.anki2"))
    try:
        # Prepare a real media file inside Anki's collection.media dir
        media_dir = Path(col.media.dir())
        (media_dir / "diagram.png").write_bytes(b"\x89PNG\r\n")

        law_did = col.decks.add_normal_deck_with_name("Law::Criminal").id
        other_did = col.decks.add_normal_deck_with_name("Exam::Politics").id

        basic = col.models.by_name("Basic")
        assert basic is not None
        cloze = col.models.by_name("Cloze")
        assert cloze is not None

        # Note 1: Law card with media and tags
        n1 = col.new_note(basic)
        n1["Front"] = "正当防卫的成立条件"
        n1["Back"] = '<img src="diagram.png"><div>起因、时间、对象、主观、限度</div>'
        n1.tags = ["law", "high_freq"]
        col.add_note(n1, law_did)
        c1 = n1.cards()[0]

        # Note 2: Cloze card producing 2 sibling cards
        n2 = col.new_note(cloze)
        n2["Text"] = "紧急避险不得超过{{c1::必要限度}}造成{{c2::不应有的损害}}"
        n2.tags = ["law", "cloze"]
        col.add_note(n2, law_did)
        c2_list = n2.cards()
        assert len(c2_list) == 2

        # Note 3: Another deck card
        n3 = col.new_note(basic)
        n3["Front"] = "马克思主义哲学基本问题"
        n3["Back"] = "思维和存在的关系问题"
        col.add_note(n3, other_did)
        c3 = n3.cards()[0]

        # Populate real revlog history: miss c1 once (Again), pass c1 (Good), pass c3 (Easy)
        _answer_via_scheduler(col, int(c1.id), CardAnswer.AGAIN)
        _answer_via_scheduler(col, int(c1.id), CardAnswer.GOOD)
        _answer_via_scheduler(col, int(c3.id), CardAnswer.EASY)

        c1_refreshed = col.get_card(c1.id)
        reviewer = _FakeReviewer(c1_refreshed)
        mw = types.SimpleNamespace(
            addonManager=_FakeAddonManager(),
            col=col,
            reviewer=reviewer,
            state="review",
        )
        controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
        dock = _RecordingDock()
        controller._dock = dock  # type: ignore[assignment]
        controller._current_snapshot = extract_snapshot_from_anki_card(c1_refreshed, phase="question")
        server = AnkiMcpServer(lambda name, args: execute_anki_mcp_tool(controller, name, args))

        # 1. tools/list advertises all new tools
        list_resp = server.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert list_resp is not None
        names = {t["name"] for t in list_resp["result"]["tools"]}
        assert {
            "get_current_card",
            "get_card_or_note",
            "search_cards",
            "search_notes",
            "list_decks",
            "list_note_types",
            "get_study_history",
            "reviewer_action",
            "update_card_state",
            "propose_note_patch",
            "propose_new_card",
            "add_tags",
            "delete_notes",
        } <= names

        # 2. get_current_card defaults to lightweight fields-only payload and supports fields filter
        cur_default, is_err = _call_tool(server, "get_current_card", {})
        assert not is_err
        assert cur_default["hasActiveCard"] is True
        assert cur_default["cardId"] == int(c1.id)
        assert cur_default["noteId"] == int(n1.id)
        assert cur_default["phase"] == "question"
        assert cur_default["reviewerState"] == "review"
        assert "正当防卫" in cur_default["fields"]["Front"]
        assert "起因、时间" in cur_default["fields"]["Back"]
        assert "questionHtml" not in cur_default
        assert "answerHtml" not in cur_default
        assert "templateCss" not in cur_default
        assert "plainFields" not in cur_default
        assert "reviewHistory" not in cur_default
        assert "mediaPaths" not in cur_default

        cur_filtered, is_err = _call_tool(server, "get_current_card", {"fields": ["front", "missing_key"]})
        assert not is_err
        assert list(cur_filtered["fields"].keys()) == ["Front"]
        assert cur_filtered["missingFields"] == ["missing_key"]
        assert "Back" in cur_filtered["availableFields"]

        # 2b. scope='full' + includeReviewHistory=True returns full HTML/text, template info, mediaPaths, and revlog
        cur, is_err = _call_tool(server, "get_current_card", {"scope": "full", "includeReviewHistory": True})
        assert not is_err
        assert cur["hasActiveCard"] is True
        assert cur["cardId"] == int(c1.id)
        assert cur["phase"] == "question"
        assert cur["reviewerState"] == "review"
        assert cur["templateOrd"] == 0
        assert cur["templateName"]
        assert "正当防卫" in cur["questionText"]
        assert "起因、时间" in cur["answerText"]
        assert cur["mediaDir"] == str(media_dir)
        assert cur["mediaPaths"] == [{"name": "diagram.png", "path": str(media_dir / "diagram.png"), "exists": True}]
        assert cur["reviewStats"]["stateLabel"] in {"learning", "review", "relearning"}
        assert len(cur["reviewHistory"]) == 2
        assert [r["easeLabel"] for r in cur["reviewHistory"]] == ["again", "good"]

        # 3. get_card_or_note by noteId returns all sibling Cloze cards
        note_data, is_err = _call_tool(server, "get_card_or_note", {"noteId": int(n2.id)})
        assert not is_err
        assert note_data["noteType"] == "Cloze"
        assert len(note_data["cards"]) == 2
        assert {c["templateOrd"] for c in note_data["cards"]} == {0, 1}

        card_data, is_err = _call_tool(server, "get_card_or_note", {"cardId": int(c2_list[1].id)})
        assert not is_err
        assert card_data["templateOrd"] == 1
        assert set(card_data["siblingCardIds"]) == {int(c2_list[0].id), int(c2_list[1].id)}

        # 4. search_cards returns scheduling stats, sorting, pagination, and includeFields toggle
        sc, is_err = _call_tool(
            server,
            "search_cards",
            {"query": 'deck:"Law::Criminal"', "sortBy": "reps", "reverse": True, "limit": 2, "includeFields": False},
        )
        assert not is_err
        assert sc["totalCount"] == 3
        assert sc["count"] == 2
        assert sc["cards"][0]["cardId"] == int(c1.id)
        assert sc["cards"][0]["reviewStats"]["reps"] >= 2
        assert "fields" not in sc["cards"][0]

        # 5. list_decks returns hierarchy and due counts
        decks_res, is_err = _call_tool(server, "list_decks", {"includeCounts": True})
        assert not is_err
        by_deck = {d["name"]: d for d in decks_res["decks"]}
        assert "Law::Criminal" in by_deck
        assert by_deck["Law::Criminal"]["totalInDeck"] == 3
        assert "Exam::Politics" in by_deck

        # 6. list_note_types exposes Cloze indicator, fields, and templates
        nt_res, is_err = _call_tool(server, "list_note_types", {"name": "cloze"})
        assert not is_err
        assert nt_res["count"] == 1
        assert nt_res["noteTypes"][0]["isCloze"] is True
        assert "Text" in nt_res["noteTypes"][0]["fields"]
        assert nt_res["noteTypes"][0]["templates"][0]["qfmt"]

        # 7. get_study_history returns summary analytics, daily breakdown, mostMissedCards, and records
        hist_all, is_err = _call_tool(server, "get_study_history", {"days": 7})
        assert not is_err
        assert hist_all["summary"]["totalReviews"] == 3
        assert hist_all["summary"]["uniqueCards"] == 2
        assert hist_all["summary"]["easeCounts"] == {"again": 1, "hard": 0, "good": 1, "easy": 1}
        assert hist_all["summary"]["passRate"] == round(2 / 3, 4)
        assert len(hist_all["summary"]["dailyBreakdown"]) >= 1
        assert hist_all["summary"]["mostMissedCards"][0]["cardId"] == int(c1.id)
        assert hist_all["summary"]["mostMissedCards"][0]["againCount"] == 1
        assert hist_all["count"] == 3
        assert hist_all["records"][0]["cardPreview"]

        # Filter study history by deckName & ease=[1]
        hist_missed, is_err = _call_tool(
            server,
            "get_study_history",
            {"deckName": "Law", "ease": [1], "days": 0},
        )
        assert not is_err
        assert hist_missed["summary"]["totalReviews"] == 1
        assert hist_missed["records"][0]["cardId"] == int(c1.id)
        assert hist_missed["records"][0]["deckName"] == "Law::Criminal"
    finally:
        col.close()


def test_reviewer_flip_answer_card_state_and_delete_with_undo(tmp_path: Path) -> None:
    col = Collection(str(tmp_path / "collection.anki2"))
    try:
        did1 = col.decks.add_normal_deck_with_name("Law::Civil").id
        did2 = col.decks.add_normal_deck_with_name("Law::ReviewArchive").id
        basic = col.models.by_name("Basic")
        assert basic is not None

        n1 = col.new_note(basic)
        n1["Front"] = "合同成立要件"
        n1["Back"] = "要约与承诺一致"
        n1.tags = ["civil", "draft"]
        col.add_note(n1, did1)
        c1 = n1.cards()[0]

        reviewer = _FakeReviewer(c1)
        moved_states: list[str] = []
        mw = types.SimpleNamespace(
            addonManager=_FakeAddonManager(),
            col=col,
            reviewer=reviewer,
            state="review",
            moveToState=lambda st: moved_states.append(st),
        )
        controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
        dock = _RecordingDock()
        controller._dock = dock  # type: ignore[assignment]
        controller._current_snapshot = extract_snapshot_from_anki_card(c1, phase="question")
        server = AnkiMcpServer(lambda name, args: execute_anki_mcp_tool(controller, name, args))

        # 1. Flip card from question -> answer via reviewer_action
        flip_res, is_err = _call_tool(server, "reviewer_action", {"action": "show_answer"})
        assert not is_err
        assert flip_res["status"] == "ok"
        assert reviewer.state == "answer"
        assert flip_res["card"]["phase"] == "answer"
        assert "要约与承诺一致" in flip_res["card"]["answerText"]

        # Calling show_answer again is idempotent
        flip_again, is_err = _call_tool(server, "reviewer_action", {"action": "show_answer"})
        assert not is_err
        assert flip_again["status"] == "already_showing_answer"

        # 2. Answer card (Good=3) via reviewer_action
        ans_res, is_err = _call_tool(server, "reviewer_action", {"action": "answer_card", "ease": 3})
        assert not is_err
        assert ans_res["easeLabel"] == "good"
        assert reviewer.answered_calls == [(int(c1.id), 3)]

        # When back on question side, flipIfNeeded=False rejects; flipIfNeeded=True flips then answers
        assert reviewer.state == "question"
        _, is_err = _call_tool(
            server,
            "reviewer_action",
            {"action": "answer_card", "ease": 1, "flipIfNeeded": False},
        )
        assert is_err

        ans2, is_err = _call_tool(
            server,
            "reviewer_action",
            {"action": "answer_card", "ease": 1, "flipIfNeeded": True},
        )
        assert not is_err
        assert ans2["easeLabel"] == "again"
        assert reviewer.answered_calls[-1] == (int(c1.id), 1)

        # 3. Replay audio, bury, suspend, start_deck_review
        _, is_err = _call_tool(server, "reviewer_action", {"action": "replay_audio"})
        assert not is_err and reviewer.replayed == 1
        _, is_err = _call_tool(server, "reviewer_action", {"action": "bury_card"})
        assert not is_err and reviewer.buried_cards == [int(c1.id)]
        _, is_err = _call_tool(server, "reviewer_action", {"action": "suspend_card"})
        assert not is_err and reviewer.suspended_cards == [int(c1.id)]
        start_res, is_err = _call_tool(
            server,
            "reviewer_action",
            {"action": "start_deck_review", "deckName": "Law::ReviewArchive"},
        )
        assert not is_err
        assert start_res["deckId"] == int(did2)
        assert moved_states == ["review"]

        # 4. update_card_state: flag, suspend, move deck -> real Anki mutation + single Undo restores all
        st_res, is_err = _call_tool(
            server,
            "update_card_state",
            {
                "cardIds": [int(c1.id)],
                "flag": 2,
                "suspend": True,
                "deckName": "Law::ReviewArchive",
                "setDueDate": "3!",
            },
        )
        assert not is_err
        assert st_res["status"] == "applied"
        c1_after = col.get_card(c1.id)
        assert c1_after.flags == 2
        assert c1_after.queue == -1  # suspended
        assert int(c1_after.did) == int(did2)
        assert c1_after.ivl == 3

        # Undo via reviewer_action restores pre-mutation state
        _, is_err = _call_tool(server, "reviewer_action", {"action": "undo"})
        assert not is_err
        c1_reverted = col.get_card(c1.id)
        assert c1_reverted.flags == 0
        assert c1_reverted.queue == 0
        assert int(c1_reverted.did) == int(did1)

        # 5. removeTags via propose_note_patch + auto-apply propose_new_card when confirm is off
        controller._handle_frontend_command(
            {"action": "set_permissions", "autoAllowAllTools": True, "requireConfirmNoteWrite": False}
        )
        tag_res, is_err = _call_tool(
            server,
            "propose_note_patch",
            {"noteId": int(n1.id), "addTags": ["verified"], "removeTags": ["draft"]},
        )
        assert not is_err
        assert tag_res["status"] == "applied"
        assert tag_res["removedTags"] == ["draft"]
        n1_updated = col.get_note(n1.id)
        assert "verified" in n1_updated.tags and "draft" not in n1_updated.tags

        new_res, is_err = _call_tool(
            server,
            "propose_new_card",
            {
                "deckName": "Law::Civil",
                "noteType": "Basic",
                "fields": {"Front": "表见代理", "Back": "无权代理但相对人有理由相信"},
                "tags": ["civil"],
            },
        )
        assert not is_err
        assert new_res["status"] == "applied"
        created_nid = int(new_res["createdNoteId"])
        assert col.get_note(created_nid)["Front"] == "表见代理"

        # 6. delete_notes deletes note and can be undone natively
        del_res, is_err = _call_tool(
            server,
            "delete_notes",
            {"noteIds": [created_nid], "reason": "Remove duplicate test card"},
        )
        assert not is_err
        assert del_res["deletedNoteIds"] == [created_nid]
        assert list(col.find_notes(f"nid:{created_nid}")) == []

        col.undo()
        assert col.get_note(created_nid)["Front"] == "表见代理"
    finally:
        col.close()


def test_per_method_mcp_tool_settings_toggle_and_enforcement(tmp_path: Path) -> None:
    from anki_agent_sidebar.i18n import SUPPORTED_LANGUAGES
    from anki_agent_sidebar.mcp.tool_l10n import MCP_TOOL_DESCRIPTIONS
    from anki_agent_sidebar.mcp.tools import ANKI_MCP_TOOL_NAMES

    # All supported UI languages must cover every built-in MCP tool description
    for lang in SUPPORTED_LANGUAGES:
        assert set(MCP_TOOL_DESCRIPTIONS[lang].keys()) == set(ANKI_MCP_TOOL_NAMES)

    col = Collection(str(tmp_path / "collection.anki2"))
    try:
        did = col.decks.add_normal_deck_with_name("Law::ToggleTest").id
        basic = col.models.by_name("Basic")
        assert basic is not None
        note = col.new_note(basic)
        note["Front"] = "要约邀请"
        note["Back"] = "希望他人向自己发出要约的表示"
        col.add_note(note, did)
        card = note.cards()[0]

        mgr = _FakeAddonManager()
        reviewer = _FakeReviewer(card)
        mw = types.SimpleNamespace(
            addonManager=mgr,
            col=col,
            reviewer=reviewer,
            state="review",
        )
        controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
        dock = _RecordingDock()
        controller._dock = dock  # type: ignore[assignment]
        controller._current_snapshot = extract_snapshot_from_anki_card(card, phase="question")

        server = AnkiMcpServer(
            lambda name, args: execute_anki_mcp_tool(controller, name, args),
            is_tool_enabled=lambda name: controller._config.permissions.is_mcp_tool_enabled(name),
        )

        # 1. open_settings exposes all MCP tools with enabled=True by default
        controller._handle_frontend_command({"action": "open_settings"})
        settings_payload = [p for evt, p in dock.events if evt == "settings_state"][-1]
        mcp_items = settings_payload["mcpTools"]
        assert {item["name"] for item in mcp_items} == set(ANKI_MCP_TOOL_NAMES)
        assert all(item["enabled"] is True for item in mcp_items)
        assert all(item["category"] in {"read", "control", "write"} for item in mcp_items)
        assert all(bool(item["description"]) for item in mcp_items)

        # 2. Disable specific methods (and verify unknown tool names are ignored)
        controller._handle_frontend_command(
            {
                "action": "set_mcp_tools",
                "tools": {
                    "reviewer_action": False,
                    "delete_notes": False,
                    "unknown_tool_xyz": False,
                },
            }
        )
        assert mgr.config["permissions"]["mcp_tools"]["reviewer_action"] is False
        assert mgr.config["permissions"]["mcp_tools"]["delete_notes"] is False
        assert "unknown_tool_xyz" not in mgr.config["permissions"]["mcp_tools"]

        updated_settings = [p for evt, p in dock.events if evt == "settings_state"][-1]
        by_name = {item["name"]: item["enabled"] for item in updated_settings["mcpTools"]}
        assert by_name["reviewer_action"] is False
        assert by_name["delete_notes"] is False
        assert by_name["get_current_card"] is True

        # 3. tools/list hides disabled tools immediately
        list_resp = server.handle_jsonrpc({"jsonrpc": "2.0", "id": 10, "method": "tools/list"})
        assert list_resp is not None
        listed_names = {t["name"] for t in list_resp["result"]["tools"]}
        assert "reviewer_action" not in listed_names
        assert "delete_notes" not in listed_names
        assert "get_current_card" in listed_names

        # 4. tools/call AND direct execute_anki_mcp_tool reject disabled tools while enabled tools still work
        blocked, is_err = _call_tool(server, "reviewer_action", {"action": "show_answer"})
        assert is_err and blocked.get("disabled") is True
        assert reviewer.state == "question"

        direct_blocked, direct_err = execute_anki_mcp_tool(controller, "delete_notes", {"noteIds": [int(note.id)]})
        assert direct_err and direct_blocked.get("disabled") is True
        assert col.get_note(note.id)["Front"] == "要约邀请"

        ok_card, ok_err = _call_tool(server, "get_current_card", {})
        assert not ok_err and ok_card["cardId"] == int(card.id)

        # 5. Re-enabling reviewer_action restores tools/list visibility and execution
        controller._handle_frontend_command({"action": "set_mcp_tools", "tools": {"reviewer_action": True}})
        list_resp2 = server.handle_jsonrpc({"jsonrpc": "2.0", "id": 11, "method": "tools/list"})
        assert list_resp2 is not None
        assert "reviewer_action" in {t["name"] for t in list_resp2["result"]["tools"]}
        flipped, flip_err = _call_tool(server, "reviewer_action", {"action": "show_answer"})
        assert not flip_err and flipped["status"] == "ok" and reviewer.state == "answer"
    finally:
        col.close()


def test_read_mcp_tools_use_background_query_op_when_available(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    import threading
    from anki_agent_sidebar import mcp_handlers

    col = Collection(str(tmp_path / "collection.anki2"))
    try:
        did = col.decks.add_normal_deck_with_name("BG::QueryOpDeck").id
        basic = col.models.by_name("Basic")
        assert basic is not None
        note = col.new_note(basic)
        note["Front"] = "后台查询"
        note["Back"] = "QueryOp"
        col.add_note(note, did)
        card = note.cards()[0]

        query_op_calls: list[dict[str, Any]] = []
        main_thread_id = threading.get_ident()
        raise_boom = {"value": False}

        class _FakeQueryOp:
            def __init__(self, *, parent: Any, op: Any, success: Any) -> None:
                self._parent = parent
                self._op = op
                self._success = success
                self._failure: Any = None

            def failure(self, fn: Any) -> _FakeQueryOp:
                self._failure = fn
                return self

            def run_in_background(self) -> None:
                def _worker() -> None:
                    query_op_calls.append({"thread_id": threading.get_ident(), "parent": self._parent})
                    try:
                        if raise_boom["value"]:
                            raise RuntimeError("simulated db error")
                        res = self._op(col)
                    except Exception as exc:
                        if self._failure is not None:
                            self._failure(exc)
                        return
                    self._success(res)

                t = threading.Thread(target=_worker, daemon=True)
                t.start()

        class _ImmediateTaskman:
            def run_on_main(self, fn: Any) -> None:
                fn()

        reviewer = _FakeReviewer(card)
        mw = types.SimpleNamespace(
            addonManager=_FakeAddonManager(),
            col=col,
            reviewer=reviewer,
            state="review",
            taskman=_ImmediateTaskman(),
        )
        controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
        controller._current_snapshot = extract_snapshot_from_anki_card(card, phase="question")
        monkeypatch.setattr(mcp_handlers, "_resolve_query_op_class", lambda _mw: _FakeQueryOp)

        # 1. Pure collection read tool runs in QueryOp background thread
        search_res, search_err = execute_anki_mcp_tool(controller, "search_cards", {"query": "deck:BG::QueryOpDeck"})
        assert not search_err
        assert search_res["totalCount"] == 1
        assert len(query_op_calls) == 1
        assert query_op_calls[0]["thread_id"] != main_thread_id
        assert query_op_calls[0]["parent"] is mw

        # 2. Failure callback returns structured error cleanly without hanging
        raise_boom["value"] = True
        fail_res, fail_err = execute_anki_mcp_tool(controller, "list_decks", {})
        assert fail_err is True
        assert "simulated db error" in fail_res["error"]
        assert len(query_op_calls) == 2

        # 3. get_current_card stays on main thread (reads mw.reviewer)
        raise_boom["value"] = False
        cur_res, cur_err = execute_anki_mcp_tool(controller, "get_current_card", {})
        assert not cur_err
        assert cur_res["cardId"] == int(card.id)
        assert len(query_op_calls) == 2
    finally:
        col.close()
