"""Pipeline portable y automatizado: VOD de Twitch -> Shorts/TikTok/Reels con Remotion."""

from __future__ import annotations

import argparse
import array
import json
import math
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BASE_DIR / "scripts"
REF_PATH = BASE_DIR / "referencia" / "estilo_ref.json"
VODS_NUEVOS = BASE_DIR / "vods_nuevos"
VODS_PROCESADOS = BASE_DIR / "vods_procesados"
TEMP_DIR = BASE_DIR / "temp_clips"
FINAL_DIR = BASE_DIR / "final_clips"
REMOTION_DIR = BASE_DIR / "remotion-project"
PUBLIC_CLIPS_DIR = REMOTION_DIR / "public" / "clips"
HISTORIAL_FILE = BASE_DIR / "historial_vods.txt"

sys.path.insert(0, str(SCRIPTS_DIR))
import leer_markers as lm  # noqa: E402


def resolve_tool(name: str) -> str | None:
    """Busca ejecutables en .venv, PATH o paquetes WinGet en Windows."""
    venv_dir = BASE_DIR / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    exts = (".exe", ".cmd", ".bat", "") if os.name == "nt" else ("",)
    for ext in exts:
        cand = venv_dir / f"{name}{ext}"
        if cand.is_file():
            return str(cand)

    found = shutil.which(name)
    if found:
        return found

    if os.name == "nt":
        winget_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        if winget_root.is_dir():
            for match in winget_root.rglob(f"{name}.exe"):
                return str(match)
    return None


def build_env_with_tools(ffmpeg_path: str) -> dict[str, str]:
    """Devuelve env con la carpeta de ffmpeg y .venv al principio de PATH."""
    env = os.environ.copy()
    extra = [str(Path(ffmpeg_path).parent)]
    venv_dir = BASE_DIR / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    if venv_dir.is_dir():
        extra.append(str(venv_dir))
    env["PATH"] = os.pathsep.join(extra) + os.pathsep + env.get("PATH", "")
    return env


def load_preset() -> dict:
    """Carga referencia/estilo_ref.json si existe."""
    if REF_PATH.is_file():
        with open(REF_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {"channelHandle": "joseov22", "gameplayPosition": "56% 50%"}


def obtain_vod(
    vod_arg: str | None,
    video_url: str | None,
    channel: str,
    ytdlp_bin: str,
    ffmpeg_bin: str,
    env: dict[str, str],
) -> tuple[Path, bool]:
    """Obtiene el VOD de entrada. Devuelve (ruta_vod, es_externo)."""
    if vod_arg:
        p = Path(vod_arg).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"No existe el archivo VOD: {p}")
        return p, True

    VODS_NUEVOS.mkdir(parents=True, exist_ok=True)
    existing = sorted(VODS_NUEVOS.glob("*.mp4"))
    if existing and not video_url:
        return existing[0], False

    target_url = video_url or f"https://www.twitch.tv/{channel}/videos"
    cmd = [
        ytdlp_bin,
        "--concurrent-fragments", "8",
        "--ffmpeg-location", str(Path(ffmpeg_bin).parent),
        "-f", "bestvideo[height<=1080]+bestaudio/best",
        "--merge-output-format", "mp4",
        "-o", str(VODS_NUEVOS / "%(id)s_%(title)s.%(ext)s"),
    ]
    if not video_url:
        cmd.extend(["--download-archive", str(HISTORIAL_FILE), "--max-downloads", "1"])
    cmd.append(target_url)

    subprocess.run(cmd, env=env, check=False)
    downloaded = sorted(VODS_NUEVOS.glob("*.mp4"))
    if not downloaded:
        raise RuntimeError(f"No se descargó ningún VOD nuevo desde {target_url}")
    return downloaded[0], False


