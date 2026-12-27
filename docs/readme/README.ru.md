<div align="center">

# Anki Agent Sidebar (ACP)

**Превратите Anki Desktop в мультимодального ИИ-наставника — на базе Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20языков-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#разработка-и-тестирование)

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
  <b>Русский</b><br/>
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
  <img src="../media/youtube_thumbnail.png" alt="Превью промо-видео Anki Agent Sidebar" width="880" />
</a>

*Нажмите выше, чтобы посмотреть полную 1080p-демонстрацию с озвучкой ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Зачем нужен Anki Agent Sidebar?

**Anki Agent Sidebar** встраивает закрепляемую боковую ИИ-панель прямо в **Anki Desktop** и подключает локальных CLI/IDE-агентов по открытому протоколу **Agent Client Protocol (ACP)** — Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness, Goose и другие.

Агент видит активную карточку в реальном времени, читает поля и историю повторений (`revlog`) через **14 встроенных Anki MCP-инструментов**, озвучивает задания на аудирование через встроенный TTS Anki, поддерживает **голосовой ввод** при наличии поддержки у ACP-агента и безопасно обновляет заметки через **Diff-предпросмотр со стандартной отменой (`Cmd+Z` / `Ctrl+Z`)**.

---

## Реальные примеры использования

### 1. Изучение языков — Японская карточка со сценой *(Англоязычный учащийся)*

Учите японские фразы по визуальным сценам и получайте точные пояснения грамматики на английском.

- **Колода**: `Japanese::Immersion` (Сцена кафе в Киото + фраза + чтение + перевод + заметки)
- **Как это работает**:
  1. Произнесите `窓際の席が空いていたら、そこに座りたいんですが。` через **голосовой ввод ACP** и попросите разобрать интонацию и нюансы `〜ていたら` и `〜たいんですが`.
  2. Агент объясняет вежливую форму на английском и добавляет **аудиокарточку `ja-JP`** (`0.8x / 1x / 1.2x`) через `play_audio`.
  3. Через `propose_note_patch` предлагает Diff-изменение поля `Notes` и теги — одно нажатие **Apply to Card** применяет правку с поддержкой Undo.

![Демо изучения японского](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Посмотреть анимацию (Японский язык)</summary>

![Анимация японского](../media/previews/demo_japanese.gif)

</details>

---

### 2. Практика английских слов — ИИ-аудирование и грамматика *(Китайский интерфейс)*

При каждом повторении слова ИИ создаёт свежее **задание на аудирование (со скрытым текстом)** или **грамматический тест на смешиваемые слова**.

- **Колода**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Пользовательский режим (`user_files/modes/en_quiz_coach.json`)**:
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
- **Как это работает**:
  1. Лицевая сторона остаётся в **слепом режиме** (слово и перевод скрыты). Нажмите **`出听力题`** — агент читает скрытую карточку через `get_current_card`, вызывает `play_audio` (`hideTranscript: true`, `lang: "en-US"`) и создаёт аудирование.
  2. Ответьте `B`, проверьте транскрипт и нажмите **`出语法题`** для грамматического теста.
  3. После ответа `A` агент проверяет `get_study_history`, даёт **комплексную оценку владения словом**, **автоматически переворачивает карточку** (`reviewer_action: show_answer`) и **ставит оценку `Good (3)`** (`reviewer_action: answer_card`).

![Демо аудирования по английскому](../media/screenshots/demo_english_listening_quiz.png)
![Демо грамматики по английскому](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Посмотреть анимацию (Аудирование и грамматика)</summary>

![Анимация английских слов](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Заучивание правовых норм — 4-я поправка Конституции США *(Английский)*

Тренируйте точные формулировки законов без спойлеров до переворота карточки.

- **Колода**: `Law::US Constitutional Law` (Сторона вопроса)
- **Как это работает**:
  1. Введите по памяти в боковой панели текст Четвёртой поправки.
  2. Агент читает скрытый оригинал через `get_current_card` и строит **таблицу построчной проверки** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Выделяет **точную формулировку Warrant Clause** для запоминания, рекомендует оценку `Hard` и сам переворачивает карточку через `reviewer_action` (`show_answer`).

![Демо заучивания законов](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Посмотреть анимацию (Заучивание статей)</summary>

![Анимация заучивания законов](../media/previews/demo_law_statute.gif)

</details>

---

## Голосовой ввод и воспроизведение аудио (по возможностям ACP)

| Функция | Как работает | Требования ACP / модели |
| :--- | :--- | :--- |
| **Голосовой ввод (Микрофон)** | Записывает 16 кГц моно WAV (`AudioContext` + нативный резерв Anki) и отправляет ACP-блок `audio` в `session/prompt`. | Включается автоматически при `promptCapabilities.audio = true`. Для текстовых агентов отображается понятная подсказка. |
| **Нативный ACP-аудиовывод** | Отображает блоки `ContentBlock::Audio` со шкалой прогресса и скоростью `0.8x / 1x / 1.2x`. | Работает автоматически при поддержке аудио агентом/моделью. |
| **Аудирование и TTS (`play_audio` MCP)** | Любой ACP-агент может вызвать `play_audio` (или ```` ```anki-audio ````) через TTS Anki или `collection.media` с `hideTranscript: true`. | Работает со **всеми** ACP-агентами и моделями. |
| **Озвучка ответов** | Кнопка динамика у каждого ответа ИИ с автоопределением языка. | Работает со **всеми** ACP-агентами и моделями. |

---

## Поддержка локального шлюза Magpie

- Автоматически определяет конфигурации CLI и переменные окружения, маршрутизируемые через локальный шлюз **Magpie** (по умолчанию `127.0.0.1:3425`, для Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code и Cline).
- Отображает в боковой панели статус подключения **Magpie** (подключено / не в сети) с обновлением в один клик.
- Автоматически запрашивает список моделей с `/v1/models` шлюза Magpie и подставляет его в выбор модели.

---

## Быстрый старт

1. Соберите аддон: `python3.13 scripts/package_addon.py`
2. Установите `dist/anki_agent_sidebar.ankiaddon` (**Инструменты → Дополнения → Установить из файла...**).
3. Перезапустите Anki и нажмите **Agent** на верхней панели.

## Разработка и тестирование

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
