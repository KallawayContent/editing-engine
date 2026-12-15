// fonts.ts -- the fonts of a video. Two kinds:
//  1. A Google Font (free, OFL): add its loader below, e.g. `import {loadFont as inter} from "@remotion/google-fonts/Inter";` and a line in
//     FONTS. Remotion waits for it before each frame.
//  2. A font file the user owns (a licence for video use): put it in public/fonts/ and add it to LOCAL. Fonts never go into the
//     Editing Engine repository; each user brings their own.
import {continueRender, delayRender, staticFile} from "remotion";
import {loadFont as inter} from "@remotion/google-fonts/Inter";

const FONTS: Record<string, string> = {
  Inter: inter("normal", {weights: ["400", "700", "800", "900"], subsets: ["latin"]}).fontFamily,
};

const LOCAL: [string, string, string][] = [
  // ["My Font", "fonts/MyFont-Bold.otf", "700"],
];
if (LOCAL.length) {
  const h = delayRender("local fonts");
  Promise.all(LOCAL.map(([n, u, w]) => new FontFace(n, `url('${staticFile(u)}')`, {weight: w}).load().then((ff) => (document.fonts as any).add(ff))))
    .then(() => continueRender(h)).catch(() => continueRender(h));
}

export const font = (name?: string) => (name && FONTS[name]) || name || FONTS.Inter;
