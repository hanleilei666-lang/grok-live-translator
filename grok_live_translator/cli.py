"""Command-line interface for grok-live-translator."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from .client import Glossary, GrokLiveTranslator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grok-live",
        description="Real-time multilingual livestream interpreter powered by xAI Grok.",
    )
    parser.add_argument(
        "--text",
        type=str,
        default=None,
        help="Translate a single text and exit. If omitted, interactive mode starts.",
    )
    parser.add_argument("--source", type=str, default="zh", help="Source language code (default: zh).")
    parser.add_argument("--target", type=str, default="en", help="Target language code (default: en).")
    parser.add_argument(
        "--model",
        type=str,
        default="grok-3-mini",
        help="xAI Grok model: grok-3-mini (default) or grok-3.",
    )
    parser.add_argument(
        "--glossary",
        type=str,
        default=None,
        help="Path to a JSON terminology-lock glossary file.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    glossary = None
    if args.glossary:
        glossary = Glossary.from_file(args.glossary)

    translator = GrokLiveTranslator(model=args.model, glossary=glossary)

    if args.text:
        print(
            translator.translate(
                args.text, source_lang=args.source, target_lang=args.target
            )
        )
        translator.close()
        return 0

    print(
        f"grok-live interactive mode ({args.source} -> {args.target}, model={args.model}). "
        "Type a line and press Enter. Type 'exit' or 'quit' to leave."
    )
    try:
        for line in sys.stdin:
            text = line.strip()
            if not text:
                continue
            if text.lower() in {"exit", "quit", ":q"}:
                break
            try:
                print(
                    translator.translate(
                        text, source_lang=args.source, target_lang=args.target
                    ),
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001 - keep the REPL alive on API errors
                print(f"[error] {exc}", file=sys.stderr, flush=True)
    finally:
        translator.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
