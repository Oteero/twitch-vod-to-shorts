import React, { useMemo } from "react";
import {
  AbsoluteFill,
  OffthreadVideo,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export type WhisperWord = { word: string; start: number; end: number };

export type CropRect = {
  x: number;
  y: number;
  width: number;
  height: number;
  sourceWidth: number;
  sourceHeight: number;
  alignX?: number;
  alignY?: number;
};

export type TwitchShortProps = {
  /** Path relative to public/ or an absolute http(s) URL */
  videoSrc: string;
  /** Optional separate gameplay source; defaults to videoSrc */
  gameplaySrc?: string;
  /** whisperx words (seconds) */
  words: WhisperWord[];
  durationInSeconds: number;
  wordsPerLine: number;
  /** Exact pixel crop for the webcam inside videoSrc */
  webcamCrop: CropRect;
  /** Deprecated: kept optional for backward compatibility */
  webcamPosition?: string;
  gameplayPosition: string;
  /** Streamer channel handle shown inside social badges */
  channelHandle: string;
};

export const defaultTwitchShortProps: TwitchShortProps = {
  videoSrc: "clip.mp4",
  words: [],
  durationInSeconds: 60,
  wordsPerLine: 3,
  webcamCrop: {
    x: 50,
    y: 458,
    width: 292,
    height: 292,
    sourceWidth: 1920,
    sourceHeight: 1080,
    alignX: 0.5,
    alignY: 0.25,
  },
  gameplayPosition: "56% 50%",
  channelHandle: "joseov22",
};

const W = 1080;
const H = 1920;
const WEBCAM_H = 806; // 42%
const SUB_Y = 980;

const resolve = (src: string) =>
  /^(https?:|data:|file:)/.test(src) ? src : staticFile(src);

const TwitchIcon: React.FC = () => (
  <svg width={28} height={28} viewBox="0 0 24 24" fill="none">
    <path
      d="M4.2 1.5L2 5.4v14.8h5.2V23l3.1-2.8h4.5l6.2-6.2V1.5H4.2z"
      fill="#9146FF"
    />
    <path
      d="M19.2 13l-3.4 3.4h-5.3l-2.9 2.6v-2.6H4.2V3.3h15V13z"
      fill="#FFFFFF"
    />
    <rect x="14.2" y="6.6" width="1.9" height="5.2" fill="#9146FF" />
    <rect x="9.6" y="6.6" width="1.9" height="5.2" fill="#9146FF" />
  </svg>
);

const TikTokIcon: React.FC = () => (
  <svg width={28} height={28} viewBox="0 0 24 24" fill="none">
    <path
      d="M15.8 2c.3 2.3 1.7 4 4 4.3v2.8c-1.5 0-2.9-.5-4-1.3v6.2a5.5 5.5 0 1 1-4.8-5.4v2.9a2.7 2.7 0 1 0 2 2.6V2h2.8z"
      transform="translate(-1,-0.8)"
      fill="#25F4EE"
    />
    <path
      d="M15.8 2c.3 2.3 1.7 4 4 4.3v2.8c-1.5 0-2.9-.5-4-1.3v6.2a5.5 5.5 0 1 1-4.8-5.4v2.9a2.7 2.7 0 1 0 2 2.6V2h2.8z"
      transform="translate(1,0.8)"
      fill="#FE2C55"
    />
    <path
      d="M15.8 2c.3 2.3 1.7 4 4 4.3v2.8c-1.5 0-2.9-.5-4-1.3v6.2a5.5 5.5 0 1 1-4.8-5.4v2.9a2.7 2.7 0 1 0 2 2.6V2h2.8z"
      fill="#FFFFFF"
    />
  </svg>
);

const YouTubeIcon: React.FC = () => (
  <svg width={32} height={24} viewBox="0 0 28 20" fill="none">
    <rect x="0" y="0" width="28" height="20" rx="5.5" fill="#FF0000" />
    <polygon points="11.2,5.5 19.2,10 11.2,14.5" fill="#FFFFFF" />
  </svg>
);

const Badge: React.FC<{
  icon: React.ReactNode;
  handle: string;
  color: string;
}> = ({ icon, handle, color }) => (
  <div
    style={{
      display: "inline-flex",
      alignItems: "center",
      gap: 10,
      padding: "10px 22px",
      borderRadius: 999,
      background: "rgba(0,0,0,0.68)",
      border: `3px solid ${color}`,
      boxShadow: "0 4px 16px rgba(0,0,0,0.55)",
      color: "#fff",
      fontFamily: "Arial, Helvetica, sans-serif",
      fontWeight: 700,
      fontSize: 30,
      lineHeight: 1,
      whiteSpace: "nowrap",
    }}
  >
    {icon}
    <span>{handle}</span>
  </div>
);

const Subtitles: React.FC<{ words: WhisperWord[]; perLine: number }> = ({
  words,
  perLine,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const pages = useMemo(() => {
    const out: WhisperWord[][] = [];
    for (let i = 0; i < words.length; i += perLine) {
      out.push(words.slice(i, i + perLine));
    }
    return out;
  }, [words, perLine]);

  const pageIdx = pages.findIndex((p, i) => {
    const next = pages[i + 1];
    const end = next ? next[0].start : p[p.length - 1].end + 0.3;
    return t >= p[0].start && t < end;
  });
  if (pageIdx < 0) return null;
  const page = pages[pageIdx];

  return (
    <div
      style={{
        position: "absolute",
        top: SUB_Y,
        left: 0,
        width: W,
        transform: "translateY(-50%)",
        display: "flex",
        justifyContent: "center",
        flexWrap: "wrap",
        gap: "0 22px",
        padding: "0 60px",
        boxSizing: "border-box",
        fontFamily: "Arial Black, Arial, Helvetica, sans-serif",
        fontWeight: 900,
        fontSize: 92,
        lineHeight: 1.15,
        textAlign: "center",
      }}
    >
      {page.map((w, i) => {
        const active = t >= w.start && t < w.end;
        return (
          <span
            key={`${pageIdx}-${i}`}
            style={{
              color: active ? "#FFFF00" : "#FFFFFF",
              WebkitTextStroke: "10px #000",
              paintOrder: "stroke fill",
              textShadow: "0 6px 24px rgba(0,0,0,0.8)",
              transform: active ? "scale(1.08)" : "scale(1)",
            }}
          >
            {w.word.trim()}
          </span>
        );
      })}
    </div>
  );
};

const cropStyle = (
  crop: CropRect,
  boxW: number,
  boxH: number,
): React.CSSProperties => {
  const scale = Math.max(boxW / crop.width, boxH / crop.height);
  const renderedW = crop.sourceWidth * scale;
  const renderedH = crop.sourceHeight * scale;
  const scaledCropW = crop.width * scale;
  const scaledCropH = crop.height * scale;
  const alignX = crop.alignX ?? 0.5;
  const alignY = crop.alignY ?? 0.25;
  const left = -(crop.x * scale) - (scaledCropW - boxW) * alignX;
  const top = -(crop.y * scale) - (scaledCropH - boxH) * alignY;
  return {
    position: "absolute",
    left,
    top,
    width: renderedW,
    height: renderedH,
    maxWidth: "none",
    maxHeight: "none",
  };
};

export const TwitchShort: React.FC<TwitchShortProps> = ({
  videoSrc,
  gameplaySrc,
  words,
  wordsPerLine,
  webcamCrop,
  gameplayPosition,
  channelHandle,
}) => {
  const fill = (pos: string): React.CSSProperties => ({
    width: "100%",
    height: "100%",
    objectFit: "cover",
    objectPosition: pos,
  });

  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width: W,
          height: WEBCAM_H,
          overflow: "hidden",
        }}
      >
        <OffthreadVideo
          src={resolve(videoSrc)}
          style={cropStyle(webcamCrop, W, WEBCAM_H)}
        />
      </div>
      <div
        style={{
          position: "absolute",
          top: WEBCAM_H,
          left: 0,
          width: W,
          height: H - WEBCAM_H,
          overflow: "hidden",
        }}
      >
        <OffthreadVideo
          src={resolve(gameplaySrc ?? videoSrc)}
          muted={gameplaySrc === undefined ? true : false}
          style={fill(gameplayPosition)}
        />
      </div>
      {/* soft dark gradient seam */}
      <div
        style={{
          position: "absolute",
          top: WEBCAM_H - 120,
          left: 0,
          width: W,
          height: 240,
          background:
            "linear-gradient(to bottom, rgba(0,0,0,0) 0%, rgba(0,0,0,0.65) 50%, rgba(0,0,0,0) 100%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          top: WEBCAM_H,
          left: 0,
          width: W,
          transform: "translateY(-50%)",
          display: "flex",
          justifyContent: "center",
          flexWrap: "nowrap",
          gap: 18,
          padding: "0 24px",
          boxSizing: "border-box",
        }}
      >
        <Badge icon={<TwitchIcon />} handle={channelHandle} color="#9146FF" />
        <Badge icon={<TikTokIcon />} handle={channelHandle} color="#25F4EE" />
        <Badge icon={<YouTubeIcon />} handle={channelHandle} color="#FF0000" />
      </div>
      <Subtitles words={words} perLine={wordsPerLine} />
    </AbsoluteFill>
  );
};
