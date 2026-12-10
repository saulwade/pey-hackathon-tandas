import { Easing, interpolate } from "remotion";
import { loadFont } from "@remotion/google-fonts/Nunito";

// Tokens de marca: los mismos de code/web/styles.css (Tanda Clara)
export const C = {
  bg: "#FBF6EE",
  bg2: "#F4ECDF",
  surface: "#FFFFFF",
  ink: "#1E1B18",
  ink2: "#57504A",
  ink3: "#6E655C",
  line: "#E7DCCB",
  brand: "#B0174F",
  brand2: "#8E0F3E",
  brandSoft: "#FBE3EC",
  jade: "#0B7257",
  jadeSoft: "#DBF2E8",
  gold: "#6F5400",
  goldSoft: "#FDF1C2",
  amber: "#8F5300",
  amberSoft: "#FFF0D2",
};

export const { fontFamily: FONT } = loadFont("normal", {
  weights: ["600", "700", "800", "900"],
  subsets: ["latin", "latin-ext"],
});

// Entrar rápido y frenar lento (expo-out); salir acelerando.
export const EASE_OUT = Easing.bezier(0.16, 1, 0.3, 1);
export const EASE_IN = Easing.bezier(0.7, 0, 0.84, 0);

export const io = (
  frame: number,
  input: [number, number],
  output: [number, number],
  easing = EASE_OUT,
) =>
  interpolate(frame, input, output, {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing,
  });

/** Escalón 0→1 con resorte suave (sin rebote exagerado). */
export const pop = (frame: number, start: number, dur = 14) =>
  interpolate(frame, [start, start + dur], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.spring({ damping: 12, mass: 0.6 }),
  });
