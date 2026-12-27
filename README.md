<div align="center">

# Anki Agent Sidebar (ACP)

**Turn Anki Desktop into a Multimodal AI Study Partner — Powered by Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20Locales-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#development--testing)

<p id="-languages">
  <b>English</b> ·
  <a href="docs/readme/README.zh.md">简体中文</a> ·
  <a href="docs/readme/README.zh-tw.md">繁體中文</a> ·
  <a href="docs/readme/README.ja.md">日本語</a> ·
  <a href="docs/readme/README.ko.md">한국어</a> ·
  <a href="docs/readme/README.es.md">Español</a> ·
  <a href="docs/readme/README.fr.md">Français</a> ·
  <a href="docs/readme/README.de.md">Deutsch</a> ·
  <a href="docs/readme/README.pt-br.md">Português (BR)</a> ·
  <a href="docs/readme/README.ru.md">Русский</a><br/>
  <a href="docs/readme/README.it.md">Italiano</a> ·
  <a href="docs/readme/README.pl.md">Polski</a> ·
  <a href="docs/readme/README.tr.md">Türkçe</a> ·
  <a href="docs/readme/README.vi.md">Tiếng Việt</a> ·
  <a href="docs/readme/README.nl.md">Nederlands</a> ·
  <a href="docs/readme/README.id.md">Bahasa Indonesia</a> ·
  <a href="docs/readme/README.uk.md">Українська</a> ·
  <a href="docs/readme/README.th.md">ภาษาไทย</a> ·
  <a href="docs/readme/README.cs.md">Čeština</a> ·
  <a href="docs/readme/README.ar.md">العربية</a>
</p>

<a href="docs/media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="docs/media/youtube_thumbnail.png" alt="Anki Agent Sidebar Promo Video Preview" width="880" />
</a>

