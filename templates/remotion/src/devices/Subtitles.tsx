// Subtitles.tsx -- word-by-word subtitles from the cut's words (frames). One word at a time by default; the inspiration video decides
// how many words show at once, the font, the size, the place and the highlight colour. No sound ever goes on a subtitle.
import React from "react";
import {useCurrentFrame} from "remotion";
import {font} from "../fonts";

export const Subtitles: React.FC<{s: any}> = ({s}) => {
  const f = useCurrentFrame();
  const w = s.words.find((x: any) => f >= x.f0 && f < x.f1);
  if (!w) return null;
  return (
    <div style={{position: "absolute", left: 0, right: 0, top: s.y, textAlign: "center", fontFamily: font(s.font), fontSize: s.size,
      fontWeight: 800, color: s.color ?? "white", textShadow: "0 3px 12px rgba(0,0,0,0.45)"}}>
      <span style={{color: s.highlight ?? s.color ?? "white"}}>{w.w}</span>
    </div>
  );
};
