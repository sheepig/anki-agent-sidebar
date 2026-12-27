<div align="center">

# Anki Agent Sidebar (ACP)

**Biến Anki Desktop thành trợ lý học tập AI đa phương thức — qua Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20Ngôn%20ngữ-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#phát-triển-và-kiểm-thử)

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
  <b>Tiếng Việt</b> ·
  <a href="README.nl.md">Nederlands</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.th.md">ภาษาไทย</a> ·
  <a href="README.cs.md">Čeština</a> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="Xem trước video giới thiệu Anki Agent Sidebar" width="880" />
</a>

*Nhấp vào ảnh trên để xem video hướng dẫn 1080p có thuyết minh ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Tại sao chọn Anki Agent Sidebar?

**Anki Agent Sidebar** tích hợp thanh bên AI trực tiếp vào **Anki Desktop**, kết nối với mọi agent CLI/IDE cục bộ hỗ trợ **Agent Client Protocol (ACP)** — Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness và Goose.

Đồng bộ trực tiếp thẻ đang ôn tập, đọc dữ liệu thẻ và lịch sử (`revlog`) qua **14 công cụ Anki MCP tích hợp**, phát bài tập nghe bằng TTS có sẵn của Anki, hỗ trợ **nhập giọng nói** khi agent/mô hình ACP cho phép và cập nhật ghi chú an toàn với **xem trước Diff + Hoàn tác gốc (`Cmd+Z` / `Ctrl+Z`)**.

---

## Ví dụ học tập thực tế

### 1. Học ngoại ngữ theo ngữ cảnh — Thẻ hình ảnh tiếng Nhật *(Người học dùng tiếng Anh)*

Học câu tiếng Nhật từ khung cảnh thực tế và nhận giải thích sắc thái, ngữ pháp bằng tiếng Anh.

- **Bộ thẻ**: `Japanese::Immersion` (Cảnh quán cà phê Kyoto + câu + cách đọc + nghĩa + ghi chú)
- **Quy trình**:
  1. Đọc câu `窓際の席が空いていたら、そこに座りたいんですが。` qua **nhập giọng nói ACP** để kiểm tra phát âm và sắc thái của `〜ていたら`, `〜たいんですが`.
  2. Agent giải thích cách nói lịch sự bằng tiếng Anh và đính kèm **thẻ âm thanh `ja-JP`** (`0.8x / 1x / 1.2x`) qua `play_audio`.
  3. Đề xuất bổ sung ghi chú bằng `propose_note_patch` — nhấn **Apply to Card** để lưu với hỗ trợ Undo.

![Demo học tiếng Nhật](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Xem hoạt ảnh minh họa (Học tiếng Nhật)</summary>

![Hoạt ảnh tiếng Nhật](../media/previews/demo_japanese.gif)

</details>

---

### 2. Luyện từ vựng tiếng Anh — AI tạo bài nghe & ngữ pháp *(Giao diện tiếng Trung)*

Biến mỗi lượt ôn từ vựng thành bài luyện nghe hiểu (ẩn bản chép lời) và bài tập ngữ pháp phân biệt từ dễ nhầm.

- **Bộ thẻ**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Chế độ tùy chỉnh (`user_files/modes/en_quiz_coach.json`)**:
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
- **Quy trình**:
  1. Mặt trước thẻ giữ **chế độ ẩn đáp án** (không lộ từ vựng hay nghĩa). Nhấn **`出听力题`** — agent gọi `get_current_card` và `play_audio` (`hideTranscript: true`, `lang: "en-US"`) để tạo bài nghe hiểu.
  2. Trả lời `B`, mở bản chép lời để kiểm tra, rồi nhấn **`出语法题`** làm câu hỏi ngữ pháp.
  3. Sau khi trả lời `A`, agent kiểm tra `get_study_history`, đưa ra **đánh giá mức độ thành thạo toàn diện**, **tự động lật thẻ** (`reviewer_action: show_answer`) rồi **chấm `Good (3)`** (`reviewer_action: answer_card`).

![Demo bài luyện nghe tiếng Anh](../media/screenshots/demo_english_listening_quiz.png)
![Demo bài ngữ pháp tiếng Anh](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Xem hoạt ảnh minh họa (Luyện nghe & ngữ pháp)</summary>

![Hoạt ảnh luyện từ vựng](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Học thuộc điều khoản pháp luật — Tu chính án thứ 4 Hoa Kỳ *(Tiếng Anh)*

Kiểm tra thuộc lòng điều luật nguyên văn mà không làm lộ đáp án trước khi lật thẻ.

- **Bộ thẻ**: `Law::US Constitutional Law` (Mặt câu hỏi)
- **Quy trình**:
  1. Nhập lại nội dung Tu chính án thứ 4 theo trí nhớ trong thanh bên.
  2. Agent gọi `get_current_card` để đối chiếu nguyên văn ẩn và lập **bảng kiểm tra từng điều khoản** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Làm nổi bật **nguyên văn Warrant Clause** cần nhớ, gợi ý đánh giá `Hard` và tự động lật thẻ qua `reviewer_action` (`show_answer`).

![Demo học thuộc điều khoản](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Xem hoạt ảnh minh họa (Học thuộc điều luật)</summary>

![Hoạt ảnh điều luật](../media/previews/demo_law_statute.gif)

</details>

---

## Nhập giọng nói và phát âm thanh (theo hỗ trợ ACP)

| Tính năng | Cách hoạt động | Yêu cầu ACP / Mô hình |
| :--- | :--- | :--- |
| **Nhập giọng nói (Micrô)** | Ghi âm WAV mono 16 kHz (`AudioContext` + dự phòng gốc Anki) và gửi khối ACP `audio`. | Tự động bật khi `promptCapabilities.audio = true`. |
| **Âm thanh ACP gốc** | Hiển thị khối `ContentBlock::Audio` với thanh tiến trình và chỉnh tốc độ. | Tự động với agent/mô hình trả về âm thanh. |
| **Bài nghe & TTS (`play_audio` MCP)** | Mọi agent ACP đều dùng được `play_audio` (hoặc ```` ```anki-audio ````) với TTS Anki / `collection.media` và `hideTranscript: true`. | Hoạt động trên **mọi** agent và mô hình ACP. |
| **Đọc to phản hồi** | Nút loa ở mỗi câu trả lời, tự động nhận diện ngôn ngữ. | Hoạt động trên **mọi** agent và mô hình ACP. |

---

## Hỗ trợ Cổng cục bộ Magpie

- Tự động phát hiện cấu hình CLI và biến môi trường định tuyến qua cổng cục bộ **Magpie** (mặc định `127.0.0.1:3425` cho Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code và Cline).
- Hiển thị trực tiếp trạng thái **Magpie** đang kết nối / ngoại tuyến ngay trên thanh bên với nút làm mới một chạm.
- Tự động lấy danh sách mô hình từ `/v1/models` của Magpie để chọn trực tiếp trên thanh bên.

---

## Bắt đầu nhanh

1. Đóng gói tiện ích: `python3.13 scripts/package_addon.py`
2. Cài `dist/anki_agent_sidebar.ankiaddon` (**Công cụ → Tiện ích → Cài từ tệp...**).
3. Khởi động lại Anki và nhấn **Agent** trên thanh công cụ.

## Phát triển và kiểm thử

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
