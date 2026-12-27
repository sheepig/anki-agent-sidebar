<div align="center">

# Anki Agent Sidebar (ACP)

**Ubah Anki Desktop menjadi Mitra Belajar AI Multimodal — ditenagai Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20Bahasa-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#pengembangan--pengujian)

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
  <b>Bahasa Indonesia</b> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.th.md">ภาษาไทย</a> ·
  <a href="README.cs.md">Čeština</a> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="Pratinjau Video Promo Anki Agent Sidebar" width="880" />
</a>

*Klik di atas untuk menonton video demo 1080p lengkap dengan narasi ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Mengapa Anki Agent Sidebar?

**Anki Agent Sidebar** menghadirkan bilah samping AI langsung di dalam **Anki Desktop** dan terhubung ke agen CLI/IDE lokal melalui **Agent Client Protocol (ACP)** — Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness, dan Goose.

Menyinkronkan kartu aktif secara langsung, membaca bidang kartu serta riwayat belajar (`revlog`) lewat **14 alat MCP Anki bawaan**, memutar soal menyimak lewat TTS Anki, mendukung **input suara** pada agen ACP yang kompatibel, dan menyimpan pembaruan catatan dengan **pratinjau Diff + Undo bawaan (`Cmd+Z` / `Ctrl+Z`)**.

---

## Contoh Penggunaan Nyata

### 1. Belajar Bahasa Asing — Kartu Visual Bahasa Jepang *(Pengguna Bahasa Inggris)*

Pelajari kalimat bahasa Jepang dari adegan visual dengan penjelasan nuansa dan tata bahasa dalam bahasa Inggris.

- **Dek**: `Japanese::Immersion` (Adegan kafe Kyoto + kalimat + cara baca + arti + catatan)
- **Alur**:
  1. Ucapkan `窓際の席が空いていたら、そこに座りたいんですが。` melalui **input suara ACP** untuk umpan balik pelafalan dan nuansa `〜ていたら` serta `〜たいんですが`.
  2. Agen menjelaskan bentuk sopan dalam bahasa Inggris dan melampirkan **kartu audio `ja-JP`** (`0.8x / 1x / 1.2x`) via `play_audio`.
  3. Mengusulkan pembaruan catatan lewat `propose_note_patch` — klik **Apply to Card** untuk menerapkan dengan dukungan Undo.

![Demo Belajar Bahasa Jepang](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Tonton animasi (Imersi Bahasa Jepang)</summary>

![Animasi Bahasa Jepang](../media/previews/demo_japanese.gif)

</details>

---

### 2. Latihan Kosakata Bahasa Inggris — Kuis Menyimak & Tata Bahasa AI *(Antarmuka Bahasa Mandarin)*

Ubah setiap sesi ulasan kosakata menjadi soal menyimak (transkrip tersembunyi) dan latihan tata bahasa.

- **Dek**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Mode Kustom (`user_files/modes/en_quiz_coach.json`)**:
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
- **Alur**:
  1. Sisi depan kartu tetap dalam **mode buta** (kata dan arti disembunyikan). Klik **`出听力题`** — agen membaca kartu via `get_current_card`, memanggil `play_audio` (`hideTranscript: true`, `lang: "en-US"`), lalu membuat kuis menyimak.
  2. Balas `B`, periksa transkrip, lalu klik **`出语法题`** untuk kuis tata bahasa.
  3. Setelah menjawab `A`, agen memeriksa `get_study_history`, memberikan **evaluasi penguasaan menyeluruh**, **membalik kartu otomatis** (`reviewer_action: show_answer`), lalu **memberi nilai `Good (3)`** (`reviewer_action: answer_card`).

![Demo Kuis Menyimak Bahasa Inggris](../media/screenshots/demo_english_listening_quiz.png)
![Demo Kuis Tata Bahasa Inggris](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Tonton animasi (Kuis Menyimak & Tata Bahasa)</summary>

![Animasi Kuis Bahasa Inggris](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Hafalan Pasal Hukum — Amendemen Keempat AS *(Bahasa Inggris)*

Latih hafalan pasal secara presisi tanpa spoiler sebelum membalik kartu.

- **Dek**: `Law::US Constitutional Law` (Sisi pertanyaan)
- **Alur**:
  1. Ketik hafalan Amendemen Keempat dari ingatan di bilah sisi.
  2. Agen membaca teks tersembunyi via `get_current_card` dan menampilkan **tabel audit per klausul** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Menyoroti **teks lengkap Warrant Clause** yang terlewat, menyarankan nilai `Hard`, lalu membalik kartu otomatis lewat `reviewer_action` (`show_answer`).

![Demo Hafalan Pasal Hukum](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Tonton animasi (Hafalan Pasal Hukum)</summary>

![Animasi Pasal Hukum](../media/previews/demo_law_statute.gif)

</details>

---

## Input Suara & Pemutaran Audio (Adaptif terhadap ACP)

| Fitur | Cara Kerja | Persyaratan ACP / Model |
| :--- | :--- | :--- |
| **Input Suara (Mikrofon)** | Merekam WAV mono 16 kHz (`AudioContext` + cadangan perekam Anki) dan mengirim blok ACP `audio`. | Aktif otomatis jika `promptCapabilities.audio = true`. |
| **Audio ACP Bawaan** | Menampilkan `ContentBlock::Audio` dengan bilah progres dan pengaturan kecepatan. | Otomatis pada agen/model yang mendukung keluaran audio. |
| **Kuis Menyimak & TTS (`play_audio` MCP)** | Semua agen ACP dapat memanggil `play_audio` (atau ```` ```anki-audio ````) dengan TTS Anki / `collection.media` serta `hideTranscript: true`. | Bekerja di **semua** agen dan model ACP. |
| **Baca Jawaban** | Ikon speaker di setiap jawaban asisten dengan deteksi bahasa otomatis. | Bekerja di **semua** agen dan model ACP. |

---

## Dukungan Gateway Lokal Magpie

- Mendeteksi otomatis konfigurasi CLI dan variabel lingkungan yang diarahkan melalui gateway lokal **Magpie** (default `127.0.0.1:3425`, untuk Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code, dan Cline).
- Menampilkan status **Magpie** terhubung / offline secara langsung di bilah samping dengan segarkan satu klik.
- Mengambil daftar model secara otomatis dari `/v1/models` Magpie untuk pemilih model di bilah samping.

---

## Mulai Cepat

1. Kemas add-on: `python3.13 scripts/package_addon.py`
2. Pasang `dist/anki_agent_sidebar.ankiaddon` (**Alat → Add-on → Pasang dari berkas...**).
3. Mulai ulang Anki lalu klik **Agent** di bilah atas.

## Pengembangan & Pengujian

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
