import type { ReactNode } from "react";
import { AbsoluteFill, Audio as SoundTrack, interpolate, Sequence, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { theme } from "../theme";
import { APP_SCENES, APP_SECONDS, type AppSceneId } from "./appTimeline";
import { Lockup } from "./Lockup";
import { ChatScreen, ConstellationScreen, CreateScreen, InfographicScreen, NotebooksScreen, QuizScreen, ReportScreen, VideoScreen, VoicesScreen } from "./appLaunch/screens";
import { C, Caption, FPS, Phone, S, Sky, XF, clamp, ease, pop, ramp, useCamera, useExit, useFlip, useLayout } from "./appLaunch/ui";

/** iOS + Android app launch video, about a minute. One sky runs under every scene and one phone stays in place
 * while its screen changes: Mind Constellations, Blog2Video style videos, ElevenLabs voices, grounded answers, then
 * the space themed reports, infographics and quizzes. Scene lengths come from the narration (appTimeline.ts,
 * written with the score by scripts/make_app_music.py). Registered at 1920x1080 and 1080x1920. */

export const APP_FPS = FPS;
export const APP_DURATION = S(APP_SECONDS);

// ---------------------------------------------------------------- audio

const VO_WINDOWS: [number, number][] = APP_SCENES.map((s) => [S(s.start + s.vo), S(s.start + s.vo + s.voLen)]);
const VOICE = 0.5;
const MUSIC = 0.9;
const DUCKED = 0.34;

function musicVolume(frame: number): number {
  let level = MUSIC;
  for (const [a, b] of VO_WINDOWS) {
    const into = interpolate(frame, [a - 8, a, b, b + 10], [0, 1, 1, 0], clamp);
    level = Math.min(level, MUSIC - (MUSIC - DUCKED) * into);
  }
  return level;
}

// ---------------------------------------------------------------- scenes

/** The logo with its orbit: two rings and a star going round. */
function Orbit({ size, at = 0 }: { size: number; at?: number }) {
  const frame = useCurrentFrame() - at;
  const open = ramp(frame, 0, 40);
  const a = frame * 0.035;
  const rx = size * open;
  const ry = size * 0.3 * open;
  return (
    <svg width={size * 2.4} height={size * 2.4} style={{ position: "absolute", left: "50%", top: "50%", marginLeft: -size * 1.2, marginTop: -size * 1.2, overflow: "visible" }}>
      <g transform={`translate(${size * 1.2} ${size * 1.2}) rotate(-18)`} opacity={open}>
        <ellipse rx={rx} ry={ry} fill="none" stroke={C.blue} strokeOpacity={0.7} strokeWidth={2} />
        <ellipse rx={rx * 0.72} ry={ry * 0.72} fill="none" stroke={C.white} strokeOpacity={0.22} strokeWidth={1.5} strokeDasharray="4 10" />
        <circle cx={Math.cos(a) * rx} cy={Math.sin(a) * ry} r={6} fill={C.white} style={{ filter: `drop-shadow(0 0 10px ${C.white}) drop-shadow(0 0 22px ${C.blue})` }} />
        <circle cx={Math.cos(a + 2.6) * rx * 0.72} cy={Math.sin(a + 2.6) * ry * 0.72} r={3.5} fill={C.sky} />
      </g>
    </svg>
  );
}

function Intro() {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const { wide } = useLayout();
  const PHONES = 84;
  const logo = pop(frame, 6, 13);
  const tag = pop(frame, 24, 20);
  const away = interpolate(frame, [PHONES - 12, PHONES], [1, 0], clamp);
  const front = pop(frame, PHONES, 17);
  const back = pop(frame, PHONES + 6, 17);
  const exit = useExit(12);
  const drop = (1 - exit) * 260;
  const badge = (label: string, at: number, x: number, y: number) => {
    const s = pop(frame, at, 13);
    return (
      <div style={{ position: "absolute", left: x, top: y, transform: `translate(-50%, -50%) scale(${0.7 + 0.3 * s})`, opacity: Math.min(1, s) * exit, padding: "12px 26px", borderRadius: 999, background: "rgba(0,0,0,0.8)", border: `1.5px solid ${C.blue}`, boxShadow: `0 0 30px ${C.blue}77`, fontFamily: theme.mono, fontSize: wide ? 24 : 26, letterSpacing: 4, color: C.white, zIndex: 5 }}>
        {label}
      </div>
    );
  };
  const p = wide
    ? { ios: { x: 1270, y: 575, s: 0.98, rot: -5 }, android: { x: 1610, y: 520, s: 0.86, rot: 6 } }
    : { ios: { x: 380, y: 1215, s: 1.22, rot: -4 }, android: { x: 750, y: 1150, s: 1.06, rot: 5 } };
  const half = (s: number) => 434 * s;
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", opacity: away }}>
        <div style={{ position: "relative" }}>
          <Orbit size={wide ? 520 : 440} at={4} />
          <div style={{ opacity: Math.min(1, logo), transform: `scale(${0.8 + 0.2 * logo})` }}>
            <Lockup size={wide ? 150 : 112} suffix="AI" glow={1} />
          </div>
        </div>
        <p style={{ margin: "44px 0 0", fontFamily: theme.display, fontWeight: 500, fontSize: wide ? 52 : 46, color: "rgba(255,255,255,0.9)", opacity: tag, transform: `translateY(${(1 - tag) * 20}px)` }}>
          Your knowledge, in orbit.
        </p>
      </AbsoluteFill>

      <Sequence from={PHONES - 4} durationInFrames={durationInFrames - PHONES + 4} layout="none">
        <Caption eyebrow="NOW ON iOS AND ANDROID" title={<>Now in your pocket.</>} line="Your whole archive, everything you make from it, and every answer cited. On your phone." />
      </Sequence>
      <Phone {...p.android} y={p.android.y + (1 - back) * 1300 + drop} os="android" opacity={exit}>
        <NotebooksScreen />
      </Phone>
      <Phone {...p.ios} y={p.ios.y + (1 - front) * 1300 + drop} os="ios" opacity={exit} z={2}>
        <CreateScreen />
      </Phone>
      {badge("iOS", 168, p.ios.x - 40 * p.ios.s, p.ios.y - half(p.ios.s) - 46)}
      {badge("ANDROID", 186, p.android.x + 40 * p.android.s, p.android.y - half(p.android.s) - 46)}
    </AbsoluteFill>
  );
}

