"""Build the cuberton standing sets (runs inside Blender; stdlib + bpy only).

blender --background --python build_sets.py -- --spec build_spec.json --out <assets_dir>
        --only corner,bakery,... --fragments <dir>

Each set: simple flat-colored block geometry, cameras CAM_wide and
CAM_medium, floor markers MARK_1..3 in front of CAM_medium, and two empty
plates at 1080x1920. Signs are built BLANK (lettering is composited in post).
Write-once: an existing .blend or plate is never overwritten.
"""

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402, F401

import common as C  # noqa: E402

PLATE_W, PLATE_H = 1080, 1920
WOOD = "#8A5A33"
BOARD = "#C18B5A"
ROAD = "#4A4D52"
SIDEWALK = "#C9CDD2"
GRASS = "#6CC24A"
WHITE = "#F4F4F2"


class SetBuilder:
    def __init__(self, set_id: str, r6: dict):
        self.id = set_id
        self.r6 = r6
        self.coll = bpy.data.collections.new(f"SET_{set_id}")
        bpy.context.scene.collection.children.link(self.coll)
        self.palette = []

    def mat(self, hexc, emissive=0.0):
        if hexc.upper() not in self.palette:
            self.palette.append(hexc.upper())
        return C.material(hexc, self.r6["roughness"], emissive)

    def box(self, name, size, loc, hexc, rot=(0, 0, 0), bevel=0.04, emissive=0.0):
        obj = C.make_block(f"{self.id}_{name}", size, loc, self.mat(hexc, emissive), self.coll, bevel)
        obj.rotation_euler = rot
        return obj

    def cyl(self, name, radius, depth, loc, hexc, rot=(0, 0, 0), segments=32, emissive=0.0):
        return C.make_cylinder(f"{self.id}_{name}", radius, depth, loc, self.mat(hexc, emissive), self.coll,
                               segments=segments, rotation=rot)

    def ground(self, hexc, size=(60, 60), z=-0.05):
        return self.box("ground", (size[0], size[1], 0.1), (0, size[1] / 2.0 - 15, z), hexc, bevel=0)

    def markers(self, z=0.0):
        # In front of CAM_medium, left to right: MARK_1, MARK_2, then MARK_3 slightly behind center.
        for i, (x, y) in enumerate(((-1.7, 0.0), (1.7, 0.0), (0.0, 2.2)), start=1):
            empty = bpy.data.objects.new(f"MARK_{i}", None)
            empty.empty_display_type = "SINGLE_ARROW"
            empty.location = (x, y, z)
            self.coll.objects.link(empty)

    def cameras(self, wide_loc, wide_target, medium_loc=(0, -12.0, 2.8), medium_target=(0, 0, 2.4)):
        wide = C.make_camera("CAM_wide", wide_loc, wide_target, lens=24, collection=self.coll)
        medium = C.make_camera("CAM_medium", medium_loc, medium_target, lens=30, collection=self.coll)
        return wide, medium


def build_corner(b: SetBuilder):
    b.ground(ROAD)
    b.box("sidewalk", (40, 9, 0.2), (0, -1.5, 0.1), SIDEWALK, bevel=0.02)
    b.box("curb", (40, 0.3, 0.25), (0, 3.15, 0.125), "#AEB3B8", bevel=0.02)
    # Crosswalk across the road; the paint stops halfway, at a hedge.
    for i in range(6):
        b.box(f"stripe{i}", (0.6, 3.6, 0.03), (-5.5 + i * 1.1, 5.1, 0.015), WHITE, bevel=0)
    b.box("hedge", (7.4, 1.0, 1.0), (-2.75, 7.4, 0.5), "#2F8F46")
    # Traffic light: pole plus a head with three lit circles.
    b.cyl("pole", 0.12, 4.5, (4.2, 2.6, 2.25), "#33333A")
    b.box("light_head", (0.8, 0.6, 2.0), (4.2, 2.6, 4.5 + 0.6), "#2A2C30")
    for i, (hexc, dz) in enumerate((("#FF3B30", 0.6), ("#FFCC00", 0.0), ("#34C759", -0.6))):
        b.cyl(f"lamp{i}", 0.22, 0.06, (4.2, 2.28, 5.1 + dz), hexc, rot=(math.radians(90), 0, 0), emissive=3.0)
    for i, (x, w, h, hexc) in enumerate(((-9, 6, 7, "#C9B8A3"), (-2.5, 5, 9, "#A9B7C6"),
                                          (3.5, 6, 6, "#D8C8A8"), (10, 6, 8, "#B9A6B8"))):
        b.box(f"building{i}", (w, 5, h), (x, 13.5, h / 2.0), hexc)
        b.box(f"door{i}", (1.2, 0.1, 2.0), (x, 10.95, 1.0), "#5A5F66", bevel=0.01)
    b.markers(z=0.2)
    return b.cameras((0, -20, 7), (0, 6, 2.5), (0, -12, 3.0), (0, 0, 2.6))


