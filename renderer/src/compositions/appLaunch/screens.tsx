import type { ReactNode } from "react";
import { Img, interpolate, random, staticFile, useCurrentFrame } from "remotion";
import { theme } from "../../theme";
import { C, NotebookBar, Pill, SCREEN_H, SCREEN_W, Sheet, Tap, TopBar, Wave, card, clamp, ease, mono, pop, ramp, typed } from "./ui";

/** The app's screens, redrawn for the launch video at 390 x 844. Each one plays from its scene's first frame. */

const body = (size: number, color: string = C.white, weight = 400) => ({ fontFamily: theme.body, fontSize: size, color, fontWeight: weight }) as const;
const display = (size: number, weight = 700) => ({ fontFamily: theme.display, fontSize: size, fontWeight: weight, color: C.white }) as const;

// ---------------------------------------------------------------- notebooks, create

export function NotebooksScreen() {
  const frame = useCurrentFrame();
  const books: [string, string][] = [["My whole archive", "248 posts"], ["Pricing essays", "14 posts"], ["AI tools", "22 posts"], ["Audience building", "31 posts"], ["Writing habits", "9 posts"]];
  return (
    <>
      <TopBar title="Notebooks" />
      <div style={{ position: "absolute", left: 16, right: 16, top: 112 }}>
        <Pill primary style={{ width: "100%", boxSizing: "border-box" }}>New notebook</Pill>
        {books.map(([name, count], i) => {
          const s = pop(frame, 96 + i * 5, 16);
          return (
            <div key={name} style={{ ...card, marginTop: 12, padding: "16px 16px", display: "flex", alignItems: "center", gap: 14, opacity: Math.min(1, s), transform: `translateY(${(1 - s) * 18}px)` }}>
              <svg width={34} height={34}>
                <circle cx={17} cy={17} r={9} fill={i === 0 ? C.white : C.blue} />
                <ellipse cx={17} cy={17} rx={15} ry={4} fill="none" stroke={C.sky} strokeWidth={1.4} transform="rotate(-18 17 17)" />
              </svg>
              <div>
                <div style={display(16.5)}>{name}</div>
                <div style={{ ...mono(11.5), marginTop: 4 }}>{count.toUpperCase()}</div>
              </div>
            </div>
          );
        })}
      </div>
    </>
  );
}

const GLYPH: Record<string, ReactNode> = {
  "Audio overview": [3, 9, 15, 21].map((x, i) => <rect key={x} x={x} y={[8, 3, 6, 10][i]} width={3} height={[8, 18, 12, 4][i]} rx={1.5} fill={C.white} />),
  Video: <><rect x={2} y={5} width={20} height={14} rx={3} fill="none" stroke={C.white} strokeWidth={1.8} /><path d="M10 9 L15 12 L10 15 Z" fill={C.white} /></>,
  Report: <><rect x={5} y={2} width={14} height={20} rx={2.5} fill="none" stroke={C.white} strokeWidth={1.8} />{[8, 12, 16].map((y) => <line key={y} x1={8.5} x2={15.5} y1={y} y2={y} stroke={C.white} strokeWidth={1.6} />)}</>,
  Infographic: <><rect x={3} y={3} width={8} height={8} rx={2} fill={C.white} /><rect x={13} y={3} width={8} height={8} rx={2} fill="none" stroke={C.white} strokeWidth={1.6} /><rect x={3} y={14} width={18} height={7} rx={2} fill="none" stroke={C.white} strokeWidth={1.6} /></>,
  Quiz: <><circle cx={12} cy={12} r={9.5} fill="none" stroke={C.white} strokeWidth={1.8} /><path d="M9 9.5 a3 3 0 1 1 4.2 2.8 c-0.9 0.5 -1.2 1 -1.2 2" fill="none" stroke={C.white} strokeWidth={1.8} strokeLinecap="round" /><circle cx={12} cy={17.3} r={1.1} fill={C.white} /></>,
  Flashcards: <><rect x={6} y={3} width={15} height={12} rx={2.5} fill="none" stroke={C.white} strokeWidth={1.6} opacity={0.6} /><rect x={3} y={8} width={15} height={12} rx={2.5} fill="#05070c" stroke={C.white} strokeWidth={1.8} /></>,
  "Slide deck": <><rect x={2} y={4} width={20} height={13} rx={2.5} fill="none" stroke={C.white} strokeWidth={1.8} /><line x1={12} x2={12} y1={17} y2={21} stroke={C.white} strokeWidth={1.8} /><line x1={7} x2={17} y1={21} y2={21} stroke={C.white} strokeWidth={1.8} strokeLinecap="round" /></>,
  Launch: <path d="M12 2 C16 5 17.5 9.5 17.5 14 V19 H6.5 V14 C6.5 9.5 8 5 12 2 Z M6.5 13 L3 17 V21 L6.5 19 M17.5 13 L21 17 V21 L17.5 19" fill="none" stroke={C.white} strokeWidth={1.7} strokeLinejoin="round" />,
};