/** A feature: its words, and the phone showing it. The phone rises in when the scene before had none there, and
 * otherwise flips over from the last screen. `camera` pushes in on whatever is happening on the screen. */
function Feature({ enter, camera, caption, children }: { enter?: boolean; camera: [number, number, number][]; caption: ReactNode; children: ReactNode }) {
  const frame = useCurrentFrame();
  const cam = useCamera(camera);
  const flip = useFlip(!enter);
  const up = enter ? pop(frame, 2, 18) : 1;
  return (
    <AbsoluteFill>
      {caption}
      <Phone x={cam.x} y={cam.y + (1 - up) * 1300} s={cam.s * flip.squeeze} rotY={flip.rotY} opacity={flip.opacity}>{children}</Phone>
    </AbsoluteFill>
  );
}

/** A band of light crossing the frame on each cut. */
function Sweep({ cuts }: { cuts: number[] }) {
  const frame = useCurrentFrame();
  const { width } = useVideoConfig();
  return (
    <>
      {cuts.map((cut) => {
        if (frame < cut - 10 || frame > cut + 14) return null;
        const p = interpolate(frame, [cut - 10, cut + 14], [0, 1], clamp);
        return (
          <AbsoluteFill key={cut} style={{ mixBlendMode: "screen", opacity: Math.sin(p * Math.PI) }}>
            <div style={{ position: "absolute", top: "-20%", bottom: "-20%", width: width * 0.5, left: -width * 0.6 + p * width * 1.7, transform: "skewX(-18deg)", background: `linear-gradient(90deg, transparent, ${C.blue}66 35%, rgba(255,255,255,0.75) 50%, ${C.blue}66 65%, transparent)`, filter: "blur(30px)" }} />
          </AbsoluteFill>
        );
      })}
    </>
  );
}

const SPACE = [
  { word: "Reports.", os: "ios", Screen: ReportScreen },
  { word: "Infographics.", os: "android", Screen: InfographicScreen },
  { word: "Quizzes.", os: "ios", Screen: QuizScreen },
] as const;

