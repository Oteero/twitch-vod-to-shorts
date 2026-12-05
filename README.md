# Twitch VOD a Shorts / TikTok / Reels (Automatizado)

Convierte automáticamente directos (VODs) de Twitch en **5 clips verticales (`1080x1920`, `60fps`)** con:
- Webcam del streamer recortada arriba y gameplay centrado abajo.
- Banners centrales con los logos de **Twitch**, **TikTok** y **YouTube** + el nombre del canal (`joseov22` por defecto, editable en `referencia/estilo_ref.json`).
- Eliminación automática de silencios (`auto-editor`) y subtítulos animados palabra a palabra en español (`WhisperX` + `Remotion`).
- Soporte prioritario para **`/marker` de editor en Twitch** (API Helix o CSV) con respaldo automático por picos de energía de audio.

---

## Usarlo directamente con Codex (1 solo paso)

Si le pasas este repositorio a **Codex**, no necesitas configurar nada a mano. Abre Codex en una carpeta vacía (o en el repo clonado) y pégale exactamente este mensaje:

```text
Clona y configura este repositorio siguiendo paso a paso las instrucciones de AGENTS.md:
https://github.com/Oteero/twitch-vod-to-shorts

1. Instala las dependencias que falten (FFmpeg, yt-dlp, entorno virtual Python con requirements.txt y npm install en remotion-project).
2. Pregúntame qué canal o URL de VOD quiero procesar y si voy a usar /marker por API de Twitch.
3. Ejecuta primero `python scripts/pipeline_auto.py --preview-only`, revisa `temp_clips/preview_clip01.png` para confirmar el encuadre de la webcam y, si está correcto, renderiza los clips finales en `final_clips/`.
```

> **Importante:** Cada persona que quiera leer `/marker` privados de Twitch usa sus **propias credenciales gratuitas** en su propio ordenador (nunca se comparten secretos en GitHub ni por chat). Si no tiene permisos de editor en el canal, todo funciona igualmente usando VODs públicos y detección automática de picos de audio.

---

## Instalación Manual Paso a Paso (Windows / macOS / Linux)

### 1. Requisitos previos
- **Python 3.10+** y **Node.js 20+**
- **FFmpeg / FFprobe** y **yt-dlp**:
  - **Windows (PowerShell):**
    ```powershell
    winget install Gyan.FFmpeg
    winget install yt-dlp.yt-dlp
    ```
  - **macOS:** `brew install ffmpeg yt-dlp node python`
  - **Linux (Ubuntu/Debian):** `sudo apt install -y ffmpeg python3-venv nodejs npm && pip install yt-dlp`

### 2. Clonar e instalar dependencias del proyecto
```bash
git clone https://github.com/Oteero/twitch-vod-to-shorts.git
cd twitch-vod-to-shorts

python -m venv .venv
# Windows:
.venv\Scripts\pip install -r requirements.txt
# macOS / Linux:
# .venv/bin/pip install -r requirements.txt

cd remotion-project
npm install
npm run lint
cd ..
```

### 3. (Opcional) Configurar `/marker` de Twitch si eres streamer o editor
Solo necesario si quieres que el script lea los `/marker` que pusiste durante el directo:

1. Entra en [Twitch Developers Console](https://dev.twitch.tv/console/apps) con tu cuenta de Twitch.
2. Pulsa **Register Your Application**:
   - **Name:** el que prefieras (ej. `clips-twitch-local`)
   - **OAuth Redirect URLs:** `http://localhost:3000`
   - **Category:** `Application Integration`
3. Copia `.env.example` a `.env` y rellena tu `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET` y `TWITCH_CHANNEL`:
   ```bash
   copy .env.example .env   # en macOS/Linux: cp .env.example .env
   ```
4. Autoriza tu cuenta una sola vez ejecutando:
   ```bash
   python scripts/twitch_auth.py
   ```
   Abre la URL que imprime en tu navegador y pulsa **Autorizar**. Se guardará `.twitch_tokens.json` en tu equipo y se renovará automáticamente.

> Si prefieres no usar la API, puedes exportar los markers desde **Twitch Video Producer → Highlighter** como `.csv` y pasarlos con `--markers-csv ruta/markers.csv`, o dejar que el pipeline detecte los 5 mejores picos por audio.

### 4. Ejecutar el pipeline
- **Modo vista previa (verifica 1 fotograma antes de renderizar todo):**
  ```bash
  python scripts/pipeline_auto.py --channel joseov22 --preview-only
  ```
  Revisa `temp_clips/preview_clip01.png`. Si el canal usa la webcam en otra esquina, ajusta `webcamCrop` y `channelHandle` en `referencia/estilo_ref.json`.
- **Ejecución completa (genera `final_clips/clip_01.mp4` .. `clip_05.mp4`):**
  ```bash
  python scripts/pipeline_auto.py --channel joseov22
  ```
- **Sobre un VOD concreto por URL o archivo local:**
  ```bash
  python scripts/pipeline_auto.py --video-url https://www.twitch.tv/videos/ID_DEL_VOD
  python scripts/pipeline_auto.py --vod ruta/a/mi_vod.mp4
  ```

---

## Automatización Periódica (0 Tokens de IA)

Una vez ajustado `referencia/estilo_ref.json` a tu canal, puedes programar `scripts/pipeline_auto.py` para que revise si hay un VOD nuevo cada 6 horas sin gastar tokens de IA:

- **Windows (Programador de tareas):**
  - Programa: `C:\ruta\a\twitch-vod-to-shorts\.venv\Scripts\python.exe`
  - Argumentos: `C:\ruta\a\twitch-vod-to-shorts\scripts\pipeline_auto.py --channel joseov22`
- **macOS / Linux (`crontab -e`):**
  ```bash
  0 */6 * * * /ruta/a/twitch-vod-to-shorts/.venv/bin/python /ruta/a/twitch-vod-to-shorts/scripts/pipeline_auto.py --channel joseov22
  ```
