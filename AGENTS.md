# AGENTS.md — Playbook para Codex

Este repositorio automatiza la conversión de **VODs de Twitch** en **5 clips verticales (`1080x1920`, `60fps`)** listos para Shorts / TikTok / Reels, usando `yt-dlp`, `FFmpeg`, `auto-editor`, `WhisperX` y `Remotion`.

## Arquitectura del Repositorio

- `scripts/pipeline_auto.py` — Orquestador portable todo-en-uno (descarga VOD o usa `.mp4` local, lee `/marker` o detecta picos RMS de audio, corta con FFmpeg, limpia silencios, transcribe con WhisperX, valida fotograma y renderiza con Remotion).
- `scripts/twitch_auth.py` — Flujo OAuth 2.0 local en `http://localhost:3000` (guarda `.twitch_tokens.json` con `refresh_token`).
- `scripts/leer_markers.py` — Lee `/marker` de Twitch vía Helix API (con auto-refresh) o desde CSV exportado (`--csv`).
- `scripts/detectar_picos.py` — Detector determinista de picos sobre chat JSON de Twitch.
- `referencia/estilo_ref.json` — Preset persistente con `channelHandle`, `webcamCrop` y `gameplayPosition`.
- `remotion-project/` — Proyecto React/Remotion (`src/TwitchShort.tsx`, `src/Root.tsx`).

---

## Playbook Obligatorio Paso a Paso (para Codex)

Cuando el usuario te pase este repositorio y te pida ponerlo en marcha o generar clips, sigue **exactamente este orden**:

### 1. Comprobar e instalar requisitos del sistema
Verifica que existan `python` (`>=3.10`), `node` (`>=20`), `npm`, `ffmpeg`, `ffprobe` y `yt-dlp`.
Si falta alguno, instálalo según el sistema operativo (pidiendo confirmación si requiere permisos elevados):
- **Windows:**
  ```powershell
  winget install Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
  winget install yt-dlp.yt-dlp --accept-package-agreements --accept-source-agreements
  ```
- **macOS:** `brew install ffmpeg yt-dlp node python`
- **Linux (Debian/Ubuntu):** `sudo apt update && sudo apt install -y ffmpeg python3-venv nodejs npm` y `pip install yt-dlp`

### 2. Preparar entornos Python y Node.js
Desde la raíz del repositorio:
```bash
python -m venv .venv
# Windows: .venv\Scripts\pip install -r requirements.txt
# macOS/Linux: .venv/bin/pip install -r requirements.txt

cd remotion-project
npm install
npm run lint
```

### 3. Confirmar entrada del usuario (solo si no la indicó ya)
Pregunta únicamente lo que falte:
1. **Canal de Twitch o URL/archivo del VOD** (por defecto el preset usa `joseov22`).
2. **¿Quiere leer `/marker` de editor por API de Twitch?**
   - Si **NO** (o no tiene rol de editor): continúa directamente; `pipeline_auto.py` usará los picos de audio RMS (o un CSV exportado con `--markers-csv`).
   - Si **SÍ**: indícale que cree su propia app gratuita en `https://dev.twitch.tv/console/apps` (`Redirect URL: http://localhost:3000`), copie `.env.example` a `.env` con sus claves en su propio PC y ejecute `python scripts/twitch_auth.py` para autorizar en su navegador.

### 4. Ejecutar primera pasada con vista previa (`--preview-only`)
Antes de renderizar los 5 MP4 completos, ejecuta:
```bash
python scripts/pipeline_auto.py --preview-only
```
*(Añade `--channel <canal>`, `--video-url <url>`, `--vod <ruta.mp4>` o `--markers-csv <ruta.csv>` según corresponda.)*

### 5. Verificación visual obligatoria antes del render final
Inspecciona visualmente `temp_clips/vod_check.jpg` y `temp_clips/preview_clip01.png`:
- Comprueba que en el panel superior (`1080x806`) se ve **únicamente la cara del streamer** bien encuadrada (sin gameplay duplicado ni bordes).
- Comprueba que en el panel inferior (`1080x1114`) se ve **únicamente el gameplay** sin solapar minimapas indeseados.
- Comprueba que los 3 banners centrales (**Twitch**, **TikTok**, **YouTube** con sus logos + `channelHandle`) y los subtítulos se leen limpios.
- **Solo si la webcam cambió de posición o el canal es otro:** actualiza `webcamCrop` / `channelHandle` en `referencia/estilo_ref.json`, regenera `temp_clips/props_*.json` o `remotion still` y vuelve a verificar `temp_clips/preview_clip01.png`.

### 6. Renderizar todos los clips y entregar resultados
Una vez validado `preview_clip01.png`:
- Si ya tienes `temp_clips/props_1.json`..`props_5.json` generados en el paso 4, puedes renderizar directamente desde `remotion-project/` sin repetir WhisperX:
  ```bash
  npx remotion render TwitchShort ../final_clips/clip_01.mp4 --props=../temp_clips/props_1.json
  ```
  *(O volver a correr `python scripts/pipeline_auto.py --vod <ruta_vod>` para que ejecute y limpie `temp_clips/` al final.)*
- Verifica que existan los MP4 en `final_clips/` con tamaño `> 0` y entrega al usuario las rutas junto con títulos y hashtags sugeridos.

---

## Reglas de Seguridad (Estrictas)
- **NUNCA** pidas `TWITCH_CLIENT_SECRET`, contraseñas ni tokens al usuario por chat.
- **NUNCA** hagas `git add` o `git commit` de `.env`, `.twitch_tokens.json`, `.venv/`, `node_modules/` ni archivos `.mp4`.
- Si editas `remotion-project/src/TwitchShort.tsx`, ejecuta siempre `npm run lint` dentro de `remotion-project/` antes de renderizar.
