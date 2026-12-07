# Cuberton builder status

**Current (Dec 6, 2026):** Ep 11 "Everyone Is a Guest" part 1 is gating: director shot specs applied, all 42 shots
dry-run through the preflight guards, then the full 30 fps render and the reviewer's frame-by-frame gate before Aidan.
The body below is the Dec 4 snapshot.

## Dec 4, 2026 snapshot (paused for storage)

## Done (on branch claude/cuberton-followup, PR 2)
- Roblox-style look in Blender (EEVEE): sky gradient + 3D clouds, warm sun, soft shadows, DOF, sunset sky from
  the twist beat, haze (mist pass) + bloom compositor, lightness/saturation QC warnings.
- Town textures at render time (`stage_shot.texture_set_materials`): brick or lap-siding walls, shingle roofs,
  asphalt, tiled sidewalks, patchy grass, leafy trees, wood grain, glossy windows, striped awnings.
- Characters at render time (`stage_shot.style_characters`): rounder bevels, bottom shading, fabric/skin texture.
- Camera: framing by mesh bounds, distinct REACTION angle, LOOP framed like shot 1.
- Captions: Fredoka Bold with pop-in. Motion: more verbs, livelier idle.
- Episode 9 "One Best Friend" prompt: `app/cuberton/prompts/ep009.md` (from ideas tab C6). Its 3 props are built
  from the prompt's Kit spec (v3, unapproved): friendship_bracelet, request_pile, petra_poster.
- Importer fix: "Idea:" inside a TOWN REQUEST no longer ends the block; "Kit spec:" lines are read (YAML flow).
- **R15 kit prototype** `app/cuberton/blender/r15.py`: R15 blocky body (elbows/knees), 2D prints, 3D hoodie /
  jacket / sweater / sweats / sneakers, 7 lock-hair styles. Aidan approved the Willa prototype ("awesome!").

Previews (durable): /mnt/project-files/cuberton-characters/ (R15_WILLA_PROTOTYPE.png, HAIR_STYLES_NEW.png,
ALL_CHARACTERS_NEW_LOOK.png, town_textures_test.png, ep9_props_v3.png). Prop builds + registry backup:
/mnt/project-files/cuberton-kit-backup/.

## Dec 4 11:45 UTC: town renovation toward TheDrizzleShow style (Drizzle-Style-Specs.md)
- `blender/dressing.py`: original street props placed where the plate camera looks (trees, bushes, planters,
  flower beds, benches, hydrants, trash cans, mailboxes, cones, bikes, parked cars), never covering the subject.
- `stage_shot.add_horizon`: mountain ring with snow caps + pine line. Stronger DOF (f/0.9 close, f/1.6 medium).
- Background townspeople (render.BG_CROWD) behind the action on wide/medium shots.
- Before/after: /mnt/project-files/cuberton-characters/town_before_after.png
- Still to do for the Drizzle look: grass scatter, speckled asphalt, soft shadow pools under characters, cobble
  paving, string lights at night, crowd farther back for small subjects, R15 cast rebuild.

## Dec 4 12:30 UTC: main cast rebuilt on R15 (commit 445805c), lineup at
/mnt/project-files/cuberton-characters/CAST_R15.png. Rebuilt masters are in /tmp/ft/r15out (not yet installed into
assets/cuberton/masters; back up the R6 masters first). Open: Rue's sign is held high; Willa's hair sits close to the face.

## Next (in order)
1. Install the R15 masters, rebuild the 15 new kit characters + crowd extras on r15.py (needs bones: one per part, R15 names, and the action
   library mapped onto them: Arm.L -> LeftUpperArm etc.). Vary heights a little per character (Jett shortest).
   Give each main cast member one signature 3D piece + a hair style; send Aidan the lineup.
