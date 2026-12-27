<div align="center">

# Anki Agent Sidebar (ACP)

**Anki Desktop をマルチモーダル AI 学習パートナーへ — Agent Client Protocol (ACP) 対応**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20言語対応-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#開発とテスト)

<p id="-languages">
  <a href="../../README.md">English</a> ·
  <a href="README.zh.md">简体中文</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <b>日本語</b> ·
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
  <img src="../media/youtube_thumbnail.png" alt="Anki Agent Sidebar プロモーション動画プレビュー" width="880" />
</a>

*上の画像をクリックすると 1080p ナレーション付きデモ動画（[`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)）を再生できます。*

</div>

---

## Anki Agent Sidebar の特長

**Anki Agent Sidebar** は **Anki Desktop** 内にドッキング可能な AI サイドバーを追加し、オープン規格 **Agent Client Protocol (ACP)** 経由でローカル CLI/IDE エージェント（Claude Code、OpenAI Codex、Gemini CLI、OpenCode、GitHub Copilot CLI、Cursor Agent、Qwen Code、Kimi CLI、DeepSeek Harness、Goose など 16 種類以上）と連携します。

カードをブラウザへコピーする手間は不要です。復習中のカード状態とリアルタイム同期し、**14 個の内蔵 Anki MCP ツール**でフィールドや `revlog` 学習履歴をオンデマンド参照。Anki 標準 TTS による**リスニング出題・音声再生**、ACP 対応モデルでの**音声入力**、さらに**2段階 Diff プレビュー＋Anki 標準 Undo（`Cmd+Z` / `Ctrl+Z`）**による安全なノート追記まで完結します。

---

## 実践ユースケース

### 1. 外国語イマージョン学習 — 日本語シーン画像カード（英語話者向け）

京都の喫茶店シーン画像付きカードを見ながら、英語で自然なニュアンスや敬語表現を学べます。

- **デッキ**：`Japanese::Immersion`（シーン画像・例文・読み・英訳・ノート）
- **学習フロー**：
  1. **ACP 音声入力**で `窓際の席が空いていたら、そこに座りたいんですが。` を発話し、ピッチと `〜ていたら` / `〜たいんですが` のニュアンス解説を依頼。
  2. エージェントが英語で文法・文化的ニュアンスを解説し、`play_audio` で **`ja-JP` シャドーイング音声カード**（`0.8x / 1x / 1.2x` 再生速度切替）を表示。
  3. `propose_note_patch` でノート追記とタグ追加の Diff プレビューを提案し、**Apply to Card** を押すだけで安全にカードへ反映（Undo 対応）。

![日本語イマージョン学習デモ](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>アニメーションデモを見る（日本語イマージョン学習）</summary>

![日本語イマージョン学習 GIF](../media/previews/demo_japanese.gif)

</details>

---

### 2. 英単語ドリル — AI によるリスニング問題・文法問題（中国語 UI）

単語を眺めるだけの復習から、毎回復習カードに合わせて AI が**リスニング問題（スクリプト非表示）**や**類義語・文法問題**を自動出題する演習へ変えます。

- **デッキ**：`英语词汇::雅思核心`（例：`ambiguous /æmˈbɪɡjuəs/ adj.`）
- **カスタム学習モード（`user_files/modes/en_quiz_coach.json`）**：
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
- **学習フロー**：
  1. カード表面は**ネタバレ防止のブラインド表示**のまま。**`出听力题`** を押すと `get_current_card` と `play_audio`（`hideTranscript: true`, `lang: "en-US"`）でスクリプト非表示のリスニング問題を出題。
  2. `B` と回答してスクリプトを確認し、続けて **`出语法题`** で類義語空欄補充に挑戦。
  3. `A` と回答すると、エージェントが `get_study_history` も踏まえて**多角的な習熟度評価**を行い、`reviewer_action` で**自動めくり（`show_answer`）**して答えを表示後、**自動評価 `Good (3)`（`answer_card`）**で次のカードへ進めます。

![英語リスニング問題デモ](../media/screenshots/demo_english_listening_quiz.png)
![英語文法・類義語ドリルデモ](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>アニメーションデモを見る（英語リスニング＆文法ドリル）</summary>

![英単語クイズ GIF](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. 英語条文の暗唱チェック — 米国憲法修正第4条（英語 UI・英語学習）

法律条文や専門規定を、カードの答えをめくる前にネタバレなしで一字一句チェックできます。

- **デッキ**：`Law::US Constitutional Law`（問題面のまま暗唱）
- **学習フロー**：
  1. サイドバーに記憶した修正第4条（Search & Seizure / Warrant Clause）をテキストで入力。
  2. エージェントが `get_current_card` で隠された原文を取得し、**条項別チェック表**（完全一致 `✅`・一部不足 `⚠️`・欠落 `❌ supported by Oath or affirmation`）を出力。
  3. 抜けていた **Warrant Clause の正確な原文**をハイライトして `Hard` 評価を提案し、`reviewer_action`（`show_answer`）で自動的にカードをめくって並べて比較できます。

![英語条文暗唱チェックデモ](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>アニメーションデモを見る（英語条文暗唱チェック）</summary>

![条文暗唱チェック GIF](../media/previews/demo_law_statute.gif)

</details>

---

## 音声入力・音声再生（ACP とモデルの対応状況に自動適応）

| 機能 | 仕組み | ACP / モデル要件 |
| :--- | :--- | :--- |
| **音声入力（マイクボタン）** | 16 kHz モノラル WAV を録音（WebView `AudioContext` ＋ Anki 標準レコーダーフォールバック）し、ACP `{"type": "audio", "mimeType": "audio/wav", "data": "<base64>"}` ブロックを送信。 | エージェントが `promptCapabilities.audio = true` を宣言している場合に自動有効化。テキスト専用エージェントでは無効状態とツールチップを表示。 |
| **ACP ネイティブ音声出力** | `ContentBlock::Audio` をチャット内で直接再生（シークバー・速度調整付き）。 | 音声ブロックを返す ACP エージェント／モデルで自動動作。 |
| **リスニング問題・TTS（`play_audio` MCP）** | テキスト専用エージェントを含む全エージェントから `play_audio`（または ```` ```anki-audio ````）で Anki 標準 TTS / メディアを再生。`hideTranscript: true` でスクリプト非表示に対応。 | **すべて**の ACP エージェント・モデルで利用可能。 |
| **返信の読み上げボタン** | 完了した各 AI メッセージ右下のスピーカーアイコンから言語自動判定で読み上げ再生。 | **すべて**の ACP エージェント・モデルで利用可能。 |

---

## Magpie ローカルゲートウェイ対応

- **Magpie** ローカルゲートウェイ（既定 `127.0.0.1:3425`）経由でルーティングされた CLI 設定・環境変数（Claude Code、Codex、Gemini CLI、OpenCode、DeepSeek Harness、Qwen Code、Cline など）を自動検出します。
- サイドバーに **Magpie 接続中 / 未起動** ステータスを表示し、Magpie 起動後にワンクリックで更新できます。
- ACP アダプタ側がモデル一覧を返さない場合も、Magpie の `/v1/models` から自動でモデル候補を取得し、サイドバーのモデル選択メニューに反映します。

---

## クイックスタート

1. パッケージをビルド：`python3.13 scripts/package_addon.py`
2. `dist/anki_agent_sidebar.ankiaddon` をダブルクリック（または Anki の **ツール → アドオン → ファイルからインストール...**）。
3. Anki を再起動し、上部ツールバーの **Agent** からサイドバーを開いて開始します。

## 開発とテスト

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
