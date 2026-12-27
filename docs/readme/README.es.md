<div align="center">

# Anki Agent Sidebar (ACP)

**Convierte Anki Desktop en un compañero de estudio multimodal con IA — mediante Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20idiomas-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#desarrollo-y-pruebas)

<p id="-languages">
  <a href="../../README.md">English</a> ·
  <a href="README.zh.md">简体中文</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <b>Español</b> ·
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
  <img src="../media/youtube_thumbnail.png" alt="Vista previa del video promocional de Anki Agent Sidebar" width="880" />
</a>

*Haz clic arriba para ver el recorrido completo en 1080p con narración ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## ¿Por qué Anki Agent Sidebar?

**Anki Agent Sidebar** añade una barra lateral acoplable con IA directamente dentro de **Anki Desktop** y se conecta a cualquier agente local CLI/IDE compatible con el estándar abierto **Agent Client Protocol (ACP)** — incluyendo Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness y Goose.

Sincroniza en vivo la tarjeta que estás repasando, consulta campos e historial (`revlog`) bajo demanda mediante **14 herramientas Anki MCP integradas**, reproduce ejercicios de comprensión auditiva con el TTS nativo de Anki, admite **entrada de voz** cuando el agente/modelo ACP lo soporta y aplica mejoras a tus notas con **vista previa Diff en dos fases y deshacer nativo (`Cmd+Z` / `Ctrl+Z`)**.

---

## Ejemplos reales de uso

### 1. Inmersión en idiomas — Tarjeta visual de japonés *(Estudiante en inglés)*

Estudia tarjetas con escenas reales de japonés mientras recibes explicaciones de matices culturales y gramática en inglés.

- **Mazo**: `Japanese::Immersion` (Escena de cafetería en Kioto + oración + lectura + significado + notas)
- **Flujo real**:
  1. Pronuncia `窓際の席が空いていたら、そこに座りたいんですが。` mediante **entrada de voz ACP** y pide corrección de entonación y matices de `〜ていたら` y `〜たいんですが`.
  2. El agente explica la forma cortés en inglés y adjunta un **reproductor de audio `ja-JP`** (`0.8x / 1x / 1.2x`) mediante `play_audio`.
  3. Propone añadir la nota de matiz y etiquetas (`polite_request`, `n3_grammar`) con `propose_note_patch` — haz clic en **Apply to Card** para actualizar la tarjeta con soporte completo de Undo.

![Demo de inmersión en japonés](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Ver animación completa (Inmersión en japonés)</summary>

![Animación de japonés](../media/previews/demo_japanese.gif)

</details>

---

### 2. Práctica de vocabulario en inglés — Audios de comprensión y gramática *(Interfaz en chino)*

Convierte cada repaso de vocabulario en un ejercicio interactivo de comprensión auditiva y gramática generado en tiempo real.

- **Mazo**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Modo personalizado (`user_files/modes/en_quiz_coach.json`)**:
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
- **Flujo real**:
  1. La cara frontal permanece en **modo ciego** (sin revelar la palabra ni el significado). Pulsa **`出听力题`** — el agente lee la tarjeta oculta con `get_current_card`, ejecuta `play_audio` (`hideTranscript: true`, `lang: "en-US"`) y genera un quiz de comprensión auditiva.
  2. Responde `B`, revisa la transcripción y pulsa **`出语法题`** para un ejercicio de palabras confusas.
  3. Tras responder `A`, el agente consulta `get_study_history`, evalúa tu **dominio integral**, **voltea la tarjeta automáticamente** (`reviewer_action: show_answer`) para revelar `ambiguous` y la **califica como `Good (3)`** (`reviewer_action: answer_card`).

![Demo de ejercicio auditivo de inglés](../media/screenshots/demo_english_listening_quiz.png)
![Demo de ejercicio gramatical de inglés](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Ver animación completa (Comprensión auditiva y gramática)</summary>

![Animación de vocabulario en inglés](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Memorización literal de leyes — Cuarta Enmienda de EE. UU. *(Inglés)*

Practica artículos legales o normativos sin spoilers antes de voltear la tarjeta.

- **Mazo**: `Law::US Constitutional Law` (Tarjeta en la cara de pregunta)
- **Flujo real**:
  1. Escribe de memoria en la barra lateral las dos cláusulas de la Cuarta Enmienda.
  2. El agente llama a `get_current_card`, compara tu respuesta con el texto legal exacto y genera una **tabla de auditoría cláusula por cláusula** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Resalta el **texto literal de la Warrant Clause** para memorizar, sugiere calificar `Hard` y voltea la tarjeta automáticamente con `reviewer_action` (`show_answer`).

![Demo de recitación legal](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Ver animación completa (Recitación de artículos legales)</summary>

![Animación de recitación legal](../media/previews/demo_law_statute.gif)

</details>

---

## Entrada de voz y reproducción de audio (según soporte ACP)

| Función | Cómo funciona | Requisito ACP / Modelo |
| :--- | :--- | :--- |
| **Entrada de voz (Micrófono)** | Graba WAV mono 16 kHz (WebView `AudioContext` con respaldo nativo de Anki) y envía un bloque ACP `audio` en `session/prompt`. | Se activa automáticamente si el agente anuncia `promptCapabilities.audio = true`. Los agentes solo-texto muestran un aviso claro. |
| **Audio nativo ACP** | Muestra bloques `ContentBlock::Audio` en línea con barra de progreso y control de velocidad. | Automático en agentes/modelos con salida de audio. |
| **Ejercicios auditivos y TTS (`play_audio` MCP)** | Cualquier agente ACP puede invocar `play_audio` (o ```` ```anki-audio ````) usando el TTS de Anki o archivos de `collection.media`, con `hideTranscript: true` opcional. | Funciona con **todos** los agentes y modelos ACP. |
| **Lectura en voz alta** | Botón de altavoz en cada respuesta del asistente con detección automática de idioma. | Funciona con **todos** los agentes y modelos ACP. |

---

## Soporte para Magpie Local Gateway

- Detecta automáticamente configuraciones CLI y variables de entorno enrutadas a través de **Magpie** (por defecto `127.0.0.1:3425`, compatible con Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code y Cline).
- Muestra en vivo el estado **Magpie** conectado / desconectado en la barra lateral con actualización en un clic.
- Consulta automáticamente `/v1/models` en la pasarela Magpie para poblar el selector de modelos de la barra lateral.

---

## Inicio rápido

1. Empaqueta el complemento: `python3.13 scripts/package_addon.py`
2. Abre `dist/anki_agent_sidebar.ankiaddon` en Anki (**Herramientas → Complementos → Instalar desde archivo...**).
3. Reinicia Anki y pulsa **Agent** en la barra superior.

## Desarrollo y pruebas

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
