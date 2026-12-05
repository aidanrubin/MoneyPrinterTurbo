# Cuberton lessons log

Aidan, Dec 5: "every time these errors happen, have the builder understand what's going wrong and how to make
sure it doesn't happen again in the git files. We don't want the same problems twice."

**Standing rule.** When an error reaches review, whether from the self-check, the reviewer's gate or Aidan:
1. Find the root cause, not just the symptom.
2. Fix it in code.
3. Add a guard that fails automatically the next time.
4. Log it here: error, cause, guard, file.

Read this file before every episode build. A shot that breaks a guard stops before it renders, so a bad shot costs about a minute, not hours.

**Where the guards run**
- **Pre-render**: `app/cuberton/guards.py`, called from `render.run`. It checks the built jobs before Blender starts. Tests are in `test/services/test_cuberton_guards.py`.
- **In-Blender preflight**: `preflight()` in `app/cuberton/blender/stage_shot.py`. It runs on the posed, animated scene before frame 1.
  - Dry run with no frames: set `CUBERTON_PREFLIGHT_ONLY=1`.
  - `CUBERTON_GATE=warn` only logs failures, for debugging. Never use it for a final.
- **Face layer gate**: `face_gaps()` in `stage_shot.py`. It already refused any frame with no face layer on.

| # | Error (where it showed) | Root cause | Guard (fails automatically) | Files |
|---|---|---|---|---|
| L1 | Frozen bodies. Ep 11 shots 10, 17, 18, 27, 29, 35, 39 and 40 had 82-98% identical frames. | The plan gave some subjects no body action: `sit_still` held every bone, Dice got `dice_sit`, Joe got `idle_still`. A camera creep moves the frame but not the body. | Preflight L1: every character in frame must have a body channel that changes value. `sit_still` now breathes (Torso loop). Dice wags. Joe's talk sways. | stage_shot.py `preflight`, actions.py |
| L2 | Guests lip-flapped (Ep 11 shot 3: the whole crowd talking). Guests never speak. | `talkers` came from any `talk`/`talk_gesture` action, including crowd members the locked-camera rule had given `talk_gesture`. | `render.py` mutes `id == guest`. Pre-render L2: a FACE_RULES character with `talk: False` can't be a talker. | render.py, guards.py |
| L3 | Fly-through started in the void: half the frame was empty, past the edge of the town (Ep 11 shot 1). | `fly_schedule` multiplies the landing distance by about 20, so the start sat about 200 units out, outside the dressed set. | The fly start is capped at 60 units. Preflight L3: the camera is never more than 85 units from the action. Pre-render: one fly per episode. | stage_shot.py `move_camera`, guards.py |
| L4 | Hop arms crossed through each other in front of the chest (2035, 9001, 312, 7, 50). | At the apex the hop keyed `Arm z = +k*52°`, which swings the arms inward, not out. | The hop apex now puts both arms straight up and slightly apart. Preflight L4: the hands never swap sides. A folded-arms `crossed` idle is exempt. | actions.py hop, stage_shot.py |
| L5 | Faces swapped to "surprised" on punch shots: Guests in 4, 12, 20 and 31, and Joe in 25 and 36. | The punch-zoom face swap applied to any focus character. Guests have one face, and Joe is deadpan (FIX #2). | The swap is skipped for `guest` and `narrator_extra` (FACE_RULES `punch_face: False`). | stage_shot.py, guards.py FACE_RULES |
| L6 | Guests overlapped: arms crossed and tags stacked into "54274" (test render 1). The pinned 802 stood 1.6 apart from a crowd Guest. | The crowd went on a 2-unit grid behind the marks, and crowd slots ignored pinned characters. | Scattered slots at least 3 apart, and never within 3 of a pinned character. Pre-render L6: Guests at least 2.8 apart, and no repeated tag number in a shot. | render.py `guest_layout`, guards.py |
| L7 | Joe stood in a stiff A-pose in shots 1, 3 and 34. | `talk` keyed only the head, so the arms stayed at the rig's rest pose. | `talk` now keys inward arm sway, forearm bend and a hip bob. Preflight L7: a humanoid in frame needs arm keys or an idle style. | actions.py, stage_shot.py |
| L8 | Number tags were cropped at the top at the hop apex (shots 14, 20, 32 and 33). | Close-up framing ignored the tag and the 1.4-unit hop rise above the head. | A tagged focus Guest gets the tag and hop room added to its framing span. Preflight L8: no visible tag may leave the top 5% margin. | stage_shot.py `place_camera`, `preflight` |
| L9 | Joe's close-ups put his chin at about 50% height (FIX #12; gate A4). | The CLOSE-UP span ran from the waist line to the hat, with a 3.4-unit minimum span. | The span now runs from the chest line to the hat with a 2.6 minimum. Preflight L9: the focus face must be above 58% from the top (70% for a tagged Guest). A CLOSE-UP on a person needs the chin 66-80% from the top (target 70-75%) and the hair top inside the frame. The measured values are in the shot report. | stage_shot.py |
| L10 | Beat 20: Joe was out of frame, so the flicker over his head never showed. | The shot framed only the focus Guest, and nothing checked that the beat's subject was on screen. | Beat 20 is now a set two-shot. Preflight L10: a shot with `joe_tag_flicker` fails unless Joe's head is in frame. | stage_shot.py, ep011.shots.json |
| L11 | Shots 6, 7 and 8 used the same setup. Auto coverage cuts copied `fly`, which made 2 fly-throughs and 4 locked shots in a row. | The plan repeated MEDIUM ×3 on one plate. `timeline` auto-cuts inherited the parent camera. | Auto-cuts never inherit fly or pull. Pre-render L11: at most 2 same-setup shots and 3 locked shots in a row. Locked share 35-55% is a warning. | timeline.py, guards.py |
| L12 | One shot lit orange-sunset made the white Guest read as brown (beat 9, then beat 20 as the twist). | The `sky_preset` sunset-from-twist rule plus a one-shot "next morning" preset. | Pre-render L12: no lone-shot light flip, and no last shot alone on its own sky. Night is exempt. | guards.py |
| L13 | Tag digits with an 8 (318, 6208, 802) had a stray stroke. | The black outline was a curve `offset` or `bevel`, which tears the font's overlapping 8 contour. | The outline is now a 1.16x scaled black copy behind the white digits, with no offset or bevel. | stage_shot.py `make_tag` |
| L14 | The WIDE camera was buried in a shop wall (night beat 7, first test). | The townhall_long plate looks 150 units up the street. `clear_camera` walked back from that far target and hit a wall. | WIDE aims at most 24 units ahead, with `wide_loc` and `wide_target` overrides. L3's distance guard and the void check catch a stray camera. | stage_shot.py |
| L15 | In the empty-mat shot, the "hidden" Guest's face floated on the door. | Hiding rig children missed face layers that blink keys turn back on. | `invisible` members' meshes and face layers are removed from the scene, not hidden. | stage_shot.py `guest_extras` |
| L16 | The hand shot plan was lost on the next `--make`. | `store_episode` rewrote the episode from the prompt. | `make` applies `prompts/epNNN.shots.json` right after `build_episode`, every time. | make.py |
| L17 | Found by the guard dry run: Joe and the Guest crowd did a hips-only "jump" (Ep 11 shots 1, 9, 10, 17, 18, 28, 29, 34 and 36). 318 did `look_down`. Joe did `idle_still`. | The verb table maps "hopping"/"poof" in the action text to `jump` for every cast member, and the Guest override only replaced idle-type acts. | Guests are limited to GUEST_ACTS (hop, circle_jump, sit_still, look_up). Joe's jump or idle_still becomes talk or idle. Preflight L1 and L7 fail on any leftover. | render.py |
| L18 | The sitting Guest's breath never moved in a 1 s shot. | The breath `_loop` period of 2.4 s was longer than the shot, so only one key landed. | Breath is keyed as a lean from start to about 1.2 s, so every shot moves. L1 catches any regression. | actions.py sit_still |
| L19 | Gate A3: number tags landed on the caption band (60-72% from the top) or over a nearer Guest's face, in mediums and wides. | Tags float at a fixed height above every head, and nothing checked their screen position. | `drop_crowd_tags` removes a crowd tag that clashes in any sampled frame. Preflight L19 fails if any visible tag (including named ones) still clashes. | stage_shot.py |
| L20 | Gate A8: a forearm through the torso. | No check existed. Hands crossing (L4) misses a hand inside the chest. | Preflight L20 fails when a hand is inside the torso block. A folded-arms idle is exempt. | stage_shot.py |
| L21 | Gate A9: tag glyph artifacts (the 8). | See L13. A bad outline was only caught by eye. | Preflight L21: the black outline's box has to hug the white digits' box. A stray stroke or a gap fails. | stage_shot.py |
| L22 | A Guest close-up used `idle_still`, which keyed only the head (beat 2). | The plan asked for a still Guest, and no Guest act was "still but alive". | New `stand_still` Guest act: breath plus arm drift. `idle_still` is not in GUEST_ACTS. | actions.py, render.py |

## Process lessons
- Render a short low-sample test of the riskiest shots before any full render. Then dry-run the preflight on every shot with `CUBERTON_PREFLIGHT_ONLY=1`.
- A render that is killed loses nothing only if each shot is encoded as it finishes. Use per-shot workers, not one Blender run for the whole episode.
- A job-hash change re-renders every shot. Only add job keys when they're set, so cached shots stay valid.
