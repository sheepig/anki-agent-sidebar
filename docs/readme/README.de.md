<div align="center">

# Anki Agent Sidebar (ACP)

**Macht Anki Desktop zum multimodalen KI-Lernpartner — über das Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20Sprachen-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#entwicklung--tests)

<p id="-languages">
  <a href="../../README.md">English</a> ·
  <a href="README.zh.md">简体中文</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <b>Deutsch</b> ·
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
  <img src="../media/youtube_thumbnail.png" alt="Vorschau des Anki Agent Sidebar Promo-Videos" width="880" />
</a>

*Oben klicken für das vollständige 1080p-Demovideo mit Vertonung ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Warum Anki Agent Sidebar?

**Anki Agent Sidebar** integriert eine andockbare KI-Seitenleiste direkt in **Anki Desktop** und verbindet sich per offenem **Agent Client Protocol (ACP)** mit lokalen CLI/IDE-Agenten wie Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness und Goose.

Kein Kopieren in den Browser mehr: Der KI-Lernpartner verfolgt deine aktuelle Karte live, liest Felder und Lernverlauf (`revlog`) über **14 integrierte Anki-MCP-Tools**, spielt Hörübungen per Anki-TTS ab, unterstützt **Spracheingabe** bei geeigneten ACP-Agenten/Modellen und schreibt Verbesserungen sicher per **Diff-Vorschau mit nativem Undo (`Cmd+Z` / `Ctrl+Z`)** zurück.

---

## Praxisbeispiele

### 1. Fremdsprachen-Immersion — Japanische Bildkarte *(Englischsprachiger Lernender)*

Lerne japanische Szenenkarten im Kontext mit verständlichen Nuancen- und Grammatikerklärungen auf Englisch.

- **Stapel**: `Japanese::Immersion` (Kyoto-Café-Szene + Satz + Lesung + Bedeutung + Notizen)
- **Ablauf**:
  1. Sprich `窓際の席が空いていたら、そこに座りたいんですが。` per **ACP-Spracheingabe** ein und frage nach Aussprache sowie `〜ていたら` / `〜たいんですが`.
  2. Der Agent erklärt die höfliche Bitte auf Englisch und fügt über `play_audio` eine **`ja-JP`-Audio-Karte** (`0.8x / 1x / 1.2x`) zum Nachsprechen ein.
  3. Mit `propose_note_patch` wird eine Diff-Vorschau für das Feld `Notes` samt Tags vorgeschlagen — ein Klick auf **Apply to Card** übernimmt alles mit Undo-Schutz.

![Japanisch-Immersion Demo](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Animierte Vorschau ansehen (Japanisch-Immersion)</summary>

![Japanisch-Immersion Animation](../media/previews/demo_japanese.gif)

</details>

---

### 2. Englisch-Vokabeltraining — KI-Hör- & Grammatikaufgaben *(Chinesische Oberfläche)*

Verwandle passives Vokabelwiederholen in aktive Hörverständnis- und Grammatikübungen.

- **Stapel**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Benutzerdefinierter Modus (`user_files/modes/en_quiz_coach.json`)**:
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
- **Ablauf**:
  1. Die Vorderseite bleibt im **Blindmodus** (Wort und Bedeutung bleiben verborgen). Klicke auf **`出听力题`** — der Agent liest die Karte via `get_current_card`, ruft `play_audio` (`hideTranscript: true`, `lang: "en-US"`) auf und stellt eine Hörfrage.
  2. Antworte mit `B`, prüfe das Transkript und klicke auf **`出语法题`** für eine Lückentext-Aufgabe.
  3. Nach deiner Antwort `A` prüft der Agent `get_study_history`, bewertet deine **Gesamtbeherrschung**, **dreht die Karte automatisch um** (`reviewer_action: show_answer`) und **bewertet sie mit `Good (3)`** (`reviewer_action: answer_card`).

![Englisch-Hörübung Demo](../media/screenshots/demo_english_listening_quiz.png)
![Englisch-Grammatikübung Demo](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Animierte Vorschau ansehen (Hör- & Grammatikquiz)</summary>

![Englisch-Quiz Animation](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Gesetzestexte wörtlich lernen — 4. Verfassungszusatz der USA *(Englisch)*

Prüfe juristische oder medizinische Klauseln spoilerfrei vor dem Aufdecken der Karte.

- **Stapel**: `Law::US Constitutional Law` (Karte bleibt auf der Frageseite)
- **Ablauf**:
  1. Tippe den 4. Zusatzartikel aus dem Gedächtnis in der Seitenleiste ein.
  2. Der Agent liest den verborgenen Gesetzestext über `get_current_card` und erstellt eine **Klausel-für-Klausel-Auswertung** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Er hebt den **exakten Wortlaut der Warrant Clause** hervor, empfiehlt `Hard` und dreht die Karte per `reviewer_action` (`show_answer`) automatisch um.

![Gesetzestext-Abfrage Demo](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Animierte Vorschau ansehen (Gesetzestext-Rezitation)</summary>

![Gesetzestext-Rezitation Animation](../media/previews/demo_law_statute.gif)

</details>

---

## Spracheingabe & Audiowiedergabe (ACP-fähig)

| Funktion | Funktionsweise | ACP- / Modell-Voraussetzung |
| :--- | :--- | :--- |
| **Spracheingabe (Mikrofon)** | Nimmt 16-kHz-Mono-WAV auf (WebView `AudioContext` + nativer Anki-Fallback) und sendet einen ACP-`audio`-Block in `session/prompt`. | Automatisch aktiv bei `promptCapabilities.audio = true`. Text-only-Agenten zeigen einen klaren Hinweis. |
| **Native ACP-Audioausgabe** | Spielt `ContentBlock::Audio` direkt im Chat mit Fortschrittsbalken und Geschwindigkeitswahl ab. | Automatisch bei audiofähigen ACP-Agenten/Modellen. |
| **Hörübungen & TTS (`play_audio` MCP)** | Jeder ACP-Agent kann `play_audio` (oder ```` ```anki-audio ````) für Anki-TTS oder `collection.media` mit `hideTranscript: true` nutzen. | Funktioniert mit **allen** ACP-Agenten und Modellen. |
| **Vorlesefunktion** | Lautsprecher-Symbol an jeder KI-Antwort mit automatischer Spracherkennung. | Funktioniert mit **allen** ACP-Agenten und Modellen. |

---

## Unterstützung für Magpie Local Gateway

- Erkennt automatisch CLI-Konfigurationen und Umgebungsvariablen, die über ein lokales **Magpie**-Gateway laufen (Standard `127.0.0.1:3425`, u. a. für Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code und Cline).
- Zeigt den Live-Status **Magpie** verbunden / offline direkt in der Seitenleiste mit Ein-Klick-Aktualisierung an.
- Lädt verfügbare Modelle automatisch über `/v1/models` aus Magpie in die Modellauswahl der Seitenleiste.

---

## Schnellstart

1. Add-on packen: `python3.13 scripts/package_addon.py`
2. `dist/anki_agent_sidebar.ankiaddon` in Anki installieren (**Extras → Erweiterungen → Aus Datei installieren...**).
3. Anki neu starten und in der oberen Leiste auf **Agent** klicken.

## Entwicklung & Tests

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