def build_bakery(b: SetBuilder):
    b.ground(SIDEWALK)
    b.box("storefront", (12, 2, 7), (0, 5, 3.5), "#F3E3C3")
    b.box("window", (6, 0.05, 2.8), (-1.2, 3.98, 2.2), "#2B2F36", bevel=0)
    b.box("door", (1.6, 0.05, 2.8), (3.6, 3.98, 1.4), "#7A4A21", bevel=0)
    # Awning: alternating red and white slanted slats.
    for i in range(10):
        hexc = "#E63946" if i % 2 == 0 else "#FFFFFF"
        b.box(f"awning{i}", (0.8, 1.6, 0.06), (-3.6 + i * 0.8, 3.3, 4.3), hexc,
              rot=(math.radians(-22), 0, 0), bevel=0.01)
    b.box("sign_board", (6.5, 0.15, 1.1), (0, 3.9, 5.6), "#FFFFFF", bevel=0.03)  # BLANK: text in post
    # Delivery cart, parked at an angle beside the front.
    cart = [
        b.box("cart_body", (1.8, 1.2, 1.0), (0, 0, 0.9), "#B07D4F"),
        b.cyl("cart_wheel0", 0.4, 0.15, (-0.8, 0, 0.4), "#33333A", rot=(0, math.radians(90), 0)),
        b.cyl("cart_wheel1", 0.4, 0.15, (0.8, 0, 0.4), "#33333A", rot=(0, math.radians(90), 0)),
        b.box("cart_handle", (1.6, 0.12, 0.12), (0, 1.1, 1.6), "#33333A"),
        b.box("cart_handle_l", (0.1, 0.6, 0.1), (-0.75, 0.8, 1.45), "#33333A", rot=(math.radians(-25), 0, 0)),
        b.box("cart_handle_r", (0.1, 0.6, 0.1), (0.75, 0.8, 1.45), "#33333A", rot=(math.radians(-25), 0, 0)),
    ]
    pivot = bpy.data.objects.new("bakery_cart", None)
    b.coll.objects.link(pivot)
    for obj in cart:
        obj.parent = pivot
    pivot.location = (6.8, 2.2, 0)
    pivot.rotation_euler = (0, 0, math.radians(28))
    b.markers(z=0.0)
    return b.cameras((0, -16, 5), (0, 3, 2.8))


def build_green(b: SetBuilder):
    b.ground(GRASS)
    b.box("path", (2.4, 30, 0.04), (0, 8, 0.02), "#E6D3A3", bevel=0)
    # Bench: three slats on two legs.
    for i, (y, z, rot) in enumerate(((3.4, 0.9, 0), (3.75, 0.9, 0), (4.05, 1.5, math.radians(-12)))):
        b.box(f"bench_slat{i}", (2.6, 0.3, 0.12), (-4.2, y, z), "#B07D4F", rot=(rot, 0, 0), bevel=0.02)
    for i, x in enumerate((-5.2, -3.2)):
        b.box(f"bench_leg{i}", (0.2, 0.8, 0.85), (x, 3.7, 0.425), "#5C3A21")
    # One tree: cylinder trunk, a PERFECT cube of foliage.
    b.cyl("tree_trunk", 0.3, 2.4, (4.6, 6.0, 1.2), WOOD)
    b.box("tree_foliage", (2.6, 2.6, 2.6), (4.6, 6.0, 2.4 + 1.3), "#2E9E5B", bevel=0.06)
    # One tiny round pond with a thin rim.
    b.cyl("pond", 1.1, 0.05, (3.6, 2.4, 0.03), "#7EC8F2")
    C.make_torus("green_pond_rim", 1.12, 0.06, (3.6, 2.4, 0.05), b.mat("#C9CDD2"), b.coll)
    b.markers(z=0.0)
    return b.cameras((0, -16, 6), (0, 4, 1.5), (0, -12, 2.8), (0, 0, 2.4))


