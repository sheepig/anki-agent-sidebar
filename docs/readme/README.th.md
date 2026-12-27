<div align="center">

# Anki Agent Sidebar (ACP)

**เปลี่ยน Anki Desktop ให้เป็นคู่หูการเรียน AI แบบมัลติโมดอล — ผ่าน Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20ภาษา-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#การพัฒนาและทดสอบ)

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
  <b>ภาษาไทย</b> ·
  <a href="README.cs.md">Čeština</a> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="ตัวอย่างวิดีโอแนะนำ Anki Agent Sidebar" width="880" />
</a>

*คลิกด้านบนเพื่อชมวิดีโอสาธิตความละเอียด 1080p พร้อมเสียงบรรยาย ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4))*

</div>

---

## ทำไมต้อง Anki Agent Sidebar?

**Anki Agent Sidebar** ฝังแถบข้าง AI ลงใน **Anki Desktop** โดยตรง เชื่อมต่อกับเอเจนต์ CLI/IDE บนเครื่องผ่านมาตรฐาน **Agent Client Protocol (ACP)** เช่น Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness และ Goose

ซิงก์การ์ดที่กำลังทบทวนแบบเรียลไทม์ อ่านข้อมูลการ์ดและประวัติการทบทวน (`revlog`) ผ่าน **14 เครื่องมือ Anki MCP ในตัว** เล่นแบบฝึกหัดฟังด้วย TTS ของ Anki รองรับ**การป้อนเสียง**เมื่อเอเจนต์ ACP รองรับ และอัปเดตโน้ตอย่างปลอดภัยผ่าน **Diff พรีวิวพร้อม Undo ของ Anki (`Cmd+Z` / `Ctrl+Z`)**

---

## ตัวอย่างการใช้งานจริง

### 1. การเรียนภาษาต่างประเทศ — การ์ดภาพฉากภาษาญี่ปุ่น *(ผู้เรียนภาษาอังกฤษ)*

ฝึกประโยคภาษาญี่ปุ่นจากภาพฉากจริง พร้อมคำอธิบายไวยากรณ์และน้ำเสียงเป็นภาษาอังกฤษ

- **สำรับ**: `Japanese::Immersion` (ภาพร้านกาแฟเกียวโต + ประโยค + คำอ่าน + ความหมาย + โน้ต)
- **ขั้นตอน**:
  1. พูดประโยค `窓際の席が空いていたら、そこに座りたいんですが。` ผ่าน**การป้อนเสียง ACP** เพื่อตรวจการออกเสียงและอธิบาย `〜ていたら` กับ `〜たいんですが`
  2. เอเจนต์อธิบายรูปสุภาพเป็นภาษาอังกฤษและแนบ**การ์ดเสียง `ja-JP`** (`0.8x / 1x / 1.2x`) ผ่าน `play_audio`
  3. เสนออัปเดตช่อง `Notes` ผ่าน `propose_note_patch` — คลิก **Apply to Card** เพื่อบันทึกพร้อมรองรับ Undo

