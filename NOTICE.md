# Notices

fde_demo_builder is released under the MIT License (see LICENSE). Apart from what is listed under "Ported and
adapted routines" below, the code, the measured rules, the shaders, the synthesized sounds, the skins and the
documentation in this repository are original work by Ahmed Awan and the contributors to this repository.

## Ported and adapted routines

Some routines that have been in the plugin since version 4 are ported from, or follow, the open-source HyperFrames
project (https://github.com/heygen-com/hyperframes), Copyright 2026 HeyGen, Inc., licensed under the Apache
License, Version 2.0. A copy of that licence is in `LICENSES/Apache-2.0.txt`. The routines were changed for this
plugin. The plugin's paths below are under `skills/demo-video-builder/scripts/film/`.

Ported (translated into Python or JavaScript and changed here):

- `tools/grade.py`: the adjust maths (`apply_adjust`, `_legacy_apply`, the weights in `ffmpeg_filter`) and the
  probe with its suggestion (`_ffprobe_meta`, `parse_signalstats`, `summarize`, `suggest`, `probe`), from
  `packages/core/src/runtime/colorGrading.ts` and `packages/core/src/mediaGradeAnalyzer.ts`; the speed-ramp lane
  maths (`rate_at`, `ramp_table`), from `packages/core/src/speedRamp.ts`.
- `lib/vfx.js`: the vignette and the grain mix, from `packages/core/src/runtime/colorGrading.ts`; the lattice hash
  and value-noise helper (`hash`, `vnoise`, `fbm`), from `packages/core/src/vfx/fractalNoise.frag.ts`; the
  speed-ramp table, from `packages/core/src/speedRamp.ts`.
- `lib/shaders.js`: the numbers of the `vignette` pass, from `packages/core/src/runtime/colorGrading.ts`.
- `audio/beat_grid.py`: `rms_at`, `gate_quiet_beats` (its threshold is this plugin's), `canonical`, `octave_align`,
  the rule in `analyse` that compares the two tempo readings, and in `fit_grid` the entry check, the lower bound
  and the layout of the beats to the end of the track, from `packages/core/src/beats/beatDetection.ts`. Onset
  detection, both tempo estimates and the fit of the grid are written here.

Written here, following that project's names, values or design:

- `audio/voice_presets.py`: the preset chains, the five named EQ jobs and the one-knob compressor curve
  (`packages/core/src/audioFxPresets.ts`, `audioFxJobs.ts` and `audioFxProfiles.ts`).
- `audio/carve_bed.py`: the one-knob profile, the analysis frame and the half-depth floor
  (`packages/core/src/audioCarve.ts`).
- `lib/shaders.js`: the value-noise helper (`vnoise`, `fbm`) (`packages/shader-transitions/src/shaders/common.ts`).

Other measured rules, constants and technique names in the caption, overlay, block, camera, seam, lint and
finishing kits were re-expressed from that project in version 4; the code for them is written here.

## Third-party libraries

The plugin uses the libraries below, each under its own licence. None of their source is vendored here: the
scaffold installs the JavaScript packages into a project's `node_modules`, Python packages come from pip, and
ffmpeg is an external binary on PATH. Check the LICENSE file shipped with the installed version before
redistributing a build.

| Library | Used for | Licence |
|---|---|---|
| gsap | timelines mounted on the film clock (`lib/motion.js` and every lib built on it) | GSAP standard licence (no charge; keep its notice) |
| three | 3D titles (`lib/title3d.js`) and the 3D world kit (`lib/world3d.js`) | MIT |
| d3-delaunay | Voronoi shard geometry for the 3D titles | ISC |
| puppeteer | headless Chrome for the deterministic frame render, studio taps and gates | Apache License 2.0 |
| puppeteer-screen-recorder (optional, v1/v2 bookends only) | real-time capture of the animated opener/outro in `scripts/render_bookend.js` / `render_scene.js`; the v3+ film render does not use it | MIT |
| numpy | audio analysis, cursor tracking, idle detection, brand kit colour maths, gates | BSD-3-Clause |
| scipy | filters for the synthesized SFX and bus chains, the account-badge detector, cursor tracking | BSD-3-Clause |
| Pillow | frames, contact sheets, style sheets, review-pack thumbnails, the end-screen credit stamp | MIT-CMU (HPND) |
| scikit-learn (optional) | cross-check engine for the brand kit's colour clustering (`BRAND_KIT_ENGINE=sklearn`) | BSD-3-Clause |
| winocr (optional, Windows) | OCR engine for the leak gate (the OS text recogniser) | MIT |
| rapidocr-onnxruntime + onnxruntime + opencv-python-headless (optional) | OCR engine for the leak gate on other platforms; opencv also gives `tools/people_check.py` its optional face hint (the cascade files of the installed build, or a local model file given with `--face-model`; nothing is downloaded) | Apache License 2.0 / MIT / Apache License 2.0 |
| edge-tts | narration synthesis, imported in the same Python process by `tts_providers.py` and `gen_vo.py`; `tools/doctor.py` also runs `python -m edge_tts --list-voices` as a separate process to probe the voice list; optional at render time | LGPL-3.0 (one file, `srt_composer.py`, is MIT) |
| oci-cli (optional) | OCI Speech narration: `tts_providers.py` runs `oci speech synthesize-speech` as a separate process (external program on PATH, not bundled) | UPL-1.0 or Apache License 2.0 |
| faster-whisper (optional) | word-timestamp alignment for the v1/v2 bookends; the take check of OCI Speech narration (`tts_providers.py`); the transcription check of the QA rows `voice heard` and `voice sync` (`gates/voice_gate.py`, from a local model folder only) | MIT |
| pillow-heif (optional) | HEIC and HEIF stills in `tools/ingest.py still`; ffmpeg reads them when the package is absent | BSD-3-Clause; its wheels bundle codec libraries under their own licences |
| ffmpeg / ffprobe | encode, mix, loudness measurement, libass burn-in (external binary, not bundled) | LGPL-2.1+ / GPL-2.0+ / GPL-3.0+ depending on the build |

Fonts, music beds and product recordings that go into a film are the project's own assets; their rights are
recorded per asset in that project's media ledger (`tools/ledger.py`), never in this file. Fonts named by the
skins are faces that ship with the operating system and are never copied into this repository.
