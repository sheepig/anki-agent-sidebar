<div align="center">

# Anki Agent Sidebar (ACP)

**Перетворіть Anki Desktop на мультимодального ШІ-помічника для навчання — на базі Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20мов-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#розробка-та-тестування)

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
  <b>Українська</b> ·
  <a href="README.th.md">ภาษาไทย</a> ·
  <a href="README.cs.md">Čeština</a> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="Попередній перегляд промо-відео Anki Agent Sidebar" width="880" />
</a>

*Натисніть вище, щоб переглянути повне 1080p-відео з озвученням ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Чому Anki Agent Sidebar?

**Anki Agent Sidebar** додає закріплювану бічну ШІ-панель у **Anki Desktop** і підключає локальних CLI/IDE-агентів через відкритий протокол **Agent Client Protocol (ACP)** — Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness та Goose.

Синхронізує активну картку в реальному часі, читає поля та історію (`revlog`) через **14 вбудованих Anki MCP-інструментів**, озвучує вправи на аудіювання через TTS Anki, підтримує **голосовий ввід** для сумісних ACP-агентів і безпечно оновлює нотатки з **Diff-переглядом та нативним Undo (`Cmd+Z` / `Ctrl+Z`)**.

---

## Реальні приклади навчання

### 1. Вивчення іноземних мов — Японська картка зі сценою *(Англомовний учень)*

Вивчайте японські фрази в контексті сцен із поясненнями нюансів і граматики англійською.

- **Колода**: `Japanese::Immersion` (Сцена кав'ярні в Кіото + речення + читання + переклад + нотатки)
- **Сценарій**:
  1. Вимовте `窓際の席が空いていたら、そこに座りたいんですが。` через **голосовий ввід ACP** для перевірки вимови й розбору `〜ていたら` та `〜たいんですが`.
  2. Агент пояснює ввічливу форму англійською та додає **аудіокартку `ja-JP`** (`0.8x / 1x / 1.2x`) через `play_audio`.
  3. Пропонує оновити поле `Notes` через `propose_note_patch` — натисніть **Apply to Card** для збереження з Undo.

![Демо вивчення японської](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Дивитися анімацію (Японська мова)</summary>

![Анімація японської](../media/previews/demo_japanese.gif)

</details>

---

### 2. Практика англійських слів — ШІ-аудіювання та граматика *(Китайський інтерфейс)*

Перетворюйте кожне повторення слова на свіже завдання на аудіювання (зі схованим текстом) та граматичний тест.

- **Колода**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Користувацький режим (`user_files/modes/en_quiz_coach.json`)**:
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
- **Сценарій**:
  1. Лицьова сторона лишається в **сліпому режимі** (слово та переклад приховані). Натисніть **`出听力题`** — агент читає картку через `get_current_card`, викликає `play_audio` (`hideTranscript: true`, `lang: "en-US"`) і створює аудіювання.
  2. Відповідайте `B`, перевірте текст і натисніть **`出语法题`** для граматичного завдання.
  3. Після відповіді `A` агент аналізує `get_study_history`, дає **комплексну оцінку володіння**, **автоматично перевертає картку** (`reviewer_action: show_answer`) та **виставляє `Good (3)`** (`reviewer_action: answer_card`).

![Демо аудіювання](../media/screenshots/demo_english_listening_quiz.png)
![Демо граматики](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Дивитися анімацію (Аудіювання та граматика)</summary>

![Анімація англійського тесту](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Заучування правових норм — 4-та поправка Конституції США *(Англійська)*

Перевіряйте дослівне відтворення статей закону без спойлерів до перевертання картки.

- **Колода**: `Law::US Constitutional Law` (Сторона запитання)
- **Сценарій**:
  1. Введіть по пам'яті в бічній панелі текст Четвертої поправки.
  2. Агент перевіряє прихований оригінал через `get_current_card` і формує **таблицю перевірки пунктів** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Виділяє **точне формулювання Warrant Clause** для запам'ятовування, радить оцінку `Hard` та автоматично перевертає картку через `reviewer_action` (`show_answer`).

![Демо заучування законів](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Дивитися анімацію (Заучування статей)</summary>

![Анімація заучування законів](../media/previews/demo_law_statute.gif)

</details>

---

## Голосовий ввід і відтворення аудіо (адаптивно до ACP)

| Можливість | Як працює | Вимоги ACP / моделі |
| :--- | :--- | :--- |
| **Голосовий ввід (Мікрофон)** | Записує 16 кГц моно WAV (`AudioContext` + нативний резерв Anki) і надсилає ACP-блок `audio`. | Вмикається автоматично за `promptCapabilities.audio = true`. |
| **Нативне ACP-аудіо** | Відображає `ContentBlock::Audio` із прогрес-баром та зміною швидкості. | Автоматично для агентів/моделей з аудіовиводом. |
| **Аудіювання та TTS (`play_audio` MCP)** | Будь-який ACP-агент може викликати `play_audio` (або ```` ```anki-audio ````) через TTS Anki / `collection.media` з `hideTranscript: true`. | Працює з **усіма** ACP-агентами й моделями. |
| **Озвучення відповідей** | Кнопка динаміка на кожній відповіді з автовизначенням мови. | Працює з **усіма** ACP-агентами й моделями. |

---

## Підтримка локального шлюзу Magpie

- Автоматично виявляє конфігурації CLI та змінні середовища, спрямовані через локальний шлюз **Magpie** (за замовчуванням `127.0.0.1:3425`, для Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code та Cline).
- Показує у бічній панелі живий статус **Magpie** (підключено / офлайн) з оновленням в один клік.
- Автоматично завантажує список моделей із `/v1/models` шлюзу Magpie до перемикача моделей.

---

## Швидкий старт

1. Зберіть доповнення: `python3.13 scripts/package_addon.py`
2. Встановіть `dist/anki_agent_sidebar.ankiaddon` (**Інструменти → Доповнення → Встановити з файлу...**).
3. Перезапустіть Anki й натисніть **Agent** на верхній панелі.

## Розробка та тестування

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
