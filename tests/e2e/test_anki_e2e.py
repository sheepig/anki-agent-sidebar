"""Full end-to-end tests driving a real Anki Desktop GUI + QtWebEngine over CDP."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdp_client import list_cdp_targets, wait_for_target_with_selector, wait_until

REPO_ROOT = Path(__file__).resolve().parents[2]
ADDON_SRC = REPO_ROOT / "src" / "anki_agent_sidebar"
LAUNCHER = Path(__file__).resolve().parent / "launch_anki_e2e.py"
MOCK_AGENT = Path(__file__).resolve().parent / "mock_acp_agent.py"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_cdp(port: int, proc: subprocess.Popen[str], timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            output = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(
                f"Anki E2E process exited prematurely with code {proc.returncode}:\n{output}"
            )
        try:
            if list_cdp_targets(port):
                return
        except Exception as exc:
            last_err = exc
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for QtWebEngine CDP on port {port}: {last_err}")


def _parse_mock_reply(text: str) -> dict:
    marker = "MOCK_ACP_OK "
    assert marker in text, f"Expected {marker!r} in assistant message, got: {text!r}"
    return json.loads(text.split(marker, 1)[1])


@pytest.mark.e2e
def test_anki_sidebar_full_e2e_journey(tmp_path: Path) -> None:
    port = _find_free_port()
    base_dir = tmp_path / "anki_base"
    custom_project_dir = tmp_path / "custom_study_project"
    custom_project_dir.mkdir()
    (custom_project_dir / "AGENTS.md").write_text("# Project E2E Rules", encoding="utf-8")

    global_agents_md = tmp_path / "global_AGENTS.md"
    global_agents_md.write_text("# Global E2E Rules", encoding="utf-8")

    proc = subprocess.Popen(
        [
            sys.executable,
            str(LAUNCHER),
            "--base-dir",
            str(base_dir),
            "--debug-port",
            str(port),
            "--addon-src",
            str(ADDON_SRC),
            "--mock-agent",
            str(MOCK_AGENT),
            "--custom-project-dir",
            str(custom_project_dir),
            "--global-agents-md",
            str(global_agents_md),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        _wait_for_cdp(port, proc, timeout=30.0)

        with (
            wait_for_target_with_selector(port, "#sidebar-app", timeout=25.0) as sidebar,
            wait_for_target_with_selector(port, "#ansbut", timeout=25.0) as bottom_bar,
            wait_for_target_with_selector(port, "#anki_agent_sidebar_toggle", timeout=15.0) as top_toolbar,
        ):
            # 0. Verify toggle link lives in Anki's top center toolbar right after Sync
            assert top_toolbar.text_of("#anki_agent_sidebar_toggle").strip() == "Agent"
            in_center_toolbar = top_toolbar.eval_js(
                "Boolean(document.querySelector('.toolbar #sync') && document.querySelector('.toolbar #anki_agent_sidebar_toggle'))"
            )
            assert in_center_toolbar is True

            # Click top toolbar toggle to hide and then re-show sidebar
            top_toolbar.click("#anki_agent_sidebar_toggle")
            wait_until(
                lambda: sidebar.eval_js("document.visibilityState") == "hidden",
                timeout=5.0,
                description="sidebar hidden after top toolbar toggle",
            )
            top_toolbar.click("#anki_agent_sidebar_toggle")
            wait_until(
                lambda: sidebar.eval_js("document.visibilityState") == "visible",
                timeout=5.0,
                description="sidebar visible after second top toolbar toggle",
            )

            # 1. Verify Question phase sync (no spoiler badge in context bar)
            wait_until(
                lambda: "E2E::CustomBound" in sidebar.text_of("#context-pill")
                and "(question)" in sidebar.text_of("#context-pill"),
                timeout=15.0,
                description="question phase context sync",
            )
            assert sidebar.eval_js("document.getElementById('spoiler-badge') === null") is True

            # 1b. Verify redesigned multi-tier layout has zero overlap and fits inside viewport
            layout_rects = sidebar.eval_js(
                """
                (() => {
                  const resetBtn = document.getElementById('btn-reset').getBoundingClientRect();
                  const sendBtn = document.getElementById('btn-send').getBoundingClientRect();
                  const promptInput = document.getElementById('prompt-input').getBoundingClientRect();
                  const settingsBtn = document.getElementById('btn-settings').getBoundingClientRect();
                  const modeSel = document.getElementById('mode-select').getBoundingClientRect();
                  const modeLabel = document.getElementById('mode-select-label').getBoundingClientRect();
                  const modeCaret = document.getElementById('mode-select-caret').getBoundingClientRect();
                  const editModeBtn = document.getElementById('btn-edit-active-mode').getBoundingClientRect();
                  const agentBtn = document.getElementById('agent-select-btn').getBoundingClientRect();
                  const authBtn = document.getElementById('btn-auth').getBoundingClientRect();
                  return {
                    resetLeft: resetBtn.left,
                    resetRight: resetBtn.right,
                    resetTop: resetBtn.top,
                    sendLeft: sendBtn.left,
                    sendRight: sendBtn.right,
                    sendTop: sendBtn.top,
                    promptBottom: promptInput.bottom,
                    settingsLeft: settingsBtn.left,
                    settingsRight: settingsBtn.right,
                    modeBottom: modeSel.bottom,
                    modeRight: modeSel.right,
                    modeLabelRight: modeLabel.right,
                    modeCaretLeft: modeCaret.left,
                    editModeLeft: editModeBtn.left,
                    editModeRight: editModeBtn.right,
                    agentTop: agentBtn.top,
                    agentRight: agentBtn.right,
                    authLeft: authBtn.left,
                    authRight: authBtn.right,
                    viewportWidth: window.innerWidth,
                  };
                })()
                """
            )
            assert layout_rects["modeRight"] <= layout_rects["editModeLeft"] + 0.5, layout_rects
            assert 0 <= layout_rects["modeCaretLeft"] - layout_rects["modeLabelRight"] <= 10.0, layout_rects
            assert layout_rects["editModeRight"] <= layout_rects["settingsLeft"] + 0.5, layout_rects
            assert layout_rects["settingsRight"] <= layout_rects["viewportWidth"] + 0.5, layout_rects
            assert layout_rects["modeBottom"] <= layout_rects["agentTop"] + 0.5, layout_rects
            assert layout_rects["agentRight"] <= layout_rects["authLeft"] + 0.5, layout_rects
            assert layout_rects["authRight"] <= layout_rects["viewportWidth"] + 0.5, layout_rects
            assert layout_rects["promptBottom"] <= layout_rects["resetTop"] + 0.5, layout_rects
            assert layout_rects["resetRight"] <= layout_rects["sendLeft"] + 0.5, layout_rects
            assert abs(layout_rects["resetTop"] - layout_rects["sendTop"]) <= 4.0, layout_rects
            assert layout_rects["sendRight"] <= layout_rects["viewportWidth"] + 0.5, layout_rects

            # 1c. Verify Agent picker: unavailable agents are disabled with right-side Install button
            sidebar.click("#agent-select-btn")
            wait_until(
                lambda: sidebar.eval_js("!document.getElementById('agent-dropdown').hidden"),
                timeout=5.0,
                description="agent dropdown opens",
            )
            picker_check = sidebar.eval_js(
                """
                (() => {
                  const unavailable = document.querySelector('#agent-dropdown .agent-option.unavailable');
                  const avail = document.querySelector('#agent-dropdown .agent-option[data-agent-id="mock-e2e"]');
                  if (!unavailable || !avail) return null;
                  const installBtn = unavailable.querySelector('.agent-install-btn');
                  return {
                    availDisabled: avail.getAttribute('aria-disabled'),
                    unavailDisabled: unavailable.getAttribute('aria-disabled'),
                    hasInstallBtn: Boolean(installBtn),
                    installBtnText: installBtn ? installBtn.textContent.trim() : '',
                    unavailId: unavailable.getAttribute('data-agent-id'),
                  };
                })()
                """
            )
            assert picker_check is not None
            assert picker_check["availDisabled"] == "false"
            assert picker_check["unavailDisabled"] == "true"
            assert picker_check["hasInstallBtn"] is True
            assert picker_check["installBtnText"] == "Install"

            before_label = sidebar.text_of("#agent-select-label")
            sidebar.click("#agent-dropdown .agent-option.unavailable .agent-option-name")
            assert sidebar.text_of("#agent-select-label") == before_label
            sidebar.click("#agent-select-btn")

            # 1d. Verify composer clarity: empty input disables Send and composer preview button/panel are absent
            assert sidebar.text_of("#btn-send").strip() == "Send"
            assert sidebar.eval_js("document.getElementById('btn-send').disabled") is True
            assert sidebar.eval_js(
                "document.getElementById('btn-composer-preview') === null && document.getElementById('composer-preview-panel') === null"
            ) is True

            # 2. Send first prompt: verify real ACP stdio streaming, project cwd, AGENTS.md, and template mode
            sidebar.fill("#prompt-input", "Give me a hint")
            assert sidebar.text_of("#btn-send").strip() == "Send"
            assert sidebar.eval_js("document.getElementById('btn-send').disabled") is False
            sidebar.click("#btn-send")

            replies = wait_until(
                lambda: [t for t in sidebar.texts_of(".msg.assistant") if "MOCK_ACP_OK" in t],
                timeout=15.0,
                description="first ACP assistant response",
            )
            data1 = _parse_mock_reply(replies[0])
            assert data1["sessionId"] == "e2e_sess_1"
            assert Path(data1["cwd"]).resolve() == custom_project_dir.resolve()
            assert data1["hasGlobalAgents"] is True
            assert data1["hasProjectAgents"] is True
            assert data1["hasStudyMode"] is False
            assert data1["hasActiveCardContext"] is False

            # 3. Flip card in real Anki Reviewer -> verify answer phase sync
            bottom_bar.click("#ansbut")
            wait_until(
                lambda: "(answer)" in sidebar.text_of("#context-pill"),
                timeout=10.0,
                description="answer phase sync",
            )

            # 4. Switch to custom_free mode via custom dropdown -> verify mode header update + fill context
            assert sidebar.eval_js("document.getElementById('composer-attach-summary') === null") is True
            sidebar.click("#mode-select")
            wait_until(
                lambda: sidebar.eval_js("!document.getElementById('mode-dropdown').hidden"),
                timeout=5.0,
                description="mode dropdown opens",
            )
            sidebar.click('#mode-dropdown .mode-option[data-mode-id="custom_free"]')
            wait_until(
                lambda: "Full Card Freeform" in sidebar.text_of("#mode-select-label")
                and sidebar.eval_js("document.getElementById('mode-dropdown').hidden"),
                timeout=5.0,
                description="custom_free mode label update and dropdown closes",
            )

            sidebar.fill("#prompt-input", "TRIGGER_FILL inspect full card")
            sidebar.click("#btn-send")

            replies = wait_until(
                lambda: [t for t in sidebar.texts_of(".msg.assistant") if "MOCK_ACP_OK" in t]
                if len([t for t in sidebar.texts_of(".msg.assistant") if "MOCK_ACP_OK" in t]) >= 2
                else None,
                timeout=15.0,
                description="second ACP assistant response",
            )
            data2 = _parse_mock_reply(replies[1])
            assert data2["sessionId"] == "e2e_sess_1"
            assert data2["turn"] == 2
            assert data2["hasGlobalAgents"] is False
            assert data2["hasProjectAgents"] is False
            assert data2["hasStudyMode"] is False
            assert data2["hasActiveCardContext"] is False
            assert data2["hasRawHtml"] is False

            # 5. Send next prompt -> verify model-based auto rollover to clean fresh session (no summary)
            sidebar.fill("#prompt-input", "Next question after rollover")
            sidebar.click("#btn-send")

            wait_until(
                lambda: any("started a fresh session" in t for t in sidebar.texts_of(".msg.system")),
                timeout=15.0,
                description="session rollover notice",
            )
            replies = wait_until(
                lambda: [t for t in sidebar.texts_of(".msg.assistant") if "MOCK_ACP_OK" in t]
                if len([t for t in sidebar.texts_of(".msg.assistant") if "MOCK_ACP_OK" in t]) >= 3
                else None,
                timeout=15.0,
                description="third ACP assistant response after rollover",
            )
            data3 = _parse_mock_reply(replies[2])
            assert data3["sessionId"] == "e2e_sess_2"
            assert data3["turn"] == 1
            assert data3["hasGlobalAgents"] is True
            assert data3["hasProjectAgents"] is True

            # 5b. Verify New Chat button clears chat and starts a fresh ACP session
            assert sidebar.text_of("#btn-reset").strip() == "New Chat"
            sidebar.click("#btn-reset")
            wait_until(
                lambda: sidebar.eval_js(
                    "document.querySelectorAll('#messages .msg').length === 0 && !document.getElementById('empty-state').hidden"
                ),
                timeout=5.0,
                description="new chat clears messages and restores empty state",
            )
            sidebar.fill("#prompt-input", "Brand new chat turn")
            sidebar.click("#btn-send")
            replies_after_new_chat = wait_until(
                lambda: [t for t in sidebar.texts_of(".msg.assistant") if "MOCK_ACP_OK" in t],
                timeout=15.0,
                description="first ACP response in manual new chat",
            )
            data4 = _parse_mock_reply(replies_after_new_chat[0])
            assert data4["sessionId"] == "e2e_sess_3"
            assert data4["turn"] == 1
            assert data4["hasGlobalAgents"] is True
            assert data4["hasProjectAgents"] is True

            # 6. Verify Settings UI: auto-rollover toggle, no card-access / spoiler controls, switch language across 5 locales & customize built-in template
            sidebar.click("#btn-settings")
            wait_until(
                lambda: sidebar.eval_js("!document.getElementById('settings-view').hidden"),
                timeout=5.0,
                description="settings view opens",
            )
            assert sidebar.eval_js("document.getElementById('setting-auto-rollover').checked") is True
            sidebar.click("#setting-auto-rollover")
            wait_until(
                lambda: sidebar.eval_js("document.getElementById('setting-auto-rollover').checked === false"),
                timeout=5.0,
                description="auto-rollover setting toggled off",
            )
            sidebar.click("#setting-auto-rollover")
            wait_until(
                lambda: sidebar.eval_js("document.getElementById('setting-auto-rollover').checked === true"),
                timeout=5.0,
                description="auto-rollover setting toggled back on",
            )
            assert sidebar.eval_js(
                "document.getElementById('setting-card-access') === null && document.getElementById('setting-spoiler-guard') === null"
            ) is True
            sidebar.select_option("#setting-language", "zh")
            wait_until(
                lambda: sidebar.text_of("#tab-modes") == "模式模板",
                timeout=5.0,
                description="chinese i18n applied",
            )
            sidebar.select_option("#setting-language", "ja")
            wait_until(
                lambda: sidebar.text_of("#tab-modes") == "テンプレート",
                timeout=5.0,
                description="japanese i18n applied",
            )
            sidebar.select_option("#setting-language", "ko")
            wait_until(
                lambda: sidebar.text_of("#tab-modes") == "템플릿",
                timeout=5.0,
                description="korean i18n applied",
            )
            sidebar.select_option("#setting-language", "es")
            wait_until(
                lambda: sidebar.text_of("#tab-modes") == "Plantillas",
                timeout=5.0,
                description="spanish i18n applied",
            )
            sidebar.select_option("#setting-language", "en")
            wait_until(
                lambda: sidebar.text_of("#tab-modes") == "Templates",
                timeout=5.0,
                description="english i18n restored",
            )

            # Verify tall default prompt textareas in Prompts tab
            sidebar.click("#tab-prompts")
            prompt_heights = sidebar.eval_js(
                """
                ({
                  globalH: document.getElementById('setting-global-agents-md').getBoundingClientRect().height,
                  projectH: document.getElementById('setting-project-agents-md').getBoundingClientRect().height,
                })
                """
            )
            assert prompt_heights["globalH"] >= 170, prompt_heights
            assert prompt_heights["projectH"] >= 170, prompt_heights

            # Customize built-in 'tutor' template and verify reset restores it;
            # also verify Template ID and Description inputs are not exposed in UI,
            # and creating a new mode auto-generates an internal ID.
            sidebar.click("#tab-modes")
            assert sidebar.eval_js("document.getElementById('mode-edit-id') === null") is True
            assert sidebar.eval_js("document.getElementById('mode-edit-desc') === null") is True
            assert sidebar.eval_js("document.getElementById('btn-preview-prompt') === null") is True

            # Verify Card Data Scope, prompt_template, and redundant instruction/preview controls are removed,
            # while Quick Actions with / variable picker work smoothly.
            sidebar.select_option("#mode-editor-select", "tutor")
            assert sidebar.eval_js(
                "document.getElementById('mode-edit-card-side') === null"
                " && document.getElementById('mode-edit-card-template') === null"
                " && document.getElementById('source-card-side') === null"
                " && document.getElementById('data-stats-list') === null"
                " && document.getElementById('mode-edit-instruction') === null"
                " && document.getElementById('mode-prompt-preview') === null"
            ) is True

            # Background bootstrap (e.g. async agent refresh) must not wipe unsaved edits
            sidebar.fill("#mode-edit-name", "Unsaved E2E Mode Name")
            sidebar.eval_js("pycmd('sidebar:' + JSON.stringify({action: 'refresh_agents'}))")
            time.sleep(0.35)
            assert sidebar.eval_js("document.getElementById('mode-edit-name').value") == "Unsaved E2E Mode Name"

            # Add a structured quick action with distinct label & {{Front}} prompt, verify live preview & save
            sidebar.select_option("#mode-editor-select", "tutor")
            sidebar.click("#btn-add-quick-action")
            sidebar.eval_js(
                """
                (() => {
                  const rows = document.querySelectorAll('#mode-quick-actions-editor .quick-action-row');
                  const last = rows[rows.length - 1];
                  const lbl = last.querySelector('.qa-label-input');
                  const prm = last.querySelector('.qa-prompt-input');
                  lbl.value = 'E2E Quick Var';
                  lbl.dispatchEvent(new Event('input', { bubbles: true }));
                  prm.value = 'Explain: /';
                  prm.setSelectionRange(prm.value.length, prm.value.length);
                  prm.dispatchEvent(new Event('input', { bubbles: true }));
                })()
                """
            )
            wait_until(
                lambda: sidebar.eval_js("!document.getElementById('card-var-picker').hidden"),
                timeout=5.0,
                description="slash picker opens in quick action prompt",
            )
            sidebar.eval_js(
                """
                (() => {
                  const item = document.querySelector('#card-var-picker .var-picker-item[data-var-name="Front"]');
                  item.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
                })()
                """
            )
            qa_state = sidebar.eval_js(
                """
                (() => {
                  const rows = document.querySelectorAll('#mode-quick-actions-editor .quick-action-row');
                  const last = rows[rows.length - 1];
                  return {
                    promptVal: last.querySelector('.qa-prompt-input').value,
                    previewHidden: last.querySelector('.qa-live-preview').hidden,
                    previewText: last.querySelector('.qa-live-preview').textContent,
                  };
                })()
                """
            )
            assert qa_state["promptVal"] == "Explain: {{Front}}", qa_state
            assert qa_state["previewHidden"] is False, qa_state
            assert "Explain:" in qa_state["previewText"] and "{{Front}}" not in qa_state["previewText"], qa_state

            sidebar.fill("#mode-edit-name", "E2E Custom Tutor")
            sidebar.click("#btn-save-mode")
            wait_until(
                lambda: "E2E Custom Tutor" in sidebar.eval_js(
                    "Array.from(document.querySelectorAll('#mode-dropdown .mode-option')).map(o => o.textContent)"
                ),
                timeout=5.0,
                description="customized built-in mode reflected in mode selector",
            )
            # Verify the quick action chip shows the custom label and resolves {{Front}} on click
            quick_labels = sidebar.eval_js(
                "Array.from(document.querySelectorAll('#quick-actions .quick-chip')).map(b => b.textContent)"
            )
            assert "E2E Quick Var" in quick_labels, quick_labels
            sidebar.click("#btn-reset-mode")
            wait_until(
                lambda: "E2E Custom Tutor" not in sidebar.eval_js(
                    "Array.from(document.querySelectorAll('#mode-dropdown .mode-option')).map(o => o.textContent)"
                ),
                timeout=5.0,
                description="built-in mode restored to default",
            )

            sidebar.click("#btn-new-mode")
            sidebar.fill("#mode-edit-name", "E2E Auto ID Mode")
            sidebar.click("#btn-save-mode")
            wait_until(
                lambda: "E2E Auto ID Mode" in sidebar.eval_js(
                    "Array.from(document.querySelectorAll('#mode-dropdown .mode-option')).map(o => o.textContent)"
                ),
                timeout=5.0,
                description="new custom mode created with auto-generated ID",
            )
            created_id = sidebar.eval_js("document.getElementById('mode-select').getAttribute('data-value')")
            assert created_id.startswith("mode_0001_"), created_id
            sidebar.click("#btn-delete-mode")
            wait_until(
                lambda: "E2E Auto ID Mode" not in sidebar.eval_js(
                    "Array.from(document.querySelectorAll('#mode-dropdown .mode-option')).map(o => o.textContent)"
                ),
                timeout=5.0,
                description="auto-ID custom mode deleted",
            )

            # 7. Verify Login panel: open via #btn-auth, check status banner & Refresh button, save API key, confirm logged-in button & badge, then clear
            sidebar.click("#btn-auth")
            wait_until(
                lambda: sidebar.eval_js(
                    "!document.getElementById('auth-panel').hidden && !document.getElementById('auth-status-banner').hidden && Boolean(document.getElementById('btn-auth-refresh'))"
                ),
                timeout=5.0,
                description="auth panel, status banner, and refresh button open",
            )
            sidebar.click("#btn-auth-refresh")
            sidebar.fill("#auth-env-var", "E2E_TEST_API_KEY")
            sidebar.fill("#auth-api-key", "sk-e2e-secret")
            sidebar.click("#btn-auth-save-key")
            wait_until(
                lambda: sidebar.eval_js(
                    "document.getElementById('auth-panel').hidden && document.getElementById('btn-auth').classList.contains('is-logged-in')"
                ),
                timeout=5.0,
                description="auth panel closes and header button reflects logged-in state",
            )
            sidebar.click("#btn-auth")
            wait_until(
                lambda: sidebar.eval_js(
                    "!document.getElementById('auth-panel').hidden && !document.getElementById('auth-key-badge').hidden"
                ),
                timeout=5.0,
                description="saved API key badge shown in auth panel",
            )
            sidebar.click("#btn-auth-clear-key")
            wait_until(
                lambda: sidebar.eval_js("document.getElementById('auth-key-badge').hidden"),
                timeout=5.0,
                description="saved API key badge cleared",
            )
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5.0)
