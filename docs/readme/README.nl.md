<div align="center">

# Anki Agent Sidebar (ACP)

**Maak van Anki Desktop een multimodale AI-studiepartner — via Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20Talen-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#ontwikkeling-en-tests)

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
  <a href="README.pl.md">Polski</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <b>Nederlands</b> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.th.md">ภาษาไทย</a> ·
  <a href="README.cs.md">Čeština</a> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="Voorbeeld van de Anki Agent Sidebar promovideo" width="880" />
</a>

*Klik hierboven voor de volledige 1080p-demo met voice-over ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Waarom Anki Agent Sidebar?

**Anki Agent Sidebar** integreert een AI-zijbalk direct in **Anki Desktop** via het open **Agent Client Protocol (ACP)** en werkt met lokale CLI/IDE-agents zoals Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness en Goose.

Synchroniseert je actieve kaart live, leest velden en leergeschiedenis (`revlog`) via **14 ingebouwde Anki MCP-tools**, speelt luisteroefeningen af via Anki TTS, ondersteunt **spraakinvoer** bij geschikte ACP-agents en past notities veilig aan met **Diff-voorbeeld en native Ongedaan maken (`Cmd+Z` / `Ctrl+Z`)**.

---

## Praktijkvoorbeelden

### 1. Vreemde talen leren — Japanse beeldkaart *(Engelstalige gebruiker)*

Oefen Japanse zinnen bij echte scènes met duidelijke uitleg over nuance en beleefdheid in het Engels.

- **Deck**: `Japanese::Immersion` (Kyoto caféscène + zin + uitspraak + betekenis + notities)
- **Stappen**:
  1. Spreek `窓際の席が空いていたら、そこに座りたいんですが。` in via **ACP-spraakinvoer** voor feedback op uitspraak en `〜ていたら` / `〜たいんですが`.
  2. De agent legt de beleefde vorm uit in het Engels en voegt via `play_audio` een **`ja-JP`-audiokaart** (`0.8x / 1x / 1.2x`) toe.
  3. Met `propose_note_patch` wordt een Diff-voorstel getoond — klik op **Apply to Card** om met Undo op te slaan.

![Demo Japans leren](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Bekijk animatie (Japans leren)</summary>

![Animatie Japans](../media/previews/demo_japanese.gif)

</details>

---

### 2. Engelse woordenschat — AI-luister- en grammaticavragen *(Chinese interface)*

Verander elke herhaling in een actieve luisteroefening (met verborgen transcript) en grammaticatoets.

- **Deck**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Aangepaste modus (`user_files/modes/en_quiz_coach.json`)**:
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
- **Stappen**:
  1. De voorkant blijft in **blinde modus** (woord en betekenis blijven verborgen). Klik op **`出听力题`** — de agent leest de kaart via `get_current_card`, roept `play_audio` (`hideTranscript: true`, `lang: "en-US"`) aan en maakt een luistervraag.
  2. Antwoord `B`, bekijk het transcript en klik op **`出语法题`** voor een grammaticavraag.
  3. Na antwoord `A` bekijkt de agent `get_study_history`, geeft een **volledige beheersingsbeoordeling**, **draait de kaart automatisch om** (`reviewer_action: show_answer`) en **beoordeelt deze met `Good (3)`** (`reviewer_action: answer_card`).

![Demo luisteroefening Engels](../media/screenshots/demo_english_listening_quiz.png)
![Demo grammaticaoefening Engels](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Bekijk animatie (Luister- en grammaticaquiz)</summary>

![Animatie Engelse quiz](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Wetteksten uit het hoofd leren — Vierde Amendement VS *(Engels)*

Controleer letterlijke recitatie van artikelen zonder spoilers voordat je de kaart omdraait.

- **Deck**: `Law::US Constitutional Law` (Vraagzijde)
- **Stappen**:
  1. Typ het Vierde Amendement uit je hoofd in de zijbalk.
  2. De agent leest de verborgen tekst via `get_current_card` en maakt een **clausule-voor-clausule controle** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Markeert de **letterlijke tekst van de Warrant Clause**, adviseert `Hard` en draait de kaart automatisch om via `reviewer_action` (`show_answer`).

![Demo wettekst reciteren](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Bekijk animatie (Wettekst reciteren)</summary>

![Animatie wettekst](../media/previews/demo_law_statute.gif)

</details>

---

## Spraakinvoer & audio-afspelen (ACP-gestuurd)

| Functie | Werking | ACP / Modelvereiste |
| :--- | :--- | :--- |
| **Spraakinvoer (Microfoon)** | Neemt 16 kHz mono WAV op (`AudioContext` + Anki-fallback) en stuurt een ACP-`audio`-blok. | Automatisch actief bij `promptCapabilities.audio = true`. |
| **Native ACP-audio** | Speelt `ContentBlock::Audio` inline af met voortgangsbalk en snelheidskeuze. | Automatisch bij audio-ondersteunende agents/modellen. |
| **Luisteroefeningen & TTS (`play_audio` MCP)** | Elke ACP-agent kan `play_audio` (of ```` ```anki-audio ````) gebruiken met Anki TTS of `collection.media` en `hideTranscript: true`. | Werkt met **alle** ACP-agents en modellen. |
| **Voorlezen van antwoorden** | Luidsprekerknop op elk antwoord met automatische taaldetectie. | Werkt met **alle** ACP-agents en modellen. |

---

## Ondersteuning voor Magpie Local Gateway

- Detecteert automatisch CLI-configuraties en omgevingsvariabelen die via een lokale **Magpie**-gateway lopen (standaard `127.0.0.1:3425`, voor o.a. Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code en Cline).
- Toont live de **Magpie**-status (verbonden / offline) in de zijbalk met één-klik vernieuwen.
- Haalt automatisch beschikbare modellen op via `/v1/models` van Magpie voor de modelkiezer in de zijbalk.

---

## Snel aan de slag

1. Bouw de add-on: `python3.13 scripts/package_addon.py`
2. Installeer `dist/anki_agent_sidebar.ankiaddon` (**Extra → Add-ons → Installeren uit bestand...**).
3. Herstart Anki en klik bovenaan op **Agent**.

## Ontwikkeling en tests

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
