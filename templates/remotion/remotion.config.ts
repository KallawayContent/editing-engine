// Editing Engine renders: H.264 at a high quality. Remotion picks how many frames to render at once from the computer's cores.
import {Config} from "@remotion/cli/config";
Config.setVideoImageFormat("jpeg");
Config.setJpegQuality(95);
Config.setCodec("h264");
Config.setCrf(16);
Config.setOverwriteOutput(true);
