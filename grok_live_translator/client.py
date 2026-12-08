"""Core client for the grok-live-translator SDK.

This module talks to the OpenAI-compatible xAI Grok chat completions API:

    https://api.x.ai/v1/chat/completions

It is intentionally dependency-light (httpx only) and keeps every pure parsing
function separate so offline unit tests never need network access.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Iterable, Iterator, Optional

import httpx

DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-3-mini"


class Glossary:
    """Source -> target terminology mapping used to lock brand/SKU terms.

    In livestream commerce, brand names and SKU selling points must never be
    transliterated on the fly. The rendered prompt enforces that strict lock.
    """

    def __init__(self, mapping: Optional[Dict[str, str]] = None) -> None:
        self.mapping: Dict[str, str] = dict(mapping or {})

    @classmethod
    def from_file(cls, path: str) -> "Glossary":
        """Load a JSON glossary file, e.g. ``{"mapping": {"zh": "en"}}``."""
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        mapping = data.get("mapping", data) if isinstance(data, dict) else {}
        return cls(mapping)

    def to_system_prompt(self) -> str:
        """Render a strict terminology-lock system prompt for the API."""
        if not self.mapping:
            return (
                "No custom terminology lock is active for this session. "
                "Translate naturally while preserving brand names and proper nouns."
            )

        lines = [
            "TERMINOLOGY LOCK (highest priority). Translate the following terms "
            "exactly as mapped, never transliterate or paraphrase them:"
        ]
        for source, target in self.mapping.items():
            lines.append(f'- "{source}" -> "{target}"')
        lines.append(
            "When a locked source term appears in the user text, always replace "
            "it with its locked target term verbatim."
        )
        return "\n".join(lines)


class GrokLiveTranslator:
    """Low-latency translator and danmaku Q&A agent backed by xAI Grok."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        glossary: Optional[Glossary] = None,
        timeout: float = 15.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("XAI_API_KEY")
        if not self.api_key:
            raise ValueError("XAI_API_KEY environment variable is required")

        self.model = model
        self.base_url = base_url.rstrip("/")
        self.glossary = glossary or Glossary()
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )

    def _build_messages(
        self, text: str, source_lang: str, target_lang: str
    ) -> list[Dict[str, str]]:
        system_prompt = (
            "You are Grok Live Translator, a low-latency multilingual livestream "
            f"interpreter. Translate the user's text from {source_lang} to {target_lang}.\n"
            "Rules:\n"
            "- Preserve tone, emojis, numbers, brand names and proper nouns.\n"
            "- Return ONLY the translation, with no explanation and no quotation marks.\n"
            f"{self.glossary.to_system_prompt()}"
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ]

    def translate(
        self, text: str, source_lang: str = "zh", target_lang: str = "en"
    ) -> str:
        """Translate ``text`` synchronously and return the full string."""
        if not text or not text.strip():
            return ""

        payload = {
            "model": self.model,
            "messages": self._build_messages(text, source_lang, target_lang),
            "temperature": 0.2,
            "stream": False,
        }
        response = self._client.post("/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()

    def stream_translate(
        self, text: str, source_lang: str = "zh", target_lang: str = "en"
    ) -> Iterator[str]:
        """Stream translation tokens from an SSE ``data: {...}`` response."""
        payload = {
            "model": self.model,
            "messages": self._build_messages(text, source_lang, target_lang),
            "temperature": 0.2,
            "stream": True,
        }
        with self._client.stream("POST", "/chat/completions", json=payload) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                for chunk in self.parse_sse_lines([line]):
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    token = choices[0].get("delta", {}).get("content")
                    if token:
                        yield token

    @staticmethod
    def parse_sse_lines(lines: Iterable[str]) -> Iterator[Dict[str, Any]]:
        """Parse OpenAI/xAI-compatible SSE lines into JSON chunks.

        Pure function: no network, no globals. ``[DONE]``, comments, empty
        lines, and malformed JSON are safely ignored.
        """
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith(":"):
                continue
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                yield json.loads(payload)
            except json.JSONDecodeError:
                continue

    @staticmethod
    def classify_intent(viewer_comment: str) -> str:
        """Classify a livestream viewer comment.

        Returns one of: ``shipping``, ``price``, ``sizing``, ``general``.
        """
        text = (viewer_comment or "").lower()
        shipping_keywords = [
            "ship", "shipping", "delivery", "deliver", "物流", "发货", "快递", "运费",
        ]
        price_keywords = [
            "price", "cost", "how much", "discount", "coupon", "价格", "多少钱", "优惠", "打折",
        ]
        sizing_keywords = [
            "size", "sizing", "fit", "true to size", "尺码", "码数", "大小", "合身",
        ]

        if any(keyword in text for keyword in shipping_keywords):
            return "shipping"
        if any(keyword in text for keyword in price_keywords):
            return "price"
        if any(keyword in text for keyword in sizing_keywords):
            return "sizing"
        return "general"

    def draft_danmaku_reply(
        self,
        viewer_comment: str,
        product_context: str = "",
        target_lang: str = "en",
    ) -> str:
        """Draft a short, high-conversion reply for a viewer comment.

        This is an offline rule-based agent so streamers get instant answers
        for the four most common e-commerce intents without waiting for an API
        round-trip.
        """
        intent = self.classify_intent(viewer_comment)
        product = product_context.strip() or "this item"

        replies_en = {
            "shipping": f"🚚 {product} ships within 48h! Free shipping over $49. Tap the cart to order!",
            "price": f"💰 {product}: today's livestream price is locked — use code LIVE10 at checkout before it's gone!",
            "sizing": f"📏 {product} runs true to size. Prefer a relaxed fit? Size up. Size chart in bio!",
            "general": f"🎁 {product} is a viewer favorite right now — tap the cart and claim your live-only gift!",
        }
        replies_zh = {
            "shipping": f"🚚 {product} 48小时内发货，满$49包邮，点击购物车下单！",
            "price": f"💰 {product} 今日直播专属价，结算时用码 LIVE10，手慢无！",
            "sizing": f"📏 {product} 尺码标准，喜欢宽松建议拍大一码，尺码表见主页！",
            "general": f"🎁 {product} 正在热卖，点击购物车领取直播专属赠品！",
        }

        replies = replies_zh if target_lang.lower().startswith("zh") else replies_en
        return replies[intent]

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> "GrokLiveTranslator":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


# Backwards-friendly alias for users importing the Q&A reply type.
DanmakuReply = str
