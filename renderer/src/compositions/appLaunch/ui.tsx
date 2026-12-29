import type { CSSProperties, ReactNode } from "react";
import { AbsoluteFill, Easing, interpolate, random, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { theme } from "../../theme";

/** Shared pieces of the app launch video: timing helpers, the sky, the phone, the caption block and the small
 * bits of app chrome the screens are built from. Screens are drawn at the phone's logical size (390 x 844). */

export const FPS = 30;
export const S = (seconds: number) => Math.round(seconds * FPS);
export const XF = 0.3; // a scene fades in over the tail of the one before it
export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
export const ease = Easing.bezier(0.22, 1, 0.36, 1);

/** The app's palette (mobile/src/ui/theme.ts): black, one blue, white; depth from opacity. */
export const C = {
  blue: theme.blue,
  white: theme.white,
  sky: "#9cc4ff",
  text2: "rgba(255,255,255,0.72)",
  text3: "rgba(255,255,255,0.56)",
  line: "rgba(255,255,255,0.1)",
  lineStrong: "rgba(255,255,255,0.18)",
  surface: "rgba(255,255,255,0.04)",
  surface2: "rgba(255,255,255,0.08)",
  green: "#5fe0a0",
} as const;

export const SCREEN_W = 390;
export const SCREEN_H = 844;
const BEZEL = 12;

export const pop = (frame: number, delay: number, damping = 16) => spring({ frame: frame - delay, fps: FPS, config: { damping } });
export const ramp = (frame: number, from: number, to: number) => interpolate(frame, [from, to], [0, 1], { ...clamp, easing: ease });
export const typed = (text: string, frame: number, start: number, cps = 32) =>
  text.slice(0, Math.max(0, Math.floor(((frame - start) / FPS) * cps)));

/** Where the phone and the caption sit: side by side in 16:9, stacked in 9:16. */
export function useLayout() {
  const { width, height } = useVideoConfig();
  const wide = width > height;
  return wide
    ? { wide, width, height, phone: { x: 1400, y: 540, s: 1.1 }, gap: 400 }
    : { wide, width, height, phone: { x: 540, y: 1185, s: 1.42 }, gap: 530 };
}

/** Frames left before this scene hands over to the next one (the crossfade tail is not counted). */
export function useExit(frames = 9) {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const end = durationInFrames - S(XF);
  return interpolate(frame, [end - frames, end], [1, 0], clamp);
}

/** The camera on the phone: `keys` are [frame it arrives, zoom, the screen row it looks at]. It eases from one to the
 * next, and starts and ends every scene level so the phone lines up with the scene on either side. */
export function useCamera(keys: [number, number, number][]) {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const { wide, phone } = useLayout();
  const end = durationInFrames - S(XF);
  let zoom = 1;
  let row = SCREEN_H / 2;
  for (const [at, z, r] of keys) {
    const p = interpolate(frame, [at - 24, at], [0, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) });
    zoom += (z - zoom) * p;
    row += (r - row) * p;
  }
  const level = Math.min(ramp(frame, 6, 26), 1 - interpolate(frame, [end - 26, end - 9], [0, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) }));
  // Stacked, the caption sits above the phone, so it pushes in less and never climbs over the words.
  const z = 1 + (zoom - 1) * level * (wide ? 1 : 0.45);
  const s = phone.s * z;
  const y = phone.y - (row - SCREEN_H / 2) * level * s;
  return { x: phone.x, y: wide ? y : Math.max(y, 570 + (SCREEN_H / 2 + BEZEL) * s), s };
}

/** The flip between two screens: the phone turns edge-on as its scene ends and the next one turns in. */
export function useFlip(turnIn: boolean, turnOut = true) {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const end = durationInFrames - S(XF);
  const inn = turnIn ? interpolate(frame, [0, 11], [1, 0], { ...clamp, easing: Easing.out(Easing.cubic) }) : 0;
  const out = turnOut ? interpolate(frame, [end - 9, end], [0, 1], { ...clamp, easing: Easing.in(Easing.cubic) }) : 0;
  return { rotY: inn * 88 - out * 88, opacity: turnOut && frame >= end ? 0 : 1, squeeze: 1 - 0.1 * Math.max(inn, out) };
}

// ---------------------------------------------------------------- sky

