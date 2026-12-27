<div align="center">

# Anki Agent Sidebar (ACP)

**Trasforma Anki Desktop in un tutor IA multimodale — tramite Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20lingue-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#sviluppo-e-test)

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
  <b>Italiano</b> ·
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
  <img src="../media/youtube_thumbnail.png" alt="Anteprima video promozionale Anki Agent Sidebar" width="880" />
</a>

*Clicca sopra per guardare la demo completa 1080p con voce narrante ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Perché Anki Agent Sidebar?

**Anki Agent Sidebar** aggiunge una barra laterale IA integrata in **Anki Desktop** collegandosi a qualsiasi agente CLI/IDE locale compatibile con **Agent Client Protocol (ACP)** — Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness e Goose.

Sincronizza in tempo reale la carta attiva, accede a campi e storico (`revlog`) con **14 strumenti Anki MCP integrati**, riproduce esercizi di ascolto via TTS di Anki, supporta **input vocale** su agenti/modelli ACP abilitati e aggiorna le note con **anteprima Diff in due fasi e Undo nativo (`Cmd+Z` / `Ctrl+Z`)**.

---

## Esempi reali di studio

### 1. Immersione linguistica — Carta visiva giapponese *(Studente anglofono)*

Studia frasi giapponesi da scene reali ricevendo spiegazioni chiare di sfumature e grammatica in inglese.

- **Mazzo**: `Japanese::Immersion` (Scena di caffetteria a Kyoto + frase + lettura + significato + note)
- **Flusso**:
  1. Pronuncia `窓際の席が空いていたら、そこに座りたいんですが。` tramite **input vocale ACP** per feedback su intonazione e forme cortesi.
  2. L'agente spiega `〜ていたら` e `〜たいんですが` in inglese e allega un **player audio `ja-JP`** (`0.8x / 1x / 1.2x`) tramite `play_audio`.
  3. Propone l'aggiornamento del campo `Notes` con `propose_note_patch` — un clic su **Apply to Card** applica il Diff con Undo nativo.

![Demo immersione giapponese](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Guarda l'animazione (Immersione giapponese)</summary>

![Animazione giapponese](../media/previews/demo_japanese.gif)

</details>

---

### 2. Vocabolario inglese — Quiz di ascolto e grammatica con IA *(Interfaccia cinese)*

Trasforma ogni ripasso in quiz interattivi di ascolto (con trascrizione nascosta) e grammatica generati al momento.

- **Mazzo**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Modalità personalizzata (`user_files/modes/en_quiz_coach.json`)**:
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
- **Flusso**:
  1. Il fronte della carta resta in **modalità cieca** (senza mostrare parola né traduzione). Clicca **`出听力题`** — l'agente legge la carta via `get_current_card`, chiama `play_audio` (`hideTranscript: true`, `lang: "en-US"`) e crea il quiz di ascolto.
  2. Rispondi `B`, controlla la trascrizione e clicca **`出语法题`** per l'esercizio di grammatica.
  3. Dopo la risposta `A`, l'agente consulta `get_study_history`, fornisce una **valutazione completa della padronanza**, **gira automaticamente la carta** (`reviewer_action: show_answer`) e la **valuta `Good (3)`** (`reviewer_action: answer_card`).

![Demo quiz ascolto inglese](../media/screenshots/demo_english_listening_quiz.png)
![Demo quiz grammatica inglese](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Guarda l'animazione (Quiz di ascolto e grammatica)</summary>

![Animazione vocabolario inglese](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Memorizzazione di articoli di legge — Quarto Emendamento USA *(Inglese)*

Verifica la recitazione letterale di norme senza spoiler prima di girare la carta.

- **Mazzo**: `Law::US Constitutional Law` (Lato domanda)
- **Flusso**:
  1. Scrivi a memoria nella barra laterale le clausole del Quarto Emendamento.
  2. L'agente legge il testo nascosto con `get_current_card` e crea una **tabella di verifica clausola per clausola** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Evidenzia il **testo letterale della Warrant Clause**, suggerisce `Hard` e gira automaticamente la carta tramite `reviewer_action` (`show_answer`).

![Demo recitazione articoli legali](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Guarda l'animazione (Recitazione legale)</summary>

![Animazione recitazione legale](../media/previews/demo_law_statute.gif)

</details>

---

## Input vocale e riproduzione audio (in base al supporto ACP)

| Funzione | Come funziona | Requisito ACP / Modello |
| :--- | :--- | :--- |
| **Input vocale (Microfono)** | Registra WAV mono 16 kHz (`AudioContext` + fallback nativo Anki) e invia un blocco ACP `audio`. | Attivo automaticamente se `promptCapabilities.audio = true`. Disabilitato con tooltip sugli agenti solo testo. |
| **Audio nativo ACP** | Riproduce inline i blocchi `ContentBlock::Audio` con controllo velocità. | Automatico con agenti/modelli che emettono audio. |
| **Ascolto & TTS (`play_audio` MCP)** | Qualsiasi agente ACP può usare `play_audio` (o ```` ```anki-audio ````) con TTS Anki o `collection.media` e `hideTranscript: true`. | Funziona con **tutti** gli agenti e modelli ACP. |
| **Lettura risposte** | Icona altoparlante su ogni risposta con rilevamento automatico della lingua. | Funziona con **tutti** gli agenti e modelli ACP. |

---

## Supporto per il Gateway Locale Magpie

- Rileva automaticamente configurazioni CLI e variabili d'ambiente instradate tramite **Magpie** (predefinito `127.0.0.1:3425`, per Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code e Cline).
- Mostra in tempo reale lo stato **Magpie** connesso / offline nella barra laterale con aggiornamento in un clic.
- Recupera automaticamente i modelli da `/v1/models` di Magpie nel selettore della barra laterale.

---

## Avvio rapido

1. Crea il pacchetto: `python3.13 scripts/package_addon.py`
2. Installa `dist/anki_agent_sidebar.ankiaddon` (**Strumenti → Componenti aggiuntivi → Installa da file...**).
3. Riavvia Anki e clicca **Agent** nella barra superiore.

## Sviluppo e test

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