/** A notebook's Create tab: everything the app makes from your posts. */
export function CreateScreen() {
  const frame = useCurrentFrame();
  const hero = pop(frame, 94, 16);
  const stars: [number, number, number][] = [[8, 30, 2], [24, 12, 3.2], [44, 24, 2.2], [60, 8, 2.6], [78, 22, 3.6], [92, 6, 2]];
  return (
    <>
      <NotebookBar tab="Create" />
      <div style={{ ...card, position: "absolute", left: 14, right: 14, top: 112, padding: 14 }}>
        <div style={mono(11.5, C.text3, 2.4)}>CREATE</div>
        <div style={{ marginTop: 12, padding: "16px 16px", borderRadius: 14, border: `1px solid ${C.blue}`, background: `linear-gradient(120deg, ${C.blue}40, ${C.blue}10)`, display: "flex", justifyContent: "space-between", alignItems: "center", opacity: Math.min(1, hero), transform: `scale(${0.94 + 0.06 * hero})`, boxShadow: `0 0 26px ${C.blue}44` }}>
          <div>
            <div style={display(17)}>Mind Constellation</div>
            <div style={{ ...body(13.5, C.text2), marginTop: 3 }}>Explore your posts as stars</div>
          </div>
          <svg width={100} height={40}>
            <polyline points={stars.map(([x, y]) => `${x},${y}`).join(" ")} fill="none" stroke="#cfe0ff" strokeOpacity={0.6} strokeWidth={1} />
            {stars.map(([x, y, r], i) => <circle key={i} cx={x} cy={y} r={r * (0.8 + 0.2 * Math.sin(frame * 0.15 + i))} fill="#cfe0ff" />)}
          </svg>
        </div>
        <div style={{ marginTop: 10, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          {Object.keys(GLYPH).map((label, i) => {
            const s = pop(frame, 100 + i * 4, 15);
            return (
              <div key={label} style={{ padding: "15px 14px", borderRadius: 14, border: `1px solid ${C.line}`, background: C.surface2, display: "flex", alignItems: "center", gap: 11, opacity: Math.min(1, s), transform: `translateY(${(1 - s) * 16}px)` }}>
                <svg width={24} height={24}>{GLYPH[label]}</svg>
                <span style={body(14.5, C.white, 600)}>{label}</span>
              </div>
            );
          })}
        </div>
      </div>
    </>
  );
}

// ---------------------------------------------------------------- mind constellation

const ACCENTS = ["#217cff", "#6fb0ff", "#4a96ff", "#8cc0ff", "#3b86f0"];
const THEMES = [
  { label: "Pricing", deg: -90, rad: 170, subs: ["Charge early", "Free is a signal", "Raise by tier"] },
  { label: "Audience", deg: -15, rad: 185, subs: ["Small is strong", "Reply to everyone", "One true fan"] },
  { label: "AI tools", deg: 50, rad: 160, subs: ["Drafts, not voice", "Cite or cut", "Ask the archive"] },
  { label: "Habits", deg: 130, rad: 175, subs: ["Write at dawn", "Ship weekly", "Keep a log"] },
  { label: "Voice", deg: 195, rad: 165, subs: ["Short lines", "Open on a question", "No jargon"] },
].map((t, i) => {
  const a = (t.deg * Math.PI) / 180;
  const x = Math.cos(a) * t.rad;
  const y = Math.sin(a) * t.rad;
  return {
    ...t, x, y, color: ACCENTS[i],
    stars: t.subs.map((label, j) => {
      const b = a + (j - 1) * 0.9;
      return { label, x: x + Math.cos(b) * 58, y: y + Math.sin(b) * 58, dx: Math.cos(b), dy: Math.sin(b) };
    }),
  };
});

/** The explorer: the map forms, the camera flies to one theme, a tap on a star opens what you wrote. */
export function ConstellationScreen() {
  const frame = useCurrentFrame();
  const fly = ramp(frame, 96, 150);
  const sheet = pop(frame, 196, 20);
  const lift = frame < 196 ? 0 : Math.min(1, sheet);
  const scale = 0.72 + fly * 0.98;
  const focus = { x: THEMES[0].x * 1.14 * fly, y: THEMES[0].y * 1.14 * fly + Math.sin(frame * 0.03) * 4 };
  const origin = { x: SCREEN_W / 2, y: 440 - lift * 160 };
  const toScreen = (p: { x: number; y: number }) => ({ x: origin.x + (p.x - focus.x) * scale, y: origin.y + (p.y - focus.y) * scale });
  const picked = THEMES[0].stars[0];
  const tap = toScreen(picked);
  const lit = frame >= 186;
  const subs = interpolate(scale, [1.0, 1.5], [0, 1], clamp);
  return (
    <>
      <svg width={SCREEN_W} height={SCREEN_H} style={{ position: "absolute", background: "#04060c" }}>
        <defs>
          {[...ACCENTS, "#bcd6ff"].map((c, i) => (
            <radialGradient key={i} id={`mc-g${i}`}>
              <stop offset="0%" stopColor={c} stopOpacity={0.95} />
              <stop offset="30%" stopColor={c} stopOpacity={0.4} />
              <stop offset="100%" stopColor={c} stopOpacity={0} />
            </radialGradient>
          ))}
        </defs>
        {Array.from({ length: 90 }).map((_, i) => (
          <circle key={i} cx={random(`mc-x${i}`) * SCREEN_W} cy={random(`mc-y${i}`) * SCREEN_H} r={0.4 + random(`mc-r${i}`) * 1.1} fill={random(`mc-b${i}`) > 0.7 ? C.sky : C.white} opacity={0.25 + random(`mc-o${i}`) * 0.5} />
        ))}
        <g transform={`translate(${origin.x} ${origin.y}) scale(${scale}) translate(${-focus.x} ${-focus.y})`}>
          <circle r={150} fill="url(#mc-g5)" opacity={0.22} />
          {THEMES.map((t, i) => {
            const next = THEMES[(i + 1) % THEMES.length];
            const p = ramp(frame, 34 + i * 6, 62 + i * 6);
            return <line key={`f${i}`} x1={t.x} y1={t.y} x2={t.x + (next.x - t.x) * p} y2={t.y + (next.y - t.y) * p} stroke={C.sky} strokeWidth={0.9} opacity={0.2} />;
          })}
          {THEMES.map((t, i) => {
            const p = ramp(frame, 10 + i * 6, 34 + i * 6);
            const s = pop(frame, 16 + i * 6, 12);
            return (
              <g key={t.label}>
                <line x1={0} y1={0} x2={t.x * p} y2={t.y * p} stroke={t.color} strokeWidth={2.2} strokeLinecap="round" opacity={0.55} />
                <circle cx={t.x} cy={t.y} r={110} fill={`url(#mc-g${i})`} opacity={0.2 * Math.min(1, s)} />
                {t.stars.map((st, j) => {
                  const q = pop(frame, 40 + i * 6 + j * 4, 12);
                  const on = lit && i === 0 && j === 0;
                  return (
                    <g key={st.label} opacity={Math.min(1, q)}>
                      <line x1={t.x} y1={t.y} x2={st.x} y2={st.y} stroke={t.color} strokeWidth={1.2} opacity={0.5} />
                      <circle cx={st.x} cy={st.y} r={(on ? 16 : 9) * q} fill={`url(#mc-g${on ? 5 : i})`} />
                      <circle cx={st.x} cy={st.y} r={(on ? 3.6 : 2.6) * q} fill={on ? C.white : t.color} />
                      <text x={st.x + st.dx * 9} y={st.y + st.dy * 9 + (Math.abs(st.dx) < 0.3 ? -2 : 3.5)} textAnchor={Math.abs(st.dx) < 0.3 ? "middle" : st.dx > 0 ? "start" : "end"} fontFamily={theme.body} fontWeight={on ? 600 : 400} fontSize={11 / scale} fill={on ? C.white : "#dbe6ff"} opacity={subs}>
                        {st.label}
                      </text>
                    </g>
                  );
                })}
                <circle cx={t.x} cy={t.y} r={24 * s} fill={`url(#mc-g${i})`} />
                <circle cx={t.x} cy={t.y} r={5.5 * s} fill={t.color} />
                <text x={t.x} y={t.y + 9 + 15 / scale} textAnchor="middle" fontFamily={theme.display} fontWeight={600} fontSize={15 / scale} fill={C.white} stroke="#04060c" strokeWidth={4 / scale} paintOrder="stroke" opacity={Math.min(1, s)}>
                  {t.label}
                </text>
              </g>
            );
          })}
          <g transform={`scale(${pop(frame, 2, 11)})`}>
            <circle r={44 + Math.sin(frame * 0.1) * 3} fill="url(#mc-g5)" />
            <circle r={9} fill={C.white} />
          </g>
          <text y={28 + 13 / scale} textAnchor="middle" fontFamily={theme.display} fontWeight={700} fontSize={13 / scale} letterSpacing={1.5 / scale} fill={C.white} stroke="#04060c" strokeWidth={4 / scale} paintOrder="stroke" opacity={ramp(frame, 8, 22)}>
            MY NEWSLETTER
          </text>
        </g>
      </svg>
      <TopBar title="Mind Constellation" close />
      <div style={{ position: "absolute", left: 0, right: 0, top: 104, display: "flex", justifyContent: "center", gap: 7 }}>
        {["Orbit", "Spiral", "Figure", "Cluster"].map((shape) => (
          <Pill key={shape} small primary={shape === "Figure"} style={{ background: shape === "Figure" ? C.blue : "rgba(0,0,0,0.6)" }}>{shape}</Pill>
        ))}
      </div>
      <Tap at={182} x={tap.x} y={tap.y} />
      {frame >= 196 ? (
        <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 262, transform: `translateY(${(1 - sheet) * 262}px)`, borderRadius: "24px 24px 0 0", background: "#07090f", borderTop: `1px solid ${C.lineStrong}`, boxShadow: `0 -20px 60px ${C.blue}33`, padding: "26px 22px 0" }}>
          <div style={{ position: "absolute", left: SCREEN_W / 2 - 20, top: 9, width: 40, height: 4, borderRadius: 2, background: C.lineStrong }} />
          <div style={mono(11.5, C.blue, 2.2)}>POINT · PRICING</div>
          <div style={{ ...display(22), marginTop: 8 }}>Charge early</div>
          <div style={{ ...body(15, C.text2), marginTop: 9, lineHeight: 1.5 }}>Charge from day one. Free teaches people your work is worth nothing.</div>
          <div style={{ ...card, marginTop: 14, padding: "11px 13px", display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ ...mono(11, C.white, 0), padding: "2px 8px", borderRadius: 6, background: C.blue }}>1</span>
            <span style={body(13.5, C.white, 600)}>Price early</span>
            <span style={{ ...mono(11), marginLeft: "auto" }}>LINES 12-14</span>
          </div>
        </div>
      ) : null}
    </>
  );
}

