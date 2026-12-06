"""Pre-render guards (app/cuberton/guards.py): each test is one lesson from app/cuberton/LESSONS.md."""

import unittest

from app.cuberton import guards


def job(i, **kw):
    base = {"index": i, "plate": {"id": "townhall_long"}, "shot": "MEDIUM", "focus": f"s{i}", "camera": "creep",
            "sky_preset": "day", "cast": [], "talkers": []}
    base.update(kw)
    return base


class GuardTests(unittest.TestCase):
    def test_l2_guests_never_talk(self):
        j = job(1, cast=[{"id": "guest", "uid": "guest0"}], talkers=["guest0"])
        self.assertTrue(any(e.startswith("L2") for e in guards.check_job(j)))

    def test_l6_guests_spaced_and_tags_unique(self):
        j = job(1, cast=[{"id": "guest", "uid": "a", "pos": [0, 0, 0], "tag": "7"},
                         {"id": "guest", "uid": "b", "pos": [1.6, 0, 0], "tag": "7"}])
        errs = guards.check_job(j)
        self.assertTrue(any("apart" in e for e in errs))
        self.assertTrue(any("repeat" in e for e in errs))

    def test_l23_fast_shots_skip_optical_flow(self):
        from app.cuberton import render
        j = job(1, camera="creep", fps=15, actions=[{"who": "a", "act": "hop"}])
        self.assertTrue(render.fast_motion(j))
        self.assertNotIn("minterpolate", render._to30(j))
        self.assertFalse(any(e.startswith("L23") for e in guards.check_job(j)))

    def test_l27_hop_with_moving_camera_is_flat_move(self):
        from app.cuberton import render
        j = job(1, camera="creep", fps=15, frames=24, pad_seconds=0, actions=[{"who": "a", "act": "hop"}])
        self.assertTrue(render.flat_move_needed(j))
        j["flat_move"] = True
        self.assertIn("eval=frame", render.flat_move_vf(j))
        self.assertFalse(render.flat_move_needed(job(2, camera="locked", fps=15, actions=[{"act": "hop"}])))

    def test_l30_stale_plate_not_cached(self):
        import tempfile

        from app.cuberton import render
        with tempfile.TemporaryDirectory() as d:
            j = {"out_dir": d}
            self.assertFalse(render.plate_fresh(j))
            render.stamp_plate(j)
            self.assertTrue(render.plate_fresh(j))
            with open(f"{d}/plate_code.txt", "w") as f:
                f.write("old")
            self.assertFalse(render.plate_fresh(j))

    def test_l35_joe_never_jumps(self):
        j = job(1, actions=[{"who": "narrator_extra", "act": "hop"}])
        self.assertTrue(any(e.startswith("L35") for e in guards.check_job(j)))

    def test_l11_same_setup_run(self):
        jobs = [job(i, focus="g", shot="MEDIUM") for i in range(1, 4)]
        errs, _ = guards.check_sequence(jobs)
        self.assertTrue(any(e.startswith("L11") for e in errs))

    def test_l11_locked_run(self):
        jobs = [job(i, camera="locked") for i in range(1, 6)]
        errs, _ = guards.check_sequence(jobs)
        self.assertTrue(any("locked shots in a row" in e for e in errs))

    def test_l3_one_fly(self):
        errs, _ = guards.check_sequence([job(1, camera="fly"), job(2, camera="fly"), job(3)])
        self.assertTrue(any(e.startswith("L3") for e in errs))

    def test_l12_lone_light_flip(self):
        errs, _ = guards.check_sequence([job(1), job(2, sky_preset="sunset"), job(3)])
        self.assertTrue(any(e.startswith("L12") for e in errs))
        errs, _ = guards.check_sequence([job(1), job(2), job(3, sky_preset="sunset")])
        self.assertTrue(any(e.startswith("L12") for e in errs))

    def test_night_beat_allowed(self):
        errs, _ = guards.check_sequence([job(1), job(2, sky_preset="night"), job(3)])
        self.assertFalse(any(e.startswith("L12") for e in errs))

    def test_clean_plan_passes(self):
        jobs = [job(1, camera="locked"), job(2), job(3, camera="locked", shot="CLOSE-UP"), job(4, camera="pull")]
        errs, _ = guards.check_sequence(jobs)
        self.assertEqual(errs, [])


class TestCaptionBand(unittest.TestCase):
    """L46: captions move above the face on person close-ups; tag-framed Guests keep the normal band."""

    def test_person_closeup_raised(self):
        from app.cuberton import captions
        self.assertTrue(captions.caption_raised({"shot": "CLOSE-UP", "focus": "narrator_extra"}))
        self.assertEqual(captions.caption_band({"shot": "CLOSE-UP", "focus": "narrator_extra"}), (0.2, 0.32))

    def test_tagged_guest_keeps_band(self):
        from app.cuberton import captions
        self.assertFalse(captions.caption_raised({"shot": "REACTION", "focus": "g_50"}))
        self.assertTrue(captions.caption_raised({"shot": "REACTION", "focus": "g_50", "hide_tags": True}))

    def test_override(self):
        from app.cuberton import captions
        self.assertTrue(captions.caption_raised({"shot": "MEDIUM", "focus": "dog", "caption_y": "raised"}))
        self.assertFalse(captions.caption_raised({"shot": "CLOSE-UP", "focus": "narrator_extra", "caption_y": "normal"}))


if __name__ == "__main__":
    unittest.main()
