<div align="center">

# Anki Agent Sidebar (ACP)

**將 Anki Desktop 升級為多模態 AI 伴學夥伴 — 基於 Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20種語言-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#開發與測試)

<p id="-languages">
  <a href="../../README.md">English</a> ·
  <a href="README.zh.md">简体中文</a> ·
  <b>繁體中文</b> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.pt-br.md">Português (BR)</a> ·
  <a href="README.ru.md">Русский</a><br/>
  <a href="README.it.md">Italiano</a> ·
  <a href="README.pl.md">Polski</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.nl.md">Nederlands</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.th.md">ภาษาไทย</a> ·
  <a href="README.cs.md">Čeština</a> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="Anki Agent Sidebar 宣傳影片預覽" width="880" />
</a>

*點擊上方觀看完整 1080p 旁白示範影片（[`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)）。*

</div>

---

## 為什麼選擇 Anki Agent Sidebar？

**Anki Agent Sidebar** 將可停靠的 AI 側邊欄直接內建於 **Anki Desktop**，透過開放標準 **Agent Client Protocol (ACP)** 統一串接各大本機 CLI/IDE Agent（Claude Code、OpenAI Codex、Gemini CLI、OpenCode、GitHub Copilot CLI、Cursor Agent、Qwen Code、Kimi CLI、DeepSeek Harness、Goose 等）。

不必反覆複製卡片內容到瀏覽器，AI 學習夥伴會即時掌握複習進度，透過 **14 個內嵌 Anki MCP 工具**按需讀取卡片欄位與 `revlog` 複習紀錄，使用 Anki 原生 TTS 播放聽力題與跟讀音訊，在 ACP Agent／模型支援時接收**語音輸入**，並以**兩階段 Diff 預覽與原生復原（`Cmd+Z` / `Ctrl+Z`）**安全更新筆記。

---

## 真實學習場景範例

### 1. 外語沉浸學習 — 日語實景圖文卡（英語學習者）

結合日語場景圖文卡進行沉浸記憶，並以英語獲得道地語氣與文法解析。

- **範例牌組**：`Japanese::Immersion`（京都喫茶店場景圖 + 日語例句 + 讀音 + 英文釋義 + 筆記）
- **操作流程**：
  1. 使用 **ACP 語音輸入** 朗讀例句 `窓際の席が空いていたら、そこに座りたいんですが。`，請 AI 檢查發音並拆解 `〜ていたら` 與 `〜たいんですが` 的委婉語氣。
  2. AI 以英語解析文法細節，並呼叫 `play_audio` 附上 **`ja-JP` 跟讀播放器**（支援 `0.8x / 1x / 1.2x` 倍速）。
  3. AI 透過 `propose_note_patch` 提交筆記補充 Diff 預覽（含標籤 `polite_request`、`n3_grammar`），點擊 **Apply to Card** 即可寫回卡片並支援原生復原。

![日語沉浸學習示範](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>展開觀看動態示範（日語沉浸學習）</summary>

![日語沉浸學習動圖](../media/previews/demo_japanese.gif)

</details>

---

### 2. 英語單字練習 — AI 即時出聽力題與文法題（中文介面）

每次複習單字都能讓 AI 現場出題：包含**隱藏逐字稿的情境聽力題**與**易混淆詞文法填空題**。

- **範例牌組**：`英语词汇::雅思核心`（例如 `ambiguous /æmˈbɪɡjuəs/ adj.`）
- **自訂模式範本（`user_files/modes/en_quiz_coach.json`）**：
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
- **操作流程**：
  1. 卡片正面維持**防劇透盲測狀態**（隱藏單字與釋義）。點擊 **`出听力题`** — AI 呼叫 `get_current_card` 與 `play_audio`（`hideTranscript: true`、`lang: "en-US"`），產生折疊逐字稿聽力卡與四選一聽力題。
  2. 回覆 `B` 即刻批改並展開逐字稿精聽，再點 **`出语法题`** 完成易混淆詞填空。
  3. 作答 `A` 後，AI 結合 `get_study_history` 輸出**全方位熟悉度評價**，並透過 `reviewer_action` **自動翻卡**（`show_answer`）揭曉答案與**自動評分 `Good (3)`**（`answer_card`）推進下一張。

![英語聽力出題示範](../media/screenshots/demo_english_listening_quiz.png)
![英語文法辨析示範](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>展開觀看動態示範（英語聽力與文法練習）</summary>

![英語單字刷題動圖](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. 英文條文背誦 — 美國憲法第四修正案逐款核對（英語介面與內容）

在不翻面劇透的前提下進行精準條文背誦核對，適用於法律、醫學指南與專業規範。

- **範例牌組**：`Law::US Constitutional Law`（卡片維持在問題面）
- **操作流程**：
  1. 在側邊欄以文字憑記憶默寫第四修正案核心條款。
  2. AI 呼叫 `get_current_card` 比對隱藏的條文原文，列出 **逐條準確度核對表**（精準命中 `✅`、部分改述 `⚠️`、遺漏關鍵詞 `❌ supported by Oath or affirmation`）。
  3. AI 標出遺漏的 **Warrant Clause 原文重點**、建議評分 `Hard`，並透過 `reviewer_action`（`show_answer`）自動翻卡對照原文。

![英文條文背誦示範](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>展開觀看動態示範（英文條文背誦核對）</summary>

![英文條文背誦動圖](../media/previews/demo_law_statute.gif)

</details>

---

## 語音輸入與語音播放（依 ACP 與模型支援程度自動適配）

| 功能 | 運作方式 | ACP／模型需求 |
| :--- | :--- | :--- |
| **語音輸入（麥克風按鈕）** | 錄製 16 kHz 單聲道 WAV（WebView `AudioContext` 錄音並附 Anki 原生錄音備援），透過 ACP `{"type": "audio", "mimeType": "audio/wav", "data": "<base64>"}` 傳送。 | 當使用中的 ACP Agent 宣告 `promptCapabilities.audio = true` 時自動啟用；純文字 Agent 會清楚標示未支援。 |
| **ACP 原生音訊輸出** | 解析串流或回應中的 `ContentBlock::Audio`，於訊息內嵌可調速播放器。 | 支援音訊輸出的 ACP Agent／模型自動啟用。 |
| **聽力練習與語音朗讀（`play_audio` MCP）** | 任何 ACP Agent 皆可呼叫 `play_audio`（或輸出 ```` ```anki-audio ```` 區塊），透過 Anki 內建 TTS 或 `collection.media` 播放音訊，支援 `hideTranscript: true` 隱藏逐字稿。 | **所有** ACP Agent 與模型皆支援。 |
| **回覆一鍵朗讀** | 每則 AI 回覆右下角皆附朗讀按鈕，自動偵測語種並以 Anki 播放器朗讀。 | **所有** ACP Agent 與模型皆支援。 |

---

## Magpie 本機閘道支援

- 自動偵測透過 **Magpie** 本機閘道（預設 `127.0.0.1:3425`）轉發的 CLI 設定與環境變數（涵蓋 Claude Code、Codex、Gemini CLI、OpenCode、DeepSeek Harness、Qwen Code、Cline 等）。
- 於側邊欄即時顯示 **Magpie** 連線／離線狀態，啟動 Magpie 後可一鍵重新整理連線。
- 當 ACP Agent 未回報模型清單時，自動從 Magpie `/v1/models` 讀取可用模型並顯示於側邊欄模型選單。

---

## 快速安裝

1. 打包 `.ankiaddon`：`python3.13 scripts/package_addon.py`
2. 雙擊 `dist/anki_agent_sidebar.ankiaddon`（或於 Anki 選擇 **工具 → 附加元件 → 從檔案安裝...**）。
3. 重新啟動 Anki，點擊頂部工具列 **Agent** 開啟側邊欄並選擇本機 ACP Agent 即可開始複習。

## 開發與測試

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