/** One continuous sky under every scene: slow drifting stars and two breathing glows. */
export function Sky({ cuts = [] }: { cuts?: number[] }) {
  const frame = useCurrentFrame();
  // At each cut the stars rush past: `rush` is how far they have been thrown, `speed` how long their streaks are.
  let rush = 0;
  let speed = 0;
  for (const cut of cuts) {
    const p = interpolate(frame, [cut - 9, cut + 13], [0, 1], clamp);
    rush += p * p * (3 - 2 * p);
    speed += 6 * p * (1 - p);
  }
  const { width, height } = useVideoConfig();
  const t = frame / FPS;
  const gx = 62 + Math.sin(t * 0.11) * 10;
  const gy = 46 + Math.cos(t * 0.09) * 8;
  return (
    <AbsoluteFill style={{ backgroundColor: theme.black }}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(46% 42% at ${gx}% ${gy}%, ${C.blue}2e, transparent 72%), radial-gradient(38% 30% at ${100 - gx}% ${108 - gy}%, ${C.blue}1c, transparent 70%)`,
        }}
      />
      <svg width={width} height={height} style={{ position: "absolute" }}>
        {Array.from({ length: 240 }).map((_, i) => {
          const depth = 0.3 + random(`app-d${i}`) * 0.7;
          const x = random(`app-x${i}`) * width;
          const y = (((random(`app-y${i}`) * height - (t * 9 + rush * 620) * depth) % height) + height) % height;
          const tw = 0.35 + 0.65 * Math.abs(Math.sin(t * (0.4 + random(`app-p${i}`)) + i));
          const fill = random(`app-b${i}`) < 0.22 ? C.sky : C.white;
          const r = 0.5 + depth * 1.5;
          return speed > 0.05
            ? <line key={i} x1={x} x2={x} y1={y} y2={y + speed * 48 * depth} stroke={fill} strokeWidth={r * 1.2} strokeLinecap="round" opacity={Math.min(0.75, tw * depth + speed * 0.12)} />
            : <circle key={i} cx={x} cy={y} r={r} fill={fill} opacity={tw * depth} />;
        })}
      </svg>
    </AbsoluteFill>
  );
}

// ---------------------------------------------------------------- phone

/** A phone, centred on (x, y). `os` only changes the camera cut-out and the home bar. */
export function Phone({ x, y, s, rot = 0, rotY = 0, os = "ios", opacity = 1, z = 0, children }: {
  x: number; y: number; s: number; rot?: number; rotY?: number; os?: "ios" | "android"; opacity?: number; z?: number; children: ReactNode;
}) {
  const w = SCREEN_W + BEZEL * 2;
  const h = SCREEN_H + BEZEL * 2;
  return (
    <div
      style={{
        position: "absolute", left: x - w / 2, top: y - h / 2, width: w, height: h, opacity, zIndex: z,
        transform: `perspective(2600px) rotateY(${rotY}deg) rotate(${rot}deg) scale(${s})`, borderRadius: os === "ios" ? 62 : 48, background: "#0a0c11",
        border: "1.5px solid rgba(255,255,255,0.28)",
        boxShadow: `0 0 0 1px #000, 0 30px 110px ${C.blue}55, 0 0 26px ${C.blue}33, inset 0 0 0 2px rgba(255,255,255,0.05)`,
      }}>
      <div style={{ position: "absolute", inset: BEZEL, borderRadius: os === "ios" ? 50 : 36, overflow: "hidden", background: "#000" }}>
        <div style={{ position: "absolute", left: 0, top: 0, width: SCREEN_W, height: SCREEN_H }}>{children}</div>
        <StatusBar />
        {os === "ios" ? (
          <div style={{ position: "absolute", left: SCREEN_W / 2 - 56, top: 11, width: 112, height: 32, borderRadius: 16, background: "#000", border: "1px solid rgba(255,255,255,0.06)" }} />
        ) : (
          <div style={{ position: "absolute", left: SCREEN_W / 2 - 8, top: 17, width: 16, height: 16, borderRadius: 8, background: "#000", border: "1px solid rgba(255,255,255,0.14)" }} />
        )}
        <div style={{ position: "absolute", left: SCREEN_W / 2 - (os === "ios" ? 67 : 46), bottom: 8, width: os === "ios" ? 134 : 92, height: os === "ios" ? 5 : 4, borderRadius: 3, background: "rgba(255,255,255,0.75)" }} />
      </div>
    </div>
  );
}

