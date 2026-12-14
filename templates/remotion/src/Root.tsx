import React from "react";
import {Composition} from "remotion";
import {Main} from "./Main";
import P from "../public/plan.json";
// ONE composition, "Main", driven by public/plan.json. The size, the frame rate and the length come from the plan.
// A render with --props=other_plan.json MERGES over these defaults: a key the other plan leaves out keeps the default, so write every key.
const fps = (p: any) => (typeof p.fps === "string" ? Number(p.fps.split("/")[0]) / Number(p.fps.split("/")[1] || 1) : p.fps);
export const RemotionRoot: React.FC = () => (
  <Composition id="Main" component={Main as any} durationInFrames={(P as any).frames} fps={fps(P)} width={(P as any).width}
    height={(P as any).height} defaultProps={P as any}
    calculateMetadata={({props}) => ({durationInFrames: (props as any).frames, fps: fps(props), width: (props as any).width, height: (props as any).height})} />
);