// ---------------------------------------------------------------- video

const TEMPLATES = [
  { bg: "linear-gradient(140deg, #071a3f, #020409)", ink: "#ffffff", accent: "#217cff" },
  { bg: "linear-gradient(140deg, #f4efe6, #e6dccb)", ink: "#14110d", accent: "#d2542c" },
  { bg: "linear-gradient(140deg, #2a0f3d, #0f0520)", ink: "#ffffff", accent: "#ff7ad9" },
  { bg: "linear-gradient(140deg, #0c2a22, #03100c)", ink: "#eafff5", accent: "#5fe0a0" },
];
const VIDEO_SCENES = [
  { name: "Hook", line: "Why pricing early works" },
  { name: "The claim", line: "Charge from day one" },
  { name: "The proof", line: "Free is a signal" },
  { name: "Call to action", line: "Raise by tier, not by year" },
];
const EDIT_FROM = "Charge early";
const EDIT_TO = "Charge from day one";

/** One playing scene of the video, drawn at w x h. */
function Preview({ w, h, at, headline }: { w: number; h: number; at: number; headline: string }) {
  const frame = useCurrentFrame() - at;
  const scene = frame < 62 ? 0 : frame < 128 ? 1 : 2;
  const f = frame - [0, 62, 128][scene];
  const wipe = interpolate(f, [0, 8], [1, 0], clamp);
  const u = w / 366;
  const words = VIDEO_SCENES[0].line.split(" ");
  return (
    <div style={{ position: "relative", width: w, height: h, borderRadius: 12 * u, overflow: "hidden", background: TEMPLATES[0].bg, border: `1px solid ${C.lineStrong}` }}>
      <div style={{ position: "absolute", inset: 0, background: `radial-gradient(70% 90% at 85% 10%, ${C.blue}66, transparent 70%)` }} />
      {scene === 0 ? (
        <div style={{ position: "absolute", left: 22 * u, top: 40 * u, right: 22 * u }}>
          <div style={{ ...mono(9.5 * u, C.sky, 2 * u) }}>FROM YOUR POST</div>
          <div style={{ marginTop: 8 * u, display: "flex", flexWrap: "wrap", gap: `${2 * u}px ${9 * u}px` }}>
            {words.map((word, i) => {
              const s = pop(f, 4 + i * 5, 11);
              return <span key={i} style={{ ...display(34 * u), lineHeight: 1.05, opacity: Math.min(1, s), transform: `translateY(${(1 - s) * 22 * u}px)`, display: "inline-block" }}>{word}</span>;
            })}
          </div>
          <div style={{ marginTop: 10 * u, height: 4 * u, width: ramp(f, 26, 48) * 170 * u, borderRadius: 2 * u, background: C.blue }} />
        </div>
      ) : scene === 1 ? (
        <div style={{ position: "absolute", inset: `${24 * u}px ${22 * u}px` }}>
          <div style={{ ...display(23 * u), opacity: ramp(f, 2, 12) }}>{headline}</div>
          <div style={{ position: "absolute", left: 0, bottom: 26 * u, display: "flex", alignItems: "flex-end", gap: 14 * u }}>
            {[0.35, 0.6, 1].map((v, i) => (
              <div key={i} style={{ width: 44 * u, height: v * 84 * u * ramp(f, 8 + i * 6, 34 + i * 6), borderRadius: `${5 * u}px ${5 * u}px 0 0`, background: i === 2 ? C.white : C.blue, opacity: 0.6 + i * 0.2 }} />
            ))}
          </div>
          <div style={{ position: "absolute", right: 0, bottom: 26 * u, textAlign: "right" }}>
            <div style={display(46 * u)}>{(1 + 1.4 * ramp(f, 14, 46)).toFixed(1)}x</div>
            <div style={mono(9 * u, C.sky, 1.5 * u)}>PAID READERS</div>
          </div>
        </div>
      ) : (
        <div style={{ position: "absolute", inset: `${26 * u}px ${24 * u}px` }}>
          <div style={{ ...display(60 * u), color: C.blue, lineHeight: 0.6, height: 26 * u }}>“</div>
          <div style={{ ...display(21 * u, 600), lineHeight: 1.25, opacity: ramp(f, 3, 14) }}>
            Free teaches people your work is{" "}
            <span style={{ backgroundImage: `linear-gradient(${C.blue}, ${C.blue})`, backgroundRepeat: "no-repeat", backgroundSize: `${ramp(f, 16, 34) * 100}% 100%`, padding: `0 ${4 * u}px`, borderRadius: 4 * u }}>worth nothing.</span>
          </div>
        </div>
      )}
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 7 * u, textAlign: "center" }}>
        <span style={{ ...body(10.5 * u, C.white, 600), padding: `${3 * u}px ${9 * u}px`, borderRadius: 5 * u, background: "rgba(0,0,0,0.62)" }}>
          {["Most writers wait too long to charge.", "Paid readers arrive sooner than you think.", "Price is how readers judge worth."][scene]}
        </span>
      </div>
      <div style={{ position: "absolute", inset: 0, background: "#000", opacity: wipe * 0.9 }} />
    </div>
  );
}

