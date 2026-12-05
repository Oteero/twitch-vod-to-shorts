"""Lee markers (/marker) de un VOD de Twitch vía Helix API o CSV exportado."""

import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")
TOKENS_PATH = os.path.join(BASE_DIR, ".twitch_tokens.json")


def load_env(path: str = ENV_PATH) -> dict[str, str]:
    """Carga variables KEY=VALUE desde .env."""
    env: dict[str, str] = {}
    if not os.path.exists(path):
        return env
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def load_tokens() -> dict:
    """Lee .twitch_tokens.json."""
    if not os.path.exists(TOKENS_PATH):
        raise FileNotFoundError(
            f"No existe {TOKENS_PATH}. Ejecuta primero scripts/twitch_auth.py."
        )
    with open(TOKENS_PATH, encoding="utf-8") as f:
        return json.load(f)


def refresh_tokens(client_id: str, client_secret: str, refresh_token: str) -> dict:
    """Renueva el access_token usando el refresh_token."""
    payload = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://id.twitch.tv/oauth2/token",
        data=payload,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    expires_in = int(data.get("expires_in", 14400))
    data["expires_at"] = time.time() + expires_in - 60
    with open(TOKENS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return data


def get_valid_token(client_id: str, client_secret: str) -> str:
    """Devuelve un access_token vigente, renovándolo si ha caducado."""
    tokens = load_tokens()
    if time.time() >= float(tokens.get("expires_at", 0)):
        rt = tokens.get("refresh_token", "")
        if not rt:
            raise RuntimeError("Token caducado y sin refresh_token disponible.")
        tokens = refresh_tokens(client_id, client_secret, rt)
    return str(tokens["access_token"])


def extract_video_id(value: str) -> str:
    """Extrae el ID numérico del VOD a partir de un ID, ruta o URL."""
    base = os.path.basename(value)
    match = re.search(r"(?:^|v)(\d{6,})", base)
    if match:
        return match.group(1)
    digits = re.sub(r"\D", "", value)
    if not digits:
        raise ValueError(f"No se pudo extraer un video_id válido de: {value}")
    return digits


def fetch_markers(video_id: str, client_id: str, client_secret: str) -> list[dict]:
    """Consulta GET /helix/streams/markers con paginación y auto-refresh en 401."""
    vid = extract_video_id(video_id)
    token = get_valid_token(client_id, client_secret)
    markers: list[dict] = []
    cursor: str | None = None
    retried = False

    while True:
        params: dict[str, str] = {"video_id": vid, "first": "100"}
        if cursor:
            params["after"] = cursor
        url = f"https://api.twitch.tv/helix/streams/markers?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            headers={
                "Client-Id": client_id,
                "Authorization": f"Bearer {token}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and not retried:
                retried = True
                tokens = load_tokens()
                tokens = refresh_tokens(
                    client_id, client_secret, str(tokens["refresh_token"])
                )
                token = str(tokens["access_token"])
                continue
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Twitch API HTTP {exc.code}: {body}") from exc

        for user_entry in payload.get("data", []):
            for video_entry in user_entry.get("videos", []):
                markers.extend(video_entry.get("markers", []))

        cursor = payload.get("pagination", {}).get("cursor")
        if not cursor:
            break

    return markers


def parse_timestamp_to_seconds(ts: str) -> float:
    """Convierte 'HH:MM:SS', 'MM:SS' o segundos numéricos a float."""
    ts = ts.strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", ts):
        return float(ts)
    parts = [float(p) for p in ts.split(":")]
    total = 0.0
    for p in parts:
        total = total * 60.0 + p
    return total


def read_markers_csv(path: str) -> list[dict]:
    """Lee un CSV exportado desde Twitch Highlighter como respaldo manual."""
    markers: list[dict] = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            pos_raw = (
                norm.get("position_seconds")
                or norm.get("timestamp")
                or norm.get("time")
                or norm.get("start")
                or ""
            )
            if not pos_raw:
                continue
            pos = parse_timestamp_to_seconds(pos_raw)
            markers.append(
                {
                    "id": norm.get("id") or f"csv_{idx}",
                    "position_seconds": pos,
                    "description": norm.get("description") or norm.get("label") or "",
                }
            )
    return markers


def format_segments(markers: list[dict], pre: float, post: float) -> list[dict]:
    """Convierte markers en intervalos listos para cortar con ffmpeg."""
    out: list[dict] = []
    for m in markers:
        pos = float(m.get("position_seconds", 0))
        start_sec = max(0.0, pos - pre)
        end_sec = pos + post
        out.append(
            {
                "id": str(m.get("id", "")),
                "position_seconds": pos,
                "description": str(m.get("description", "")),
                "start_sec": round(start_sec, 3),
                "end_sec": round(end_sec, 3),
                "duration_sec": round(end_sec - start_sec, 3),
            }
        )
    out.sort(key=lambda item: item["position_seconds"])
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Obtiene markers de Twitch Helix API o CSV."
    )
    parser.add_argument(
        "--video-id",
        help="ID del VOD o nombre de archivo (ej. v2948076980 o v2948076980_titulo.mp4).",
    )
    parser.add_argument("--csv", help="Ruta opcional a un CSV exportado de markers.")
    parser.add_argument("--pre", type=float, default=15.0, help="Segundos antes del marker.")
    parser.add_argument("--post", type=float, default=25.0, help="Segundos después del marker.")
    parser.add_argument("--out", help="Ruta JSON de salida opcional.")
    args = parser.parse_args()

    if not args.video_id and not args.csv:
        parser.error("Debes indicar --video-id o --csv.")

    if args.csv:
        raw_markers = read_markers_csv(args.csv)
    else:
        env = load_env()
        client_id = os.environ.get("TWITCH_CLIENT_ID") or env.get("TWITCH_CLIENT_ID", "")
        client_secret = os.environ.get("TWITCH_CLIENT_SECRET") or env.get(
            "TWITCH_CLIENT_SECRET", ""
        )
        if not client_id or not client_secret:
            print(
                "Error: faltan TWITCH_CLIENT_ID o TWITCH_CLIENT_SECRET en .env",
                file=sys.stderr,
            )
            return 1
        raw_markers = fetch_markers(args.video_id, client_id, client_secret)

    segments = format_segments(raw_markers, pre=args.pre, post=args.post)
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(segments, f, indent=2, ensure_ascii=False)

    print(json.dumps(segments, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
