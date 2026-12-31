import React from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { theme } from "./theme";

const FONT_CSS = `
@font-face {
  font-family: "${theme.fonts.display}";
  src: url("${staticFile("fonts/Outfit-800.ttf")}") format("truetype");
  font-weight: 800;
  font-style: normal;
  font-display: block;
}
@font-face {
  font-family: "${theme.fonts.display}";
  src: url("${staticFile("fonts/Outfit-300.ttf")}") format("truetype");
  font-weight: 300;
  font-style: normal;
  font-display: block;
}
`;

const BgMesh: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const d1 = Math.sin(t * 1.1) * 70;
  const d2 = Math.cos(t * 0.85) * 60;
  const d3 = Math.sin(t * 0.65) * 40;

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(135deg, ${theme.colors.bgDeep} 0%, ${theme.colors.bg} 55%, #07224E 100%)`,
      }}
    >
      <div
        style={{
          position: "absolute",
          width: 1300,
          height: 1300,
          borderRadius: "50%",
          top: -520 + d3,
          left: -280 + d1,
          filter: "blur(90px)",
          background: `radial-gradient(circle, ${theme.colors.sapphire}66, transparent 62%)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 980,
          height: 980,
          borderRadius: "50%",
          bottom: -440 - d3,
          right: -180 - d2,
          filter: "blur(100px)",
          background: `radial-gradient(circle, ${theme.colors.tealAmbient}42, transparent 65%)`,
        }}
      />
    </AbsoluteFill>
  );
};

const ArchitecturalGuides: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const drawEnd = Math.round(fps * 1.0);
  const exitStart = durationInFrames - Math.round(fps * 0.4);
  const exitEnd = durationInFrames - 2;

  const lineScale = interpolate(frame, [2, drawEnd], [0, 1], {
    easing: theme.ease.out,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const guideFadeIn = interpolate(frame, [0, Math.round(fps * 0.5)], [0, 1], {
    easing: theme.ease.out,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const guideFadeOut = interpolate(frame, [exitStart, exitEnd], [1, 0], {
    easing: theme.ease.in,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Single precision sheen sweep across baseline right as 365 locks in
  const sweepStart = Math.round(fps * 1.15);
  const sweepEnd = Math.round(fps * 2.15);
  const sweepX = interpolate(frame, [sweepStart, sweepEnd], [-640, 640], {
    easing: theme.ease.inOut,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const sweepOpacity = interpolate(
    frame,
    [sweepStart, sweepStart + 8, sweepEnd - 8, sweepEnd],
    [0, 0.85, 0.85, 0],
    {
      easing: theme.ease.out,
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        opacity: guideFadeIn * guideFadeOut,
        justifyContent: "center",
        alignItems: "center",
      }}
    >
      {/* Subtle architectural baseline */}
      <div
        style={{
          position: "absolute",
          top: "50%",
          marginTop: 112,
          width: 960,
          height: 1,
          background: theme.colors.hairline,
          transform: `scaleX(${lineScale})`,
          transformOrigin: "center center",
        }}
      />
      {/* Subtle upper rule */}
      <div
        style={{
          position: "absolute",
          top: "50%",
          marginTop: -124,
          width: 960,
          height: 1,
          background: theme.colors.hairline,
          transform: `scaleX(${lineScale})`,
          transformOrigin: "center center",
        }}
      />
      {/* Precision horizontal cyan accent beam (matches 365 arrival) */}
      <div
        style={{
          position: "absolute",
          top: "50%",
          marginTop: 111,
          width: 240,
          height: 2,
          borderRadius: 2,
          opacity: sweepOpacity,
          transform: `translateX(${sweepX}px)`,
          background: `linear-gradient(90deg, transparent, ${theme.colors.heroCyan}, transparent)`,
        }}
      />
    </AbsoluteFill>
  );
};

const Grade: React.FC = () => (
  <AbsoluteFill style={{ pointerEvents: "none" }}>
    <AbsoluteFill
      style={{
        backgroundColor: theme.colors.sapphire,
        mixBlendMode: "soft-light",
        opacity: 0.2,
      }}
    />
    <AbsoluteFill
      style={{
        background: `linear-gradient(180deg, ${theme.colors.gradeTop}, transparent 28%, transparent 72%, ${theme.colors.gradeBottom})`,
      }}
    />
  </AbsoluteFill>
);

const Grain: React.FC = () => {
  const frame = useCurrentFrame();
  const noise = `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='220' height='220'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2'/%3E%3C/filter%3E%3Crect width='220' height='220' filter='url(%23n)' opacity='0.5'/%3E%3C/svg%3E")`;
  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        backgroundImage: noise,
        backgroundSize: "220px",
        backgroundPosition: `${(frame * 7) % 220}px ${(frame * 13) % 220}px`,
        opacity: 0.055,
        mixBlendMode: "overlay",
      }}
    />
  );
};

const Vignette: React.FC = () => (
  <AbsoluteFill
    style={{
      pointerEvents: "none",
      background: `radial-gradient(ellipse at center, transparent 54%, ${theme.colors.vignetteEdge} 100%)`,
    }}
  />
);

const WORD_LETTERS = ["F", "i", "n", "d", "i", "x"];
const NUM_DIGITS = ["3", "6", "5"];