/** Three phones on a carousel; the one in the middle is the one being named. */
function Space() {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const { wide, phone, gap } = useLayout();
  const exit = useExit(10);
  const flip = useFlip(true, false);
  const each = (durationInFrames - S(XF)) / SPACE.length;
  const starts = SPACE.map((_, i) => Math.round(i * each));
  const active = SPACE.reduce((n, _, i) => (i ? n + interpolate(frame, [starts[i] - 12, starts[i] + 8], [0, 1], { ...clamp, easing: ease }) : n), 0);
  const now = Math.round(active);
  return (
    <AbsoluteFill>
      <Caption
        eyebrow="05 · MADE FROM YOUR POSTS"
        title={
          <>
            {SPACE.map((s, i) => (
              <span key={s.word} style={{ display: "block", opacity: i === now ? 1 : 0.32, color: C.white, textShadow: i === now ? `0 0 44px ${C.blue}` : "none" }}>{s.word}</span>
            ))}
          </>
        }
        line={<>All of it, <span style={{ color: C.sky }}>space themed</span>.</>}
      />
      {SPACE.map(({ os, Screen }, i) => {
        const d = i - active;
        const far = Math.min(1, Math.abs(d));
        // The first phone is already on screen from the scene before, so only the others arrive.
        const arrive = i === 0 ? 1 : ramp(frame, 0, 14);
        // Side by side with the caption, a phone that has been shown leaves rather than sliding over the words.
        const gone = wide ? interpolate(d, [-0.9, -0.15], [0, 1], clamp) : 1;
        return (
          <Phone key={i} os={os} x={phone.x + d * gap} y={phone.y + (1 - exit) * 120} s={phone.s * (1 - 0.2 * far) * (i === 0 ? flip.squeeze : 1)} rotY={i === 0 ? flip.rotY : 0} opacity={(1 - 0.5 * far) * exit * arrive * gone} z={far < 0.5 ? 2 : 1}>
            <Screen at={Math.max(0, starts[i] - 6)} />
          </Phone>
        );
      })}
      <Sweep cuts={CUTS} />
    </AbsoluteFill>
  );
}

function Outro() {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const { wide } = useLayout();
  const logo = pop(frame, 4, 13);
  const tag = pop(frame, 22, 20);
  const end = interpolate(frame, [durationInFrames - 24, durationInFrames], [1, 0], clamp);
  const store = (small: string, big: string, at: number) => {
    const s = pop(frame, at, 13);
    return (
      <div style={{ width: wide ? 330 : 380, padding: "16px 0", borderRadius: 18, background: "rgba(0,0,0,0.75)", border: "1.5px solid rgba(255,255,255,0.4)", boxShadow: `0 0 34px ${C.blue}55`, textAlign: "center", opacity: Math.min(1, s), transform: `translateY(${(1 - s) * 30}px)` }}>
        <div style={{ fontFamily: theme.body, fontSize: wide ? 18 : 20, color: "rgba(255,255,255,0.7)" }}>{small}</div>
        <div style={{ fontFamily: theme.display, fontWeight: 600, fontSize: wide ? 36 : 40, color: C.white, marginTop: 2 }}>{big}</div>
      </div>
    );
  };
  const url = pop(frame, 74, 16);
  return (
    <AbsoluteFill style={{ opacity: end, justifyContent: "center", alignItems: "center" }}>
      <AbsoluteFill style={{ background: `radial-gradient(40% 36% at 50% 46%, ${C.blue}3d, transparent 75%)` }} />
      <div style={{ position: "relative", display: "flex", flexDirection: "column", alignItems: "center" }}>
        <div style={{ position: "relative" }}>
          <Orbit size={wide ? 560 : 460} at={2} />
          <div style={{ opacity: Math.min(1, logo), transform: `scale(${0.8 + 0.2 * logo})` }}>
            <Lockup size={wide ? 160 : 116} suffix="AI" glow={1} />
          </div>
        </div>
        <p style={{ margin: "40px 0 0", fontFamily: theme.display, fontWeight: 500, fontSize: wide ? 50 : 46, color: "rgba(255,255,255,0.9)", opacity: tag, transform: `translateY(${(1 - tag) * 20}px)` }}>
          Your knowledge, in orbit.
        </p>
        <div style={{ marginTop: 56, display: "flex", flexDirection: wide ? "row" : "column", gap: 22 }}>
          {store("Download on the", "App Store", 50)}
          {store("Get it on", "Google Play", 60)}
        </div>
        <p style={{ margin: "48px 0 0", fontFamily: theme.display, fontWeight: 600, fontSize: wide ? 58 : 56, letterSpacing: "0.01em", color: C.white, opacity: Math.min(1, url), transform: `translateY(${(1 - url) * 20}px)`, textShadow: `0 0 30px ${C.blue}, 0 0 70px ${C.blue}` }}>
          notestack<span style={{ color: C.blue }}>.ai</span>
        </p>
      </div>
    </AbsoluteFill>
  );
}

