<div align="center">

# Anki Agent Sidebar (ACP)

**Anki Desktop을 멀티모달 AI 학습 파트너로 — Agent Client Protocol (ACP) 기반**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20언어-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#개발-및-테스트)

<p id="-languages">
  <a href="../../README.md">English</a> ·
  <a href="README.zh.md">简体中文</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <b>한국어</b> ·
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
  <img src="../media/youtube_thumbnail.png" alt="Anki Agent Sidebar 홍보 영상 미리보기" width="880" />
</a>

*위 이미지를 클릭해 1080p 내레이션 데모 영상([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4))을 확인하세요.*

</div>

---

## 왜 Anki Agent Sidebar인가요?

**Anki Agent Sidebar**는 **Anki Desktop** 안에 도킹형 AI 사이드바를 통합하고, 개방형 **Agent Client Protocol (ACP)**를 통해 Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness, Goose 등 16개 이상의 로컬 AI 에이전트를 연결합니다.

카드를 복사해 브라우저로 옮길 필요 없이 실시간 복습 상태와 동기화되며, **14개 내장 Anki MCP 도구**로 카드 필드와 복습 이력(`revlog`)을 조회하고, Anki 내장 TTS로 **듣기 문제 및 발음 재생**, ACP 지원 모델에서의 **음성 입력**, 그리고 **2단계 Diff 미리보기 + 기본 실행 취소(`Cmd+Z` / `Ctrl+Z`)**로 안전하게 노트를 보강할 수 있습니다.

---

## 실제 학습 활용 예시

### 1. 외국어 몰입 학습 — 일본어 장면 이미지 카드 *(영어 학습자)*

실제 일본어 장면 이미지 카드를 보며 영어로 자연스러운 뉘앙스와 문법 피드백을 받습니다.

- **덱**: `Japanese::Immersion` (교토 킷사텐 장면 이미지 + 일본어 예문 + 읽기 + 영어 뜻 + 노트)
- **진행 과정**:
  1. **ACP 음성 입력**으로 `窓際の席が空いていたら、そこに座りたいんですが。`를 말하고 발음과 `〜ていたら`, `〜たいんですが`의 뉘앙스 해설을 요청합니다.
  2. 에이전트가 영어로 공손한 요청 표현을 설명하고, `play_audio`로 **`ja-JP` 섀도잉 오디오 카드**(`0.8x / 1x / 1.2x`)를 첨부합니다.
  3. `propose_note_patch`로 노트 보강 Diff 카드를 제안하면 **Apply to Card** 클릭 한 번으로 반영됩니다(Undo 지원).

![일본어 몰입 학습 데모](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>애니메이션 데모 보기 (일본어 몰입 학습)</summary>

![일본어 몰입 학습 GIF](../media/previews/demo_japanese.gif)

</details>

---

### 2. 영단어 연습 — AI 실시간 듣기·문법 퀴즈 *(중국어 UI 학습자)*

단어 암기를 매 복습마다 AI가 새 **듣기 문제(스크립트 숨김)**와 **혼동 어휘 문법 문제**를 출제하는 능동 훈련으로 바꿉니다.

- **덱**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **사용자 정의 모드 (`user_files/modes/en_quiz_coach.json`)**:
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
- **진행 과정**:
  1. 카드 앞면은 **스포일러 방지 블라인드 상태**를 유지합니다. **`出听力题`** 클릭 시 `get_current_card`와 `play_audio`(`hideTranscript: true`, `lang: "en-US"`)로 듣기 퀴즈를 출제합니다.
  2. `B`로 답하고 스크립트를 확인한 뒤, **`出语法题`**으로 혼동 어휘 빈칸 문제를 풉니다.
  3. `A`를 제출하면 에이전트가 `get_study_history`까지 반영해 **종합 숙련도 평가**를 제시하고, `reviewer_action`으로 **자동 카드 뒤집기(`show_answer`)** 후 **`Good (3)` 자동 평가(`answer_card`)**까지 완료합니다.

![영어 듣기 퀴즈 데모](../media/screenshots/demo_english_listening_quiz.png)
![영어 문법 퀴즈 데모](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>애니메이션 데모 보기 (영어 듣기 및 문법 퀴즈)</summary>

![영단어 퀴즈 GIF](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. 영어 법조문 암송 — 미국 수정헌법 제4조 조항별 검증 *(영어 UI·영어 학습)*

카드를 뒤집기 전 스포일러 없이 정확한 조문 암송 여부를 검증합니다.

- **덱**: `Law::US Constitutional Law` (질문 면 유지)
- **진행 과정**:
  1. 사이드바에 기억나는 수정헌법 제4조 조문을 텍스트로 입력합니다.
  2. 에이전트가 `get_current_card`로 숨겨진 원문을 확인한 뒤 **조항별 정확도 감사표**(`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation` 누락)를 출력합니다.
  3. 누락된 **Warrant Clause 원문**을 강조하고 `Hard` 평가를 제안한 뒤 `reviewer_action`(`show_answer`)으로 카드를 자동 뒤집어 대조합니다.

![법조문 암송 데모](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>애니메이션 데모 보기 (영어 법조문 암송)</summary>

![법조문 암송 GIF](../media/previews/demo_law_statute.gif)

</details>

---

## 음성 입력 및 오디오 재생 (ACP·모델 지원 자동 감지)

| 기능 | 동작 방식 | ACP / 모델 요구사항 |
| :--- | :--- | :--- |
| **음성 입력 (마이크 버튼)** | 16 kHz 모노 WAV 녹음(WebView `AudioContext` + Anki 네이티브 녹음기 폴백) 후 ACP `audio` 콘텐츠 블록으로 전송. | 활성 에이전트가 `promptCapabilities.audio = true`를 선언할 때 자동 활성화. 텍스트 전용 에이전트는 비활성화 및 안내 툴팁 표시. |
| **ACP 네이티브 오디오 출력** | 응답의 `ContentBlock::Audio`를 재생바·배속 조절기와 함께 인라인 표시. | 오디오 블록을 반환하는 ACP 에이전트/모델에서 자동 작동. |
| **듣기 퀴즈 & TTS (`play_audio` MCP)** | 모든 ACP 에이전트에서 `play_audio`(또는 ```` ```anki-audio ````)로 Anki TTS / 미디어 재생 및 `hideTranscript: true` 지원. | **모든** ACP 에이전트 및 모델 지원. |
| **메시지 읽어주기** | 완료된 AI 응답 하단 스피커 아이콘으로 언어 자동 감지 후 즉시 낭독. | **모든** ACP 에이전트 및 모델 지원. |

---

## Magpie 로컬 게이트웨이 지원

- 로컬 **Magpie** 게이트웨이(기본 `127.0.0.1:3425`)를 경유하도록 설정된 CLI 구성 및 환경 변수(Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code, Cline 등)를 자동 감지합니다.
- 사이드바에 **Magpie 연결됨 / 오프라인** 상태를 실시간 표시하며, Magpie 실행 후 한 번의 클릭으로 새로고침할 수 있습니다.
- ACP 어댑터가 모델 목록을 제공하지 않을 경우 Magpie `/v1/models` 엔드포인트에서 사용 가능한 모델을 자동으로 불러와 사이드바 모델 선택기에 표시합니다.

---

## 빠른 시작

1. 애드온 패키징: `python3.13 scripts/package_addon.py`
2. `dist/anki_agent_sidebar.ankiaddon` 실행 (또는 Anki **도구 → 애드온 → 파일에서 설치...**).
3. Anki 재시작 후 상단 툴바의 **Agent**를 클릭해 사이드바를 엽니다.

## 개발 및 테스트

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
