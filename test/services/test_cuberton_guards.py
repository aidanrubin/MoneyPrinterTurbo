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

    def test_l68_light_cut_is_one_shot(self):
        cam = {"loc": [0, -8, 3], "target": [0, 0, 2]}
        skies = ["dawn", "night", "dawn", "night", "dawn"]
        jobs = [job(i + 1, camera="locked", focus="j", shot="MEDIUM", cam=cam, sky_preset=k) for i, k in enumerate(skies)]
        errs, _ = guards.check_sequence(jobs)
        self.assertFalse([e for e in errs if e.startswith("L11")], errs)

    def test_l68_light_cut_schema(self):
        from app.cuberton import episodes
        cam = {"loc": [0, -8, 3], "target": [0, 0, 2]}
        shots = [{"camera": "locked", "cam": cam, "light": k} for k in ("dawn", "night", "dawn", "night", "dawn")]
        self.assertEqual(episodes.max_shots(shots), episodes.MAX_LIGHT_CUTS)
        shots[2] = dict(shots[2], cam={"loc": [1, -8, 3], "target": [0, 0, 2]})
        self.assertEqual(episodes.max_shots(shots), episodes.MAX_SHOTS_PER_BEAT)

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
    """L46 / M8.13: captions never move unless the plan asks."""

    def test_default_never_raised(self):
        from app.cuberton import captions
        for shot in ({"shot": "CLOSE-UP", "focus": "narrator_extra"}, {"shot": "REACTION", "focus": "g_50"}):
            self.assertFalse(captions.caption_raised(shot))
            self.assertEqual(captions.caption_band(shot), (0.6, 0.72))

    def test_override(self):
        from app.cuberton import captions
        self.assertTrue(captions.caption_raised({"shot": "MEDIUM", "focus": "dog", "caption_y": "raised"}))


