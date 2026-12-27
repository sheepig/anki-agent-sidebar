<div align="center">

# Anki Agent Sidebar (ACP)

**Proměňte Anki Desktop v multimodálního AI studijního partnera — přes Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20jazyků-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#vývoj-a-testování)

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
  <a href="README.nl.md">Nederlands</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.th.md">ภาษาไทย</a> ·
  <b>Čeština</b> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="Náhled propagačního videa Anki Agent Sidebar" width="880" />
</a>

*Klikněte výše pro přehrání 1080p ukázkového videa s komentářem ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Proč Anki Agent Sidebar?

**Anki Agent Sidebar** přináší dokovatelný AI postranní panel přímo do **Anki Desktop** a propojuje místní CLI/IDE agenty přes otevřený protokol **Agent Client Protocol (ACP)** — Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness a Goose.

Živě synchronizuje aktuální kartu, čte pole i historii opakování (`revlog`) pomocí **14 vestavěných Anki MCP nástrojů**, přehrává poslechová cvičení přes TTS v Anki, podporuje **hlasový vstup** u kompatibilních ACP agentů a bezpečně ukládá úpravy přes **Diff náhled s nativním Zpět (`Cmd+Z` / `Ctrl+Z`)**.

---

## Reálné studijní ukázky

### 1. Imerze do cizího jazyka — Japonská obrazová karta *(Anglicky mluvící student)*

Učte se japonské věty z autentických scén s jasným vysvětlením nuancí a gramatiky v angličtině.

- **Balíček**: `Japanese::Immersion` (Scéna kavárny v Kjótu + věta + čtení + význam + poznámky)
- **Průběh**:
  1. Namluvte `窓際の席が空いていたら、そこに座りたいんですが。` přes **ACP hlasový vstup** a požádejte o kontrolu výslovnosti a rozbor `〜ていたら` a `〜たいんですが`.
  2. Agent vysvětlí zdvořilou formu anglicky a připojí **`ja-JP` audio kartu** (`0.8x / 1x / 1.2x`) přes `play_audio`.
  3. Navrhne úpravu pole `Notes` přes `propose_note_patch` — kliknutím na **Apply to Card** změnu uložíte s podporou Undo.

![Ukázka japonštiny](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Zobrazit animaci (Japonská imerze)</summary>

![Animace japonštiny](../media/previews/demo_japanese.gif)

</details>

---

### 2. Procvičování anglických slovíček — AI poslechové a gramatické kvízy *(Čínské rozhraní)*

Proměňte opakování slovíček v aktivní poslechová cvičení (se skrytým přepisem) a gramatické testy.

- **Balíček**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Vlastní režim (`user_files/modes/en_quiz_coach.json`)**:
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
- **Průběh**:
  1. Přední strana karty zůstává ve **slepém režimu** (slovo i význam jsou skryté). Klikněte na **`出听力题`** — agent načte kartu přes `get_current_card`, zavolá `play_audio` (`hideTranscript: true`, `lang: "en-US"`) a vytvoří poslechovou otázku.
  2. Odpovězte `B`, projděte si přepis a klikněte na **`出语法题`** pro gramatický kvíz.
  3. Po odpovědi `A` agent vyhodnotí `get_study_history` i **celkovou úroveň znalosti**, **automaticky otočí kartu** (`reviewer_action: show_answer`) a **ohodnotí ji `Good (3)`** (`reviewer_action: answer_card`).

![Ukázka poslechového kvízu](../media/screenshots/demo_english_listening_quiz.png)
![Ukázka gramatického kvízu](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Zobrazit animaci (Poslech a gramatika)</summary>

![Animace anglického kvízu](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Recitace právních předpisů — Čtvrtý dodatek Ústavy USA *(Angličtina)*

Ověřte doslovnou znalost paragrafů bez spoilerů ještě před otočením karty.

- **Balíček**: `Law::US Constitutional Law` (Strana otázky)
- **Průběh**:
  1. Napište znění Čtvrtého dodatku zpaměti do postranního panelu.
  2. Agent načte skrytý text přes `get_current_card` a vytvoří **tabulku kontroly klauzulí** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Zvýrazní **doslovné znění Warrant Clause**, doporučí `Hard` a automaticky otočí kartu přes `reviewer_action` (`show_answer`).

![Ukázka recitace paragrafů](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Zobrazit animaci (Recitace paragrafů)</summary>

![Animace recitace paragrafů](../media/previews/demo_law_statute.gif)

</details>

---

## Hlasový vstup a přehrávání zvuku (podle podpory ACP)

| Funkce | Jak funguje | Požadavek ACP / modelu |
| :--- | :--- | :--- |
| **Hlasový vstup (Mikrofon)** | Nahrává 16 kHz mono WAV (`AudioContext` + záložní záznamník Anki) a posílá ACP `audio` blok. | Aktivuje se automaticky při `promptCapabilities.audio = true`. |
| **Nativní ACP audio** | Přehrává bloky `ContentBlock::Audio` přímo v chatu s ovládáním rychlosti. | Automaticky u agentů/modelů vracejících audio. |
| **Poslechová cvičení & TTS (`play_audio` MCP)** | Každý ACP agent může volat `play_audio` (nebo ```` ```anki-audio ````) s Anki TTS nebo `collection.media` a `hideTranscript: true`. | Funguje se **všemi** ACP agenty a modely. |
| **Předčítání odpovědí** | Ikona reproduktoru u každé odpovědi s automatickou detekcí jazyka. | Funguje se **všemi** ACP agenty a modely. |

---

## Podpora lokální brány Magpie

- Automaticky rozpozná konfigurace CLI a proměnné prostředí směrované přes lokální bránu **Magpie** (výchozí `127.0.0.1:3425`, pro Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code a Cline).
- Zobrazuje aktuální stav **Magpie** (připojeno / offline) v postranním panelu s obnovením jedním kliknutím.
- Automaticky načítá dostupné modely z `/v1/models` brány Magpie přímo do výběru modelu.

---

## Rychlý start

1. Zabalte doplněk: `python3.13 scripts/package_addon.py`
2. Nainstalujte `dist/anki_agent_sidebar.ankiaddon` (**Nástroje → Doplňky → Instalovat ze souboru...**).
3. Restartujte Anki a klikněte na **Agent** v horní liště.

## Vývoj a testování

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
