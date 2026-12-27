<div align="center">

# Anki Agent Sidebar (ACP)

**Transformez Anki Desktop en partenaire d'étude IA multimodal — via Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20langues-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#développement-et-tests)

<p id="-languages">
  <a href="../../README.md">English</a> ·
  <a href="README.zh.md">简体中文</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <b>Français</b> ·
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
  <img src="../media/youtube_thumbnail.png" alt="Aperçu de la vidéo promotionnelle Anki Agent Sidebar" width="880" />
</a>

*Cliquez ci-dessus pour regarder la démonstration narrée en 1080p ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Pourquoi Anki Agent Sidebar ?

**Anki Agent Sidebar** intègre un panneau latéral IA ancrable directement dans **Anki Desktop** et se connecte à tout agent local CLI/IDE compatible avec le protocole ouvert **Agent Client Protocol (ACP)** — Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness, Goose et bien d'autres.

Votre tuteur IA suit votre carte en temps réel, lit les champs et l'historique (`revlog`) à la demande via **14 outils MCP Anki intégrés**, génère des exercices d'écoute avec la synthèse vocale native d'Anki, accepte la **saisie vocale** lorsque l'agent/modèle ACP la prend en charge et enrichit vos notes via un **aperçu Diff en deux étapes avec annulation native (`Cmd+Z` / `Ctrl+Z`)**.

---

## Exemples concrets d'utilisation

### 1. Immersion en langue étrangère — Carte visuelle de japonais *(Apprenant anglophone)*

Étudiez des cartes illustrées de scènes japonaises tout en recevant des explications de nuances et de politesse en anglais.

- **Paquet** : `Japanese::Immersion` (Scène de café à Kyoto + phrase + lecture + sens + notes)
- **Déroulement** :
  1. Prononcez `窓際の席が空いていたら、そこに座りたいんですが。` via la **saisie vocale ACP** et demandez un retour sur l'accentuation et la nuance de `〜ていたら` et `〜たいんですが`.
  2. L'agent détaille la formule polie en anglais et joint une **carte audio `ja-JP`** (`0.8x / 1x / 1.2x`) via `play_audio`.
  3. Il propose une mise à jour de note (`propose_note_patch`) avec aperçu Diff et tags — cliquez sur **Apply to Card** pour l'appliquer avec Undo natif.

![Démo immersion japonaise](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Voir la démonstration animée (Immersion japonaise)</summary>

![Animation immersion japonaise](../media/previews/demo_japanese.gif)

</details>

---

### 2. Vocabulaire anglais — Quiz audio et grammaire générés par l'IA *(Interface chinoise)*

Transformez chaque révision de vocabulaire en exercice actif de compréhension orale et de grammaire.

- **Paquet** : `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Mode personnalisé (`user_files/modes/en_quiz_coach.json`)** :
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
- **Déroulement** :
  1. Le recto reste en **mode aveugle** (sans dévoiler le mot ni le sens). Cliquez sur **`出听力题`** — l'agent lit la carte cachée via `get_current_card`, appelle `play_audio` (`hideTranscript: true`, `lang: "en-US"`) et crée un QCM d'écoute.
  2. Répondez `B`, vérifiez la transcription, puis cliquez sur **`出语法题`** pour le quiz de mots proches.
  3. Après votre réponse `A`, l'agent consulte `get_study_history`, évalue votre **maîtrise globale**, **retourne la carte automatiquement** (`reviewer_action: show_answer`) puis la **note `Good (3)`** (`reviewer_action: answer_card`).

![Démo quiz d'écoute anglais](../media/screenshots/demo_english_listening_quiz.png)
![Démo quiz de grammaire anglais](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Voir la démonstration animée (Quiz d'écoute et grammaire)</summary>

![Animation vocabulaire anglais](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Mémorisation de textes juridiques — 4e Amendement américain *(Anglais)*

Répétez des articles de loi mot à mot sans spoiler avant de retourner la carte.

- **Paquet** : `Law::US Constitutional Law` (Face question visible)
- **Déroulement** :
  1. Saisissez de mémoire dans le panneau latéral les clauses du 4e Amendement.
  2. L'agent lit le texte caché via `get_current_card` et dresse un **audit clause par clause** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Il met en évidence le **texte exact de la Warrant Clause**, conseille `Hard` et retourne la carte automatiquement via `reviewer_action` (`show_answer`).

![Démo récitation juridique](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Voir la démonstration animée (Récitation d'articles juridiques)</summary>

![Animation récitation juridique](../media/previews/demo_law_statute.gif)

</details>

---

## Saisie vocale et lecture audio (adaptées aux capacités ACP)

| Fonction | Fonctionnement | Prérequis ACP / Modèle |
| :--- | :--- | :--- |
| **Saisie vocale (Micro)** | Enregistre en WAV mono 16 kHz (`AudioContext` + repli natif Anki) et envoie un bloc ACP `audio` dans `session/prompt`. | Activée automatiquement si l'agent annonce `promptCapabilities.audio = true`. Désactivée avec info-bulle pour les agents texte seul. |
| **Audio natif ACP** | Affiche les blocs `ContentBlock::Audio` avec barre de progression et vitesse réglable. | Automatique dès qu'un agent/modèle renvoie de l'audio. |
| **Exercices d'écoute & TTS (`play_audio` MCP)** | Tout agent ACP peut appeler `play_audio` (ou ```` ```anki-audio ````) via le TTS d'Anki ou `collection.media`, avec `hideTranscript: true` en option. | Compatible avec **tous** les agents et modèles ACP. |
| **Lecture des réponses** | Icône haut-parleur sur chaque réponse avec détection automatique de la langue. | Compatible avec **tous** les agents et modèles ACP. |

---

## Prise en charge de la passerelle locale Magpie

- Détecte automatiquement les configurations CLI et variables d'environnement routées via **Magpie** (par défaut `127.0.0.1:3425` pour Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code et Cline).
- Affiche en direct l'état **Magpie** connecté / hors ligne dans la barre latérale avec actualisation en un clic.
- Récupère automatiquement les modèles disponibles depuis `/v1/models` sur Magpie dans le sélecteur de modèles.

---

## Démarrage rapide

1. Construisez l'extension : `python3.13 scripts/package_addon.py`
2. Installez `dist/anki_agent_sidebar.ankiaddon` (**Outils → Extensions → Installer depuis un fichier...**).
3. Redémarrez Anki et cliquez sur **Agent** dans la barre supérieure.

## Développement et tests

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