export const FindixLogoMotion: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const exitStart = durationInFrames - Math.round(fps * 0.4); // 12 frames exit
  const exitEnd = durationInFrames - 2;

  const exitY = interpolate(frame, [exitStart, exitEnd], [0, -34], {
    easing: theme.ease.in,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const exitScale = interpolate(frame, [exitStart, exitEnd], [1, 0.96], {
    easing: theme.ease.in,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const exitOpacity = interpolate(frame, [exitStart, exitEnd], [1, 0], {
    easing: theme.ease.in,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Subtle breathing scale during the hold phase (after entrance settles)
  const breatheActive = interpolate(
    frame,
    [Math.round(fps * 1.6), Math.round(fps * 2.2)],
    [0, 1],
    {
      easing: theme.ease.out,
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );
  const breatheScale = 1 + breatheActive * Math.sin(frame / 22) * 0.012;

  // Hero cyan glow swells smoothly once "365" settles (ONLY 365 glows)
  const glowRamp = interpolate(
    frame,
    [Math.round(fps * 1.05), Math.round(fps * 1.55), Math.round(fps * 2.4)],
    [0.15, 1.0, 0.62],
    {
      easing: theme.ease.inOut,
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );
  const glowPulse = glowRamp * (1 + breatheActive * Math.sin(frame / 18) * 0.14);

  // Subtle tracking settle on the wordmark container
  const wordScale = interpolate(
    spring({ frame, fps, config: theme.spring.smooth }),
    [0, 1],
    [0.95, 1]
  );

  // SFX trigger frames (2–3 frames ahead of visual landings)
  const whooshFrame = Math.max(0, Math.round(fps * 0.1));
  const hitFrame = Math.max(0, Math.round(fps * 0.85));
  const chimeFrame = Math.max(0, Math.round(fps * 1.15));

  return (
    <AbsoluteFill style={{ backgroundColor: theme.colors.bgDeep, overflow: "hidden" }}>
      <style>{FONT_CSS}</style>

      {/* Audio bed & synced procedural SFX */}
      <Audio src={staticFile("sfx/bed.wav")} volume={0.18} />
      <Sequence from={whooshFrame}>
        <Audio src={staticFile("sfx/whoosh.wav")} volume={0.55} />
      </Sequence>
      <Sequence from={hitFrame}>
        <Audio src={staticFile("sfx/sub_hit.wav")} volume={0.65} />
      </Sequence>
      <Sequence from={chimeFrame}>
        <Audio src={staticFile("sfx/chime.wav")} volume={0.48} />
      </Sequence>

      {/* Layer 1: Animated background mesh */}
      <BgMesh />

      {/* Layer 2: Precision geometric guides & baseline sweep */}
      <ArchitecturalGuides />

      {/* Layer 3: Pure typographic Bitrix24-style Findix365 wordmark */}
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
          opacity: exitOpacity,
          transform: `translateY(${exitY}px) scale(${exitScale * breatheScale * wordScale})`,
        }}
      >
        <div
          style={{
            display: "flex",
            flexDirection: "row",
            alignItems: "baseline",
            gap: 10,
            fontFamily: `"${theme.fonts.display}", sans-serif`,
            fontSize: 210,
            lineHeight: 1,
            userSelect: "none",
          }}
        >
          {/* "Findix" — ExtraBold 800 pure white, staggered letter entrance */}
          <div style={{ display: "flex", flexDirection: "row", alignItems: "baseline" }}>
            {WORD_LETTERS.map((ch, idx) => {
              const delay = Math.round(fps * 0.14) + idx * 3;
              const p = spring({
                frame: frame - delay,
                fps,
                config: theme.spring.snappy,
              });
              const ty = interpolate(p, [0, 1], [54, 0], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });
              const sc = interpolate(p, [0, 1], [0.88, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });
              const op = interpolate(p, [0, 0.75], [0, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });

              return (
                <span
                  key={`f-${idx}`}
                  style={{
                    display: "inline-block",
                    fontWeight: 800,
                    letterSpacing: "-0.035em",
                    color: theme.colors.inkLight,
                    opacity: op,
                    transform: `translateY(${ty}px) scale(${sc})`,
                  }}
                >
                  {ch}
                </span>
              );
            })}
          </div>

          {/* "365" — Light 300 turquoise hero (single glowing element on frame) */}
          <div
            style={{
              display: "flex",
              flexDirection: "row",
              alignItems: "baseline",
              textShadow: `0 0 ${Math.round(52 * glowPulse)}px ${theme.colors.heroGlow}, 0 0 ${Math.round(
                110 * glowPulse
              )}px ${theme.colors.heroGlowSoft}`,
            }}
          >
            {NUM_DIGITS.map((ch, idx) => {
              const delay = Math.round(fps * 0.78) + idx * 4;
              const p = spring({
                frame: frame - delay,
                fps,
                config: theme.spring.settle,
              });
              const tx = interpolate(p, [0, 1], [48, 0], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });
              const sc = interpolate(p, [0, 1], [0.9, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });
              const op = interpolate(p, [0, 0.8], [0, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });

              return (
                <span
                  key={`n-${idx}`}
                  style={{
                    display: "inline-block",
                    fontWeight: 300,
                    letterSpacing: "-0.02em",
                    color: theme.colors.heroCyan,
                    opacity: op,
                    transform: `translateX(${tx}px) scale(${sc})`,
                  }}
                >
                  {ch}
                </span>
              );
            })}
          </div>
        </div>
      </AbsoluteFill>

      {/* Layer 4: Color grade */}
      <Grade />

      {/* Layer 5: Film grain + vignette */}
      <Grain />
      <Vignette />
    </AbsoluteFill>
  );
};