def get_duration(ffprobe_bin: str, media_path: Path) -> float:
    """Obtiene la duración exacta en segundos con ffprobe."""
    out = subprocess.check_output(
        [
            ffprobe_bin,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        text=True,
    ).strip()
    return float(out)


def extract_check_frame(ffmpeg_bin: str, ffprobe_bin: str, vod_path: Path) -> Path:
    """Extrae 1 fotograma del VOD para comprobar visualmente la posición de la webcam."""
    dur = get_duration(ffprobe_bin, vod_path)
    ts = min(max(10.0, dur * 0.15), max(1.0, dur - 2.0))
    out_img = TEMP_DIR / "vod_check.jpg"
    subprocess.run(
        [
            ffmpeg_bin, "-y",
            "-ss", f"{ts:.2f}",
            "-i", str(vod_path),
            "-frames:v", "1",
            str(out_img),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    return out_img


def detect_audio_peaks(
    ffmpeg_bin: str,
    vod_path: Path,
    top_n: int,
    clip_duration: int,
    env: dict[str, str],
) -> list[dict]:
    """Detecta los top_n picos de energía RMS en ventanas no solapadas."""
    wav_path = TEMP_DIR / "audio_scan.wav"
    subprocess.run(
        [
            ffmpeg_bin, "-y",
            "-i", str(vod_path),
            "-vn", "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le",
            str(wav_path),
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )

    try:
        with wave.open(str(wav_path), "rb") as wf:
            rate = wf.getframerate()
            step_frames = rate * 5  # bloques de 5 segundos
            block_rms: list[float] = []
            while True:
                raw = wf.readframes(step_frames)
                if not raw:
                    break
                samples = array.array("h")
                samples.frombytes(raw)
                if not samples:
                    continue
                mean_sq = sum(s * s for s in samples) / len(samples)
                block_rms.append(math.sqrt(mean_sq))
    finally:
        if wav_path.exists():
            wav_path.unlink()

    window_blocks = max(1, clip_duration // 5)
    candidates: list[dict] = []
    for idx in range(0, max(1, len(block_rms) - window_blocks + 1)):
        avg_rms = sum(block_rms[idx : idx + window_blocks]) / window_blocks
        start_sec = idx * 5
        candidates.append(
            {
                "start_sec": float(start_sec),
                "end_sec": float(start_sec + clip_duration),
                "duration_sec": float(clip_duration),
                "rms": round(avg_rms, 2),
                "source": "audio_rms",
            }
        )

    candidates.sort(key=lambda c: c["rms"], reverse=True)
    selected: list[dict] = []
    min_gap = max(45, clip_duration + 5)
    for cand in candidates:
        if all(abs(cand["start_sec"] - s["start_sec"]) >= min_gap for s in selected):
            selected.append(cand)
        if len(selected) >= top_n:
            break
    selected.sort(key=lambda c: c["start_sec"])
    return selected


def detect_moments(
    vod_path: Path,
    markers_csv: str | None,
    pre: float,
    post: float,
    top_n: int,
    clip_duration: int,
    ffmpeg_bin: str,
    env: dict[str, str],
) -> list[dict]:
    """Prioriza CSV -> Twitch API /marker -> picos de volumen RMS."""
    if markers_csv:
        raw = lm.read_markers_csv(markers_csv)
        if raw:
            segs = lm.format_segments(raw, pre=pre, post=post)[:top_n]
            for s in segs:
                s["source"] = "markers_csv"
            return segs

    env_file = lm.load_env(str(BASE_DIR / ".env"))
    cid = os.environ.get("TWITCH_CLIENT_ID") or env_file.get("TWITCH_CLIENT_ID", "")
    csec = os.environ.get("TWITCH_CLIENT_SECRET") or env_file.get("TWITCH_CLIENT_SECRET", "")
    tokens_file = BASE_DIR / ".twitch_tokens.json"
    if cid and csec and tokens_file.is_file():
        try:
            raw = lm.fetch_markers(vod_path.name, cid, csec)
            if raw:
                segs = lm.format_segments(raw, pre=pre, post=post)[:top_n]
                for s in segs:
                    s["source"] = "twitch_api_marker"
                return segs
        except Exception as exc:
            print(f"Aviso: no se pudieron leer markers por API ({exc}); usando respaldo de audio.", file=sys.stderr)

    return detect_audio_peaks(ffmpeg_bin, vod_path, top_n, clip_duration, env)


def extract_words(whisper_json_path: Path) -> list[dict]:
    """Extrae palabras con timestamps desde la salida JSON de whisperx."""
    with open(whisper_json_path, encoding="utf-8") as f:
        data = json.load(f)

    words: list[dict] = []
    if data.get("word_segments"):
        for w in data["word_segments"]:
            if "start" in w and "end" in w and str(w.get("word", "")).strip():
                words.append(
                    {
                        "word": str(w["word"]).strip(),
                        "start": round(float(w["start"]), 3),
                        "end": round(float(w["end"]), 3),
                    }
                )
    if not words:
        for seg in data.get("segments", []):
            for w in seg.get("words", []):
                if "start" in w and "end" in w and str(w.get("word", "")).strip():
                    words.append(
                        {
                            "word": str(w["word"]).strip(),
                            "start": round(float(w["start"]), 3),
                            "end": round(float(w["end"]), 3),
                        }
                    )
    if not words:
        for seg in data.get("segments", []):
            text = str(seg.get("text", "")).strip()
            if text and "start" in seg and "end" in seg:
                words.append(
                    {
                        "word": text,
                        "start": round(float(seg["start"]), 3),
                        "end": round(float(seg["end"]), 3),
                    }
                )
    return words


def npx_command() -> str:
    """Devuelve el ejecutable npx según el sistema operativo."""
    return "npx.cmd" if os.name == "nt" else "npx"


def main() -> int:
    preset = load_preset()
    parser = argparse.ArgumentParser(description="Pipeline automático VOD de Twitch -> Shorts.")
    parser.add_argument("--channel", default=preset.get("channelHandle", "joseov22"))
    parser.add_argument("--video-url", help="URL directa de un VOD de Twitch.")
    parser.add_argument("--vod", help="Ruta local de un archivo .mp4 ya descargado.")
    parser.add_argument("--markers-csv", help="CSV exportado desde Twitch Highlighter.")
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--clip-duration", type=int, default=40)
    parser.add_argument("--pre", type=float, default=15.0)
    parser.add_argument("--post", type=float, default=25.0)
    parser.add_argument("--whisper-model", default="base")
    parser.add_argument("--language", default="es")
    parser.add_argument("--skip-silence-cut", action="store_true")
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--keep-temp", action="store_true")
    args = parser.parse_args()

    ffmpeg_bin = resolve_tool("ffmpeg")
    ffprobe_bin = resolve_tool("ffprobe")
    ytdlp_bin = resolve_tool("yt-dlp")
    whisperx_bin = resolve_tool("whisperx")
    auto_editor_bin = resolve_tool("auto-editor")

    missing = [
        name
        for name, val in [
            ("ffmpeg", ffmpeg_bin),
            ("ffprobe", ffprobe_bin),
            ("yt-dlp", ytdlp_bin),
            ("whisperx", whisperx_bin),
        ]
        if not val
    ]
    if missing:
        print(f"Faltan herramientas requeridas: {', '.join(missing)}", file=sys.stderr)
        return 1

    assert ffmpeg_bin and ffprobe_bin and ytdlp_bin and whisperx_bin
    env = build_env_with_tools(ffmpeg_bin)

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    VODS_PROCESADOS.mkdir(parents=True, exist_ok=True)

    vod_path, is_external = obtain_vod(
        args.vod, args.video_url, args.channel, ytdlp_bin, ffmpeg_bin, env
    )
    print(f"VOD activo: {vod_path}", flush=True)

    check_img = extract_check_frame(ffmpeg_bin, ffprobe_bin, vod_path)
    print(f"Fotograma de verificación: {check_img}", flush=True)

    moments = detect_moments(
        vod_path,
        args.markers_csv,
        args.pre,
        args.post,
        args.top,
        args.clip_duration,
        ffmpeg_bin,
        env,
    )
    if not moments:
        print("No se detectaron momentos para cortar.", file=sys.stderr)
        return 1

    picos_path = TEMP_DIR / "picos.json"
    with open(picos_path, "w", encoding="utf-8") as f:
        json.dump(moments, f, indent=2, ensure_ascii=False)
    print(f"Momentos detectados ({len(moments)}): {picos_path}", flush=True)

    props_paths: list[Path] = []
    for idx, m in enumerate(moments, start=1):
        raw_clip = TEMP_DIR / f"raw_{idx}.mp4"
        clean_clip = PUBLIC_CLIPS_DIR / f"clean_{idx}.mp4"

        subprocess.run(
            [
                ffmpeg_bin, "-y",
                "-ss", str(m["start_sec"]),
                "-i", str(vod_path),
                "-t", str(m["duration_sec"]),
                "-c", "copy",
                str(raw_clip),
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )

        used_ae = False
        if not args.skip_silence_cut and auto_editor_bin:
            ae_res = subprocess.run(
                [
                    auto_editor_bin,
                    str(raw_clip),
                    "--margin", "0.3s",
                    "-s", "0.6s,0.2s",
                    "-o", str(clean_clip),
                ],
                env=env,
                check=False,
            )
            used_ae = ae_res.returncode == 0 and clean_clip.is_file()
        if not used_ae:
            shutil.copyfile(raw_clip, clean_clip)

        dur = get_duration(ffprobe_bin, clean_clip)
        subprocess.run(
            [
                whisperx_bin,
                str(clean_clip),
                "--language", args.language,
                "--model", args.whisper_model,
                "--compute_type", "int8",
                "--output_format", "json",
                "--output_dir", str(TEMP_DIR),
            ],
            env=env,
            check=True,
        )

        words = extract_words(TEMP_DIR / f"clean_{idx}.json")
        props: dict = {
            "videoSrc": f"clips/clean_{idx}.mp4",
            "durationInSeconds": dur,
            "words": words,
            "channelHandle": args.channel or preset.get("channelHandle", "joseov22"),
        }
        if "webcamCrop" in preset:
            props["webcamCrop"] = preset["webcamCrop"]
        if "gameplayPosition" in preset:
            props["gameplayPosition"] = preset["gameplayPosition"]

        props_file = TEMP_DIR / f"props_{idx}.json"
        with open(props_file, "w", encoding="utf-8") as f:
            json.dump(props, f, indent=2, ensure_ascii=False)
        props_paths.append(props_file)
        print(f"Clip {idx} preparado ({dur:.2f}s, {len(words)} palabras)", flush=True)

    npx_bin = npx_command()
    preview_img = TEMP_DIR / "preview_clip01.png"
    subprocess.run(
        [
            npx_bin, "remotion", "still", "TwitchShort",
            str(preview_img),
            f"--props={props_paths[0]}",
            "--frame=120",
        ],
        cwd=str(REMOTION_DIR),
        env=env,
        check=True,
    )
    print(f"Fotograma previo generado: {preview_img}", flush=True)

    if args.preview_only:
        return 0

    for idx, props_file in enumerate(props_paths, start=1):
        out_mp4 = FINAL_DIR / f"clip_{idx:02d}.mp4"
        subprocess.run(
            [
                npx_bin, "remotion", "render", "TwitchShort",
                str(out_mp4),
                f"--props={props_file}",
            ],
            cwd=str(REMOTION_DIR),
            env=env,
            check=True,
        )
        print(f"Renderizado: {out_mp4}", flush=True)

    if not args.keep_temp:
        if not is_external and vod_path.parent == VODS_NUEVOS:
            shutil.move(str(vod_path), str(VODS_PROCESADOS / vod_path.name))
        for item in TEMP_DIR.iterdir():
            if item.name != ".gitkeep":
                item.unlink(missing_ok=True)
        for item in PUBLIC_CLIPS_DIR.iterdir():
            item.unlink(missing_ok=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
