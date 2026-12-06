"""Cuberton builder: the pure-Python parts (prompt importer, parts kit, town requests, character creator).

Blender is never started here; these cover the text-to-spec steps that run before any render."""

import os
import unittest
from pathlib import Path

from app.cuberton import characters, kit_specs, make, shot_types, town_request

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ROOT / "app" / "cuberton" / "prompts"
REQUESTS = ROOT / "app" / "cuberton" / "requests"


class PromptImporterTest(unittest.TestCase):
    def setUp(self):
        self.fields = make.parse_prompt((PROMPTS / "ep008.md").read_text(encoding="utf-8"))

    def test_fields_and_beats(self):
        self.assertIn("hook line", self.fields)
        beats = make.parse_beats(self.fields["beat-by-beat"])
        self.assertGreaterEqual(len(beats), 8)

    def test_build_episode_runs_the_format_rules(self):
        episode, warnings = make.build_episode(self.fields, episode_no=8)
        self.assertTrue(8 <= len(episode["beats"]) <= 30)
        for beat in episode["beats"][1:]:
            self.assertLessEqual(len(beat["shots"]), make.MAX_SHOTS_PER_BEAT)
        first = episode["beats"][0]
        if not first.get("held"):  # v2 opening: one establishing wide, then one fly-through (not a string of cuts)
            self.assertEqual(first["shots"][0]["camera"], "establish")
            self.assertIn(first["shots"][0]["plate"], make.DIVE_PLATES)
            self.assertLessEqual(first["shots"][0]["dur"], make.ESTABLISH_S)
            if len(first["shots"]) > 1:
                self.assertEqual(first["shots"][1]["camera"], "fly")
            self.assertEqual(sum(s.get("camera") == "fly" for s in first["shots"]), min(1, len(first["shots"]) - 1))
        for beat in episode["beats"]:
            for shot in beat["shots"]:
                self.assertIn(shot["shot"], shot_types.SHOT_TYPES)
        fails, _warns = make.format_checks(episode)
        self.assertIsInstance(fails, list)
        self.assertIsInstance(warnings, list)

    def test_unknown_place_is_flagged(self):
        shots, loc, warnings = make.shots_from_where("moon_base", None)
        self.assertEqual(shots, [])
        self.assertIn("UNKNOWN_PLACE:moon_base", warnings)
        shots, loc, _ = make.shots_from_where("bakery CLOSE-UP, INSERT", None)
        self.assertEqual([s["shot"] for s in shots], ["CLOSE-UP", "INSERT"])
        self.assertEqual(loc, "bakery")

    def test_sfx_synonyms(self):
        warnings = []
        cues = make.parse_sfx("bonk", "", warnings, 1)
        self.assertTrue(cues)

    def test_huss_stat_numbers_and_silence(self):
        warnings = []
        cues = make.parse_sfx("boing, HUSS! x3 + 9,000, ticket rip", "", warnings, 4)
        self.assertEqual([c["file"] for c in cues], ["boing.wav", "rip.wav"])
        self.assertEqual(warnings, [])
        self.assertEqual(make.parse_sfx("silence", "", warnings, 5), [])
        self.assertEqual(warnings, [])

    def test_every_sfx_word_has_a_sound(self):
        from app.cuberton import sfx

        missing = sorted({v for v in make.SFX_SYNONYMS.values() if v not in sfx.RECIPES})
        self.assertEqual(missing, [])

    def test_template_has_every_field(self):
        text = (PROMPTS / "TEMPLATE.md").read_text(encoding="utf-8")
        for field in ("Hook line:", "Beat-by-beat:", "Ending:", "Chant:"):
            self.assertIn(field, text)


class PartsKitTest(unittest.TestCase):
    def test_words_to_parts(self):
        w = kit_specs.parts_from_words("yellow rain hat, green waders, long fishing rod")
        self.assertEqual(w["hat"], "rain_hat")
        self.assertEqual(w["legs"], "waders")
        self.assertEqual(w["held"], "fishing_rod")

    def test_kid_height_and_stripe(self):
        w = kit_specs.parts_from_words("kid, navy jacket with a yellow stripe")
        self.assertEqual(w["height"], 0.82)
        self.assertEqual(w["torso"], "striped_jacket")

    def test_every_r6_slot_builds(self):
        for hat in kit_specs.PART_WORDS["hat"]:
            for torso in kit_specs.PART_WORDS["torso"][:3]:
                out = kit_specs.kit_character({"id": "t", "hat": hat, "torso": torso, "legs": "waders",
                                               "accessories": ["mailbag"], "held": "building_block"})
                self.assertTrue(out["parts"])
                for p in out["parts"]:
                    if p.get("shape") == "cylinder":
                        self.assertIn("radius", p, p["name"])

    def test_creature_mold(self):
        out = kit_specs.kit_any({"id": "c", "kind": "creature", "body_color": "#9AA0A6",
                                 "body": {"ears": "wedge", "paws": "white"},
                                 "extras": [{"name": "visor", "size": [0.6, 0.6, 0.1], "color": "#48C45C"}]})
        self.assertEqual(out["kind"], "creature")
        self.assertEqual(out["body"]["paws"], "#FFFFFF")
        self.assertEqual(out["extras"][0]["color"], "#48C45C")