const RENDER: Record<AppSceneId, () => JSX.Element> = {
  intro: Intro,
  constellation: () => (
    <Feature enter camera={[[150, 1.3, 400], [214, 1.36, 600]]} caption={<Caption eyebrow="01 · MIND CONSTELLATIONS" title="Your ideas, mapped as stars." line="Every post becomes a galaxy you can fly through. Tap a star to read what you wrote." chips={["Orbit", "Spiral", "Figure", "Cluster"]} chipsAt={50} />}>
      <ConstellationScreen />
    </Feature>
  ),
  video: () => (
    <Feature camera={[[28, 1.22, 320], [84, 1, 422], [150, 1.42, 250], [214, 1.36, 470], [262, 1.3, 300]]} caption={<Caption eyebrow="02 · BLOG2VIDEO STYLE VIDEO" title="Any post, as a video." line="Made in our own Blog2Video style. Pick a template, then change any scene." chips={["Templates", "Editable scenes", "Render MP4"]} chipsAt={50} />}>
      <VideoScreen />
    </Feature>
  ),
  voices: () => (
    <Feature camera={[[30, 1.3, 330], [150, 1.34, 620]]} caption={<Caption eyebrow="03 · VOICED ON ELEVENLABS" title="Hear it out loud." line="Audio overviews and voiceovers on ElevenLabs voices. Or clone your own." chips={["Voice library", "Two host audio", "Voice cloning"]} chipsAt={44} />}>
      <VoicesScreen />
    </Feature>
  ),
  grounded: () => (
    <Feature camera={[[40, 1.38, 250], [184, 1.2, 420], [222, 1.36, 640]]} caption={<Caption eyebrow="04 · ALWAYS GROUNDED" title="Grounded in truth." line="Every answer cites the exact lines you wrote. If it is not in your writing, it says so." chips={["Line level citations", "Verified before you see them"]} chipsAt={60} />}>
      <ChatScreen />
    </Feature>
  ),
  space: Space,
  outro: Outro,
};

function FadeIn({ skip, children }: { skip: boolean; children: ReactNode }) {
  const frame = useCurrentFrame();
  return <AbsoluteFill style={{ opacity: skip ? 1 : interpolate(frame, [0, S(XF)], [0, 1], clamp) }}>{children}</AbsoluteFill>;
}

const CUTS = APP_SCENES.slice(1).map((s) => S(s.start));

export function AppLaunch() {
  return (
    <AbsoluteFill style={{ backgroundColor: theme.black }}>
      <SoundTrack src={staticFile("app-vo/music.wav")} volume={musicVolume} />
      <Sky cuts={CUTS} />
      {APP_SCENES.map((scene, i) => {
        const last = i === APP_SCENES.length - 1;
        const Scene = RENDER[scene.id];
        return (
          <Sequence key={scene.id} from={S(scene.start)} durationInFrames={S(scene.len + (last ? 0 : XF))} name={scene.id}>
            <FadeIn skip={i === 0}>
              <Scene />
            </FadeIn>
            <Sequence from={S(scene.vo)} name={`vo-${scene.id}`}>
              <SoundTrack src={staticFile(`app-vo/${scene.id}.mp3`)} volume={VOICE} />
            </Sequence>
          </Sequence>
        );
      })}
      <Sweep cuts={CUTS} />
    </AbsoluteFill>
  );
}