class TestTagCards(unittest.TestCase):
    """L52 (gate 06): number tags are cards with a closed outline and no stray strokes, for every digit."""

    def test_every_digit_and_hard_numbers(self):
        from app.cuberton import tag_cards
        for v in [str(d) for d in range(10)] + ["802", "9001", "6208", "888", "6969", "2035"]:
            self.assertEqual(tag_cards.card_problems(tag_cards.draw_card(v)), [], v)

    def test_counters_are_filled(self):
        from app.cuberton import tag_cards
        img = tag_cards.draw_card("8")
        w, h = img.size
        # the 8's lower counter sits on the vertical middle line, about two-thirds down: never see-through
        col = [img.getpixel((w // 2, y))[3] for y in range(h // 2, h - tag_cards.PAD_PX - tag_cards.STROKE_PX)]
        self.assertTrue(all(a > 200 for a in col))


class TestSparkleAvoid(unittest.TestCase):
    """L54 (gate 06, 33's punch): sparkles keep off the face box."""

    def test_no_star_on_face(self):
        from app.cuberton import fx
        box = (0.3, 0.25, 0.7, 0.5)
        frames = fx.sparkle_frames(270, 480, seed=7, avoid=[box])
        for im in frames:
            crop = im.crop((int(box[0] * 270), int(box[1] * 480), int(box[2] * 270), int(box[3] * 480)))
            self.assertIsNone(crop.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox())
        self.assertTrue(any(im.getbbox() for im in frames))


class TestHandPlanSet(unittest.TestCase):
    """L56 (director, batch 5): a hand-planned plate renders on its own set, not the beat's location."""

    def test_plate_brings_its_set(self):
        from app.cuberton.make import apply_hand_plan
        from app.cuberton.render import build_job  # noqa: F401  (build_job keeps a shot location over the plate)
        ep = {"beats": [{"id": 17, "location": "narrator_house", "shots": []}]}
        apply_hand_plan(ep, {"beats": {"17": [{"plate": "townhall_long", "shot": "CLOSE-UP"},
                                              {"plate": "narrator_house", "shot": "MEDIUM"}]}})
        self.assertEqual([s["location"] for s in ep["beats"][0]["shots"]], ["main_street", "narrator_house"])


class TestSparkleAvoidNamedFaces(unittest.TestCase):
    """L58 (gate 07, shot 13): sparkles keep off every named face, not only the focus."""

    def test_named_faces_in_avoid(self):
        import json
        import os
        import tempfile

        from app.cuberton.render import sparkle_avoid
        d = tempfile.mkdtemp()
        json.dump({"face_boxes": [], "named_face_boxes": [{"uid": "narrator_extra", "box": [0.1, 0.2, 0.3, 0.4]}]},
                  open(os.path.join(d, "report.json"), "w"))
        a = sparkle_avoid({"out_dir": d})
        self.assertTrue(any(b[0] <= 0.1 and b[1] <= 0.2 and b[2] >= 0.3 and b[3] >= 0.4 for b in a))


class TestSparkleEveryFaceAndTag(unittest.TestCase):
    """L64 (gate 9, shot 13): sparkles keep off every face and tag box on every burst frame, and refuse a stale report."""

    def test_boxes_and_guard(self):
        import json
        import os
        import tempfile

        from app.cuberton.fx import sparkle_frames
        from app.cuberton.render import RenderError, sparkle_avoid
        d = tempfile.mkdtemp()
        job = {"out_dir": d, "index": 13, "bursts": [{"kind": "sparkles", "at": 0.3}]}
        json.dump({"face_boxes": []}, open(os.path.join(d, "report.json"), "w"))
        with self.assertRaises(RenderError):
            sparkle_avoid(job)
        boxes = [[0.2, 0.3, 0.5, 0.5], [0.6, 0.1, 0.7, 0.2]]
        json.dump({"face_boxes": [], "sparkle_boxes": boxes}, open(os.path.join(d, "report.json"), "w"))
        avoid = sparkle_avoid(job)
        for b in boxes:  # L66: padded, so each box sits inside one avoid box
            self.assertTrue(any(a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3] for a in avoid))
        last = sparkle_frames(200, 356, seed=7, avoid=avoid)[3]
        for x0, y0, x1, y1 in boxes:  # no star pixel inside any box
            crop = last.crop((int(x0 * 200), int(y0 * 356), int(x1 * 200), int(y1 * 356)))
            self.assertLess(max(crop.getchannel("A").getdata()), 40)


class TestPunchMapping(unittest.TestCase):
    """L66 (gate 10): sparkle boxes follow the comp's real punch zoom. Runs the punch filter on a dot."""

    def test_dot_lands_on_mapped_box(self):
        import json
        import os
        import subprocess
        import tempfile

        from PIL import Image, ImageDraw

        from app.cuberton import render
        d = tempfile.mkdtemp()
        json.dump({"face_boxes": [], "sparkle_boxes": [[0.45, 0.47, 0.55, 0.57]], "punch_box": [0.36, 0.46, 0.64, 0.62]},
                  open(os.path.join(d, "report.json"), "w"))
        im = Image.new("RGB", (render.WIDTH, render.HEIGHT), "black")
        ImageDraw.Draw(im).rectangle((render.WIDTH * 0.5 - 6, render.HEIGHT * 0.52 - 6, render.WIDTH * 0.5 + 6,
                                      render.HEIGHT * 0.52 + 6), fill="white")
        im.save(os.path.join(d, "dot.png"))
        job = {"out_dir": d, "punch_at": 0.0, "pad_seconds": 0.0}
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "0.5", "-i", os.path.join(d, "dot.png"),
                        "-vf", "fps=30" + render.punch_vf(job), "-frames:v", "12", os.path.join(d, "o_%02d.png")],
                       check=True)
        o = Image.open(os.path.join(d, "o_12.png")).convert("L").point(lambda v: 255 if v > 128 else 0)
        x0, y0, x1, y1 = o.getbbox()
        cx, cy = (x0 + x1) / 2 / render.WIDTH, (y0 + y1) / 2 / render.HEIGHT
        boxes = render.boxes_at(job, 0.45)
        self.assertTrue(any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in boxes), (cx, cy, boxes[:2]))
        # L67 (reviewer #26 / M8.7): the punch scales about the face centre, so a dot there stays put (< 3% width)
        pcx, pcy = render.punch_center(job)
        ex, ey = render.punch_map(job, 1.27, [0.5, 0.52, 0.5, 0.52])[:2]
        self.assertLess(abs(cx - ex), 0.01)
        self.assertLess(abs(cy - ey), 0.01)
        im2 = Image.new("RGB", (render.WIDTH, render.HEIGHT), "black")
        ImageDraw.Draw(im2).rectangle((render.WIDTH * pcx - 6, render.HEIGHT * pcy - 6, render.WIDTH * pcx + 6,
                                       render.HEIGHT * pcy + 6), fill="white")
        im2.save(os.path.join(d, "dot2.png"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "0.5", "-i", os.path.join(d, "dot2.png"),
                        "-vf", "fps=30" + render.punch_vf(job), "-frames:v", "12", os.path.join(d, "p_%02d.png")],
                       check=True)
        o2 = Image.open(os.path.join(d, "p_12.png")).convert("L").point(lambda v: 255 if v > 128 else 0)
        x0, y0, x1, y1 = o2.getbbox()
        self.assertLess(abs((x0 + x1) / 2 / render.WIDTH - pcx), 0.03)
        self.assertLess(abs((y0 + y1) / 2 / render.HEIGHT - pcy) * render.HEIGHT / render.WIDTH, 0.03)


