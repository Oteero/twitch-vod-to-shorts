"""Detector determinista de picos de actividad en chat de Twitch (ahorra tokens LLM)."""

import argparse
import json
import os
import re
from collections import defaultdict

KEYWORDS = ("jaja", "clip", "god", "nooo", "wtf", "lol", "omg", "?")


def parse_chat_json(path: str, bucket_seconds: int = 30) -> list[dict]:
    """Agrupa mensajes de TwitchDownloaderCLI JSON por ventanas de tiempo."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    comments = data.get("comments", data if isinstance(data, list) else [])
    buckets: dict[int, dict] = defaultdict(lambda: {"count": 0, "keyword_hits": 0})

    for item in comments:
        offset = float(item.get("content_offset_seconds", 0))
        msg_obj = item.get("message", {})
        body = str(msg_obj.get("body", "")).lower()
        idx = int(offset // bucket_seconds)
        buckets[idx]["count"] += 1
        if any(kw in body for kw in KEYWORDS):
            buckets[idx]["keyword_hits"] += 1

    ranked = []
    for idx, stats in buckets.items():
        score = stats["count"] + stats["keyword_hits"] * 2
        start_sec = max(0, idx * bucket_seconds - 5)
        end_sec = (idx + 1) * bucket_seconds + 3
        ranked.append({
            "start_sec": start_sec,
            "end_sec": end_sec,
            "messages": stats["count"],
            "keyword_hits": stats["keyword_hits"],
            "score": score,
        })

    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked


def select_non_overlapping(ranked: list[dict], top_n: int = 5, min_gap: int = 45) -> list[dict]:
    """Selecciona los top_n picos sin solapamiento cercano."""
    selected: list[dict] = []
    for cand in ranked:
        if all(abs(cand["start_sec"] - s["start_sec"]) >= min_gap for s in selected):
            selected.append(cand)
        if len(selected) >= top_n:
            break
    return selected


def main() -> int:
    parser = argparse.ArgumentParser(description="Detecta los mejores momentos de un chat JSON.")
    parser.add_argument("chat_json", help="Ruta al JSON de chat de Twitch.")
    parser.add_argument("--top", type=int, default=5, help="Número de clips a extraer.")
    parser.add_argument("--out", default="temp_clips/picos.json", help="Archivo JSON de salida.")
    args = parser.parse_args()

    ranked = parse_chat_json(args.chat_json)
    selected = select_non_overlapping(ranked, top_n=args.top)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(selected, f, indent=2, ensure_ascii=False)

    print(json.dumps(selected, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
