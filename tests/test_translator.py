"""Offline unit tests for grok-live-translator (zero network dependency)."""

import json
import unittest

import httpx

from grok_live_translator import Glossary, GrokLiveTranslator
from grok_live_translator.client import DEFAULT_BASE_URL


def make_translator(api_key="test-key"):
    """Build a translator wired to a no-op mocked transport."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"choices": []})
    )
    return GrokLiveTranslator(api_key=api_key, transport=transport)


class GlossaryTests(unittest.TestCase):
    def test_glossary_prompt_locks_terms(self):
        glossary = Glossary({"智能戒指": "Smart Ring Pro", "包邮": "free shipping"})
        prompt = glossary.to_system_prompt()

        self.assertIn("TERMINOLOGY LOCK", prompt)
        self.assertIn('"智能戒指" -> "Smart Ring Pro"', prompt)
        self.assertIn('"包邮" -> "free shipping"', prompt)
        self.assertIn("verbatim", prompt)

    def test_glossary_empty_prompt(self):
        prompt = Glossary().to_system_prompt()
        self.assertIn("No custom terminology lock", prompt)


class ParseSSETests(unittest.TestCase):
    def test_parse_sse_chunks(self):
        lines = [
            'data: {"choices":[{"delta":{"content":"Hello"}}]}',
            "",
            ": keepalive comment",
            'data: {"choices":[{"delta":{"content":" world"}}]}',
            "data: [DONE]",
        ]

        chunks = list(GrokLiveTranslator.parse_sse_lines(lines))

        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0]["choices"][0]["delta"]["content"], "Hello")
        self.assertEqual(chunks[1]["choices"][0]["delta"]["content"], " world")

    def test_parse_sse_ignores_invalid_json(self):
        lines = [
            "data: {invalid-json",
            'data: {"ok": true}',
            "not-an-sse-line",
        ]

        chunks = list(GrokLiveTranslator.parse_sse_lines(lines))

        self.assertEqual(len(chunks), 1)
        self.assertTrue(chunks[0]["ok"])


class TranslateTransportTests(unittest.TestCase):
    def test_translate_sends_precise_request_to_xai(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["url"] = str(request.url)
            captured["headers"] = {k.lower(): v for k, v in request.headers.items()}
            captured["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": "Hello, welcome to the live room!"}}
                    ]
                },
            )

        translator = GrokLiveTranslator(
            api_key="test-key",
            glossary=Glossary({"直播间": "live room"}),
            transport=httpx.MockTransport(handler),
        )

        result = translator.translate("欢迎来到直播间", source_lang="zh", target_lang="en")

        self.assertEqual(result, "Hello, welcome to the live room!")
        self.assertEqual(captured["url"], f"{DEFAULT_BASE_URL}/chat/completions")
        self.assertEqual(captured["headers"]["authorization"], "Bearer test-key")
        self.assertEqual(captured["headers"]["content-type"], "application/json")

        body = captured["body"]
        self.assertEqual(body["model"], "grok-3-mini")
        self.assertFalse(body["stream"])
        self.assertIn("TERMINOLOGY LOCK", body["messages"][0]["content"])
        self.assertIn('"直播间" -> "live room"', body["messages"][0]["content"])
        self.assertEqual(body["messages"][1]["content"], "欢迎来到直播间")


class DanmakuReplyTests(unittest.TestCase):
    def test_classify_intent(self):
        translator = make_translator()

        self.assertEqual(translator.classify_intent("When will this ship?"), "shipping")
        self.assertEqual(translator.classify_intent("How much is it?"), "price")
        self.assertEqual(
            translator.classify_intent("Does it run true to size?"), "sizing"
        )
        self.assertEqual(translator.classify_intent("This looks awesome"), "general")
        self.assertEqual(translator.classify_intent("什么时候发货"), "shipping")

    def test_draft_danmaku_reply_is_actionable_copy(self):
        translator = make_translator()

        reply = translator.draft_danmaku_reply(
            "Does it ship to the US?", product_context="Smart Ring Pro"
        )
        self.assertIn("ship", reply.lower())
        self.assertIn("Smart Ring Pro", reply)

        zh_reply = translator.draft_danmaku_reply(
            "多少钱", product_context="智能戒指", target_lang="zh"
        )
        self.assertIn("直播", zh_reply)
        self.assertIn("智能戒指", zh_reply)


if __name__ == "__main__":
    unittest.main()
