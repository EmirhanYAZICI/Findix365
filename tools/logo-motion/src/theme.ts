import { Easing } from "remotion";

export const theme = {
  colors: {
    bg: "#041129",
    bgDeep: "#030B1A",
    sapphire: "#0E4A9E",
    tealAmbient: "#0D9488",
    heroCyan: "#22D3EE",
    heroGlow: "rgba(34, 211, 238, 0.48)",
    heroGlowSoft: "rgba(34, 211, 238, 0.22)",
    inkLight: "#FFFFFF",
    hairline: "rgba(255, 255, 255, 0.08)",
    gradeTop: "rgba(0, 0, 0, 0.16)",
    gradeBottom: "rgba(0, 0, 0, 0.26)",
    vignetteEdge: "rgba(2, 6, 18, 0.56)",
  },
  fonts: {
    display: "OutfitFindix",
  },
  ease: {
    out: Easing.bezier(0.16, 1, 0.3, 1),
    inOut: Easing.bezier(0.83, 0, 0.17, 1),
    in: Easing.bezier(0.7, 0, 0.84, 0),
  },
  spring: {
    snappy: { damping: 14, stiffness: 165, mass: 0.6 },
    smooth: { damping: 20, stiffness: 92, mass: 1 },
    settle: { damping: 17, stiffness: 135, mass: 0.78 },
  },
} as const;
