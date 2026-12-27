<div align="center">

# Anki Agent Sidebar (ACP)

**Anki Desktop'ı Çok Modlu Yapay Zeka Çalışma Arkadaşına Dönüştürün — Agent Client Protocol (ACP) ile**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20Dil-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#geliştirme-ve-test)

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
  <b>Türkçe</b> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.nl.md">Nederlands</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.th.md">ภาษาไทย</a> ·
  <a href="README.cs.md">Čeština</a> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="Anki Agent Sidebar Tanıtım Videosu Önizlemesi" width="880" />
</a>

*1080p seslendirmeli tanıtım videosunu izlemek için yukarıya tıklayın ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Neden Anki Agent Sidebar?

**Anki Agent Sidebar**, **Anki Desktop** içine sabitlenebilir bir yapay zeka kenar çubuğu ekler ve açık **Agent Client Protocol (ACP)** üzerinden Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness ve Goose gibi yerel ajanlara bağlanır.

Aktif kartı anlık senkronize eder, **14 yerleşik Anki MCP aracı** ile alanları ve tekrar geçmişini (`revlog`) okur, Anki TTS ile dinleme alıştırmaları oynatır, destekleyen ACP ajanlarında **sesli giriş** alır ve **iki aşamalı Diff önizlemesi + yerel Geri Al (`Cmd+Z` / `Ctrl+Z`)** ile notlarınızı güvenle günceller.

---

## Gerçek Kullanım Örnekleri

### 1. Yabancı Dil Öğrenimi — Japonca Görsel Sahne Kartı *(İngilizce Konuşan Öğrenci)*

Japonca görsel sahne kartlarıyla çalışırken İngilizce olarak doğal telaffuz ve dil bilgisi geri bildirimi alın.

- **Deste**: `Japanese::Immersion` (Kyoto kafe sahnesi + cümle + okunuş + anlam + notlar)
- **Akış**:
  1. **ACP sesli giriş** ile `窓際の席が空いていたら、そこに座りたいんですが。` cümlesini okuyun ve `〜ていたら` ile `〜たいんですが` nüansını sorun.
  2. Ajan İngilizce açıklama sunar ve `play_audio` ile **`ja-JP` gölgeleme ses kartı** (`0.8x / 1x / 1.2x`) ekler.
  3. `propose_note_patch` ile not güncelleme Diff kartı önerir — **Apply to Card** tıklanarak Geri Al destekli kaydedilir.

![Japonca Öğrenme Demosu](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Animasyonlu önizlemeyi izle (Japonca)</summary>

![Japonca Animasyon](../media/previews/demo_japanese.gif)

</details>

---

### 2. İngilizce Kelime Pratiği — Yapay Zeka Dinleme & Dil Bilgisi Testleri *(Çince Arayüz)*

Her kelime tekrarını canlı dinleme ve dil bilgisi testine dönüştürün.

- **Deste**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
- **Özel Mod (`user_files/modes/en_quiz_coach.json`)**:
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
- **Akış**:
  1. Kartın ön yüzü **kör test modunda** kalır (kelime ve anlam gizlidir). **`出听力题`** düğmesine basın — ajan `get_current_card` ve `play_audio` (`hideTranscript: true`, `lang: "en-US"`) ile dinleme sorusu üretir.
  2. `B` yanıtını verip metni kontrol edin, ardından **`出语法题`** ile dil bilgisi sorusunu çözün.
  3. `A` yanıtından sonra ajan `get_study_history` verisini inceler, **çok boyutlu hakimiyet değerlendirmesi** yapar, `reviewer_action` ile **kartı otomatik çevirir (`show_answer`)** ve **`Good (3)` puanlar (`answer_card`)**.

![İngilizce Dinleme Testi Demosu](../media/screenshots/demo_english_listening_quiz.png)
![İngilizce Dil Bilgisi Demosu](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Animasyonlu önizlemeyi izle (Dinleme & Dil Bilgisi)</summary>

![İngilizce Kelime Animasyonu](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Kanun Maddesi Ezberleme — ABD Anayasası 4. Değişiklik *(İngilizce)*

Kartı çevirmeden spoiler olmadan madde madde ezber kontrolü yapın.

- **Deste**: `Law::US Constitutional Law` (Soru yüzü)
- **Akış**:
  1. Dördüncü Değişiklik metnini kenar çubuğuna ezberden yazın.
  2. Ajan `get_current_card` ile gizli metni karşılaştırır ve **madde bazlı doğruluk tablosu** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`) sunar.
  3. Eksik **Warrant Clause tam metnini** vurgular, `Hard` puanı önerir ve `reviewer_action` (`show_answer`) ile kartı otomatik çevirir.

![Kanun Maddesi Ezber Demosu](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Animasyonlu önizlemeyi izle (Kanun Ezberleme)</summary>

![Kanun Ezberleme Animasyonu](../media/previews/demo_law_statute.gif)

</details>

---

## Sesli Giriş ve Ses Oynatma (ACP Desteğine Uyumlu)

| Özellik | Çalışma Şekli | ACP / Model Gereksinimi |
| :--- | :--- | :--- |
| **Sesli Giriş (Mikrofon)** | 16 kHz mono WAV kaydeder (`AudioContext` + Anki yerel kayıt yedeği) ve ACP `audio` bloğu gönderir. | `promptCapabilities.audio = true` ilan eden ajanlarda otomatik etkinleşir. |
| **Yerel ACP Ses Çıkışı** | `ContentBlock::Audio` bloklarını ilerleme çubuğu ve hız kontrolüyle gösterir. | Ses döndüren ajan/modellerde otomatik çalışır. |
| **Dinleme Testleri & TTS (`play_audio` MCP)** | Her ACP ajanı `play_audio` (veya ```` ```anki-audio ````) ile Anki TTS veya `collection.media` oynatabilir (`hideTranscript: true` destekli). | **Tüm** ACP ajan ve modelleriyle çalışır. |
| **Yanıtları Sesli Dinle** | Her asistan yanıtında otomatik dil algılamalı hoparlör düğmesi. | **Tüm** ACP ajan ve modelleriyle çalışır. |

---

## Magpie Yerel Ağ Geçidi Desteği

- Yerel **Magpie** ağ geçidi (`127.0.0.1:3425`) üzerinden yönlendirilen CLI yapılandırmalarını ve ortam değişkenlerini (Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code, Cline vb.) otomatik algılar.
- Kenar çubuğunda **Magpie** bağlı / çevrimdışı durumunu canlı gösterir ve tek tıkla yenileme sunar.
- Magpie `/v1/models` uç noktasından mevcut modelleri otomatik çekerek kenar çubuğu model seçicisine ekler.

---

## Hızlı Başlangıç

1. Eklentiyi paketleyin: `python3.13 scripts/package_addon.py`
2. `dist/anki_agent_sidebar.ankiaddon` dosyasını kurun (**Araçlar → Eklentiler → Dosyadan yükle...**).
3. Anki'yi yeniden başlatın ve üst araç çubuğunda **Agent**'a tıklayın.

## Geliştirme ve Test

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