class TestNightLuma(unittest.TestCase):
    """L63: only night shots get the luma floor."""

    def test_day_skipped(self):
        from app.cuberton.render import night_luma_errors
        self.assertEqual(night_luma_errors({"sky_preset": "day"}, "/nonexistent.mp4"), [])


class TestEmptyTagCard(unittest.TestCase):
    """L59 (director): the EMPTY tag is a card in the number tags' white + #111111 style, never a thin black frame."""

    def test_empty_card(self):
        from app.cuberton import tag_cards
        img = tag_cards.draw_card("")
        self.assertEqual(tag_cards.card_problems(img), [])
        self.assertTrue(tag_cards.card_path("").endswith("_empty.png"))
        w, h = img.size
        self.assertEqual(img.getpixel((w // 2, h // 2))[3], 0)  # the middle stays clear: no digits, no fill


@unittest.skipUnless(__import__("shutil").which("blender"), "needs Blender")
class TestL69InBlender(unittest.TestCase):
    """L69: dressing avoids walk paths; a short breath loop still moves (runs inside Blender)."""

    def test_actor_marks_and_short_loop(self):
        import os
        import subprocess
        code = (
            "import sys; sys.path.insert(0, 'app/cuberton/blender')\n"
            "import bpy, dressing, actions as A\n"
            "job = {'cast': [{'uid': 'a', 'pos': [0, 0, 0], 'yaw': 0}, {'uid': 'b', 'pos': [5, 5, 0]}],\n"
            "       'actions': [{'who': 'a', 'act': 'walk_cycle'}]}\n"
            "m = dressing.actor_marks(job)\n"
            "assert len(m) == 10, len(m)\n"
            "assert min(p.y for p in m) < -11, 'walk path runs along the heading'\n"
            "arm = bpy.data.armatures.new('t'); rig = bpy.data.objects.new('t', arm)\n"
            "bpy.context.scene.collection.objects.link(rig); bpy.context.view_layer.objects.active = rig\n"
            "bpy.ops.object.mode_set(mode='EDIT'); b = arm.edit_bones.new('Torso'); b.tail = (0, 0, 1)\n"
            "bpy.ops.object.mode_set(mode='POSE')\n"
            "A._loop_smooth(rig, 'Torso', 1, 20, 3.2, [{'x': 0}, {'x': -3}], 30)\n"
            "import walk_kit\n"
            "fc = [f for f in walk_kit._fcurves(rig) if 'Torso' in f.data_path and f.array_index == 0][0]\n"
            "vals = [k.co.y for k in fc.keyframe_points]\n"
            "assert max(vals) - min(vals) > 1e-3, vals\n"
            "print('L69 OK')\n")
        code += (
            "import walk_kit\n"
            "bpy.ops.object.mode_set(mode='OBJECT')\n"
            "bpy.ops.wm.open_mainfile(filepath='assets/cuberton/masters/narrator_extra/narrator_extra.blend')\n"
            "import stage_shot as SS\n"
            "rig = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]\n"
            "walk_kit.walk(rig, 1, 20, 30, phase=0.37)\n"
            "y0 = rig.location.y; SS.pin_feet(rig, 1, 24)\n"
            "ys = []\n"
            "for f in range(1, 25):\n"
            "    bpy.context.scene.frame_set(f); ys.append(rig.location.y)\n"
            "assert all(b <= a + 0.02 for a, b in zip(ys, ys[1:])), ys\n"
            "assert ys[-1] < y0 - 1.0, ys\n"
            "print('L70 OK')\n"
            "rig.location.y = 0; SS.add_shadow_pools(bpy.context.scene, {'j': rig})\n"
            "pool = bpy.data.objects['FX_pool_j']; rig.location.y = -7; bpy.context.view_layer.update()\n"
            "assert abs(pool.matrix_world.translation.y - rig.matrix_world.translation.y) < 0.3, 'pool follows walker'\n"
            "print('L71 OK')\n")
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fh:
            fh.write(code)
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        code = code.replace("'app/cuberton/blender'", repr(os.path.join(root, "app/cuberton/blender")))
        with open(fh.name, "w") as out:
            out.write(code)
        r = subprocess.run(["blender", "-b", "--python", fh.name], capture_output=True, text=True, cwd=root)
        os.unlink(fh.name)
        self.assertIn("L69 OK", r.stdout + r.stderr, (r.stdout + r.stderr)[-1500:])
        self.assertIn("L70 OK", r.stdout + r.stderr, (r.stdout + r.stderr)[-1500:])
        self.assertIn("L71 OK", r.stdout + r.stderr, (r.stdout + r.stderr)[-1500:])


if __name__ == "__main__":
    unittest.main()