def build_townhall(b: SetBuilder):
    b.ground(SIDEWALK)
    step_h, depth = 0.45, 1.0
    # Five stacked wide steps on the left of the front; the platform behind them.
    for i in range(5):
        top = (i + 1) * step_h
        b.box(f"step{i}", (8.0, 6 - i * depth, top), (-2.5, 3.0 + i * depth + (6 - i * depth) / 2.0, top / 2.0), "#D9D4CC", bevel=0.02)
    platform_top = 5 * step_h
    b.box("platform", (13.0, 4.0, platform_top), (0, 10.0, platform_top / 2.0), "#D9D4CC", bevel=0.02)
    b.box("podium", (1.4, 0.9, 1.3), (0, 9.0, platform_top + 0.65), "#7A4A21")
    # Under the steps (the raised base to their right): a dark recess and a locked green door.
    b.box("base", (4.5, 7.0, platform_top), (3.75, 6.5, platform_top / 2.0), "#C9C3B8", bevel=0.02)
    b.box("recess", (1.5, 0.3, 1.95), (3.75, 2.92, 0.98), "#1E2024", bevel=0)
    b.box("green_door", (1.25, 0.1, 1.75), (3.75, 2.82, 0.9), "#2E9E5B", bevel=0.02)
    b.box("lock", (0.16, 0.08, 0.2), (3.35, 2.74, 0.9), "#F5C542", bevel=0.01)
    for i, x in enumerate((-3.5, 3.5)):
        b.cyl(f"column{i}", 0.45, 5.0, (x, 11.0, platform_top + 2.5), "#EDE9E2")
    b.box("facade", (13.0, 1.0, 7.0), (0, 12.6, platform_top + 3.5), "#E4DED4")
    b.box("roof", (14.0, 2.6, 0.6), (0, 12.0, platform_top + 7.3), "#BFB8AC")
    b.markers(z=0.0)
    return b.cameras((0, -18, 6.5), (0, 6, 2.6))


def build_welcome_sign(b: SetBuilder):
    b.ground("#D9D4CC")
    b.box("grass_strip", (30, 6, 0.1), (0, 3, 0.05), GRASS, bevel=0)
    for i, x in enumerate((-2.4, 2.4)):
        b.box(f"post{i}", (0.4, 0.4, 3.6), (x, 3, 1.8), WOOD)
    b.box("board", (5.6, 0.25, 2.2), (0, 2.9, 2.6), BOARD, bevel=0.06)  # completely BLANK
    cam = C.make_camera("CAM_sign", (0, -6.5, 2.4), (0, 3, 2.4), lens=30, collection=b.coll)
    return cam


BUILDERS = {
    "corner": build_corner,
    "bakery": build_bakery,
    "green": build_green,
    "townhall": build_townhall,
    "welcome_sign": build_welcome_sign,
}


def build_one(set_id: str, spec: dict, out: str, fragments: str):
    if set_id not in BUILDERS:
        raise KeyError(f"no set builder for '{set_id}'")
    C.reset_scene()
    scene = bpy.context.scene
    C.setup_look(scene)
    b = SetBuilder(set_id, spec["r6"])
    files = []
    if set_id == "welcome_sign":
        cam = BUILDERS[set_id](b)
        path = os.path.join(out, "plates", "welcome_sign.png")
        C.render_still(scene, cam, path, PLATE_W, PLATE_H)
        files.append(path)
    else:
        wide, medium = BUILDERS[set_id](b)
        for cam, name in ((wide, "wide"), (medium, "medium")):
            path = os.path.join(out, "plates", f"{set_id}_{name}.png")
            C.render_still(scene, cam, path, PLATE_W, PLATE_H)
            files.append(path)
        scene.camera = medium
        scene.render.resolution_x, scene.render.resolution_y = PLATE_W, PLATE_H
        blend = os.path.join(out, "sets", f"{set_id}.blend")
        C.save_blend(blend)
        files.insert(0, blend)
    entry = {"id": set_id, "palette": b.palette, "files": [os.path.relpath(f, out) for f in files]}
    C.write_fragment(fragments, "location", set_id, entry)
    C.log(f"{set_id}: built")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--spec", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--only", default="")
    p.add_argument("--fragments", required=True)
    args = p.parse_args(C.script_args())
    spec = C.load_spec(args.spec)
    C.configure(spec["look"])
    ids = [x for x in args.only.split(",") if x] or [loc["id"] for loc in spec["locations"]] + ["welcome_sign"]
    for set_id in ids:
        build_one(set_id, spec, args.out, args.fragments)


if __name__ == "__main__":
    main()
