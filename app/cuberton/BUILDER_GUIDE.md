# Cuberton builder guide

One page on how to run the Cuberton builder. The rules live in `KNOWLEDGE.md` (format) and `STYLE.md` (look).
Run every command from the repo root with the project's virtualenv (`.venv/bin/python`).

## 1. First time on a machine

```
python -m app.cuberton --check-setup      # Blender, ffmpeg, Kokoro voice server, fonts, sfx
python -m app.cuberton --build-pack       # builds cast, sets and props, seeds the kit registry
```

`--check-setup` names anything missing with the one-line fix. `--build-pack` is slow the first time and
cached after that.

## 2. Make an episode (the normal path)

1. Copy `app/cuberton/prompts/TEMPLATE.md` to `app/cuberton/prompts/epNNN.md` and fill it in
   (or paste the EPISODE PROMPT straight from the research project).
2. Preview it first (fast, low-res, Workbench look, about 2-4 minutes on a laptop):
   ```
   python -m app.cuberton --make app/cuberton/prompts/epNNN.md --preview
   ```
3. Read `output/epNNN/report.md`. It lists format checks (fails and warnings), lore added, which
   models each shot used, loudness, loop match, and anything that needs a TOWN REQUEST or NEW CHARACTER.
4. Full render when the preview looks right:
   ```
   python -m app.cuberton --make app/cuberton/prompts/epNNN.md
   ```
   Output: `output/epNNN/` (final mp4, cover, caption, report).

Rough mode: a prompt that only has `Episode:` and `Idea: ...` gets expanded into a full prompt by the
LLM first. Read and fix the written prompt before you trust the render.

### Re-doing part of an episode

| You want to | Command |
|---|---|
| Re-render one or two shots | `--make ... --rerender-shot 7,12` |
| Render only one shot to look at it | `--make ... --only-shot 7 --preview` |
| Redo only the mix and captions | `--make ... --from compose` |
| Stop after the voice | `--make ... --stop-at voiceover` |
| Add a music bed | `--make ... --bed path/to/bed.mp3` |

## 3. New places and props (TOWN REQUEST)

Write the request in `app/cuberton/requests/<name>.md`, for example:

```
TOWN REQUEST
Type: building
Name: diner
Idea: chrome diner with a giant pie on the roof
Where: east of the bakery
Must have: a door, a pie on the roof
Used in episode: 9
```

```
python -m app.cuberton --town-request app/cuberton/requests/diner.md
```

It builds the model, saves it as version 1 (not approved), and writes previews including
`town_before.png` and `town_after.png`. To change it, add a `Change:` line in plain words and run it
again, for example `Change: make the pie bigger and add a blank sign board`. That builds version 2. Older
versions are never overwritten.

## 4. New characters (NEW CHARACTER, Paste 15)

```
python -m app.cuberton --new-character app/cuberton/requests/<id>.md
```

Fields: `Name:`, `Looks:`, `Signature item:`, `Personality:`, `Lives or works:`, `Recurring:`,
`First episode:`; add `Change:` later to make a new version. Builds the character from the parts kit, checks readability against the cast (colour difference and
silhouette), and writes a lineup next to the cast, face previews and a plan. The character goes into
the bible as pending until approved.

## 5. Approving models

Nothing new appears in an episode until it is approved:

```
python -m app.cuberton --approve diner 2
```

An episode that names an unapproved model stops with the name of the request file to fix or approve.
The registry is `assets/cuberton/kit_registry.json` (write-once, versioned).

## 6. Settings that are locked (change in config.toml `[cuberton]`, not in code)

- Voice: Kokoro `am_adam`, `voice_rate` 1.05 (about 190 wpm), slow "In this town," open at 0.95 with a
  0.4 s pause, `narration_fx` polish chain on.
- HUSS chant: off by default. Turn it on per episode with `Chant: yes` in the prompt. Swap the file with
  `chant_file`.
- Mix: SFX ducked 3 dB under the voice, room tone bed, two-pass loudness to -14 LUFS, `cut_whoosh = "gags"`.
- Stat card sits at `stat_card_y` 300 px or lower.
- `preview_engine = "workbench"` for `--preview`.

## 7. When something looks wrong

- A shot framed badly: re-render just that shot with `--only-shot N --preview` and set
  `CUBERTON_CAM_DEBUG=1` to log each camera angle tried and what blocked it.
- A word in the prompt was not understood: `report.md` lists unknown places, characters and sfx.
  Use the names in `TEMPLATE.md`.
- Voice too fast or slow: change `voice_rate` in config, then `--from voiceover`.
