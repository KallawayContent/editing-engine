// Title.tsx -- an on-screen title: one or more lines, a font of the inspiration video (a Google Font by name: see fonts.ts),
// an optional type-on (letters in one by one, about 2 frames each). Measure the inspiration video's title (ee ink, ee layoutdiff)
// and copy its size, place, weight, colour and entrance; only the words are ours.
import React from "react";
import {useCurrentFrame} from "remotion";
import {font} from "../fonts";

export const Title: React.FC<{t: any}> = ({t}) => {
  const f = useCurrentFrame();
  const all = t.lines.join("\n");
  const shown = t.type_on ? all.slice(0, Math.floor(f / 2) + 1) : all;
  return (
    <div style={{position: "absolute", left: t.x, top: t.y, transform: "translateX(-50%)", textAlign: "center", whiteSpace: "pre",
      fontFamily: font(t.font), fontSize: t.size, fontWeight: t.weight ?? 800, color: t.color ?? "white", lineHeight: 1.05}}>
      {shown}
    </div>
  );
};
