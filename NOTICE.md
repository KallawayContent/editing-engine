# Third-party parts

Editing Engine's own code is MIT (LICENSE). These parts keep their own licences. The setup downloads them; only the files marked
"in the repository" are part of this repository.

| Part | Where | Licence |
|---|---|---|
| YuNet face detector (`engine/face/models/yunet.onnx`) | in the repository, from the OpenCV Zoo | MIT |
| MediaPipe Face Landmarker (`engine/face/models/face_landmarker.task`) | in the repository, from Google MediaPipe | Apache-2.0 |
| Starter sounds (`assets/sounds/`) | in the repository; Kenney.nl packs + sounds made by `_build/build_starter.py` | CC0 1.0 |
| Test portrait (`tests/fixtures/portrait.jpg`) | in the repository; NASA | public domain (US government work) |
| whisper.cpp model ggml-large-v3-turbo-q5_0 (OpenAI Whisper weights) | downloaded | MIT |
| pywhispercpp | downloaded | MIT |
| wav2vec 2.0 base 960h (torchaudio) | downloaded | MIT |
| MMS forced aligner (torchaudio, only with ALIGNER=mms) | downloaded on request | CC-BY-NC 4.0 = non-commercial only |
| Silero VAD | downloaded | MIT |
| SAM 2.1 (facebookresearch/sam2) | downloaded | Apache-2.0 (code) + Apache-2.0 (checkpoints) |
| MediaPipe selfie segmenter | downloaded | Apache-2.0 |
| LAION CLAP (larger_clap_general, clap-htsat-unfused) | downloaded | Apache-2.0 |
| SigLIP 2 (google/siglip2-so400m-patch14-384) | downloaded on first use | Apache-2.0 |
| rea-video (JuneYaooo/rea-video) and its stem models | downloaded | Apache-2.0 (see its NOTICE for each model) |
| RapidOCR | downloaded | Apache-2.0 |
| PyTorch, OpenCV, NumPy, SciPy, librosa, transformers, ... | downloaded | BSD / MIT / Apache-2.0 |
| ffmpeg (a static build, only when the computer has none) | downloaded | GPL (a separate program, run as a command) |
| Node.js (only when the computer has none) | downloaded | MIT |
| Remotion | downloaded by npm | Remotion licence: free for individuals and companies of up to 3 people; bigger companies need a company licence (remotion.dev/license) |
| Apple Vision OCR + person segmentation (`engine/bin/mac/`) | in the repository; small programs built from `engine/qc/visionscan.swift` + `engine/matte/personmatte.swift` that call macOS | our code (MIT); the frameworks are part of macOS |
