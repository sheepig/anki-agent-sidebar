<div align="center">

# Anki Agent Sidebar (ACP)

**Transforme o Anki Desktop em um parceiro de estudos multimodal com IA — via Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20idiomas-7c3aed?style=flat-square)](#-languages)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-Pure%20Python%20Stdlib-047857?style=flat-square)](#desenvolvimento-e-testes)

<p id="-languages">
  <a href="../../README.md">English</a> ·
  <a href="README.zh.md">简体中文</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <b>Português (BR)</b> ·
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
  <img src="../media/youtube_thumbnail.png" alt="Prévia do vídeo promocional do Anki Agent Sidebar" width="880" />
</a>

*Clique acima para assistir à demonstração completa em 1080p com narração ([`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)).*

</div>

---

## Por que usar o Anki Agent Sidebar?

**Anki Agent Sidebar** integra uma barra lateral de IA diretamente no **Anki Desktop** usando o padrão aberto **Agent Client Protocol (ACP)** para conectar agentes locais como Claude Code, OpenAI Codex, Gemini CLI, OpenCode, GitHub Copilot CLI, Cursor Agent, Qwen Code, Kimi CLI, DeepSeek Harness e Goose.

Sincroniza o cartão atual em tempo real, lê campos e histórico (`revlog`) sob demanda por meio de **14 ferramentas MCP embutidas**, reproduz exercícios de escuta com o TTS nativo do Anki, aceita **entrada de voz** em agentes/modelos ACP compatíveis e grava melhorias com **prévia Diff em duas etapas e desfazer nativo (`Cmd+Z` / `Ctrl+Z`)**.

---

## Exemplos reais de uso

### 1. Imersão em idiomas — Cartão visual de japonês *(Estudante em inglês)*

Estude cartões com cenas em japonês enquanto recebe explicações claras de nuances e gramática em inglês.

- **Baralho**: `Japanese::Immersion` (Cena de café em Kyoto + frase + leitura + significado + notas)
- **Fluxo**:
  1. Fale `窓際の席が空いていたら、そこに座りたいんですが。` pela **entrada de voz ACP** para avaliar pronúncia e nuances de `〜ていたら` e `〜たいんですが`.
  2. O agente explica o pedido polido em inglês e anexa um **cartão de áudio `ja-JP`** (`0.8x / 1x / 1.2x`) via `play_audio`.
  3. Propõe adicionar a nota e tags via `propose_note_patch` — clique em **Apply to Card** para aplicar com Undo nativo.

![Demo de imersão em japonês](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>Ver animação (Imersão em japonês)</summary>

![Animação de japonês](../media/previews/demo_japanese.gif)

</details>

---

### 2. Prática de vocabulário em inglês — Quiz de escuta e gramática *(Interface em chinês)*

Transforme cada revisão de vocabulário em exercícios dinâmicos de compreensão auditiva e gramática gerados pela IA.

- **Baralho**: `英语词汇::雅思核心` (`ambiguous /æmˈbɪɡjuəs/ adj.`)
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
- **Fluxo**:
  1. A frente do cartão permanece em **modo cego** (ocultando a palavra e o significado). Clique em **`出听力题`** — o agente lê o cartão via `get_current_card`, chama `play_audio` (`hideTranscript: true`, `lang: "en-US"`) e gera o quiz de escuta.
  2. Responda `B`, confira a transcrição e clique em **`出语法题`** para a questão de gramática.
  3. Ao responder `A`, o agente consulta `get_study_history`, faz uma **avaliação completa de domínio**, **vira o cartão automaticamente** (`reviewer_action: show_answer`) e **avalia como `Good (3)`** (`reviewer_action: answer_card`).

![Demo de exercício de escuta](../media/screenshots/demo_english_listening_quiz.png)
![Demo de exercício de gramática](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>Ver animação (Quiz de escuta e gramática)</summary>

![Animação de vocabulário em inglês](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. Memorização de leis — Quarta Emenda dos EUA *(Inglês)*

Treine artigos legais palavra por palavra sem spoilers antes de virar o cartão.

- **Baralho**: `Law::US Constitutional Law` (Lado da pergunta)
- **Fluxo**:
  1. Digite de memória na barra lateral as cláusulas da Quarta Emenda.
  2. O agente usa `get_current_card` para comparar com o texto legal e gera uma **tabela de auditoria cláusula por cláusula** (`✅ Exact`, `⚠️ Partial`, `❌ supported by Oath or affirmation`).
  3. Destaca o **texto literal da Warrant Clause**, sugere `Hard` e vira o cartão automaticamente com `reviewer_action` (`show_answer`).

![Demo de recitação jurídica](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>Ver animação (Recitação de artigos jurídicos)</summary>

![Animação de recitação jurídica](../media/previews/demo_law_statute.gif)

</details>

---

## Entrada de voz e reprodução de áudio (conforme suporte ACP)

| Recurso | Como funciona | Requisito ACP / Modelo |
| :--- | :--- | :--- |
| **Entrada de voz (Microfone)** | Grava WAV mono 16 kHz (`AudioContext` + fallback nativo do Anki) e envia bloco ACP `audio` em `session/prompt`. | Ativada automaticamente quando `promptCapabilities.audio = true`. Agentes somente texto exibem aviso claro. |
| **Áudio nativo ACP** | Renderiza blocos `ContentBlock::Audio` com barra de progresso e controle de velocidade. | Automático em agentes/modelos com saída de áudio. |
| **Exercícios de escuta e TTS (`play_audio` MCP)** | Qualquer agente ACP pode chamar `play_audio` (ou ```` ```anki-audio ````) usando TTS do Anki ou `collection.media`, com `hideTranscript: true`. | Funciona com **todos** os agentes e modelos ACP. |
| **Leitura de respostas** | Botão de alto-falante em cada resposta com detecção automática de idioma. | Funciona com **todos** os agentes e modelos ACP. |

---

## Suporte ao Gateway Local Magpie

- Detecta automaticamente configurações de CLI e variáveis de ambiente roteadas pelo **Magpie** (padrão `127.0.0.1:3425`, para Claude Code, Codex, Gemini CLI, OpenCode, DeepSeek Harness, Qwen Code e Cline).
- Exibe em tempo real o status **Magpie** conectado / offline na barra lateral com atualização em um clique.
- Consulta automaticamente `/v1/models` no gateway Magpie para preencher o seletor de modelos da barra lateral.

---

## Início rápido

1. Empacote a extensão: `python3.13 scripts/package_addon.py`
2. Instale `dist/anki_agent_sidebar.ankiaddon` (**Ferramentas → Extensões → Instalar de arquivo...**).
3. Reinicie o Anki e clique em **Agent** na barra superior.

## Desenvolvimento e testes

```bash
pnpm --dir frontend typecheck && pnpm --dir frontend build
.venv/bin/pytest -v -m "not e2e"
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
python3.13 scripts/package_addon.py --check-only
```
