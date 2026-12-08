# grok-live-translator

Real-time, low-latency multilingual livestream interpreter, e-commerce danmaku
Q&A agent, and OBS bilingual subtitle overlay powered by the
[xAI Grok API](https://docs.x.ai/) (`https://api.x.ai/v1`).

Translate a host's speech or a viewer's comment in milliseconds, lock brand and
SKU terminology so your selling points survive translation, auto-answer common
buyer intents (shipping / price / sizing), and render a clean transparent
subtitle card straight into OBS.

---

## Why Grok for Live Streaming

| Requirement | Why Grok fits |
| --- | --- |
| Sub-second latency | `grok-3-mini` is a small, fast reasoning model that is ideal for streaming pipelines. |
| Brand-safe e-commerce copy | Terminology locking keeps SKUs, campaign names, and slogans verbatim. |
| Streaming by default | The OpenAI-compatible SSE endpoint makes incremental subtitles trivial. |
| One API, three jobs | Translation, intent classification, and short reply drafting share one endpoint. |

The default model is `grok-3-mini` for latency-sensitive streams. Pass
`--model grok-3` (or set `model="grok-3"`) when you want maximum quality for
pre-recorded or delayed feeds.

---

## Architecture

```mermaid
flowchart LR
    A[OBS / Stream Deck / Bot] -->|text| B[grok-live-translator SDK]
    B --> C[Glossary lock prompt]
    B --> D[xAI Grok API<br/>api.x.ai/v1/chat/completions]
    D -->|SSE tokens| B
    B -->|broadcast JSON| E[BroadcastChannel / WebSocket]
    E --> F[OBS Bilingual Subtitle Overlay]
    B --> G[Danmaku Intent Agent<br/>shipping · price · sizing · general]
    G --> H[Short high-conversion reply]
```

---

## Features

- **Low-latency translation** — synchronous `translate()` and token-by-token
  `stream_translate()`.
- **Strict terminology lock** — a `Glossary` renders a highest-priority system
  prompt so `SKU-001` always becomes `Smart Ring Pro`.
- **Danmaku Q&A agent** — offline intent classification with high-conversion
  reply templates for the four most common livestream commerce intents.
- **OBS overlay** — a transparent, dependency-free HTML component that renders
  bilingual subtitles from `BroadcastChannel` or `WebSocket`.
- **Offline-testable core** — `parse_sse_lines()` and intent classification are
  pure functions with zero network dependency.
- **Tiny footprint** — only `httpx` is required at runtime.

---

## Installation

```bash
# clone
git clone https://github.com/hanleilei666-lang/grok-live-translator.git
cd grok-live-translator

# create an environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# install in editable mode
pip install -e .
```

Set your API key:

```bash
export XAI_API_KEY="xai-your-key-here"   # Windows: set XAI_API_KEY=xai-your-key-here
```

---

## Quickstart

### One-shot translation

```python
import os
from grok_live_translator import GrokLiveTranslator, Glossary

glossary = Glossary.from_file("examples/sample_glossary.json")
translator = GrokLiveTranslator(
    api_key=os.environ["XAI_API_KEY"],
    model="grok-3-mini",
    glossary=glossary,
)

print(translator.translate("欢迎来到直播间，今天这款智能戒指全网最低价！"))
# Welcome to the live room — today this Smart Ring Pro is at its lowest price online!
```

### Streaming tokens for live subtitles

```python
for token in translator.stream_translate(
    "这款智能戒指支持七天无理由退货，包邮到家。",
    source_lang="zh",
    target_lang="en",
):
    print(token, end="", flush=True)
```

### Danmaku Q&A agent

```python
reply = translator.draft_danmaku_reply(
    "Does it ship to the US?",
    product_context="Smart Ring Pro",
    target_lang="en",
)
print(reply)
# 🚚 Smart Ring Pro ships within 48h! Free shipping over $49. Tap the cart to order!
```

### CLI

```bash
grok-live --text "欢迎来到直播间" --target en --glossary examples/sample_glossary.json
grok-live --target en --model grok-3          # interactive mode
```

---

## OBS Subtitle Overlay

`examples/obs_subtitle_overlay.html` is a clean, transparent, dependency-free
subtitle card designed for OBS **Browser Source**.

1. In OBS, add a **Browser Source**.
2. Check **Local file** and select `examples/obs_subtitle_overlay.html`.
3. Set the source size to `800x180` (or your lower-third dimensions).
4. From your Python pipeline, broadcast subtitle frames:

```python
import json
from grok_live_translator import GrokLiveTranslator

translator = GrokLiveTranslator()

def publish(source_text: str, target_text: str) -> None:
    frame = {"source": source_text, "target": target_text}
    print(json.dumps(frame, ensure_ascii=False))

# In a browser context, the overlay can receive frames via BroadcastChannel:
#   const channel = new BroadcastChannel("grok-live-subtitles");
#   channel.postMessage({ source: "...", target: "..." });
```

Alternatively, serve frames over WebSocket by opening the overlay as:

```
obs_subtitle_overlay.html?ws=ws://127.0.0.1:8765
```

The overlay hides itself automatically after six seconds of inactivity.

---

## Glossary format

```json
{
  "mapping": {
    "智能戒指": "Smart Ring Pro",
    "SKU-001": "Smart Ring Pro",
    "包邮": "free shipping",
    "七天无理由退货": "7-day hassle-free returns"
  }
}
```

Locked terms are injected into the system prompt with the highest priority and
are therefore preserved across every translation call.

---

## Development

```bash
pip install -e .
python -m unittest discover -s tests -v
```

The test suite is fully offline: HTTP requests are exercised through
`httpx.MockTransport`, and the SSE parser is tested as a pure function.

---

## Roadmap

- [x] `grok-3-mini` / `grok-3` chat-completions translation
- [x] Strict terminology-lock glossary
- [x] SSE streaming subtitle tokens
- [x] Offline danmaku intent classification
- [x] OBS transparent bilingual overlay
- [ ] **Grok Voice** integration for real-time speech translation
- [ ] **Realtime WebRTC** transport for sub-300ms audio/subtitle delivery
- [ ] Multi-speaker diarization for panel streams
- [ ] Auto-glossary extraction from product listing pages
- [ ] Streaming analytics dashboard (latency, token cost, top intents)

---

## License

MIT © 2026 Leilei Han