/** Pick a template, generate, then the editor: the video plays and every scene can be changed. */
export function VideoScreen() {
  const frame = useCurrentFrame();
  const EDITOR = 132;
  const pick = frame >= 34 ? 0 : -1;
  const press = interpolate(frame, [64, 68, 74], [1, 0.94, 1], clamp);
  const making = ramp(frame, 76, 84);
  const editor = ramp(frame, EDITOR - 8, EDITOR);
  const steps = ["Reading the source", "Writing the script", "Building scenes", "Finishing"];
  const playing = frame - EDITOR < 62 ? 0 : frame - EDITOR < 128 ? 1 : 2;
  const editing = frame >= EDITOR + 74 && frame < EDITOR + 118;
  const headline = frame < EDITOR + 78 ? EDIT_FROM : EDIT_FROM.slice(0, 6) + typed(EDIT_TO.slice(6), frame, EDITOR + 78, 20);
  const progress = interpolate(frame, [EDITOR, EDITOR + 190], [0, 1], clamp);
  return (
    <>
      {/* 1. the wizard */}
      <div style={{ position: "absolute", inset: 0, opacity: 1 - making }}>
        <TopBar title="New video" close />
        <div style={{ position: "absolute", left: 16, right: 16, top: 110 }}>
          <div style={mono(11.5, C.blue, 2.2)}>STEP 2 OF 3</div>
          <div style={{ ...display(21), marginTop: 6 }}>Video style</div>
          <div style={{ marginTop: 14, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            {TEMPLATES.map((tpl, i) => {
              const s = pop(frame, 4 + i * 4, 15);
              const on = pick === i;
              return (
                <div key={i} style={{ height: 150, borderRadius: 14, background: tpl.bg, border: `2px solid ${on ? C.blue : C.line}`, boxShadow: on ? `0 0 24px ${C.blue}88` : undefined, padding: 14, boxSizing: "border-box", opacity: Math.min(1, s), transform: `scale(${0.9 + 0.1 * s})`, position: "relative" }}>
                  <div style={{ width: 34, height: 4, borderRadius: 2, background: tpl.accent }} />
                  <div style={{ marginTop: 10, fontFamily: theme.display, fontWeight: 700, fontSize: 19, lineHeight: 1.1, color: tpl.ink }}>Your idea, in motion</div>
                  <div style={{ position: "absolute", left: 14, bottom: 14, display: "flex", alignItems: "flex-end", gap: 5 }}>
                    {[14, 24, 36].map((hh) => <div key={hh} style={{ width: 12, height: hh, borderRadius: 3, background: tpl.accent }} />)}
                  </div>
                  {on ? (
                    <svg width={24} height={24} style={{ position: "absolute", right: 10, top: 10 }}>
                      <circle cx={12} cy={12} r={12} fill={C.blue} />
                      <path d="M7 12.5 L10.6 16 L17 9" fill="none" stroke={C.white} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  ) : null}
                </div>
              );
            })}
          </div>
          <div style={{ ...body(13.5, C.text2, 600), marginTop: 18 }}>Video colors</div>
          <div style={{ marginTop: 10, display: "flex", gap: 10 }}>
            {[C.blue, C.white, "#04060c"].map((c) => <div key={c} style={{ width: 38, height: 38, borderRadius: 19, background: c, border: `1px solid ${C.lineStrong}` }} />)}
          </div>
          <Pill primary style={{ width: "100%", boxSizing: "border-box", marginTop: 22, transform: `scale(${press})` }}>Generate Video</Pill>
        </div>
        <Tap at={30} x={100} y={250} />
        <Tap at={64} x={195} y={641} />
      </div>

      {/* 2. making it */}
      <div style={{ position: "absolute", inset: 0, opacity: making * (1 - editor), display: "flex", flexDirection: "column", justifyContent: "center", padding: "0 32px" }}>
        <div style={display(23)}>Making your video</div>
        <div style={{ marginTop: 16, height: 6, borderRadius: 3, background: C.surface2 }}>
          <div style={{ width: `${ramp(frame, 80, EDITOR - 6) * 100}%`, height: 6, borderRadius: 3, background: C.blue, boxShadow: `0 0 12px ${C.blue}` }} />
        </div>
        {steps.map((step, i) => {
          const done = frame > 90 + i * 10;
          return (
            <div key={step} style={{ marginTop: 16, display: "flex", alignItems: "center", gap: 12, ...body(15.5, done ? C.white : C.text3) }}>
              <svg width={20} height={20}>
                <circle cx={10} cy={10} r={9} fill={done ? C.blue : "none"} stroke={done ? C.blue : C.lineStrong} strokeWidth={1.5} />
                {done ? <path d="M5.8 10.4 L8.8 13.2 L14.2 7.4" fill="none" stroke={C.white} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" /> : null}
              </svg>
              {step}
            </div>
          );
        })}
      </div>

      {/* 3. the editor */}
      <div style={{ position: "absolute", inset: 0, opacity: editor }}>
        <TopBar title="Why pricing early works" />
        <div style={{ position: "absolute", left: 12, top: 108 }}>
          <Preview w={366} h={206} at={EDITOR} headline={headline} />
        </div>
        <div style={{ position: "absolute", left: 16, right: 16, top: 328, display: "flex", alignItems: "center", gap: 10 }}>
          <svg width={18} height={18}><rect x={3} y={2} width={4} height={14} rx={1.5} fill={C.white} /><rect x={11} y={2} width={4} height={14} rx={1.5} fill={C.white} /></svg>
          <div style={{ flex: 1, height: 4, borderRadius: 2, background: C.surface2 }}>
            <div style={{ width: `${progress * 100}%`, height: 4, borderRadius: 2, background: C.blue }} />
          </div>
          <span style={mono(11, C.text2, 0.5)}>0:{String(Math.floor(progress * 42)).padStart(2, "0")} / 0:42</span>
        </div>
        <div style={{ position: "absolute", left: 16, right: 16, top: 362, display: "flex", gap: 8 }}>
          {["Scenes", "Settings", "Voice"].map((t, i) => <Pill key={t} small primary={i === 0}>{t}</Pill>)}
          <Pill small style={{ marginLeft: "auto" }}>Render MP4</Pill>
        </div>
        <div style={{ position: "absolute", left: 16, right: 16, top: 408 }}>
          {VIDEO_SCENES.map((sc, i) => {
            const on = playing === i;
            const edit = editing && i === 1;
            return (
              <div key={sc.name} style={{ ...card, marginBottom: 10, padding: "12px 13px", display: "flex", alignItems: "center", gap: 12, borderColor: edit ? C.white : on ? C.blue : C.line, background: on ? `${C.blue}22` : C.surface, boxShadow: on ? `0 0 18px ${C.blue}44` : undefined }}>
                <div style={{ width: 62, height: 36, borderRadius: 6, background: TEMPLATES[0].bg, border: `1px solid ${C.lineStrong}`, display: "grid", placeItems: "center", ...mono(11, C.sky, 0) }}>{String(i + 1).padStart(2, "0")}</div>
                <div style={{ flex: 1 }}>
                  <div style={mono(10, on ? C.blue : C.text3, 1.6)}>{sc.name.toUpperCase()}</div>
                  <div style={{ ...body(14.5, C.white, 600), marginTop: 3 }}>
                    {i === 1 ? headline : sc.line}
                    {edit ? <span style={{ opacity: frame % 16 < 8 ? 1 : 0, color: C.blue }}>|</span> : null}
                  </div>
                </div>
                <svg width={18} height={18}><path d="M3 15 L3.6 11.6 L12 3.2 L14.8 6 L6.4 14.4 Z" fill={edit ? C.white : "none"} stroke={edit ? C.white : C.text2} strokeWidth={1.5} strokeLinejoin="round" /></svg>
              </div>
            );
          })}
        </div>
        <Tap at={EDITOR + 70} x={354} y={501} />
      </div>
    </>
  );
}

// ---------------------------------------------------------------- voices

const VOICES: [string, string][] = [["Nova", "Female • American"], ["Atlas", "Male • British"], ["Luna", "Female • Australian"], ["Orion", "Male • American"]];

/** Manage voices: preview the library, then record a clone of your own. */
export function VoicesScreen() {
  const frame = useCurrentFrame();
  const playing = frame < 16 ? -1 : frame < 78 ? 0 : frame < 130 ? 1 : -1;
  const CLONE = 132;
  const seconds = Math.max(0, Math.floor((frame - CLONE - 16) / 15));
  const level = 0.35 + 0.6 * Math.abs(Math.sin(frame * 0.4) * Math.cos(frame * 0.13));
  return (
    <>
      <TopBar title="Manage voices" />
      <div style={{ position: "absolute", left: 16, right: 16, top: 110 }}>
        <div style={mono(11.5, C.blue, 2.2)}>VOICES</div>
        <div style={{ ...display(21), marginTop: 6 }}>Who reads your work aloud</div>
        <div style={{ marginTop: 14, display: "flex", gap: 8 }}>
          <Pill primary>Add voices</Pill>
          <Pill>Clone my voice</Pill>
        </div>
        <div style={{ ...body(13.5, C.text2, 600), marginTop: 22 }}>Your voices</div>
        {VOICES.map(([name, detail], i) => {
          const on = playing === i;
          const s = pop(frame, 4 + i * 4, 16);
          return (
            <div key={name} style={{ ...card, marginTop: 10, padding: "13px 14px", display: "flex", alignItems: "center", gap: 13, borderColor: on ? C.blue : C.line, background: on ? `${C.blue}22` : C.surface, boxShadow: on ? `0 0 20px ${C.blue}55` : undefined, opacity: Math.min(1, s), transform: `translateY(${(1 - s) * 14}px)` }}>
              <svg width={40} height={40}>
                <circle cx={20} cy={20} r={19} fill={on ? C.white : "none"} stroke={on ? C.white : C.lineStrong} strokeWidth={1.5} />
                {on
                  ? <><rect x={14} y={13} width={4} height={14} rx={1.5} fill="#000" /><rect x={22} y={13} width={4} height={14} rx={1.5} fill="#000" /></>
                  : <path d="M16 12.5 L28 20 L16 27.5 Z" fill={C.white} />}
              </svg>
              <div style={{ flex: 1 }}>
                <div style={display(16.5)}>{name}</div>
                <div style={{ ...body(12.5, C.text3), marginTop: 2 }}>{detail}</div>
              </div>
              {on ? <Wave bars={18} width={92} height={30} seed={i * 3} /> : <Pill small>Remove</Pill>}
            </div>
          );
        })}
        <div style={{ ...mono(10.5, C.text3, 1.4), marginTop: 18, textAlign: "center" }}>VOICED ON ELEVENLABS</div>
      </div>
      <Tap at={14} x={50} y={309} />
      <Tap at={76} x={50} y={387} />
      <Tap at={CLONE - 12} x={205} y={205} />
      <Sheet at={CLONE} height={400}>
        <div style={display(21)}>Clone your voice</div>
        <div style={{ ...body(14, C.text2), marginTop: 8, lineHeight: 1.45 }}>Record a couple of minutes and every audio overview is narrated by you.</div>
        <div style={{ marginTop: 20, display: "flex", justifyContent: "center" }}>
          <div style={{ width: 86, height: 86, borderRadius: 43, display: "grid", placeItems: "center", border: `2px solid ${C.white}`, boxShadow: `0 0 0 ${6 + level * 12}px ${C.blue}44, 0 0 40px ${C.blue}` }}>
            <div style={{ width: 30, height: 30, borderRadius: 7, background: "#ff6b6b" }} />
          </div>
        </div>
        <div style={{ ...mono(13, C.white, 1), marginTop: 20, textAlign: "center" }}>STOP TAKE (0:{String(seconds).padStart(2, "0")})</div>
        <div style={{ marginTop: 14, display: "flex", justifyContent: "center" }}>
          <Wave bars={40} width={300} height={44} speed={0.42} />
        </div>
        <div style={{ marginTop: 14, display: "flex", alignItems: "center", gap: 10 }}>
          <span style={mono(10.5)}>INPUT LEVEL</span>
          <div style={{ flex: 1, height: 6, borderRadius: 3, background: C.surface2 }}>
            <div style={{ width: `${level * 100}%`, height: 6, borderRadius: 3, background: C.green }} />
          </div>
          <span style={mono(10.5, C.green)}>GREAT LENGTH</span>
        </div>
      </Sheet>
    </>
  );
}

// ---------------------------------------------------------------- grounded chat

const QUESTION = "What have I said about pricing?";
const ANSWER = ["You argue for charging from day one, because free teaches readers your work is worth nothing.", " Later you add that prices should rise with every new tier, not every year."];

function Cite({ n, at }: { n: number; at: number }) {
  const s = pop(useCurrentFrame(), at, 12);
  return <span style={{ display: "inline-block", margin: "0 0 0 5px", padding: "0 7px", borderRadius: 6, background: C.blue, ...mono(11.5, C.white, 0), lineHeight: "19px", transform: `scale(${s})`, boxShadow: `0 0 12px ${C.blue}` }}>{n}</span>;
}

/** Ask the notebook: the answer arrives with numbered citations, and a tap opens the exact lines. */
export function ChatScreen() {
  const frame = useCurrentFrame();
  const CPS = 46;
  const A0 = 44;
  const A1 = A0 + Math.ceil((ANSWER[0].length / CPS) * 30) + 6;
  const DONE = A1 + Math.ceil((ANSWER[1].length / CPS) * 30) + 6;
  const src = pop(frame, DONE + 4, 18);
  const ok = pop(frame, DONE + 14, 14);
  const OPEN = DONE + 34;
  const lines = ["Charge from day one. Free teaches", "people your work is worth nothing.", "If they would not pay a dollar,", "they were never your readers."];
  return (
    <>
      <NotebookBar tab="Chat" />
      <div style={{ position: "absolute", left: 16, right: 16, top: 116 }}>
        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <div style={{ maxWidth: 270, padding: "11px 15px", borderRadius: "18px 18px 4px 18px", background: C.blue, ...body(15.5), opacity: ramp(frame, 2, 8) }}>
            {typed(QUESTION, frame, 6, 40)}
          </div>
        </div>
        <div style={{ ...body(16), lineHeight: 1.55, marginTop: 20, minHeight: 190 }}>
          {typed(ANSWER[0], frame, A0, CPS)}
          {frame >= A1 - 4 ? <Cite n={1} at={A1 - 4} /> : null}
          {typed(ANSWER[1], frame, A1, CPS)}
          {frame >= DONE - 4 ? <Cite n={2} at={DONE - 4} /> : null}
        </div>
        <div style={{ display: "inline-flex", alignItems: "center", gap: 7, padding: "6px 12px", borderRadius: 999, border: `1px solid ${C.green}`, ...mono(11, C.green, 1.2), opacity: Math.min(1, ok), transform: `scale(${0.85 + 0.15 * ok})` }}>
          <svg width={13} height={13}><path d="M2 7 L5.4 10.2 L11 3.6" fill="none" stroke={C.green} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" /></svg>
          CITATIONS VERIFIED
        </div>
        <div style={{ marginTop: 16, opacity: Math.min(1, src), transform: `translateY(${(1 - src) * 12}px)` }}>
          <div style={mono(11, C.text3, 2)}>SOURCES</div>
          {[["Price early", "1"], ["Tiers, not years", "2"]].map(([title, num]) => (
            <div key={title} style={{ ...card, marginTop: 8, padding: "11px 13px", display: "flex", alignItems: "center", gap: 10 }}>
              <span style={{ ...mono(11, C.white, 0), padding: "2px 8px", borderRadius: 6, background: C.blue }}>{num}</span>
              <span style={body(14, C.white, 600)}>{title}</span>
            </div>
          ))}
        </div>
      </div>
      <div style={{ ...card, position: "absolute", left: 14, right: 14, bottom: 30, padding: "14px 16px", borderRadius: 999, ...body(14.5, C.text3) }}>Ask your notebook</div>
      <Tap at={OPEN - 10} x={52} y={557} />
      <Sheet at={OPEN} height={318}>
        <div style={mono(11.5, C.blue, 2)}>PRICE EARLY · LINES 12-15</div>
        <div style={{ ...display(19), marginTop: 8 }}>The exact lines you wrote</div>
        <div style={{ ...card, marginTop: 14, padding: "12px 0", fontFamily: theme.mono, fontSize: 13, lineHeight: 1.9 }}>
          {lines.map((l, i) => {
            const mark = i < 2 ? ramp(frame, OPEN + 10 + i * 5, OPEN + 22 + i * 5) : 0;
            return (
              <div key={l} style={{ padding: "0 12px", borderLeft: `3px solid ${i < 2 ? C.blue : "transparent"}`, backgroundImage: `linear-gradient(${C.blue}44, ${C.blue}44)`, backgroundRepeat: "no-repeat", backgroundSize: `${mark * 100}% 100%`, color: i < 2 ? C.white : C.text3 }}>
                <span style={{ color: C.text3, marginRight: 12 }}>{12 + i}</span>
                {l}
              </div>
            );
          })}
        </div>
        <div style={{ ...body(13, C.text2), marginTop: 12 }}>Not in your writing? The answer says so.</div>
      </Sheet>
    </>
  );
}

// ---------------------------------------------------------------- report, infographic, quiz

/** A report: the reader's ship travels down the rail and lights each waypoint as it is reached. */
export function ReportScreen({ at = 0 }: { at?: number }) {
  const frame = useCurrentFrame() - at;
  const p = interpolate(frame, [10, 150], [0, 1], { ...clamp, easing: ease });
  const scroll = p * 250;
  const stops: [string, string][] = [
    ["Start paid", "Across fourteen posts you return to one idea: charge from day one, and let the price tell readers what the work is worth."],
    ["Tiers, not years", "You raise prices when a new tier ships, never on a calendar. Each tier earns its own number."],
    ["What free costs", "Free readers rarely convert. The posts that mention this are your most shared."],
    ["Sources", "Price early. Tiers, not years. The quiet power of a small audience."],
  ];
  const tops = [0, 168, 316, 452];
  const ship = 6 + p * 500;
  return (
    <>
      <TopBar title="Report" />
      <div style={{ position: "absolute", left: 0, right: 0, top: 104, bottom: 0, overflow: "hidden" }}>
        <div style={{ position: "absolute", left: 20, right: 18, top: 10 - scroll }}>
          <div style={mono(11, C.blue, 2.2)}>BRIEFING DOC · 14 POSTS</div>
          <div style={{ ...display(26), marginTop: 8, lineHeight: 1.1 }}>How you think about pricing</div>
          <div style={{ position: "relative", marginTop: 24, height: 640 }}>
            <div style={{ position: "absolute", left: 7, top: 6, width: 2, height: 600, background: C.lineStrong }} />
            <div style={{ position: "absolute", left: 7, top: 6, width: 2, height: ship, background: C.blue, boxShadow: `0 0 10px ${C.blue}` }} />
            {stops.map(([title, text], i) => {
              const reached = ship >= tops[i];
              return (
                <div key={title} style={{ position: "absolute", left: 0, right: 0, top: tops[i] }}>
                  <div style={{ position: "absolute", left: 2, top: 1, width: 12, height: 12, borderRadius: 6, boxSizing: "border-box", background: reached ? C.blue : "#000", border: `2px solid ${reached ? C.white : C.lineStrong}`, boxShadow: reached ? `0 0 12px ${C.blue}` : undefined }} />
                  <div style={{ marginLeft: 32 }}>
                    <div style={mono(11.5, reached ? C.blue : C.text3, 1.9)}>WAYPOINT {String(i + 1).padStart(2, "0")}</div>
                    <div style={{ ...display(19.5), marginTop: 5 }}>{title}</div>
                    <div style={{ ...body(14, C.text2), marginTop: 7, lineHeight: 1.5 }}>{text}</div>
                  </div>
                </div>
              );
            })}
            <svg width={22} height={30} style={{ position: "absolute", left: -3, top: ship - 8, overflow: "visible" }}>
              <path d="M11 30 Q11 46 11 38" stroke={C.white} strokeWidth={3} strokeLinecap="round" opacity={0.5 + 0.5 * Math.sin(frame * 0.8)} />
              <path d="M11 30 C17 26 17 12 11 2 C5 12 5 26 11 30 Z" fill={C.white} transform="rotate(180 11 16)" />
              <circle cx={11} cy={14} r={2.6} fill={C.blue} />
            </svg>
          </div>
        </div>
      </div>
    </>
  );
}

/** An infographic in the Midnight theme, assembling itself. */
export function InfographicScreen({ at = 0 }: { at?: number }) {
  const frame = (useCurrentFrame() - at) * 1.5;
  const flow: [string, string][] = [["01", "Start paid"], ["02", "Add tiers"], ["03", "Raise by tier"]];
  const stats: [string, string][] = [["3", "TIERS"], ["14", "POSTS CITED"], ["2.4x", "PAID READERS"]];
  return (
    <>
      <TopBar title="Infographic" />
      <div style={{ position: "absolute", left: 16, top: 106, display: "flex", gap: 8 }}>
        <Pill small primary>Midnight</Pill>
        <Pill small>Orbit</Pill>
        <Pill small>Tall</Pill>
      </div>
      <div style={{ position: "absolute", left: 14, right: 14, top: 152, height: 600, borderRadius: 16, overflow: "hidden", border: `1px solid ${C.lineStrong}`, background: "linear-gradient(160deg, #06112b 0%, #020409 55%, #000 100%)" }}>
        <svg width={362} height={600} style={{ position: "absolute" }}>
          {Array.from({ length: 50 }).map((_, i) => <circle key={i} cx={random(`ig-x${i}`) * 362} cy={random(`ig-y${i}`) * 600} r={0.5 + random(`ig-r${i}`)} fill={C.white} opacity={0.2 + random(`ig-o${i}`) * 0.5} />)}
          <ellipse cx={330} cy={60} rx={150} ry={46} fill="none" stroke={C.blue} strokeOpacity={0.5} strokeWidth={1.2} transform="rotate(-18 330 60)" />
          <circle cx={330} cy={60} r={38} fill={C.blue} opacity={0.5} />
          <circle cx={330 + Math.cos(frame * 0.05) * 143} cy={60 + Math.sin(frame * 0.05) * 44 - Math.cos(frame * 0.05) * 46} r={3} fill={C.white} />
        </svg>
        <div style={{ position: "absolute", left: 20, right: 20, top: 24 }}>
          <div style={{ ...mono(10.5, C.blue, 2.4), opacity: ramp(frame, 4, 14) }}>── PRICING</div>
          <div style={{ ...display(27), marginTop: 8, lineHeight: 1.08, width: 230, opacity: ramp(frame, 8, 20), transform: `translateY(${(1 - ramp(frame, 8, 20)) * 14}px)` }}>From free to paid, in three moves</div>
          <div style={{ marginTop: 20, display: "flex", gap: 10 }}>
            {stats.map(([n, label], i) => {
              const s = pop(frame, 18 + i * 6, 14);
              return (
                <div key={label} style={{ flex: 1, borderLeft: `3px solid ${C.blue}`, paddingLeft: 9, opacity: Math.min(1, s), transform: `translateY(${(1 - s) * 14}px)` }}>
                  <div style={display(26)}>{n}</div>
                  <div style={mono(8.5, C.text2, 1.2)}>{label}</div>
                </div>
              );
            })}
          </div>
          <div style={{ ...mono(10, C.sky, 2.2), marginTop: 26, opacity: ramp(frame, 34, 44) }}>THE THREE MOVES</div>
          {flow.map(([n, label], i) => {
            const s = pop(frame, 40 + i * 9, 14);
            return (
              <div key={n}>
                <div style={{ marginTop: i ? 0 : 10, padding: "13px 14px", borderRadius: 10, border: `1px solid ${i === 1 ? C.blue : C.lineStrong}`, background: i === 1 ? `${C.blue}26` : "rgba(255,255,255,0.05)", display: "flex", alignItems: "center", gap: 12, opacity: Math.min(1, s), transform: `translateX(${(1 - s) * -24}px)` }}>
                  <span style={mono(11, C.blue, 1)}>{n}</span>
                  <span style={display(16.5, 600)}>{label}</span>
                </div>
                {i < 2 ? <div style={{ margin: "0 0 0 24px", width: 2, height: 16 * ramp(frame, 48 + i * 9, 56 + i * 9), background: C.blue }} /> : null}
              </div>
            );
          })}
          <div style={{ marginTop: 22, padding: "14px 15px", borderRadius: 12, background: C.white, opacity: ramp(frame, 72, 84), transform: `translateY(${(1 - ramp(frame, 72, 84)) * 16}px)` }}>
            <div style={{ fontFamily: theme.display, fontWeight: 700, fontSize: 15.5, lineHeight: 1.25, color: "#000" }}>Free teaches people your work is worth nothing.</div>
          </div>
        </div>
        <div style={{ position: "absolute", right: 14, bottom: 14, display: "flex", alignItems: "center", gap: 7, padding: "6px 11px 6px 7px", borderRadius: 999, background: "#000", border: `1px solid ${C.lineStrong}` }}>
          <Img src={staticFile("logo.svg")} width={18} height={18} style={{ borderRadius: 5 }} />
          <span style={mono(11, C.white, 0.6)}>notestack.ai</span>
        </div>
      </div>
    </>
  );
}

/** Quiz results: a gold planet for a strong score, with the rocket passing. */
export function QuizScreen({ at = 0 }: { at?: number }) {
  const frame = useCurrentFrame() - at;
  const score = Math.round(interpolate(frame, [14, 46], [0, 9], clamp));
  const medal = pop(frame, 6, 11);
  const fly = interpolate(frame, [10, 70], [0, 1], { ...clamp, easing: ease });
  const rows: [string, boolean][] = [["Why charge from day one?", true], ["When do you raise prices?", true], ["Fill in: free is a ______", true], ["What converts free readers?", false]];
  return (
    <>
      <TopBar title="Quiz" close />
      <div style={{ position: "absolute", left: 14, right: 14, top: 108, height: 318, borderRadius: 18, overflow: "hidden", border: `1px solid ${C.lineStrong}`, background: "#04060c" }}>
        <div style={{ position: "absolute", inset: 0, background: "radial-gradient(60% 70% at 30% 20%, rgba(255,170,60,0.28), transparent 70%), radial-gradient(50% 60% at 85% 80%, rgba(255,130,40,0.16), transparent 70%)" }} />
        <svg width={362} height={318} style={{ position: "absolute" }}>
          <defs>
            <radialGradient id="qz-planet" cx="35%" cy="30%" r="80%">
              <stop offset="0%" stopColor="#fff0b8" />
              <stop offset="45%" stopColor="#ffc846" />
              <stop offset="100%" stopColor="#8a4a08" />
            </radialGradient>
          </defs>
          {Array.from({ length: 46 }).map((_, i) => <circle key={i} cx={random(`qz-x${i}`) * 362} cy={random(`qz-y${i}`) * 318} r={0.5 + random(`qz-r${i}`) * 1.1} fill={C.white} opacity={(0.3 + random(`qz-o${i}`) * 0.6) * (0.6 + 0.4 * Math.sin(frame * 0.12 + i))} />)}
          <g transform={`translate(181 100) scale(${medal})`}>
            <circle r={78} fill="#ffc846" opacity={0.14} />
            <path d="M -86 0 A 86 20 0 0 1 86 0" fill="none" stroke="#ffc846" strokeOpacity={0.5} strokeWidth={5} transform="rotate(-16)" />
            <circle r={46} fill="url(#qz-planet)" />
            <path d="m0-9 2.6 5.6 6.1.7-4.5 4.2 1.2 6L0 4.2-5.4 7.500l1.2-6-4.500-4.200 6.100-.7z" fill="#fff8dc" transform="scale(2.4)" />
            <path d="M 86 0 A 86 20 0 0 1 -86 0" fill="none" stroke="#fff0b8" strokeWidth={5} strokeLinecap="round" transform="rotate(-16)" />
          </g>
          <g transform={`translate(${-20 + fly * 330} ${250 - fly * 190 - Math.sin(fly * Math.PI) * 40}) rotate(52)`}>
            <path d="M0 9 Q0 30 0 20" stroke="#ffc846" strokeWidth={3} strokeLinecap="round" />
            <path d="M0-11c4 2.7 6 7 6 11.5v6H-6v-6c0-4.5 2-8.8 6-11.500z" fill={C.white} />
            <path d="M-6 1l-3.500 4v4L-6 7M6 1l3.500 4v4L6 7" fill="#ffc846" />
          </g>
        </svg>
        <div style={{ position: "absolute", left: 0, right: 0, top: 178, textAlign: "center" }}>
          <div style={{ ...display(27), opacity: ramp(frame, 12, 24) }}>Outstanding!</div>
          <div style={{ ...body(13.5, C.text2), marginTop: 4, opacity: ramp(frame, 18, 30) }}>You know this material inside out.</div>
          <div style={{ marginTop: 12, fontFamily: theme.mono, fontSize: 24, color: "#ffc846", letterSpacing: 2 }}>{score} / 10</div>
        </div>
      </div>
      <div style={{ position: "absolute", left: 14, right: 14, top: 442 }}>
        {rows.map(([q, right], i) => {
          const s = pop(frame, 30 + i * 6, 16);
          return (
            <div key={q} style={{ ...card, marginBottom: 9, padding: "12px 13px", display: "flex", alignItems: "center", gap: 11, opacity: Math.min(1, s), transform: `translateY(${(1 - s) * 12}px)` }}>
              <span style={mono(11, C.text3, 0.5)}>Q{i + 1}</span>
              <span style={{ ...body(14, C.white, 600), flex: 1 }}>{q}</span>
              <svg width={18} height={18}>
                <circle cx={9} cy={9} r={8.5} fill={right ? `${C.green}33` : "rgba(255,138,138,0.2)"} />
                <path d={right ? "M5 9.4 L7.8 12 L13 6.4" : "M6 6 L12 12 M12 6 L6 12"} fill="none" stroke={right ? C.green : "#ff8a8a"} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
          );
        })}
        <div style={{ marginTop: 6, display: "flex", gap: 9 }}>
          <Pill primary style={{ flex: 1 }}>Retake</Pill>
          <Pill style={{ flex: 1 }}>View details</Pill>
        </div>
      </div>
    </>
  );
}
