<div align="center" dir="rtl">

# Anki Agent Sidebar (ACP)

**حوّل Anki Desktop إلى شريك دراسة ذكي متعدد الوسائط — عبر بروتوكول Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20لغة-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#التطوير-والاختبار)

<p id="-languages" dir="ltr">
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
  <a href="README.cs.md">Čeština</a> ·
  <b>العربية</b>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="معاينة الفيديو الترويجي لإضافة Anki Agent Sidebar" width="880" />
</a>

*انقر أعلاه لمشاهدة الفيديو التوضيحي الكامل بدقة 1080p مع التعليق الصوتي ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

<div dir="rtl">

## لماذا Anki Agent Sidebar؟

تدمج إضافة **Anki Agent Sidebar** شريطاً جانبياً للذكاء الاصطناعي داخل **Anki Desktop** وتتصل بأي وكيل محلي يدعم بروتوكول **Agent Client Protocol (ACP)** — مثل Claude Code وOpenAI Codex وGemini CLI وOpenCode وGitHub Copilot CLI وCursor Agent وQwen Code وKimi CLI وDeepSeek Harness وGoose.

تتزامن الإضافة لحظياً مع البطاقة الحالية، وتقرأ الحقول وسجل المراجعة (`revlog`) عبر **14 أداة Anki MCP مدمجة**، وتشغّل تمارين الاستماع عبر محرك النطق المدمج في Anki، وتدعم **الإدخال الصوتي** عند توفره في الوكيل/النموذج، وتحدّث ملاحظاتك بأمان عبر **معاينة Diff على مرحلتين مع دعم التراجع الأصلي (`Cmd+Z` / `Ctrl+Z`)**.

---

## أمثلة دراسية واقعية

### 1. تعلم اللغات الأجنبية — بطاقة مشهد ياباني *(متعلم باللغة الإنجليزية)*

تعلّم الجمل اليابانية عبر بطاقات مصوّرة مع شرح دقيق للقواعد واللباقة باللغة الإنجليزية.

- **المجموعة**: `Japanese::Immersion` (مشهد مقهى في كيوتو + جملة + قراءة + معنى + ملاحظات)
- **خطوات التفاعل**:
  1. انطق الجملة `窓際の席が空いていたら、そこに座りたいんですが。` عبر **الإدخال الصوتي ACP** لتقييم النطق وشرح `〜ていたら` و`〜たいんですが`.
  2. يشرح الوكيل الصيغة المهذبة بالإنجليزية ويرفق **بطاقة صوتية `ja-JP`** (`0.8x / 1x / 1.2x`) عبر `play_audio`.
  3. يقترح تحديث حقل `Notes` عبر `propose_note_patch` — انقر **Apply to Card** للتطبيق مع دعم التراجع الكامل.

![عرض تعلم اليابانية](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>مشاهدة العرض المتحرك (تعلم اليابانية)</summary>

![حركة تعلم اليابانية](../media/previews/demo_japanese.gif)

</details>

---

### 2. التدرب على مفردات الإنجليزية — اختبارات استماع وقواعد بالذكاء الاصطناعي *(واجهة صينية)*

حوّل مراجعة المفردات إلى اختبارات استماع فورية (مع إخفاء النص) وتدريبات قواعد للكلمات المتشابهة.

- **المجموعة**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **الخطوات**:
  1. يبقى وجه البطاقة في **وضع الاختبار الأعمى** (إخفاء الكلمة والمعنى لمنع كشف الإجابة). انقر **`出听力题`** — يقرأ الوكيل البطاقة عبر `get_current_card` ويستدعي `play_audio` (`hideTranscript: true`, `lang: "en-US"`) لطرح سؤال استماع.
  2. أجب بـ `B` وراجع النص المنطوق، ثم انقر **`出语法题`** لاختبار القواعد والمفردات المتشابهة.
  3. بعد الإجابة بـ `A`، يراجع الوكيل `get_study_history` ويقدم **تقييماً شاملاً لمستوى الإتقان**، ثم **يقلب البطاقة تلقائياً** (`reviewer_action: show_answer`) و**يقيّمها `Good (3)`** (`reviewer_action: answer_card`).

![عرض اختبار الاستماع](../media/screenshots/demo_english_listening_quiz.png)
![عرض اختبار القواعد](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>مشاهدة العرض المتحرك (الاستماع والقواعد)</summary>

![حركة اختبار الإنجليزية](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. حفظ النصوص القانونية — التعديل الرابع للدستور الأمريكي *(بالإنجليزية)*

اختبر حفظك الحرفي للمواد القانونية دون كشف الإجابة قبل قلب البطاقة.

- **المجموعة**: `Law::US Constitutional Law` (وجه السؤال)
- **الخطوات**:
  1. اكتب نص التعديل الرابع من الذاكرة في الشريط الجانبي.
  2. يقرأ الوكيل النص المخفي عبر `get_current_card` ويعرض **جدول تدقيق بنداً ببند** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. يبرز **النص الحرفي لشرط الأمر القضائي** للحفظ، ويقترح تقييم `Hard`، ويقلب البطاقة تلقائياً عبر `reviewer_action` (`show_answer`).

![عرض حفظ المواد القانونية](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>مشاهدة العرض المتحرك (حفظ المواد القانونية)</summary>

![حركة حفظ المواد القانونية](../media/previews/demo_law_statute.gif)

</details>

---

## الإدخال الصوتي وتشغيل الصوت (وفق دعم ACP والنموذج)

| الميزة | آلية العمل | متطلب ACP / النموذج |
| :--- | :--- | :--- |
| **الإدخال الصوتي (الميكروفون)** | يسجّل WAV أحادي 16 kHz (`AudioContext` + مسجّل Anki الاحتياطي) ويرسل كتلة ACP `audio`. | يُفعّل تلقائياً عند إعلان `promptCapabilities.audio = true`. |
| **الصوت الأصلي عبر ACP** | يعرض كتل `ContentBlock::Audio` مع شريط تقدم وتحكم بالسرعة. | يعمل تلقائياً مع الوكلاء/النماذج الداعمة للصوت. |
| **تمارين الاستماع وTTS (`play_audio` MCP)** | يمكن لأي وكيل ACP استدعاء `play_audio` (أو ```` ```anki-audio ````) عبر Anki TTS أو `collection.media` مع `hideTranscript: true`. | يعمل مع **جميع** وكلاء ونماذج ACP. |
| **الاستماع للردود** | زر سماعة في كل رد مع اكتشاف تلقائي للغة. | يعمل مع **جميع** وكلاء ونماذج ACP. |

---

## دعم بوابة Magpie المحلية

- يكتشف تلقائياً إعدادات CLI ومتغيرات البيئة الموجّهة عبر بوابة **Magpie** المحلية (الافتراضي `127.0.0.1:3425` لوكلاء مثل Claude Code وCodex وGemini CLI وOpenCode وDeepSeek Harness وQwen Code وCline).
- يعرض حالة **Magpie** (متصل / غير متصل) مباشرة في الشريط الجانبي مع تحديث بنقرة واحدة.
- يجلب قائمة النماذج المتاحة تلقائياً من `/v1/models` في Magpie إلى قائمة اختيار النماذج في الشريط الجانبي.

---

## البدء السريع

1. حزم الإضافة: `python3.13 scripts/package_addon.py`
2. ثبّت `dist/anki_agent_sidebar.ankiaddon` (**أدوات ← الإضافات ← التثبيت من ملف...**).
3. أعد تشغيل Anki وانقر **Agent** في الشريط العلوي.

## التطوير والاختبار

</div>

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