![ตัวอย่างการเรียนภาษาญี่ปุ่น](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>ดูภาพเคลื่อนไหว (เรียนภาษาญี่ปุ่น)</summary>

![ภาพเคลื่อนไหวภาษาญี่ปุ่น](../media/previews/demo_japanese.gif)

</details>

---

### 2. ฝึกคำศัพท์ภาษาอังกฤษ — AI สร้างโจทย์ฟังและไวยากรณ์ *(อินเทอร์เฟซภาษาจีน)*

เปลี่ยนการท่องศัพท์ให้เป็นแบบฝึกหัดฟัง (ซ่อนบทพูด) และโจทย์ไวยากรณ์แยกคำสับสนได้ทุกครั้งที่ทบทวน

- **สำรับ**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **โหมดกำหนดเอง (`user_files/modes/en_quiz_coach.json`)**:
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
- **ขั้นตอน**:
  1. ด้านหน้าการ์ดอยู่ใน**โหมดซ่อนคำตอบ** (ไม่เฉลยคำศัพท์หรือความหมาย) กด **`出听力题`** — เอเจนต์อ่านการ์ดผ่าน `get_current_card` และเรียก `play_audio` (`hideTranscript: true`, `lang: "en-US"`) เพื่อสร้างโจทย์ฟัง
  2. ตอบ `B` ตรวจดูบทพูด แล้วกด **`出语法题`** ทำโจทย์ไวยากรณ์
  3. หลังตอบ `A` เอเจนต์ตรวจสอบ `get_study_history` และ**ประเมินความเชี่ยวชาญรอบด้าน** จากนั้นใช้ `reviewer_action` **พลิกการ์ดอัตโนมัติ (`show_answer`)** และ**ให้คะแนน `Good (3)` (`answer_card`)**

![ตัวอย่างโจทย์ฟังภาษาอังกฤษ](../media/screenshots/demo_english_listening_quiz.png)
![ตัวอย่างโจทย์ไวยากรณ์ภาษาอังกฤษ](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>ดูภาพเคลื่อนไหว (โจทย์ฟังและไวยากรณ์)</summary>

![ภาพเคลื่อนไหวฝึกคำศัพท์อังกฤษ](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. ท่องจำมาตรากฎหมายภาษาอังกฤษ — บทบัญญัติแก้ไขเพิ่มเติมที่ 4 ของสหรัฐฯ *(ภาษาอังกฤษ)*

ตรวจสอบการท่องจำถ้อยคำทางกฎหมายแบบไม่เฉลยก่อนพลิกการ์ด

- **สำรับ**: `Law::US Constitutional Law` (ด้านคำถาม)
- **ขั้นตอน**:
  1. พิมพ์ข้อความบทบัญญัติแก้ไขเพิ่มเติมที่ 4 จากความจำลงในแถบด้านข้าง
  2. เอเจนต์อ่านต้นฉบับที่ซ่อนไว้ผ่าน `get_current_card` และสรุป**ตารางตรวจสอบทีละวรรค** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`)
  3. เน้น**ข้อความต้นฉบับ Warrant Clause** ที่ตกหล่น แนะนำระดับ `Hard` และพลิกการ์ดอัตโนมัติด้วย `reviewer_action` (`show_answer`)

![ตัวอย่างการท่องมาตรากฎหมาย](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>ดูภาพเคลื่อนไหว (ท่องจำมาตรากฎหมาย)</summary>

![ภาพเคลื่อนไหวมาตรากฎหมาย](../media/previews/demo_law_statute.gif)

</details>

---

## การป้อนเสียงและการเล่นเสียง (ปรับตามความสามารถ ACP)

| ฟีเจอร์ | การทำงาน | ข้อกำหนด ACP / โมเดล |
| :--- | :--- | :--- |
| **ป้อนเสียง (ไมโครโฟน)** | บันทึก WAV โมโน 16 kHz (`AudioContext` + ตัวสำรองของ Anki) แล้วส่งบล็อก ACP `audio` | เปิดอัตโนมัติเมื่อ `promptCapabilities.audio = true` |
| **เสียงจาก ACP โดยตรง** | แสดง `ContentBlock::Audio` พร้อมแถบความคืบหน้าและปรับความเร็ว | ทำงานอัตโนมัติเมื่อเอเจนต์/โมเดลส่งเสียงกลับมา |
| **โจทย์ฟัง & TTS (`play_audio` MCP)** | ทุกเอเจนต์ ACP เรียก `play_audio` (หรือ ```` ```anki-audio ````) ผ่าน TTS ของ Anki / `collection.media` พร้อม `hideTranscript: true` | ใช้ได้กับ**ทุก**เอเจนต์และโมเดล ACP |
| **อ่านคำตอบออกเสียง** | ปุ่มลำโพงในทุกคำตอบพร้อมตรวจจับภาษาอัตโนมัติ | ใช้ได้กับ**ทุก**เอเจนต์และโมเดล ACP |

---

## รองรับ Magpie Local Gateway

- ตรวจจับการตั้งค่า CLI และตัวแปรสภาพแวดล้อมที่ส่งผ่านเกตเวย์ท้องถิ่น **Magpie** (ค่าเริ่มต้น `127.0.0.1:3425` สำหรับ Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code และ Cline) โดยอัตโนมัติ
- แสดงสถานะ **Magpie** เชื่อมต่อแล้ว / ออฟไลน์แบบเรียลไทม์บนแถบข้าง พร้อมปุ่มรีเฟรชในคลิกเดียว
- ดึงรายชื่อโมเดลจาก `/v1/models` ของ Magpie มาแสดงในเมนูเลือกโมเดลบนแถบข้างอัตโนมัติ

---

## เริ่มต้นอย่างรวดเร็ว

1. แพ็กเกจส่วนเสริม: `python3.13 scripts/package_addon.py`
2. ติดตั้ง `dist/anki_agent_sidebar.ankiaddon` (**เครื่องมือ → ส่วนเสริม → ติดตั้งจากไฟล์...**)
3. รีสตาร์ต Anki แล้วคลิก **Agent** บนแถบเครื่องมือด้านบน

## การพัฒนาและทดสอบ

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