*Click above to watch the full 1080p narrated walkthrough ([`anki_agent_sidebar_promo_youtube.mp4`](docs/media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Why Anki Agent Sidebar?

**Anki Agent Sidebar** embeds a dockable AI sidebar directly inside **Anki Desktop** and connects to any local CLI/IDE agent speaking the open **Agent Client Protocol (ACP)** — including Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness, Goose, and more.

Instead of copying cards into a browser tab, your AI study partner sees your live review state, reads cards and review history on demand via **14 embedded Anki MCP tools**, speaks listening exercises aloud with Anki's native TTS, accepts **voice input** when supported by your ACP agent/model, and writes improved mnemonics or grammar notes back to your deck through a **two-phase Diff preview with native Anki Undo (`Cmd+Z` / `Ctrl+Z`)**.

---

## Real-World Study Examples

### 1. Foreign Language Immersion — Japanese Visual Scene Card *(English Learner)*

Study sentence-mined Japanese anime or real-life scene cards while getting natural nuance coaching in English.

- **Deck**: `Japanese::Immersion` (Scene image + sentence + reading + meaning + notes)
- **What happens**:
  1. Speak the Japanese sentence (`窓際の席が空いていたら、そこに座りたいんですが。`) via **ACP Voice Input** and ask for pitch and grammar nuance feedback.
  2. The agent explains `〜ていたら` (ongoing conditional state) and `〜たいんですが` (soft polite café request), and attaches a playable **`ja-JP` shadowing audio card** (`0.8x / 1x / 1.2x`).
  3. The agent calls `propose_note_patch` to append the polite-form nuance and tags (`polite_request`, `n3_grammar`) — click **Apply to Card** to update the live card with full Undo support.

![Japanese Immersion Demo](docs/media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Watch animated walkthrough (Japanese Immersion)</summary>

![Japanese Immersion Animation](docs/media/previews/demo_japanese.gif)

</details>

---

### 2. English Vocabulary Practice — AI Listening & Grammar Quizzes *(Chinese Learner / 中文界面)*

Turn passive word recognition into active listening comprehension and confusable-word drills every time you review a card.

- **Deck**: `英语词汇::雅思核心` (e.g., `ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Custom Study Mode (`user_files/modes/en_quiz_coach.json`)**:
  ```json
  {
    "id": "en_quiz_coach",
    "name": "英语刷题教练",
    "output_format": "markdown",
    "quick_actions": [
      { "label": "出听力题", "prompt": "请先不要剧透，针对当前隐藏词条出一道真实情景听力题（先播放音频并隐藏原文）" },
      { "label": "出语法题", "prompt": "再针对当前词条出一道易混词语法填空题，等我作答后综合评估熟悉度并自动翻卡评分" },
      { "label": "口语造句", "prompt": "请听我用当前词条造句并评估发音与搭配" }
    ]
  }
  ```
- **What happens**:
  1. The card front stays in **blind mode** (hiding the target word and meaning so nothing is spoiled). Click **`出听力题`** — the agent reads the hidden card via `get_current_card`, calls `play_audio` (`hideTranscript: true`, `lang: "en-US"`), and generates a 4-choice listening comprehension quiz in Chinese.
  2. Reply `B` for instant grading, expand **`查看原文`** to check the spoken script, then click **`出语法题`** for a confusable-word quiz (`ambiguous` vs. `ambivalent` vs. `obscure`).
  3. After you answer `A`, the agent checks `get_study_history`, delivers a **holistic mastery evaluation** across listening & grammar, automatically **flips the card** (`reviewer_action: show_answer`) to reveal `ambiguous`, and **rates it `Good (3)`** (`reviewer_action: answer_card`) to advance seamlessly.

![English Listening Quiz Demo](docs/media/screenshots/demo_english_listening_quiz.png)
![English Grammar Quiz Demo](docs/media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Watch animated walkthrough (English Listening & Grammar Quizzes)</summary>

![English Vocab Quiz Animation](docs/media/previews/demo_english_quiz.gif)

</details>

---

### 3. Verbatim Statute & Rule Recitation — U.S. Fourth Amendment *(English Learner)*

Practice exact legal, medical, or policy provisions spoiler-free before flipping your card.

- **Deck**: `Law::US Constitutional Law` (Card stays on the **Question** side while reciting)
- **What happens**:
  1. Type your recitation of the Fourth Amendment from memory in the sidebar.
  2. The agent calls `get_current_card` to inspect the hidden statutory text and builds a **Clause-by-Clause Recitation Audit** showing exact matches (`✅`), partial phrasing (`⚠️`), and missing statutory language (`❌ supported by Oath or affirmation`).
  3. The agent highlights the verbatim **Warrant Clause** to memorize, suggests an Anki rating (`Hard`), and automatically flips the card via `reviewer_action` (`show_answer`) so you can compare side by side.

![Legal Statute Recitation Demo](docs/media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Watch animated walkthrough (Legal Statute Recitation)</summary>

![Legal Statute Recitation Animation](docs/media/previews/demo_law_statute.gif)

</details>

---

## Voice Input & Audio Playback (ACP Capability-Aware)

Audio capabilities automatically adapt to what your active ACP agent and model support:

| Feature | How It Works | ACP / Model Requirement |
| :--- | :--- | :--- |
| **Voice Input (Mic button)** | Records 16 kHz mono WAV (WebView `AudioContext` with Anki native recorder fallback) and sends an ACP `{"type": "audio", "mimeType": "audio/wav", "data": "<base64>"}` block in `session/prompt`. | Enabled automatically when the active agent advertises `agentCapabilities.promptCapabilities.audio = true` (e.g. audio-capable Gemini / multimodal ACP adapters). Text-only agents display a clear disabled state tooltip. |
| **Native ACP Audio Output** | Renders incoming ACP `ContentBlock::Audio` chunks inline with play/pause, scrub bar, and `0.8x / 1x / 1.2x` speed toggle. | Rendered automatically whenever an ACP agent/model streams audio content blocks. |
| **Listening Exercises & TTS (`play_audio` MCP tool)** | Any ACP agent (including text-only agents like Claude Code or Codex) can call `play_audio` (or emit an inline ```` ```anki-audio ```` block) to play Anki's built-in cross-platform TTS or `collection.media` audio with optional **hidden transcript** (`hideTranscript: true`). | Works with **every** ACP agent and model. |
| **Message Read-Aloud** | Every finished assistant message includes a one-click speaker icon with automatic language detection (`ja-JP`, `zh-CN`, `en-US`, `ko-KR`, `ar-SA`, `ru-RU`, etc.). | Works with **every** ACP agent and model. |

---

## Core Capabilities

- **16+ Built-in ACP Agents + Official Registry**: Claude Code, OpenAI Codex, Gemini CLI, Antigravity (`agy`), DeepSeek Harness (`dsh`), OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, Kiro CLI, Goose, Mistral Vibe, Cline CLI, Factory Droid, Pi, plus custom commands and automatic portable Node.js bootstrapping when needed.
- **Magpie Local Gateway Support**: Automatically detects CLI configs and environment variables routed through a local **Magpie** gateway (e.g., `127.0.0.1:3425` for Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code, and Cline), displays live `Magpie` / `Magpie Offline` status with one-click refresh, and fetches available models from Magpie's `/v1/models` endpoint right into the sidebar model selector.
- **14 Embedded Anki MCP Tools** (per-tool toggleable in Settings):
  - *Read*: `get_current_card`, `get_card_or_note`, `search_cards`, `search_notes`, `list_decks`, `list_note_types`, `get_study_history`
  - *Control & Audio*: `reviewer_action`, `play_audio`, `update_card_state`
  - *Safe Write*: `propose_note_patch`, `propose_new_card`, `add_tags`, `delete_notes`
- **Safe Two-Phase Note Edits**: Proposed field edits and new cards render as unified Diff cards in the sidebar and apply via Anki `CollectionOp` with native `Cmd+Z` / `Ctrl+Z` Undo.
- **Per-Deck Workspace Binding & Layered `AGENTS.md`**: Bind any deck (or parent deck hierarchy) to a local folder or Obsidian vault as the ACP `cwd`, with layered Global + Project `AGENTS.md` instructions.
- **Customizable Study Templates & `{{Field}}` Quick Actions**: Built-in Socratic Tutor, Variant MCQ, Contextual Cloze, Feynman Self-Test, Note Enrichment, and Full Card Freeform modes — all editable in Settings with live `/` variable picker.
- **Model-Aware Session Rollover**: Tracks token usage against the active model's context window and starts a fresh ACP session automatically near the limit.
- **20 UI Languages** (including RTL Arabic) following Anki's locale automatically or switchable in Settings.

---

## Quick Start

### Install in Anki Desktop (24.06+ / 25.x / 26.x)

1. Build or download `anki_agent_sidebar.ankiaddon`:
   ```bash
   python3.13 scripts/package_addon.py
   ```
2. Double-click `dist/anki_agent_sidebar.ankiaddon` (or open Anki → **Tools → Add-ons → Install from file...**).
3. Restart Anki, click **Agent** in the top toolbar to open the sidebar, pick an installed ACP agent (or click **Install** right in the dropdown), and start reviewing.

---

## Development & Testing

```bash
# Build frontend sidebar (TypeScript + Preact + Tailwind CSS v4 -> src/anki_agent_sidebar/web/)
pnpm --dir frontend install
pnpm --dir frontend typecheck && pnpm --dir frontend build

# Set up isolated Python 3.13 dev & E2E environment
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev,e2e]"

# Run unit + real Anki collection integration tests
.venv/bin/pytest -v -m "not e2e"

# Run real Anki Desktop GUI + QtWebEngine CDP E2E tests (isolated profile)
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py

# Validate & package .ankiaddon
python3.13 scripts/package_addon.py --check-only
python3.13 scripts/package_addon.py

# Regenerate real screenshots, GIF previews, and 1080p YouTube promo video
.venv/bin/python scripts/record_demos.py
.venv/bin/python scripts/build_promo_video.py
```

## Documentation Index

- [Project Engineering Guide (`AGENTS.md`)](AGENTS.md)
- [Technical Architecture & Design](docs/technical-design.md)
- [Tech Stack & ACP Ecosystem Research](docs/tech-stack-research.md)
- [Anki Add-on Development & Debugging Guide](docs/anki-addon-guide.md)