2. Model lots of Episode 9 props + set dressing (bracelets on pairs, envelopes, posters on walls, Jett's bike,
   Rue's rule book, mailbox, benches, lamps, planters, cars) so every wide shot has 6+ props.
3. Approve the Ep 9 props (`--approve <id> 3`) once Aidan has seen them, then render Ep 9:
   start the voice server first (`.venv/bin/python scripts/cuberton_kokoro_onnx_server.py --model-dir /opt/kokoro
   --port 8880`), then `python -m app.cuberton --make app/cuberton/prompts/ep009.md`.
   Local config.toml is set to render_scale 0.5 / render_fps 15 for test renders; set back to 1.0 / 30 for final.

## How to test a few frames fast
Write render jobs with render.build_job for chosen shot indexes, set frames=1, and run
`blender -b --python app/cuberton/blender/stage_shot.py -- --jobs jobs.json` (engine BLENDER_EEVEE, samples 16).

## Dec 4 15:30 UTC: town molds + Ep 10 "Everyone Does Bag" (RESUME HERE)
- All sets rebuilt as Drizzle-style molds (build_sets_town.py), lawns filled by `kit.fill_open_grass`, backdrop
  green belt, dressing budget 70. New sets: `playground`, `gym` (installed in assets/cuberton/sets/).
- Opal stands on the deck (MARK_Z opal_porch 1.0); proof: /mnt/project-files/cuberton-town/molds-progress/02_*.png
- Ep 10 prompt: app/cuberton/prompts/ep010.md. Prop Kit specs rewritten z-up (size [x, depth, height], offset =
  center). New props built and PASS style: tiny_baggy v4, creatine_bag v2, gym_bag v2, shaker v3.
- BLOCKED ON AIDAN: approving the four props (decision card posted). Then:
  `python -m app.cuberton --approve tiny_baggy 4` (creatine_bag 2, gym_bag 2, shaker 3), check the Kokoro server
  on :8880, run `python -m app.cuberton --make app/cuberton/prompts/ep010.md`, copy the mp4 to
  /mnt/project-files/cuberton-ep10-preview/ and post the path. Guardrails: no use on screen, no drug name, no Jett.
- Known gaps for Ep 10: DOZER SIZE stat card not parsed, Dozer size variants and frat-guy extras not built.
- Not run yet: `--save-molds` (save sets as kits), `--remodel-characters` (animals + 15 newer characters).
- Request files: a "Character spec" line after "Kit spec:" breaks the YAML (shaker fell back to a box); remove it.

## Dec 4 16:30 UTC (RESUME HERE)
- Props approved by Aidan (tiny_baggy 4, creatine_bag 2, gym_bag 2, shaker 3). Ep 10 render restarted 16:24 from
  `visuals` with a no-chant copy of the prompt (scratchpad nochant/ep010.md; huss_chant_v4.mp3 missing). config:
  render_samples 8, shot_padding 0.15 (was 16 / 1.0: ~25 s per frame, 18 h). Log /tmp/ft/ep10_make2.log.
  When done: copy storage/cuberton/output/ep010*/ep010_final.mp4 to /mnt/project-files/cuberton-ep10-preview/.
- New: painted shader clouds + sun disk (stage_shot.add_sky_clouds, add_sun_disk), elbow/knee joints
  (actions._joints), face pack draft (faces.EXTRA_EXPRESSIONS, not installed on the cast yet).
- Aidan's workflow: send approval sheets to /mnt/project-files/cuberton-town/molds-progress/ BEFORE building.
  Sent: 03 faces, 04 sky, 05 prop library plan. Waiting on his notes. Still to sheet: buildings at Opal's level,
  goopie-depth pets.

## Resume note, Dec 4 18:30 UTC
Done since 16:30: Dice creature remodel; all masters rebuilt (R15 hand props, hats over hair, heights, bigger eyes);
face style 4 (brows lifted); MEDIUM 40-55% width; flat foliage; Opal porch plate; R6 body check (CUBERTON_REQUIRE_R15);
six-look walking R15 crowd (walk_by); camera kit (snap zoom +30%/0.2 s, opening dive 0.75 s, ~1.1 s shots);
FX kit (sparkles, impact puff); town_wide remodel; foreground-person camera check. Sheet 14 sent.
Next: street kit + prop library, 10 s motion clip (sheet 15), goopie side-by-side benchmark, then Ep 10 final render
(restart Kokoro first; HUSS off until huss_chant_v4.mp3 exists).
