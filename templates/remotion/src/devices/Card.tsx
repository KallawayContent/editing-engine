// Card.tsx -- a picture or a video card. enter: "cut" (on its first frame, the default), "pop" (scale 0.85 -> 1 in 6 frames),
// "rise" (from 60 px lower, 12 frames). Change the look to match the inspiration video (radius, border, shadow); keep the frame logic.
import React from "react";
import {Img, OffthreadVideo, staticFile, useCurrentFrame} from "remotion";
import {ease} from "../Main";

export const Card: React.FC<{c: any}> = ({c}) => {
  const f = useCurrentFrame();            // 0 = the card's first frame (inside its Sequence)
  const k = c.enter === "pop" ? ease(f, 0, 6) : c.enter === "rise" ? ease(f, 0, 12) : 1;
  const scale = c.enter === "pop" ? 0.85 + 0.15 * k : 1;
  const dy = c.enter === "rise" ? 60 * (1 - k) : 0;
  const style: React.CSSProperties = {position: "absolute", left: c.x, top: c.y + dy, width: c.w, height: c.h, objectFit: "cover",
    borderRadius: c.radius ?? 0, transform: `scale(${scale})`, opacity: c.enter === "cut" || !c.enter ? 1 : Math.min(1, k * 1.6)};
  return c.kind === "video" ? <OffthreadVideo src={staticFile(c.src)} muted style={style} /> : <Img src={staticFile(c.src)} style={style} />;
};
