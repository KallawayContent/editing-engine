// Main.tsx -- the starter video of Editing Engine. It shows the patterns every edit uses; the agent adds the devices of the inspiration
// video's look (a title, a card, a counter ...) as new files in src/devices/ and puts them in the plan.
//
// LAYERS, back to front:
//   1. the cut video of the creator (plan.video), with punch-ins (plan.zooms)
//   2. cards and pictures (plan.cards)          -> devices/Card.tsx
//   3. the creator's cut-out (plan.cutout)      -> the head in FRONT of a card behind it (a transparent WebM from `ee matte`)
//   4. titles (plan.titles)                     -> devices/Title.tsx
//   5. subtitles (plan.subtitles)               -> devices/Subtitles.tsx
// Every time is a FRAME of the video (never seconds), so a thing lands on the exact frame the plan names.
import React from "react";
import {AbsoluteFill, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame} from "remotion";
import {Card} from "./devices/Card";
import {Title} from "./devices/Title";
import {Subtitles} from "./devices/Subtitles";

export type Plan = {
  width: number; height: number; fps: number | string; frames: number;
  video: string;                                   // public/ path of the cut video, e.g. "v/cut.mp4"
  video_fit?: "cover" | "contain";                 // a 16:9 raw in a 9:16 frame: "cover" crops the sides
  video_focus?: {x: number; y: number};            // the point of the raw (0-1) that stays in view when it is cropped (the face)
  zooms?: {from: number; to: number; scale: number; x?: number; y?: number}[];   // punch-ins: scale on cut frames, held, no drift
  cards?: {from: number; to: number; src: string; kind?: "image" | "video"; x: number; y: number; w: number; h: number;
           radius?: number; enter?: "cut" | "pop" | "rise"; behind_head?: boolean}[];
  cutout?: string;                                 // public/ path of the creator's cut-out WebM (same frames as the video)
  titles?: {from: number; to: number; lines: string[]; x: number; y: number; size: number; font?: string; color?: string;
            weight?: number; type_on?: boolean}[];
  subtitles?: {words: {w: string; f0: number; f1: number}[]; y: number; size: number; font?: string; color?: string; highlight?: string};
};

const Base: React.FC<{p: Plan}> = ({p}) => {
  const f = useCurrentFrame();
  const z = (p.zooms || []).find((q) => f >= q.from && f < q.to);
  const s = z ? z.scale : 1;
  const ox = (z?.x ?? 0.5) * 100, oy = (z?.y ?? 0.4) * 100;
  const focus = p.video_focus || {x: 0.5, y: 0.5};
  return (
    <AbsoluteFill style={{transform: `scale(${s})`, transformOrigin: `${ox}% ${oy}%`}}>
      <OffthreadVideo src={staticFile(p.video)} muted
        style={{width: "100%", height: "100%", objectFit: p.video_fit || "cover", objectPosition: `${focus.x * 100}% ${focus.y * 100}%`}} />
    </AbsoluteFill>
  );
};

export const Main: React.FC<Plan> = (p) => {
  const f = useCurrentFrame();
  const z = (p.zooms || []).find((q) => f >= q.from && f < q.to);
  const behind = (p.cards || []).filter((c) => c.behind_head);
  const front = (p.cards || []).filter((c) => !c.behind_head);
  return (
    <AbsoluteFill style={{backgroundColor: "black"}}>
      <Base p={p} />
      {behind.map((c, i) => (
        <Sequence key={"b" + i} from={c.from} durationInFrames={c.to - c.from} layout="none"><Card c={c} /></Sequence>
      ))}
      {p.cutout && behind.length > 0 ? (
        <AbsoluteFill style={{transform: `scale(${z ? z.scale : 1})`, transformOrigin: `${(z?.x ?? 0.5) * 100}% ${(z?.y ?? 0.4) * 100}%`}}>
          <OffthreadVideo src={staticFile(p.cutout)} transparent muted style={{width: "100%", height: "100%", objectFit: p.video_fit || "cover"}} />
        </AbsoluteFill>
      ) : null}
      {front.map((c, i) => (
        <Sequence key={"f" + i} from={c.from} durationInFrames={c.to - c.from} layout="none"><Card c={c} /></Sequence>
      ))}
      {(p.titles || []).map((t, i) => (
        <Sequence key={"t" + i} from={t.from} durationInFrames={t.to - t.from} layout="none"><Title t={t} /></Sequence>
      ))}
      {p.subtitles ? <Subtitles s={p.subtitles} /> : null}
    </AbsoluteFill>
  );
};

// a helper for devices: an eased 0 -> 1 over n frames from frame a (the default curve: fast in, slow end, no overshoot)
export const ease = (f: number, a: number, n = 12) => {
  const t = interpolate(f, [a, a + n], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  return 1 - Math.pow(1 - t, 2.5);
};
