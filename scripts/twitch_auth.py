"""Autenticación OAuth 2.0 (Authorization Code) con Twitch para leer markers."""

import argparse
import http.server
import json
import os
import sys
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")
TOKENS_PATH = os.path.join(BASE_DIR, ".twitch_tokens.json")
SCOPE = "user:read:broadcast"


def load_env(path: str = ENV_PATH) -> dict[str, str]:
    """Carga variables KEY=VALUE desde .env sin dependencias externas."""
    env: dict[str, str] = {}
    if not os.path.exists(path):
        return env
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            env[k] = v
    return env


def exchange_code(
    client_id: str, client_secret: str, redirect_uri: str, code: str
) -> dict:
    """Canjea un authorization code por access_token y refresh_token."""
    payload = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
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


def build_authorize_url(client_id: str, redirect_uri: str) -> str:
    """Construye la URL de autorización OAuth para Twitch."""
    params = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": SCOPE,
        }
    )
    return f"https://id.twitch.tv/oauth2/authorize?{params}"


def run_callback_server(client_id: str, client_secret: str, redirect_uri: str) -> int:
    """Escucha una única redirección OAuth en http://127.0.0.1:3000."""
    result = {"code": 1}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/":
                self.send_response(404)
                self.end_headers()
                return

            qs = urllib.parse.parse_qs(parsed.query)
            if "error" in qs:
                err = qs["error"][0]
                desc = qs.get("error_description", [""])[0]
                body = (
                    f"<h1>Error de autorización</h1><p>{err}: {desc}</p>"
                ).encode("utf-8")
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                result["code"] = 1
                raise SystemExit(1)

            if "code" not in qs:
                body = b"<h1>Falta el parametro code</h1>"
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                return

            auth_code = qs["code"][0]
            try:
                exchange_code(client_id, client_secret, redirect_uri, auth_code)
            except Exception as exc:
                body = (
                    f"<h1>Error canjeando token</h1><p>{exc}</p>"
                ).encode("utf-8")
                self.send_response(500)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                result["code"] = 1
                raise SystemExit(1)

            body = (
                "<h1>Autorización completada</h1>"
                "<p>Tokens guardados en .twitch_tokens.json. Ya puedes cerrar esta pestaña.</p>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            result["code"] = 0

    parsed_redir = urllib.parse.urlparse(redirect_uri)
    port = parsed_redir.port or 3000
    auth_url = build_authorize_url(client_id, redirect_uri)
    print(f"Abre esta URL en tu navegador para autorizar:\n{auth_url}", flush=True)

    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
    try:
        while result["code"] != 0:
            server.handle_request()
    except SystemExit:
        pass
    finally:
        server.server_close()

    if result["code"] == 0:
        print(f"OK: tokens guardados en {TOKENS_PATH}", flush=True)
    return result["code"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Autoriza Twitch OAuth para leer stream markers."
    )
    parser.add_argument(
        "--code",
        help="Canjea directamente un authorization code sin levantar servidor.",
    )
    args = parser.parse_args()

    env = load_env()
    client_id = os.environ.get("TWITCH_CLIENT_ID") or env.get("TWITCH_CLIENT_ID", "")
    client_secret = os.environ.get("TWITCH_CLIENT_SECRET") or env.get(
        "TWITCH_CLIENT_SECRET", ""
    )
    redirect_uri = (
        os.environ.get("TWITCH_REDIRECT_URI")
        or env.get("TWITCH_REDIRECT_URI")
        or "http://localhost:3000"
    )

    if not client_id or not client_secret:
        print("Error: faltan TWITCH_CLIENT_ID o TWITCH_CLIENT_SECRET en .env", file=sys.stderr)
        return 1

    if args.code:
        exchange_code(client_id, client_secret, redirect_uri, args.code)
        print(f"OK: tokens guardados en {TOKENS_PATH}")
        return 0

    return run_callback_server(client_id, client_secret, redirect_uri)


if __name__ == "__main__":
    raise SystemExit(main())