function StatusBar() {
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 52, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 30px", fontFamily: theme.body, fontWeight: 600, fontSize: 15, color: C.white }}>
      <span>9:41</span>
      <svg width={52} height={14}>
        {[0, 1, 2, 3].map((i) => <rect key={i} x={i * 5} y={10 - i * 3} width={3.4} height={4 + i * 3} rx={1} fill={C.white} />)}
        <rect x={27} y={1.5} width={22} height={11} rx={3.2} fill="none" stroke="rgba(255,255,255,0.6)" />
        <rect x={29} y={3.5} width={15} height={7} rx={1.6} fill={C.white} />
      </svg>
    </div>
  );
}

// ---------------------------------------------------------------- caption

/** The words beside (16:9) or above (9:16) the phone. */
export function Caption({ eyebrow, title, line, chips, chipsAt = 40, children }: {
  eyebrow: string; title: ReactNode; line?: ReactNode; chips?: string[]; chipsAt?: number; children?: ReactNode;
}) {
  const frame = useCurrentFrame();
  const { wide } = useLayout();
  const exit = useExit();
  const a = pop(frame, 4, 18);
  const b = pop(frame, 9, 16);
  const c = pop(frame, 17, 20);
  const box: CSSProperties = wide
    ? { left: 130, top: 0, bottom: 0, width: 900, justifyContent: "center", alignItems: "flex-start", textAlign: "left" }
    : { left: 70, right: 70, top: 110, height: 430, justifyContent: "center", alignItems: "center", textAlign: "center" };
  return (
    <div style={{ position: "absolute", display: "flex", flexDirection: "column", opacity: exit, transform: wide ? `translateX(${(1 - exit) * -90}px)` : `translateY(${(1 - exit) * -50}px)`, filter: exit < 1 ? `blur(${(1 - exit) * 10}px)` : undefined, ...box }}>
      <p style={{ margin: 0, fontFamily: theme.mono, fontSize: wide ? 22 : 24, letterSpacing: 6, color: C.blue, opacity: a, transform: `translateY(${(1 - a) * 16}px)` }}>{eyebrow}</p>
      <h2 style={{ margin: "20px 0 0", fontFamily: theme.display, fontWeight: 700, fontSize: wide ? 84 : 78, lineHeight: 1.03, letterSpacing: "-0.01em", color: C.white, opacity: b, transform: `translateY(${(1 - b) * 30}px)`, textShadow: `0 0 44px ${C.blue}77` }}>
        {title}
      </h2>
      {line ? (
        <p style={{ margin: "26px 0 0", fontFamily: theme.body, fontSize: wide ? 34 : 36, lineHeight: 1.35, color: "rgba(255,255,255,0.8)", opacity: c, transform: `translateY(${(1 - c) * 18}px)` }}>{line}</p>
      ) : null}
      {chips ? (
        <div style={{ marginTop: 34, display: "flex", flexWrap: "wrap", gap: 12, justifyContent: wide ? "flex-start" : "center" }}>
          {chips.map((chip, i) => {
            const s = pop(frame, chipsAt + i * 7, 14);
            return (
              <span key={chip} style={{ padding: "11px 20px", borderRadius: 999, border: `1.5px solid ${C.blue}`, background: "rgba(0,0,0,0.6)", boxShadow: `0 0 22px ${C.blue}44`, fontFamily: theme.body, fontWeight: 600, fontSize: wide ? 24 : 26, color: C.white, opacity: Math.min(1, s), transform: `scale(${0.8 + 0.2 * s})` }}>
                {chip}
              </span>
            );
          })}
        </div>
      ) : null}
      {children}
    </div>
  );
}

// ---------------------------------------------------------------- app chrome (logical pixels)

export const card: CSSProperties = { border: `1px solid ${C.line}`, borderRadius: 14, background: C.surface };
export const mono = (size: number, color: string = C.text3, spacing = 1.6): CSSProperties => ({ fontFamily: theme.mono, fontSize: size, letterSpacing: spacing, color });

/** A section's top bar: the menu button and a centred title. */
export function TopBar({ title, close }: { title: string; close?: boolean }) {
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top: 54, height: 44, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: theme.display, fontWeight: 700, fontSize: 19, color: C.white }}>
      <svg width={22} height={22} style={{ position: "absolute", left: 18, top: 11 }}>
        {close
          ? <path d="M4 4 L18 18 M18 4 L4 18" stroke={C.white} strokeWidth={2} strokeLinecap="round" />
          : [5, 11, 17].map((y) => <line key={y} x1={2} x2={20} y1={y} y2={y} stroke={C.white} strokeWidth={2} strokeLinecap="round" />)}
      </svg>
      {title}
    </div>
  );
}