class TownRequestTest(unittest.TestCase):
    REQ = "TOWN REQUEST\nType: building\nName: diner\nIdea: a chrome diner with a giant pie on the roof\n"

    def test_parse_and_spec(self):
        req = town_request.parse(self.REQ)
        spec = town_request.building_spec(req)
        self.assertEqual(spec.get("rooftop_object"), "pie")

    def test_change_makes_pie_bigger_and_adds_sign(self):
        spec = town_request.building_spec(town_request.parse(self.REQ))
        new, notes = town_request.apply_change(spec, "make the pie bigger and add a blank sign board")
        self.assertGreater(new["rooftop_scale"], spec["rooftop_scale"])
        self.assertTrue(new["sign"])
        self.assertEqual(len(notes), 2)

    def test_not_a_request(self):
        with self.assertRaises(town_request.RequestError):
            town_request.parse("hello")


class CharacterCreatorTest(unittest.TestCase):
    def test_every_request_file_designs(self):
        files = sorted(f for f in os.listdir(REQUESTS) if f.endswith(".md") and not f.endswith(".plan.md")
                       and "NEW CHARACTER" in (REQUESTS / f).read_text(encoding="utf-8"))
        self.assertTrue(files)
        for f in files:
            req = characters.parse((REQUESTS / f).read_text(encoding="utf-8"))
            spec, _notes = characters.design(req)
            built = kit_specs.kit_any(spec)
            self.assertEqual(built["id"], req["id"], f)
            plan = characters.plan_markdown(req, spec, [], characters.readability(
                spec["signature_color"], characters.silhouette_of(spec)), 1)
            self.assertIn("Approve with", plan)

    def test_delta_e(self):
        self.assertEqual(characters.delta_e("#FFFFFF", "#FFFFFF"), 0)
        self.assertGreater(characters.delta_e("#FFFFFF", "#000000"), 90)

    def test_needs_header(self):
        with self.assertRaises(characters.CharacterError):
            characters.parse("Name: Bob")


class LookAndMotionTest(unittest.TestCase):
    def test_new_verbs_are_not_idle(self):
        from app.cuberton import render

        for text, act in (("Opal whistles", "talk_gesture"), ("a bubble rises", "talk_gesture"),
                          ("he clears his throat", "talk_gesture"), ("swapping cards", "hold_item"),
                          ("the bubble droops", "talk_gesture"), ("Rue gasps", "hands_up")):
            warnings = []
            out = render.derive_actions(text, ["petra"], 1.0, warnings)
            self.assertEqual(out[0]["act"], act, text)
            self.assertEqual(warnings, [])

    def test_sky_changes_once_at_the_twist(self):
        from app.cuberton import render

        ep = {"beats": [{"id": 1}, {"id": 2, "twist": True}, {"id": 3}]}
        got = [render.sky_preset_for(ep, s) for s in (
            {"beat": 1, "shot": "WIDE"}, {"beat": 2, "shot": "CLOSE-UP"}, {"beat": 3, "shot": "MEDIUM"},
            {"beat": 3, "shot": "LOOP"}, {"beat": 1, "shot": "WIDE", "sky_preset": "night"})]
        self.assertEqual(got, ["day", "sunset", "sunset", "day", "night"])

    def test_look_warnings(self):
        import subprocess
        import tempfile

        from app.cuberton import qc, setup_check

        if not setup_check.ffmpeg_path():
            self.skipTest("ffmpeg not installed")
        with tempfile.TemporaryDirectory() as tmp:
            dark = os.path.join(tmp, "dark.mp4")
            subprocess.run([setup_check.ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i",
                            "color=c=0x101010:s=64x64:d=2", "-pix_fmt", "yuv420p", dark], check=True)
            warns = qc.look_warnings(dark, 2.0)
            self.assertTrue(any("lightness" in w for w in warns))
            self.assertTrue(any("saturation" in w for w in warns))



