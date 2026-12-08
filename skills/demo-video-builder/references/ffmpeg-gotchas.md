# ffmpeg gotchas (read before debugging)

These are the pitfalls that silently produce a stale, black, soundless, or truncated file. Most "why is
the output wrong?" moments are here.

- **Trim/seek before the right input.** Put `-ss`/`-t` **before** the `-i` you want to seek, and never
  between the video input and a second (audio) input — it will silently truncate the wrong stream. In
  filtergraphs, prefer `trim=start:end,setpts=PTS-STARTPTS` per input.

- **`setpts` must reset the origin.** Use `setpts=FACTOR*(PTS-STARTPTS)`, not `setpts=FACTOR*PTS`. With a
  non-zero starting PTS the latter offsets the whole clip and playback breaks.

- **Concat demuxer needs uniform inputs.** All segments must share codec/params (same WxH, fps, pixel
  format, and audio codec/rate/channels). Normalize every clip *and* the opener/outro to the same spec
  (this builder encodes everything as 1920x1080 / 30fps / yuv420p h264 + 48kHz stereo aac; since v5.3 also
  BT.709, limited range, tagged → `delivery-colour.md`). Mismatches cause glitches or dropped audio at the
  joins.

- **Colour tags go on every encode (v5.3).** Do not write `-pix_fmt yuv420p` by hand. Ask the colour helper for
  the filter chain and the encoder arguments: `colour.py` beside `build.py` in a v1 or v2 project,
  `tools/colour.py` in a film project. `python colour.py head video --src in.mp4` starts the chain, `scale W H`
  does every resize, `finish` ends it, `enc` gives the encoder's arguments. Through 5.2.6 a 1080p output carried
  the SD matrix tag with primaries and transfer untagged, and a player that assumes the HD matrix showed
  saturated interface colours wrong (a full green as 216). `python colour.py probe out/<video>.mp4` must read
  `bt709/bt709/bt709/tv`.

- **Tags must be on the frames.** On ffmpeg 8.1.1, the build the numbers were measured on, `-color_primaries`
  and `-color_trc` on the command line do not reach the encoder; `setparams` at the end of the chain does (that
  is what `finish` returns). Writing new tags onto an old picture does not change its pixels: a film from before
  the policy is rendered again, not re-tagged.

- **Draw boxes before the colour conversion.** `drawbox` computes its colour with BT.601 arithmetic even on a
  BT.709 picture. `build.py` therefore draws the chrome bar and the masks on the recording as it is and
  converts once, at the end of the chain.

- **An overlay on a 4:2:0 picture lands on even coordinates.** Handed an odd position, ffmpeg moves the overlay
  by a pixel, and a credit line one pixel off reads as missing. `credit.py` takes the place from the helper
  (`overlay_rgba`), which adds one clear column or row so the line lands where it was asked for.

- **An untagged input is read as BT.601, limited range**, as ffmpeg reads it and as 5.2.6 did, so a product
  recording decodes as before. Camera footage goes through `tools/ingest.py`, which reads an untagged picture
  of 720 lines or more as BT.709 and writes a tagged working copy. HDR and wide-gamut sources (BT.2020, PQ, HLG)
  are refused by the helper: that is a tone-mapping job for the ingest tool.

- **The encoder's thread count changes the bytes.** libx264 writes a different file for 1, 2, 4, 8 and automatic
  threads. The helper pins 4; `FILM_ENCODE_THREADS` (1 to 64) changes it for one machine.

- **Never join parts made under different encoder arguments.** A stretch rendered again is joined to the
  previous take only by `python tools/span.py render ... --patch`, which checks the colour policy of both parts
  and the frames around the join first, and the result is for review only (`deterministic-render.md`).

- **Concat list paths.** Use forward-slash absolute paths (`C:/work/acme-demo/clip.mp4`). A Git-Bash `$(pwd)`
  style `/c/...` path can make ffmpeg silently read nothing and emit a stale/short file.

- **A clip with no audio breaks concat.** If a segment (or a bookend) has no audio track, add silence
  (`-f lavfi -i anullsrc=channel_layout=stereo:sample_rate=48000`) so every segment has audio. `build.py`
  does this automatically.

- **VO overlay timing.** Delay narration slightly and pad it so `-shortest` cuts to the video, not the
  audio: `[1:a]adelay=150:all=1,apad`. Make the beat ~0.4s longer than the VO so it doesn't end abruptly.

- **Slow-motion freeze.** Time-fitting with a large `setpts` factor (footage much shorter than VO) looks
  like a stall. Above ~1.3×, prefer a **freeze-hold** instead: `tpad=stop_duration=N:stop_mode=clone`
  after `fps`. Holding a fully-rendered answer reads as "let it sink in," not "it froze."

- **`.hidden{display:none}` in opener HTML** gets overridden by a later `display:flex`. Use `!important`
  or toggle via opacity/transform (the example scene uses opacity/transform, which is safe).

- **Animation runs ahead of VO.** If your opener animates from page load, it finishes before recording is
  meaningful. Start it *after* recording begins via `window.__start()` (render_bookend.js calls it).

- **Headless-Chrome scale.** Pass `--force-device-scale-factor=1` and set a 1920x1080 viewport, or the
  recording comes out at the wrong resolution / DPI.

- **Machine saturation.** Many parallel headless-Chrome renders can exhaust the machine and time out.
  Render bookends one at a time; the ffmpeg beats are cheap and can run sequentially in `build.py`.

- **`zoompan` on video (the v1 flow's optional push-in, `framing-and-zoom.md`; a film with a locked product
  camera has no zoom).** Keep it identity at zoom=1.0 (`s=` equal to the frame size) so it doesn't
  upscale/soften when not zooming; ramp modestly (≤1.10). Apply it **after** fps normalization so the
  per-frame `on` counter is stable.
