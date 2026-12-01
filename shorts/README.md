# "In this town" shorts generator

Generates one kind of video: a 9:16 (1080x1920), ~60–90 s blocky-cartoon short.

1. Opening line: "In this town, everyone [does the thing]." The hero joins in.
2. Every time he does it he shouts the punch word, and something doubles
   (`escalation.mode: loudness` = the shout doubles; `effect` = the shout stays
   the same and the effect doubles).
3. Top-left stat card (count, level in an invented unit, a growing absurd
   comparison) with a red "x2 EVERY TIME" pill.
4. A quiet clicky tick track under everything; sound effects are synthesized in
   code. No music.
5. The outro ends mid-sentence ("…Because") so it flows back into the opening
   line, and the last frame matches the first.

Captions are burned in word by word: big bold yellow, thick black outline,
lower third. One fast male narrator: Edge TTS when it is reachable, otherwise
Kokoro running locally. Everything is free/open source. **Nothing is ever
uploaded**: the output is an MP4 in `storage/shorts/<id>/`.

## Workflow

```bash
# 1. write a story spec (copy shorts/stories/001-yart.yaml); all names invented
# 2. print the script for review
.venv/bin/python -m app.shorts script shorts/stories/001-yart.yaml
# 3. optional look test: voice + a few composited stills
.venv/bin/python -m app.shorts preview shorts/stories/001-yart.yaml
# 4. after approving, set `approved: true` in the spec, then:
.venv/bin/python -m app.shorts render shorts/stories/001-yart.yaml
```

`render` refuses to run until the spec says `approved: true`. Rendering is
resumable: frames already on disk are skipped.

## Setup

See `shorts/requirements.txt`. The Kokoro model files (~350 MB, Apache-2.0)
go in `models/kokoro/` (`kokoro-v1.0.onnx`, `voices-v1.0.bin` from the
kokoro-onnx GitHub release `model-files-v1.0`).

## Pieces

| File | Job |
|---|---|
| `app/shorts/spec.py` | loads/validates the story YAML |
| `app/shorts/script_view.py` | the review script |
| `app/shorts/tts.py` | Edge TTS → Kokoro fallback, word timings |
| `app/shorts/audio.py` | voice + synthesized SFX + click track, `timeline.json` |
| `app/shorts/blender_scene.py` | builds the town/cast in Blender, poses every frame from the timeline, renders with Cycles |
| `app/shorts/compose.py` | stat card, pill, captions, news cutaway, ffmpeg encode |

Render cost on a 4-core CPU: roughly 5 s per frame at 720x1280 / 8 samples,
15 fps (upscaled to 1080x1920 @ 30 fps), so ~1.5 h for a 70 s video.

Fonts: Luckiest Guy (Apache-2.0) and Inter Display (OFL), licenses in `resource/fonts/`.