/** A notebook's top bar: back, and its four tabs in one pill. */
export function NotebookBar({ tab }: { tab: "Sources" | "Chat" | "Create" | "Library" }) {
  return (
    <div style={{ position: "absolute", left: 14, right: 14, top: 56, height: 40, display: "flex", alignItems: "center", gap: 8 }}>
      <svg width={22} height={22}><path d="M14 4 L7 11 L14 18" fill="none" stroke={C.white} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" /></svg>
      <div style={{ flex: 1, display: "flex", padding: 3, borderRadius: 999, border: `1px solid ${C.lineStrong}`, background: C.surface }}>
        {(["Sources", "Chat", "Create", "Library"] as const).map((t) => (
          <div key={t} style={{ flex: 1, textAlign: "center", padding: "7px 0", borderRadius: 999, background: t === tab ? C.blue : "transparent", fontFamily: theme.body, fontWeight: 600, fontSize: 13.5, color: t === tab ? C.white : C.text2 }}>
            {t}
          </div>
        ))}
      </div>
    </div>
  );
}

export function Pill({ children, primary, small, style }: { children: ReactNode; primary?: boolean; small?: boolean; style?: CSSProperties }) {
  return (
    <div style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 6, padding: small ? "6px 13px" : "12px 20px", borderRadius: 999, background: primary ? C.blue : "transparent", border: `1px solid ${primary ? C.blue : C.lineStrong}`, fontFamily: theme.body, fontWeight: 600, fontSize: small ? 12.5 : 15, color: C.white, ...style }}>
      {children}
    </div>
  );
}

/** A finger tap: a dot and a ring that opens and fades. */
export function Tap({ at, x, y }: { at: number; x: number; y: number }) {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [at, at + 16], [0, 1], clamp);
  if (frame < at - 4 || frame > at + 18) return null;
  const dot = interpolate(frame, [at - 4, at, at + 10, at + 18], [0, 1, 1, 0], clamp);
  return (
    <div style={{ position: "absolute", left: x, top: y, pointerEvents: "none" }}>
      <div style={{ position: "absolute", left: -11, top: -11, width: 22, height: 22, borderRadius: 11, background: "rgba(255,255,255,0.85)", opacity: dot }} />
      <div style={{ position: "absolute", left: -11, top: -11, width: 22, height: 22, borderRadius: 11, border: `2px solid ${C.white}`, transform: `scale(${1 + p * 2.6})`, opacity: 1 - p }} />
    </div>
  );
}

/** A sheet that rises from the bottom of the screen over a dimmed page. */
export function Sheet({ at, height, children }: { at: number; height: number; children: ReactNode }) {
  const frame = useCurrentFrame();
  const s = pop(frame, at, 20);
  if (frame < at) return null;
  return (
    <>
      <div style={{ position: "absolute", inset: 0, background: "#000", opacity: 0.5 * Math.min(1, s) }} />
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height, transform: `translateY(${(1 - s) * height}px)`, borderRadius: "24px 24px 0 0", background: "#07090f", borderTop: `1px solid ${C.lineStrong}`, boxShadow: `0 -20px 60px ${C.blue}33`, padding: "26px 20px 0" }}>
        <div style={{ position: "absolute", left: SCREEN_W / 2 - 20, top: 9, width: 40, height: 4, borderRadius: 2, background: C.lineStrong }} />
        {children}
      </div>
    </>
  );
}

/** Bars that move like a voice. */
export function Wave({ bars, width, height, color = C.blue, speed = 0.3, seed = 0 }: { bars: number; width: number; height: number; color?: string; speed?: number; seed?: number }) {
  const frame = useCurrentFrame();
  const step = width / bars;
  return (
    <svg width={width} height={height}>
      {Array.from({ length: bars }).map((_, i) => {
        const h = Math.max(3, Math.abs(Math.sin(i * 0.7 + seed + frame * speed) * Math.cos(i * 0.23 - frame * speed * 0.35)) * height);
        return <rect key={i} x={i * step} y={(height - h) / 2} width={Math.max(2, step * 0.55)} height={h} rx={step * 0.27} fill={i % 5 === 0 ? C.white : color} />;
      })}
    </svg>
  );
}