class MotionSpecV2Test(unittest.TestCase):
    """Goopie-Motion-Specs v2: shot length mix, camera state mix, punch spacing, caption pop."""

    def test_length_mix_and_camera_plan(self):
        from app.cuberton import timeline

        mix = timeline.LENGTH_MIX
        self.assertAlmostEqual(sum(mix) / len(mix), 1.0, places=1)
        shots = [{"index": i + 1, "start": i * 1.75, "duration": 1.75 * mix[i % len(mix)], "shot": "REACTION",
                  "cast": ["wren"], "action": "stands"} for i in range(40)]
        plan = timeline.camera_plan(shots)
        modes = [s["camera"] for s in plan]
        run = best = 0
        for m in modes:
            run = run + 1 if m == "locked" else 0
            best = max(best, run)
        self.assertLessEqual(best, 3)
        self.assertTrue(0.35 <= modes.count("locked") / len(modes) <= 0.55)
        punches = [s["start"] + s["punch_at"] for s in plan if s.get("punch_at") is not None]
        self.assertTrue(all(b - a >= timeline.PUNCH_GAP_S - 1e-6 for a, b in zip(punches, punches[1:])))
        for s in plan:
            if s.get("punch_at") is not None:  # a dead hold of at least 4 frames after the 5-frame punch
                self.assertGreaterEqual(s["duration"] - s["punch_at"] - 5 / 30, 4 / 30 - 1e-6)

    def test_caption_pop_table(self):
        from app.cuberton import captions

        self.assertEqual(captions.WORD_POP_TABLE, (0.38, 0.65, 0.92, 1.16, 1.13, 1.08, 1.03, 1.00))
        self.assertTrue(captions.WORD_POP.startswith("{\\fscx38"))

    def test_fly_schedule_accelerates(self):
        from app.cuberton import render

        sched = render.fly_schedule(15)
        m = sched["mult"]
        rates = [a / b - 1 for a, b in zip(m, m[1:])]
        self.assertEqual(m[-1], 1.0)
        peak = rates.index(max(rates))
        d0 = sched["dive"][0]  # motion study 9c: settle and hold first, then the dive only accelerates
        self.assertTrue(all(b >= a - 1e-3 for a, b in zip(rates[d0:peak], rates[d0 + 1:peak + 1])))
        self.assertLessEqual(max(rates), 0.3)
        self.assertGreaterEqual(len(m) / 30.0, 1.1)  # 9c: hold + dive lands on Joe by ~1.2 s ("Guest")

if __name__ == "__main__":
    unittest.main()


class NarratorNameTest(unittest.TestCase):
    def test_joe_only_in_his_intro(self):
        from app.cuberton import script

        self.assertEqual(script.narrator_name_violations("In this town, you get one best friend. Ever. My name is Joe."), [])
        self.assertTrue(script.narrator_name_violations("Willa looked at Joe."))
        self.assertTrue(script.narrator_name_violations("My name is Joe. Joe said no."))
        self.assertTrue(script.narrator_name_violations("They call me the quiet one."))

    def test_ep9_prompt_has_intro(self):
        fields = make.parse_prompt(Path("app/cuberton/prompts/ep009.md").read_text(encoding="utf-8"))
        self.assertIn("My name is Joe.", str(fields))

    def test_ep9_format_checks_allow_intro(self):
        fields = make.parse_prompt(Path("app/cuberton/prompts/ep009.md").read_text(encoding="utf-8"))
        episode, _ = make.build_episode(fields, 9)
        fails, _ = make.format_checks(episode)
        self.assertFalse([f for f in fails if "named" in f], fails)


class CutPaceTest(unittest.TestCase):
    def test_long_beat_gets_coverage_cuts(self):
        from app.cuberton import timeline

        beat = {"id": 3, "shots": [{"plate": "green_pond", "shot": "MEDIUM", "cast": ["fern"]}]}
        shots = timeline.paced_shots(beat, 4.4, 1.1)
        self.assertEqual(len(shots), 4)
        self.assertEqual(shots[0]["shot"], "MEDIUM")
        for a, b in zip(shots, shots[1:]):
            self.assertNotEqual(a["shot"], b["shot"])
        self.assertTrue(all(s.get("auto_cut") for s in shots[1:]))

    def test_held_and_inserts_are_left_alone(self):
        from app.cuberton import timeline

        held = {"id": 1, "held": True, "shots": [{"shot": "REVEAL HOLD"}]}
        insert = {"id": 2, "shots": [{"shot": "INSERT"}]}
        self.assertEqual(len(timeline.paced_shots(held, 9.0, 1.1)), 1)
        self.assertEqual(len(timeline.paced_shots(insert, 4.0, 1.1)), 1)


class FxKitTest(unittest.TestCase):
    def test_bursts_follow_the_shot(self):
        from app.cuberton import render

        reveal = render.fx_bursts({"shot": "REVEAL HOLD", "action": "Rue lifts the bag"}, [], 8.0)
        self.assertEqual([b["kind"] for b in reveal], ["sparkles"])
        fall = render.fx_bursts({"shot": "MEDIUM", "action": "Vern walks"}, [{"act": "fall_over", "start": 1.0}], 4.0)
        self.assertEqual([b["kind"] for b in fall], ["impact"])
        self.assertEqual(render.fx_bursts({"shot": "MEDIUM", "action": "Vern walks"}, [], 4.0), [])

    def test_burst_frames_are_transparent_overlays(self):
        from app.cuberton import fx

        for kind in fx.BURSTS:
            frames = fx.BURSTS[kind](108, 192, seed=1)
            self.assertGreaterEqual(len(frames), 6)
            self.assertEqual(frames[0].mode, "RGBA")
            self.assertEqual(frames[0].getpixel((0, 0))[3], 0)
