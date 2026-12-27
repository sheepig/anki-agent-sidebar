<div align="center">

# Anki Agent Sidebar (ACP)

**Zamień Anki Desktop w multimodalnego partnera nauki AI — przez Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20języków-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#rozwój-i-testy)

<p id="-languages">
  <a href="../../README.md">English</a> ·
  <a href="README.zh.md">简体中文</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.pt-br.md">Português (BR)</a> ·
  <a href="README.ru.md">Русский</a><br/>
  <a href="README.it.md">Italiano</a> ·
  <b>Polski</b> ·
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
  <img src="../media/youtube_thumbnail.png" alt="Podgląd filmu promocyjnego Anki Agent Sidebar" width="880" />
</a>

*Kliknij powyżej, aby obejrzeć pełny film demonstracyjny 1080p z lektorem ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Dlaczego Anki Agent Sidebar?

**Anki Agent Sidebar** osadza dokowalny panel boczny AI w **Anki Desktop** i łączy się z dowolnym lokalnym agentem CLI/IDE obsługującym **Agent Client Protocol (ACP)** — Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness i Goose.

Synchronizuje aktywną kartę na żywo, odczytuje pola i historię (`revlog`) przez **14 wbudowanych narzędzi Anki MCP**, odtwarza ćwiczenia ze słuchu przez TTS Anki, obsługuje **wejście głosowe** na zgodnych agentach ACP i zapisuje poprawki przez **podgląd Diff z natywnym Cofnij (`Cmd+Z` / `Ctrl+Z`)**.

---

## Prawdziwe przykłady nauki

### 1. Immersja językowa — Japońska karta ze sceną *(Użytkownik anglojęzyczny)*

Ucz się japońskich zdań ze scenek wizualnych z objaśnieniami niuansów i gramatyki po angielsku.

- **Talia**: `Japanese::Immersion` (Scena kawiarni w Kioto + zdanie + czytanie + znaczenie + notatki)
- **Przebieg**:
  1. Wypowiedz `窓際の席が空いていたら、そこに座りたいんですが。` przez **wejście głosowe ACP** i poproś o ocenę wymowy oraz omówienie `〜ていたら` i `〜たいんですが`.
  2. Agent wyjaśnia uprzejmą formę po angielsku i dodaje **kartę audio `ja-JP`** (`0.8x / 1x / 1.2x`) przez `play_audio`.
  3. Proponuje aktualizację pola `Notes` przez `propose_note_patch` — kliknij **Apply to Card**, aby zapisać z obsługą Undo.

![Demo immersji japońskiej](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Zobacz animację (Immersja japońska)</summary>

![Animacja japońska](../media/previews/demo_japanese.gif)

</details>

---

### 2. Słownictwo angielskie — Quizy ze słuchu i gramatyki *(Interfejs chiński)*

Zamień bierne powtarzanie słówek w aktywne ćwiczenia rozumienia ze słuchu i gramatyki generowane na żywo.

- **Talia**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Własny tryb (`user_files/modes/en_quiz_coach.json`)**:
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
- **Przebieg**:
  1. Przód karty pozostaje w **trybie bez spoilerów** (słowo i znaczenie są ukryte). Kliknij **`出听力题`** — agent odczytuje kartę przez `get_current_card`, wywołuje `play_audio` (`hideTranscript: true`, `lang: "en-US"`) i tworzy test ze słuchu.
  2. Odpowiedz `B`, sprawdź transkrypcję i kliknij **`出语法题`** dla testu gramatycznego.
  3. Po odpowiedzi `A` agent sprawdza `get_study_history`, przedstawia **pełną ocenę opanowania**, **automatycznie odwraca kartę** (`reviewer_action: show_answer`) i **ocenia ją jako `Good (3)`** (`reviewer_action: answer_card`).

![Demo quizu ze słuchu](../media/screenshots/demo_english_listening_quiz.png)
![Demo quizu z gramatyki](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Zobacz animację (Słuchanie i gramatyka)</summary>

![Animacja quizu angielskiego](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Recytacja przepisów prawa — Czwarta Poprawka USA *(Angielski)*

Ćwicz dokładne brzmienie aktów prawnych bez spoilerów przed odwróceniem karty.

- **Talia**: `Law::US Constitutional Law` (Strona pytania)
- **Przebieg**:
  1. Wpisz z pamięci w panelu bocznym treść Czwartej Poprawki.
  2. Agent odczytuje ukryty oryginał przez `get_current_card` i generuje **tabelę audytu klauzul** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Wyróżnia **dokładne brzmienie Warrant Clause**, sugeruje `Hard` i automatycznie odwraca kartę przez `reviewer_action` (`show_answer`).

![Demo recytacji przepisów](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Zobacz animację (Recytacja przepisów)</summary>

![Animacja recytacji przepisów](../media/previews/demo_law_statute.gif)

</details>

---

## Wejście głosowe i odtwarzanie audio (zależne od ACP)

| Funkcja | Działanie | Wymagania ACP / modelu |
| :--- | :--- | :--- |
| **Wejście głosowe (Mikrofon)** | Nagrywa 16 kHz mono WAV (`AudioContext` + zapasowy rejestrator Anki) i wysyła blok ACP `audio`. | Włączane automatycznie przy `promptCapabilities.audio = true`. |
| **Natywne audio ACP** | Renderuje `ContentBlock::Audio` z paskiem postępu i wyborem prędkości. | Automatyczne dla agentów/modeli zwracających audio. |
| **Ćwiczenia ze słuchu i TTS (`play_audio` MCP)** | Każdy agent ACP może wywołać `play_audio` (lub ```` ```anki-audio ````) z TTS Anki lub `collection.media` i `hideTranscript: true`. | Działa ze **wszystkimi** agentami i modelami ACP. |
| **Odsłuch odpowiedzi** | Ikona głośnika przy każdej odpowiedzi z automatycznym wykrywaniem języka. | Działa ze **wszystkimi** agentami i modelami ACP. |

---

## Obsługa lokalnej bramki Magpie

- Automatycznie wykrywa konfiguracje CLI i zmienne środowiskowe kierowane przez lokalną bramkę **Magpie** (domyślnie `127.0.0.1:3425`, m.in. Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code i Cline).
- Wyświetla na żywo status **Magpie** (połączono / offline) w panelu bocznym z odświeżaniem jednym kliknięciem.
- Automatycznie pobiera listę modeli z endpointu `/v1/models` bramki Magpie do wyboru modelu w panelu.

---

## Szybki start

1. Zbuduj dodatek: `python3.13 scripts/package_addon.py`
2. Zainstaluj `dist/anki_agent_sidebar.ankiaddon` (**Narzędzia → Dodatki → Zainstaluj z pliku...**).
3. Uruchom ponownie Anki i kliknij **Agent** na górnym pasku.

## Rozwój i testy

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
