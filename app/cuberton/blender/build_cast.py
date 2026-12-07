"""Build the cuberton cast as classic R6 rigs (runs inside Blender; stdlib + bpy only).

blender --background --python build_cast.py -- --spec build_spec.json --out <assets_dir>
        --only id1,id2 --fragments <dir>

Reads ONLY build_spec.json. Write-once: an existing .blend or still is never
overwritten. Each character gets a manifest fragment in --fragments.
"""

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import common as C  # noqa: E402

BONE_PARENT = {
    "Hips": None,
    "Torso": "Hips",
    "Head": "Torso",
    "Arm.L": "Torso",
    "Arm.R": "Torso",
    "Leg.L": "Hips",
    "Leg.R": "Hips",
}


def descendants(bone: str, parents: dict) -> set:
    out = {bone}
    changed = True
    while changed:
        changed = False
        for child, parent in parents.items():
            if parent in out and child not in out:
                out.add(child)
                changed = True
    return out


class Character:
    """Parts (object, bone, hex) and bone points for one character, before rigging."""

    def __init__(self, char_id: str, collection):
        self.id = char_id
        self.collection = collection
        self.parts = []  # (obj, bone)
        self.palette = []
        self.bones = {}  # name -> [head Vector, tail Vector, parent]
        self.part_info = {}  # part name -> (location, size), for parts placed against others

    def add(self, obj, bone: str, hex_color: str | None):
        self.parts.append((obj, bone))
        if hex_color and hex_color.upper() not in self.palette:
            self.palette.append(hex_color.upper())
        return obj

    def transform(self, matrix: Matrix, bones: set | None = None):
        for obj, bone in self.parts:
            if bones is None or bone in bones:
                obj.matrix_basis = matrix @ obj.matrix_basis
        for name, (head, tail, parent) in self.bones.items():
            if bones is None or name in bones:
                self.bones[name] = [matrix @ head, matrix @ tail, parent]

    def scale(self, s: float):
        if abs(s - 1.0) < 1e-9:
            return
        m = Matrix.Scale(s, 4)
        for obj, _ in self.parts:
            loc, rot, _scl = obj.matrix_basis.decompose()
            obj.data.transform(Matrix.Scale(s, 4))
            obj.matrix_basis = Matrix.Translation(loc * s) @ rot.to_matrix().to_4x4()
            for mod in obj.modifiers:
                if mod.type == "BEVEL":
                    mod.width *= s
        for name, (head, tail, parent) in self.bones.items():
            self.bones[name] = [m @ head, m @ tail, parent]

    def rig(self, name: str):
        arm_data = bpy.data.armatures.new(name)
        rig = bpy.data.objects.new(name, arm_data)
        self.collection.objects.link(rig)
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        for bone_name, (head, tail, _parent) in self.bones.items():
            eb = arm_data.edit_bones.new(bone_name)
            eb.head, eb.tail = head, tail
        for bone_name, (_h, _t, parent) in self.bones.items():
            if parent:
                arm_data.edit_bones[bone_name].parent = arm_data.edit_bones[parent]
        bpy.ops.object.mode_set(mode="OBJECT")
        for obj, bone_name in self.parts:
            bone = arm_data.bones[bone_name]
            parent_mat = bone.matrix_local @ Matrix.Translation((0, bone.length, 0))
            obj.parent = rig
            obj.parent_type = "BONE"
            obj.parent_bone = bone_name
            obj.matrix_parent_inverse = parent_mat.inverted()
        return rig


def _hex(spec, part, default=None):
    return spec["colors"].get(part, default)


def layout(spec: dict, r6: dict) -> dict:
    torso = spec.get("torso", {})
    tw, td, th = torso.get("size", r6["torso_size"])
    top_w = torso.get("top_width", tw)
    bot_w = torso.get("bottom_width", tw)
    legs = spec.get("legs", {})
    if "size" in legs:
        lw, ld, lh = legs["size"]
    else:
        lh = legs.get("height", r6["leg_size"][2])
        lw, ld = min(r6["leg_size"][0], bot_w / 2.0), r6["leg_size"][1]
    arms = spec.get("arms", {})
    if "size" in arms:
        aw, ad, ah = arms["size"]
    else:
        aw, ad = r6["arm_size"][0], r6["arm_size"][1]
        ah = arms.get("height", r6["arm_size"][2])
    head = spec.get("head", {})
    if head.get("shape") == "cube":
        hx, hy, hh = head["size"]
        head_half_depth = hy / 2.0
    else:
        hr = head.get("radius", r6["head_radius"])
        hh = head.get("height", r6["head_height"])
        hx = hy = 2 * hr
        head_half_depth = hr
    torso_top = lh + th
    head_cz = torso_top - r6["head_sink"] + hh / 2.0
    return {
        "top_w": top_w, "bot_w": bot_w, "tw": tw, "td": td, "th": th,
        "lw": lw, "ld": ld, "lh": lh, "aw": aw, "ad": ad, "ah": ah,
        "head_shape": head.get("shape", "barrel"), "hx": hx, "hy": hy, "hh": hh,
        "head_half_depth": head_half_depth,
        "torso_cz": lh + th / 2.0, "torso_top": torso_top,
        "head_cz": head_cz, "head_top": head_cz + hh / 2.0,
        "arm_x": top_w / 2.0 + aw / 2.0, "arm_cz": torso_top - ah / 2.0, "hand_z": torso_top - ah,
        "leg_x": lw / 2.0,
    }


def anchor_point(anchor: str, size, L: dict) -> Vector:
    sx, sy, sz = size
    if anchor == "head_top":
        return Vector((0, 0, L["head_top"] - 0.05 + sz / 2.0))
    if anchor == "head_back":
        return Vector((0, L["head_half_depth"] + sy / 2.0 - 0.12, L["head_top"] + 0.05 - sz / 2.0))
    if anchor == "torso_top_edge":
        return Vector((0, 0, L["torso_top"] - sz / 2.0))
    if anchor == "torso_front":
        return Vector((0, -L["td"] / 2.0 - sy / 2.0 + 0.001, L["torso_cz"]))
    if anchor == "torso_front_lower":
        # Mostly inside the torso; the front bulges out past the torso face.
        return Vector((0, -L["td"] / 2.0 + sy * 0.12, L["torso_cz"] - L["th"] * 0.3))
    if anchor == "torso_back":
        return Vector((0, L["td"] / 2.0 + sy / 2.0 - 0.001, L["torso_cz"]))
    # Paste 15 parts-kit anchors (new characters only; the cast never used these).
    if anchor == "face":
        return Vector((0, -L["head_half_depth"] - sy / 2.0 + 0.02, L["head_cz"]))
    if anchor == "hips":
        return Vector((0, 0, L["lh"] - sz / 2.0 + 0.15))
    if anchor in ("leg_r_top", "leg_l_top"):
        side = -1.0 if anchor == "leg_r_top" else 1.0
        return Vector((side * L["leg_x"], 0, L["lh"] - sz / 2.0 + 0.01))
    if anchor in ("leg_r_foot", "leg_l_foot"):
        side = -1.0 if anchor == "leg_r_foot" else 1.0
        return Vector((side * L["leg_x"], -0.05, sz / 2.0 - 0.01))
    if anchor in ("arm_r_cuff", "arm_l_cuff"):
        side = -1.0 if anchor == "arm_r_cuff" else 1.0
        return Vector((side * L["arm_x"], 0, L["hand_z"] + sz / 2.0 + 0.15))
    if anchor == "hand_r":
        return Vector((-L["arm_x"], -L["ad"] / 2.0 - sy / 2.0, L["hand_z"] + sz / 2.0 - 0.2))
    raise ValueError(f"unknown anchor {anchor!r}")


def build_part(ch: Character, part: dict, L: dict, r6: dict):
    mat = C.material(part["color"], r6["roughness"])
    if part["shape"] == "cylinder":
        size = (2 * part["radius"], 2 * part["radius"], part["height"])
    else:
        size = part["size"]
    loc = anchor_point(part["anchor"], size, L) + Vector(part.get("offset", (0, 0, 0)))
    name = f"{ch.id}_{part['name']}"
    ch.part_info[part["name"]] = (loc.copy(), tuple(size))
    if part.get("drape_over"):
        # Top edge on the chest, bottom edge resting on the front of the named bulge.
        under_loc, under_size = ch.part_info[part["drape_over"]]
        top = Vector((0, -L["td"] / 2.0 - size[1] / 2.0, L["torso_top"] - 0.2))
        # Smallest forward tilt at which the panel's back face clears the whole
        # ellipsoidal bulge (with a small gap) along the panel's full length.
        drop = size[2]
        cy, cz = under_loc.y, under_loc.z
        ry, rz = under_size[1] / 2.0, under_size[2] / 2.0

        def clears(t):
            for i in range(41):
                d = drop * i / 40.0
                z = top.z - d * math.cos(t)
                if abs(z - cz) >= rz:
                    continue
                bulge_front = cy - ry * math.sqrt(1.0 - ((z - cz) / rz) ** 2)
                panel_back = top.y + size[1] / 2.0 - d * math.sin(t)
                if panel_back > bulge_front - 0.03:
                    return False
            return True

        tilt = next((math.radians(a / 4.0) for a in range(0, 321) if clears(math.radians(a / 4.0))), None)
        if tilt is None:
            raise ValueError(f"{ch.id}: '{part['name']}' cannot drape over '{part['drape_over']}' within 80 degrees")
        loc = top + Vector((0, -math.sin(tilt) * drop / 2.0, -math.cos(tilt) * drop / 2.0))
        obj = C.make_block(name, size, loc, mat, ch.collection, r6["bevel"])
        obj.rotation_euler = (-tilt, 0, 0)  # negative X rotation swings the bottom edge forward (-Y)
        ch.add(obj, part["bone"], part["color"])
        return
    if part["shape"] == "box":
        obj = C.make_block(name, size, loc, mat, ch.collection, r6["bevel"])
    elif part["shape"] == "sphere":
        obj = C.make_sphere(name, size, loc, mat, ch.collection)
    elif part["shape"] == "cylinder":
        obj = C.make_cylinder(name, part["radius"], part["height"], loc, mat, ch.collection, bevel=r6["bevel"])
    else:
        raise ValueError(f"{ch.id}: unknown part shape {part['shape']!r}")
    ch.add(obj, part["bone"], part["color"])


# ---------------------------------------------------------------- hats
# goopie hats are molded to the head: the crown wraps the top of the block head (sinking past the
# head top, so no gap ever shows) and the brim grows out of the crown's bottom edge. Every piece
# rides the Head bone. The spec's sizes give the colour and kind; the head decides the fit.

HAT_SINK = 0.15  # how far a crown reaches down over the head (stays above the brows, keeps the eyes lit)


def build_hats_r15(ch: Character, cid: str, hats: list, collection, r15, r6: dict):
    head_cz = r15.NECK_Z + r15.HEAD / 2
    top = head_cz + r15.HEAD / 2
    hh = r15.HEAD / 2
    for part in hats:
        name, color = part["name"], part["color"]
        mat = C.material(color, r6["roughness"])
        off = part.get("offset", [0, 0, 0])
        if "brim" in name:
            back = off[1] > 0  # a backwards cap
            sx, depth = part["size"][0] * 0.95, part["size"][1]
            y = (hh + 0.07 + depth / 2 - 0.06) * (1 if back else -1)
            z = top - HAT_SINK + 0.1
            obj = C.make_block(f"{cid}_{name}", (sx, depth, 0.07), (0, y, z), mat, collection, 0.03)
            # front brims tip up so both eyes and brows stay in view (review of sheet 15); backwards brims tip down
            obj.rotation_euler = (math.radians(-10 if not back else -7), 0, 0)
            ch.add(obj, "Head", color)
        elif part["shape"] == "cylinder":  # chef's band: a ring around the head top
            band_h = part["height"]
            z = top - HAT_SINK + band_h / 2
            obj = C.make_cylinder(f"{cid}_{name}", hh + 0.17, band_h, (0, 0, z), mat, collection, segments=40,
                                  bevel=0.03)
            ch.add(obj, "Head", color)
            ch.part_info[name] = ((0, 0, z), (2 * hh + 0.34, 2 * hh + 0.34, band_h))
        elif part["shape"] == "sphere":  # a puff resting on (and sunk into) the piece below it
            below = next((v for k, v in ch.part_info.items() if k in ("hat",)), None)
            base = below[0][2] + below[1][2] / 2 if below else top
            sx, sy, sz = part["size"]
            obj = C.make_sphere(f"{cid}_{name}", (sx, sy, sz), (0, 0, base + sz * 0.28), mat, collection)
            ch.add(obj, "Head", color)
        else:  # a cap crown: a rounded shell one size bigger than the head, sunk over its top
            crown_h = max(part["size"][2], 0.35) + HAT_SINK - 0.05
            w = r15.HEAD + 0.14
            z = top - HAT_SINK + crown_h / 2
            obj = C.make_block(f"{cid}_{name}", (w, w, crown_h), (0, 0.01, z), mat, collection, 0.24)
            ch.add(obj, "Head", color)
            btn = C.make_cylinder(f"{cid}_{name}_button", 0.1, 0.08, (0, 0.01, z + crown_h / 2 + 0.01), mat,
                                  collection, segments=16, bevel=0.02)
            ch.add(btn, "Head", color)


# ---------------------------------------------------------------- props
# Built in the arm-down frame: the hand is the arm block's bottom end; a
# signature pose rotates the arm (and its prop) afterwards.

def make_prop(ch: Character, prop: dict, L: dict, r6: dict):
    side = -1.0 if prop["bone"] == "Arm.R" else 1.0  # character faces -Y: right hand at -X
    hx, hz = side * L["arm_x"], L["hand_z"]
    front = -L["ad"] / 2.0 - 0.12
    mat = C.material(prop["color"], r6["roughness"])
    col, bone, hexc = ch.collection, prop["bone"], prop["color"]
    rot_x90 = (math.radians(90), 0, 0)
    kind = prop["type"]
    n = f"{ch.id}_prop"

    if kind == "key":
        ch.add(C.make_block(f"{n}_shaft", (0.16, 0.16, 0.9), (hx, front, hz + 0.25), mat, col), bone, hexc)
        ch.add(C.make_torus(f"{n}_bow", 0.30, 0.09, (hx, front, hz + 0.7 + 0.28), mat, col, rotation=rot_x90), bone, hexc)
        ch.add(C.make_block(f"{n}_tooth1", (0.24, 0.12, 0.12), (hx + side * -0.16, front, hz - 0.12), mat, col), bone, hexc)
        ch.add(C.make_block(f"{n}_tooth2", (0.18, 0.12, 0.12), (hx + side * -0.13, front, hz + 0.08), mat, col), bone, hexc)
    elif kind == "rolling_pin":
        # held by one handle in the fist, the roller across the front of the body (review 3: pin in his hand)
        rot_y90 = (0, math.radians(90), 0)
        cx = hx - side * 1.35
        ch.add(C.make_cylinder(f"{n}_roller", 0.2, 2.0, (cx, front - 0.15, hz), mat, col, rotation=rot_y90), bone, hexc)
        for i, dx in enumerate((-1.2, 1.2)):
            ch.add(C.make_cylinder(f"{n}_handle{i}", 0.08, 0.42, (cx + dx, front - 0.15, hz), mat, col,
                                   rotation=rot_y90, bevel=0.01), bone, hexc)
    elif kind == "dumbbell":
        ch.add(C.make_cylinder(f"{n}_bar", 0.09, 1.1, (hx, 0, hz - 0.15), mat, col, rotation=rot_x90, bevel=0.01), bone, hexc)
        for i, dy in enumerate((-0.55, 0.55)):
            ch.add(C.make_cylinder(f"{n}_weight{i}", 0.55, 0.32, (hx, dy, hz - 0.15), mat, col, rotation=rot_x90), bone, hexc)
    elif kind == "handbag":
        bx, by, top = hx + side * 0.3, -0.05, hz - 0.15
        ch.add(C.make_block(f"{n}_bag", (1.1, 0.45, 1.2), (bx, by, top - 0.6), mat, col), bone, hexc)
        ch.add(C.make_torus(f"{n}_handle", 0.42, 0.07, (bx, by, top), mat, col, rotation=rot_x90), bone, hexc)
    elif kind == "paddle":
        handle_mat = C.material(prop["handle_color"], r6["roughness"])
        ch.add(C.make_block(f"{n}_handle", (0.18, 0.18, 0.8), (hx, -0.05, hz - 0.25), handle_mat, col), bone, prop["handle_color"])
        ch.add(C.make_cylinder(f"{n}_octagon", 0.78, 0.12, (hx, -0.05, hz - 0.65 - 0.74), mat, col, segments=8,
                               rotation=(math.radians(90), math.radians(22.5), 0)), bone, hexc)
    elif kind == "scissors":
        cy, cz = front - 0.05, hz - 0.6
        for i, ang in enumerate((18, -18)):
            blade = C.make_tapered_block(f"{n}_blade{i}", 0.16, 0.04, 0.05, 1.1, (hx, cy, cz), mat, col, bevel=0.01)
            blade.rotation_euler = (0, math.radians(ang), 0)
            ch.add(blade, bone, hexc)
        for i, dx in enumerate((-0.24, 0.24)):
            ch.add(C.make_torus(f"{n}_ring{i}", 0.20, 0.05, (hx + dx, cy, hz + 0.12), mat, col, rotation=rot_x90), bone, hexc)
    elif kind == "lollipop":
        base = hz - 0.1
        # out in front of the fist, clear of the sleeve (review 3: the stick read as a strap across the face)
        fy = front - 0.32
        ch.add(C.make_cylinder(f"{n}_stick", 0.06, 0.75, (hx, fy, base + 0.375), mat, col, bevel=0.01), bone, hexc)
        ch.add(C.make_cylinder(f"{n}_disc", 0.5, 0.12, (hx, fy, base + 0.75 + 0.45), mat, col, rotation=rot_x90), bone, hexc)
    elif kind == "leash":
        pass  # built after scaling, once the dog stands at her side (see build_leash)
    else:
        raise ValueError(f"{ch.id}: unknown prop type {kind!r}")


# ---------------------------------------------------------------- bodies

def build_r6(spec: dict, r6: dict, collection, face_png: str) -> Character:
    ch = Character(spec["id"], collection)
    L = layout(spec, r6)
    rough, bevel = r6["roughness"], r6["bevel"]
    head_hex, torso_hex = _hex(spec, "head"), _hex(spec, "torso")
    arms_hex, legs_hex = _hex(spec, "arms"), _hex(spec, "legs")
    cid = spec["id"]

    for side, bone in ((-1, "Leg.R"), (1, "Leg.L")):
        ch.add(C.make_block(f"{cid}_{bone}", (L["lw"], L["ld"], L["lh"]), (side * L["leg_x"], 0, L["lh"] / 2.0),
                            C.material(legs_hex, rough), collection, bevel), bone, legs_hex)
    torso_mat = C.material(torso_hex, rough)
    if abs(L["top_w"] - L["bot_w"]) > 1e-6:
        torso = C.make_tapered_block(f"{cid}_torso", L["top_w"], L["bot_w"], L["td"], L["th"],
                                     (0, 0, L["torso_cz"]), torso_mat, collection, bevel)
    else:
        torso = C.make_block(f"{cid}_torso", (L["tw"], L["td"], L["th"]), (0, 0, L["torso_cz"]), torso_mat, collection, bevel)
    ch.add(torso, "Torso", torso_hex)
    for side, bone in ((-1, "Arm.R"), (1, "Arm.L")):
        ch.add(C.make_block(f"{cid}_{bone}", (L["aw"], L["ad"], L["ah"]), (side * L["arm_x"], 0, L["arm_cz"]),
                            C.material(arms_hex, rough), collection, bevel), bone, arms_hex)
    head_mat = C.material(head_hex, rough)
    if L["head_shape"] == "cube":
        head = C.make_block(f"{cid}_head", (L["hx"], L["hy"], L["hh"]), (0, 0, L["head_cz"]), head_mat, collection, 0.12)
        fw, fh = r6["face_plane"][0] * 1.3, r6["face_plane"][1] * 1.3
    else:
        head = C.make_barrel_head(f"{cid}_head", L["hx"] / 2.0, L["hh"], (0, 0, L["head_cz"]), head_mat, collection)
        fw, fh = r6["face_plane"]
    ch.add(head, "Head", head_hex)
    face = C.make_plane(f"{cid}_face", fw, fh, (0, -L["head_half_depth"] - r6["face_proud"], L["head_cz"]),
                        C.decal_material(f"{cid}_face_decal", face_png), collection, rotation=(math.radians(90), 0, 0))
    ch.add(face, "Head", None)

    for part in spec.get("parts", []):
        build_part(ch, part, L, r6)
    if spec.get("prop"):
        make_prop(ch, spec["prop"], L, r6)

    ch.bones = {
        "Hips": [Vector((0, 0, L["lh"])), Vector((0, 0, L["lh"] + 0.5)), None],
        "Torso": [Vector((0, 0, L["lh"])), Vector((0, 0, L["torso_top"])), "Hips"],
        "Head": [Vector((0, 0, L["torso_top"])), Vector((0, 0, L["head_top"])), "Torso"],
        "Arm.R": [Vector((-L["arm_x"], 0, L["torso_top"])), Vector((-L["arm_x"], 0, L["hand_z"])), "Torso"],
        "Arm.L": [Vector((L["arm_x"], 0, L["torso_top"])), Vector((L["arm_x"], 0, L["hand_z"])), "Torso"],
        "Leg.R": [Vector((-L["leg_x"], 0, L["lh"])), Vector((-L["leg_x"], 0, 0)), "Hips"],
        "Leg.L": [Vector((L["leg_x"], 0, L["lh"])), Vector((L["leg_x"], 0, 0)), "Hips"],
    }

    # Signature pose, baked: rotate each posed bone's parts and bones about its joint.
    pivots = {
        "Torso": Vector((0, 0, L["lh"])),
        "Arm.R": Vector((-L["arm_x"], 0, L["torso_top"] - 0.4)),
        "Arm.L": Vector((L["arm_x"], 0, L["torso_top"] - 0.4)),
    }
    for bone, degrees in spec.get("pose", {}).items():
        ch.transform(C.rotation_about(pivots[bone], "X", degrees), descendants(bone, BONE_PARENT))

    ch.scale(spec.get("height_scale", 1.0))
    ch.layout = L
    return ch


# R15 look (Character-Kit-Specs.md, Drizzle-Style-Specs.md): per-character hair, 3D layer and shoes.
# Anything not listed gets a style picked from its colors (see r15_style).
R15_STYLE = {
    "marla": {"hair": "fluffy", "hair_color": "#2A1B12", "layer": "jacket", "shirt": "#FFFFFF",
              "shirt_print": "zip", "print_color": "#F5C542", "shoes": "#26282E"},
    "bruno": {"hair": "buzz", "hair_color": "#3B2A1E", "layer": "none", "pants_kind": "fabric", "shoes": "#5C3A21"},
    "brick": {"hair": "buzz", "hair_color": "#17181C", "layer": "hoodie", "pants_kind": "sweats", "sneakers": "#FFFFFF",
              "height_scale": 1.15},
    "pearl": {"hair": "ponytail", "hair_color": "#C9CDD2", "layer": "sweater", "pants_kind": "fabric", "pants": "#6B6F78",
              "height_scale": 0.92, "shoes": "#7A4A21"},
    "wren": {"hair": "messy_fringe", "hair_color": "#1E1410", "layer": "jacket", "shirt": "#2B6FB0", "shoes": "#26282E"},
    "sal": {"hair": "wolf_cut", "hair_color": "#20242A", "layer": "jacket", "shirt": "#FFFFFF", "shoes": "#26282E",
            "height_scale": 1.03},
    "pip": {"hair": "spiky", "hair_color": "#3B2A1E", "layer": "hoodie", "pants_kind": "denim", "sneakers": "#EF3E36",
            "height_scale": 0.85},
    "fern": {"hair": "long_wavy", "hair_color": "#23272E", "layer": "sweater", "pants_kind": "denim",
             "sneakers": "#FFFFFF"},
    "narrator_extra": {"hair": "messy_fringe", "hair_color": "#5C3A21", "layer": "hoodie", "shirt": "#C9A27A", "pants_kind": "sweats",
                       "sneakers": "#FFFFFF"},
}
HAIR_PART_NAMES = ("hair", "bun")


def _hair_under(hats: list, st: dict) -> str:
    """Short hair under a cap shows at the sides; a chef's band covers the head all round (hair would poke out)."""
    if not hats:
        return st.get("hair", "messy_fringe")
    return "none" if any(p.get("shape") == "cylinder" for p in hats) else "buzz"


def r15_style(spec: dict) -> dict:
    st = dict(R15_STYLE.get(spec["id"], {}))
    if not st and spec.get("r15"):  # generated townsfolk carry their own pick (render.extra_spec)
        return dict(spec["r15"])
    if not st:  # kit characters: a stable pick from the id
        import zlib

        h = zlib.crc32(spec["id"].encode())
        st = {"hair": ("messy_fringe", "wolf_cut", "fluffy", "layered_bob", "spiky", "buzz")[h % 6],
              "layer": ("hoodie", "jacket", "sweater", "none")[(h // 7) % 4], "pants_kind": ("denim", "sweats")[h % 2],
              "sneakers": ("#FFFFFF", "#26282E", "#EF3E36")[(h // 3) % 3]}
        hair_part = next((p for p in spec.get("parts", []) if p.get("name", "").startswith(HAIR_PART_NAMES)), None)
        st["hair_color"] = hair_part["color"] if hair_part else "#3B2A1E"
    return st


def build_apron(ch, cid, hexc, collection, r15):
    col = C.material(hexc, 0.6)
    trim = C.material("#E8433F", 0.5)
    front = -r15.TORSO_D / 2 - 0.06
    belly_out = 0.3 if any(o.name == f"{cid}_belly" for o, _b in ch.parts) else 0.0
    parts = [
        ("apron_bib", (1.1, 0.1, 1.3), (0, front - belly_out, r15.SHOULDER_Z - 0.8), col, 0.04),
        ("apron_skirt", (1.75, 0.12, 1.35), (0, front - belly_out, r15.HIP_Z + 0.2), col, 0.05),
        ("apron_pocket", (0.9, 0.06, 0.4), (0, front - belly_out - 0.08, r15.HIP_Z + 0.05), trim, 0.03),
        ("apron_strap", (1.2, 0.08, 0.16), (0, front + 0.02, r15.SHOULDER_Z - 0.1), col, 0.03),
        ("apron_tie", (2.05, 0.1, 0.18), (0, 0, r15.HIP_Z + 0.75), col, 0.03),
    ]
    for name, size, loc, m, bev in parts:
        o = C.make_block(f"{cid}_{name}", size, loc, m, collection, bevel=bev)
        if name == "apron_tie":  # a band around the waist: a thin shell just outside the torso
            o.scale = (1.0, (r15.TORSO_D + 0.16 + belly_out) / 0.1, 1.0)
            o.location.y -= belly_out / 2
            o.display_type = "TEXTURED"
        ch.add(o, "Torso", None)


def build_r15(spec: dict, r6: dict, collection, face_png: str) -> Character:
    """The R15 blocky body with textured clothes, a 3D layer and lock hair (r15.py), on the same seven-bone rig
    the action library knows (plus Forearm and Shin bones so elbows and knees can bend later)."""
    import r15

    ch = Character(spec["id"], collection)
    L = layout(spec, r6)
    cid = spec["id"]
    st = r15_style(spec)
    shirt = st.get("shirt", _hex(spec, "torso"))
    hats = [p for p in spec.get("parts", []) if p.get("anchor") == "head_top" and not p["name"].startswith(HAIR_PART_NAMES)]
    rspec = {"id": cid, "skin": _hex(spec, "head"), "shirt": shirt, "pants": st.get("pants", _hex(spec, "legs")),
             "pants_kind": st.get("pants_kind", "fabric"), "shoes": st.get("shoes", "#26282E"),
             "sneakers": st.get("sneakers"), "hair": _hair_under(hats, st),
             "hair_color": st.get("hair_color", "#3B2A1E"), "layer": st.get("layer", "none"),
             "layer_color": _hex(spec, "torso"), "shirt_print": st.get("shirt_print"),
             "print_color": st.get("print_color", "#FFFFFF"), "face_png": face_png,
             "face_size": tuple(x * 1.25 for x in r6["face_plane"]), "elbow_bend": 6,
             "long_sleeves": _hex(spec, "arms") != _hex(spec, "head")}
    parts = r15.build_character(rspec, collection)
    elbow_z = r15.SHOULDER_Z - r15.UPPER_ARM_H
    knee_z = r15.FOOT_H + r15.LOWER_LEG_H
    for key, obj in parts.items():
        loc = obj.matrix_basis.translation
        side = "R" if loc.x < 0 else "L"
        if ("hood" in obj.name and "hoodie_" not in obj.name) or "string" in obj.name or "hoodie_hem" in obj.name:
            bone = "Torso"  # the lowered hood and the hem ride the chest; hoodie sleeves follow the arms below
        elif abs(loc.x) >= 1.0 and loc.z < r15.SHOULDER_Z + 0.1:
            bone = f"Forearm.{side}" if loc.z < elbow_z else f"Arm.{side}"
        elif loc.z < r15.HIP_Z - 0.05:
            bone = f"Shin.{side}" if loc.z < knee_z else f"Leg.{side}"
        elif loc.z > r15.SHOULDER_Z + 0.1:
            bone = "Head"
        else:
            bone = "Torso"
        ch.add(obj, bone, None)
    for hexc in (_hex(spec, "head"), _hex(spec, "torso"), _hex(spec, "legs"), spec["signature_color"]):
        if hexc and hexc.upper() not in ch.palette:
            ch.palette.append(hexc.upper())
    # hats, vests and aprons sit on the R15 body, not on the old R6 layout (the R6 head top floats above it)
    head_cz = r15.NECK_Z + r15.HEAD / 2
    L15 = dict(L, torso_top=r15.SHOULDER_Z, torso_cz=r15.HIP_Z + (r15.SHOULDER_Z - r15.HIP_Z) / 2, td=r15.TORSO_D,
               head_cz=head_cz, head_top=head_cz + r15.HEAD / 2 + (0.08 if rspec["hair"] != "none" else 0),
               head_half_depth=r15.HEAD / 2, lh=r15.HIP_Z, arm_x=1.5, ad=r15.ARM_D,
               hand_z=r15.SHOULDER_Z - r15.UPPER_ARM_H - r15.LOWER_ARM_H - r15.HAND_H * 0.5)
    for part in spec.get("parts", []):
        if part["name"].startswith(HAIR_PART_NAMES):
            continue
        if part["name"] == "belly":  # R6 belly ball: on R15 a soft rounded front instead (goopie: no floating balls)
            col = C.material(part.get("color") or shirt, 0.5)
            b = C.make_block(f"{cid}_belly", (r15.TORSO_W * 0.86, 0.32, 1.5),
                             (0, -r15.TORSO_D / 2 - 0.12, r15.HIP_Z + 0.85), col, collection, bevel=0.14)
            ch.add(b, "Torso", None)
            continue
        if part["name"] == "apron":  # a real 3D apron: bib, skirt, pocket and neck strap, hugging the body
            build_apron(ch, cid, part.get("color") or "#FFFFFF", collection, r15)
            continue
        if part in hats:
            continue  # molded onto the head below
        build_part(ch, part, L15, r6)
    if hats:
        build_hats_r15(ch, cid, hats, collection, r15, r6)
    if spec.get("prop"):
        make_prop(ch, spec["prop"], L15, r6)  # in the R15 hand, not where the R6 hand was
    # The skeleton follows the R15 body (joints at its real hip, shoulder, elbow and knee heights), so
    # limbs bend at the joints and sitting folds at the hips. The R6 layout was used here before.
    elbow_z, knee_z = r15.SHOULDER_Z - r15.UPPER_ARM_H, r15.FOOT_H + r15.LOWER_LEG_H
    hip, sh, ax, lx = r15.HIP_Z, r15.SHOULDER_Z - 0.25, 1.5, 0.5
    hand_z = r15.SHOULDER_Z - r15.UPPER_ARM_H - r15.LOWER_ARM_H - r15.HAND_H
    ch.bones = {
        "Hips": [Vector((0, 0, hip)), Vector((0, 0, hip + 0.5)), None],
        "Torso": [Vector((0, 0, hip)), Vector((0, 0, r15.SHOULDER_Z)), "Hips"],
        "Head": [Vector((0, 0, r15.NECK_Z)), Vector((0, 0, L15["head_top"])), "Torso"],
        "Arm.R": [Vector((-ax, 0, sh)), Vector((-ax, 0, elbow_z)), "Torso"],
        "Arm.L": [Vector((ax, 0, sh)), Vector((ax, 0, elbow_z)), "Torso"],
        "Forearm.R": [Vector((-ax, 0, elbow_z)), Vector((-ax, 0, hand_z)), "Arm.R"],
        "Forearm.L": [Vector((ax, 0, elbow_z)), Vector((ax, 0, hand_z)), "Arm.L"],
        "Leg.R": [Vector((-lx, 0, hip)), Vector((-lx, 0, knee_z)), "Hips"],
        "Leg.L": [Vector((lx, 0, hip)), Vector((lx, 0, knee_z)), "Hips"],
        "Shin.R": [Vector((-lx, 0, knee_z)), Vector((-lx, 0, 0)), "Leg.R"],
        "Shin.L": [Vector((lx, 0, knee_z)), Vector((lx, 0, 0)), "Leg.L"],
    }
    # props held in the hand ride the forearm
    ch.parts = [(o, ("Forearm." + b[-1]) if b in ("Arm.R", "Arm.L") and o.name.startswith(f"{cid}_prop") else b)
                for o, b in ch.parts]
    pivots = {"Torso": Vector((0, 0, hip)), "Arm.R": Vector((-ax, 0, sh)), "Arm.L": Vector((ax, 0, sh))}
    parent = dict(BONE_PARENT, **{"Forearm.R": "Arm.R", "Forearm.L": "Arm.L", "Shin.R": "Leg.R", "Shin.L": "Leg.L"})
    # Review 3: a baked rest pose (mesh rotated, bones not) leaves the raised arm floating off the shoulder on
    # R15. The pose is now an idle style keyed on the bones (actions.CAST_IDLE), so R15 rests arms-down.
    del pivots, parent
    ch.scale(st.get("height_scale", spec.get("height_scale", 1.0)))
    ch.layout = L
    return ch


def pet_polish(ch, prefix: str, collection, head_c: Vector, hx: float, hy: float, hz: float, body_hex: str,
               nose: bool = True):
    """Drizzle-style pet face (Dec 4 animal molds): big glossy 3D eyes with a white catch-light over the decal's
    eyes, and a glossy nose; the decal keeps the mouth and expressions."""
    front = head_c.y - hy / 2
    glossy = C.material("#1A1A1F", 0.12)
    shine = C.material("#FFFFFF", 0.2, 0.6)
    for i, sx in enumerate((-1, 1)):
        eye = C.make_sphere(f"{prefix}_eye{i}", (0.16 * hx, 0.08 * hy, 0.21 * hz),
                            head_c + Vector((sx * 0.12 * hx, -hy / 2 - 0.012, 0.05 * hz)), glossy, collection)
        ch.add(eye, "Head", None)
        hl = C.make_sphere(f"{prefix}_eye_shine{i}", (0.05 * hx, 0.03 * hy, 0.05 * hz),
                           head_c + Vector((sx * 0.12 * hx + 0.03 * hx, -hy / 2 - 0.045, 0.1 * hz)), shine, collection)
        ch.add(hl, "Head", None)
    if nose:
        n = C.make_sphere(f"{prefix}_nose", (0.13 * hx, 0.07 * hy, 0.08 * hz),
                          Vector((head_c.x, front - 0.02, head_c.z - 0.04 * hz)), glossy, collection)
        ch.add(n, "Head", None)


def build_dog(spec: dict, r6: dict, collection, face_png: str, origin=(0, 0, 0), name_prefix="dog") -> Character:
    """Dice, goopie creature recipe (review 2, Dec 4): soft 20-25% bevels, big head, light snout with a pink nose,
    pink cheeks, a light chest patch, stubby legs, floppy ears. Glossy eyes from pet_polish; the decal sits behind
    the snout so only its eyes/brows read."""
    ch = Character(name_prefix, collection)
    hexc = spec["colors"]["body"]
    light = spec["colors"].get("muzzle", "#F4DDB8")
    dark = spec["colors"].get("ears", "#B9803F")
    pink = spec["colors"].get("nose", "#F27A9B")
    cheek = spec["colors"].get("cheeks", "#F7A6B8")
    mats = {}

    def mat(hx):
        if hx not in mats:
            mats[hx] = C.material(hx, r6["roughness"])
        return mats[hx]

    o = Vector(origin)

    def block(name, size, loc, bone, color=None, bev=None, rot=None):
        color = color or hexc
        bev = bev if bev is not None else 0.24 * min(size)
        obj = C.make_block(f"{name_prefix}_{name}", size, o + Vector(loc), mat(color), collection, bev)
        if rot:
            obj.rotation_euler = tuple(math.radians(a) for a in rot)
        ch.add(obj, bone, color)
        return obj

    leg_h = 0.24
    block("body", (0.86, 0.98, 0.7), (0, 0.04, leg_h + 0.33), "Body")
    block("chest", (0.42, 0.06, 0.34), (0, -0.46, leg_h + 0.26), "Body", light, 0.025)
    for i, (x, y) in enumerate(((-0.25, -0.3), (0.25, -0.3), (-0.25, 0.36), (0.25, 0.36))):
        block(f"leg{i}", (0.26, 0.28, leg_h + 0.06), (x, y, (leg_h + 0.06) / 2), "Body")
        block(f"paw{i}", (0.28, 0.3, 0.1), (x, y - 0.02, 0.05), "Body", light, 0.03)
    hc = Vector((0, -0.5, 1.12))
    hx, hy, hz = 0.8, 0.7, 0.7
    block("head", (hx, hy, hz), tuple(hc), "Head")
    sn_y = hc.y - hy / 2 - 0.07
    block("snout", (0.42, 0.2, 0.34), (0, sn_y, hc.z - 0.12), "Head", light, 0.06)
    nose = C.make_sphere(f"{name_prefix}_nose", (0.105, 0.06, 0.07), o + Vector((0, sn_y - 0.1, hc.z - 0.08)),
                         C.material(pink, 0.18), collection)
    ch.add(nose, "Head", None)
    for i, sx in enumerate((-1, 1)):  # little "w" smile under the nose
        m = C.make_block(f"{name_prefix}_mouth{i}", (0.075, 0.02, 0.026), o + Vector((sx * 0.032, sn_y - 0.105, hc.z - 0.2)),
                         mat("#4A2A1E"), collection, 0.008)
        m.rotation_euler = (0, math.radians(-sx * 28), 0)
        ch.add(m, "Head", None)
    for i, sx in enumerate((-1, 1)):
        c = C.make_sphere(f"{name_prefix}_cheek{i}", (0.075, 0.02, 0.05),
                          o + Vector((sx * 0.27, hc.y - hy / 2 - 0.01, hc.z - 0.1)), mat(cheek), collection)
        ch.add(c, "Head", None)
        block(f"ear{i}", (0.2, 0.12, 0.3), (sx * 0.36, hc.y + 0.06, hc.z + 0.4), "Head", dark, 0.05,
              rot=(0, sx * 32, 0))
    block("tail", (0.14, 0.14, 0.3), (0, 0.56, leg_h + 0.6), "Body", rot=(-30, 0, 0))
    # eyes-and-brows band of the decal only (top 55%): the snout carries the mouth
    face = C.make_plane(f"{name_prefix}_face", 0.56, 0.31 * 0.55, o + Vector((0, hc.y - hy / 2 - 0.004, hc.z + 0.21)),
                        C.decal_material(f"{name_prefix}_face_decal", face_png), collection,
                        rotation=(math.radians(90), 0, 0))
    for loop_uv in face.data.uv_layers[0].data:
        loop_uv.uv[1] = 0.45 + loop_uv.uv[1] * 0.55
    ch.add(face, "Head", None)
    pet_polish(ch, name_prefix, collection, o + hc + Vector((0, 0, 0.15)), hx, hy, hz, hexc, nose=False)
    ch.bones = {
        "Body": [o + Vector((0, 0.4, leg_h + 0.33)), o + Vector((0, -0.3, leg_h + 0.33)), None],
        "Head": [o + Vector((0, -0.3, hc.z - 0.2)), o + Vector((0, -0.8, hc.z - 0.2)), "Body"],
    }
    return ch


def build_creature(spec: dict, r6: dict, collection, face_png: str, origin=(0, 0, 0), name_prefix=None) -> Character:
    """The creature mold: Dice's dog rig (Body + Head bones) with a body plan from the spec.
    spec["body"] = {scale, body [x,y,z], legs (count 0|4), leg [x,y,z], head [x,y,z], head_z, ears block|wedge|none,
    tail block|thin|none, paws hex}; spec["extras"] = parts {name, shape box|cylinder|sphere, size, color, offset, bone,
    rotation} placed relative to the body origin before scaling."""
    name_prefix = name_prefix or spec["id"]
    ch = Character(name_prefix, collection)
    b = dict(spec.get("body", {}))
    sc = float(b.get("scale", 1.0))
    hexc = spec["colors"]["body"]
    mat = C.material(hexc, r6["roughness"])
    o = Vector(origin)
    bev = 0.1
    bx, by, bz = b.get("body", (0.85, 0.85, 0.85))
    lx, ly, lz = b.get("leg", (0.22, 0.22, 0.35))
    hx, hy, hz = b.get("head", (0.6, 0.6, 0.6))
    nlegs = int(b.get("legs", 4))
    body_z = (lz if nlegs else 0) + bz / 2
    head_z = b.get("head_z", body_z + bz / 2)
    head_y = -(by / 2) - hy * 0.25

    def block(name, size, loc, bone, color=None, rot=None):
        m = mat if color is None else C.material(color, r6["roughness"])
        obj = C.make_block(f"{name_prefix}_{name}", size, o + Vector(loc), m, collection, bev)
        if rot:
            obj.rotation_euler = tuple(math.radians(a) for a in rot)
        ch.add(obj, bone, color or hexc)
        return obj

    block("body", (bx, by, bz), (0, 0, body_z), "Body")
    if nlegs:
        paw = b.get("paws")
        for i, (x, y) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
            block(f"leg{i}", (lx, ly, lz), (x * (bx / 2 - lx / 2), y * (by / 2 - ly / 2), lz / 2), "Body")
            if paw:
                block(f"paw{i}", (lx * 1.05, ly * 1.05, lz * 0.3), (x * (bx / 2 - lx / 2), y * (by / 2 - ly / 2), lz * 0.15),
                      "Body", paw)
    block("head", (hx, hy, hz), (0, head_y, head_z), "Head")
    ears = b.get("ears", "block")
    if ears == "block":
        for i, x in enumerate((-hx * 0.3, hx * 0.3)):
            block(f"ear{i}", (hx * 0.3, hy * 0.3, hz * 0.3), (x, head_y + hy * 0.08, head_z + hz * 0.65), "Head")
    elif ears == "wedge":  # pointed: a cube turned 45 degrees and half sunk
        for i, x in enumerate((-hx * 0.3, hx * 0.3)):
            block(f"ear{i}", (hx * 0.28, hy * 0.12, hx * 0.28), (x, head_y + hy * 0.1, head_z + hz * 0.55), "Head",
                  rot=(0, 45, 0))
    tail = b.get("tail", "block")
    if tail != "none":
        size = (0.18, 0.18, 0.18) if tail == "block" else (0.08, 0.08, 0.6)
        block("tail", size, (0, by / 2 + 0.05, body_z + bz * 0.3), "Body", rot=(-35, 0, 0))
    for part in spec.get("extras", []):
        off = Vector(part.get("offset", (0, 0, 0)))
        if part.get("bone", "Body") == "Head":
            off += Vector((0, head_y, head_z))
        col = part.get("color", hexc)
        m = C.material(col, r6["roughness"])
        shape = part.get("shape", "box")
        nm = f"{name_prefix}_{part['name']}"
        if shape == "cylinder":
            obj = C.make_cylinder(nm, part["size"][0] / 2, part["size"][2], o + off, m, collection,
                                  segments=part.get("segments", 16))
        elif shape == "sphere":
            obj = C.make_sphere(nm, part["size"], o + off, m, collection)
        else:
            obj = C.make_block(nm, part["size"], o + off, m, collection, bev)
        if part.get("rotation"):
            obj.rotation_euler = tuple(math.radians(a) for a in part["rotation"])
        ch.add(obj, part.get("bone", "Body"), col)
    face = C.make_plane(f"{name_prefix}_face", hx * 0.83, hz * 0.47, o + Vector((0, head_y - hy / 2 - 0.01, head_z)),
                        C.decal_material(f"{name_prefix}_face_decal", face_png), collection,
                        rotation=(math.radians(90), 0, 0))
    ch.add(face, "Head", None)
    if spec.get("glossy_eyes", True):
        pet_polish(ch, name_prefix, collection, o + Vector((0, head_y, head_z)), hx, hy, hz, hexc)
    ch.bones = {
        "Body": [o + Vector((0, by * 0.4, body_z)), o + Vector((0, -by * 0.35, body_z)), None],
        "Head": [o + Vector((0, head_y + hy * 0.25, head_z)), o + Vector((0, head_y - hy * 0.4, head_z)), "Body"],
    }
    ch.scale(sc)
    return ch


def build_leash(fern: Character, rig, dog_origin: Vector, prop: dict, r6: dict):
    L = fern.layout
    s = fern.scale_factor
    hand = Vector((-L["arm_x"] * s, 0, L["hand_z"] * s))
    collar = dog_origin + Vector((0, -0.2, 1.2))
    mid = (hand + collar) / 2.0 + Vector((0, -0.25, -0.35))
    curve = bpy.data.curves.new(f"{fern.id}_leash", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = 0.03
    curve.bevel_resolution = 3
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(2)
    for bp, co in zip(spline.bezier_points, (hand, mid, collar)):
        bp.co = co
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(f"{fern.id}_leash", curve)
    obj.data.materials.append(C.material(prop["color"], r6["roughness"]))
    fern.collection.objects.link(obj)
    bone = rig.data.bones[prop["bone"]]
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = prop["bone"]
    obj.matrix_parent_inverse = (bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
    return obj


# ---------------------------------------------------------------- stills

def world_bbox(objects):
    bpy.context.view_layer.update()
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for obj in objects:
        if obj.type not in ("MESH", "CURVE"):
            continue
        for corner in obj.bound_box:
            p = obj.matrix_world @ Vector(corner)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi


def render_turnaround(scene, objects, face_obj, out_dir: str) -> list[str]:
    lo, hi = world_bbox(objects)
    center = (lo + hi) / 2.0
    half = max(hi.z - lo.z, hi.x - lo.x, hi.y - lo.y) / 2.0 * 1.3
    dist = max(7.0, half / math.tan(math.atan(18.0 / 50.0)))
    aim = Vector((center.x, center.y, center.z))
    files = []
    for name, offset in (("front", (0, -dist, 0)), ("side", (dist, 0, 0)), ("back", (0, dist, 0))):
        cam = C.make_camera(f"STILL_{name}", aim + Vector(offset), aim, lens=50)
        path = os.path.join(out_dir, f"{name}.png")
        C.render_still(scene, cam, path, 1024, 1024)
        files.append(path)
    bpy.context.view_layer.update()
    face_pos = face_obj.matrix_world.translation.copy()
    normal = (face_obj.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
    cam = C.make_camera("STILL_face", face_pos + normal * 1.4, face_pos, lens=50)
    path = os.path.join(out_dir, "face.png")
    C.render_still(scene, cam, path, 1024, 1024)
    files.append(path)
    return files


def build_one(spec: dict, all_specs: dict, r6: dict, out: str, fragments: str):
    char_id = spec["id"]
    char_dir = os.path.join(out, "masters", char_id)
    C.reset_scene()
    scene = bpy.context.scene
    C.setup_look(scene)
    coll = bpy.data.collections.new(f"CHAR_{char_id}")
    scene.collection.children.link(coll)
    face_png = os.path.join(char_dir, "face_decal.png")
    if not os.path.isfile(face_png):
        raise FileNotFoundError(f"{char_id}: face decal missing: {face_png}")

    palette = []
    if spec.get("kind") == "creature":
        ch = build_creature(spec, r6, coll, face_png)
        rig = ch.rig(f"RIG_{char_id}")
        palette = ch.palette
        face_obj = next(o for o, _ in ch.parts if o.name.endswith("_face"))
        objects = [o for o, _ in ch.parts]
    elif spec.get("kind") == "dog":
        ch = build_dog(spec, r6, coll, face_png)
        rig = ch.rig(f"RIG_{char_id}")
        palette = ch.palette
        face_obj = next(o for o, _ in ch.parts if o.name.endswith("_face"))
        objects = [o for o, _ in ch.parts]
    else:
        if os.environ.get("CUBERTON_BODY", "r15") == "r15":
            ch = build_r15(spec, r6, coll, face_png)
            ch.scale_factor = r15_style(spec).get("height_scale", spec.get("height_scale", 1.0))
        else:
            ch = build_r6(spec, r6, coll, face_png)
            ch.scale_factor = spec.get("height_scale", 1.0)
        rig = ch.rig(f"RIG_{char_id}")
        palette = list(ch.palette)
        face_obj = next(o for o, _ in ch.parts if o.name == f"{char_id}_face")
        objects = [o for o, _ in ch.parts]
        prop = spec.get("prop") or {}
        if prop.get("type") == "leash":
            dog_spec = all_specs[prop["with_dog"]]
            dog_face = os.path.join(out, "masters", dog_spec["id"], "face_decal.png")
            if not os.path.isfile(dog_face):
                raise FileNotFoundError(f"{char_id}: needs the dog's face decal first: {dog_face}")
            L = ch.layout
            dog_origin = Vector((-(L["arm_x"] * ch.scale_factor) - 1.3, -0.7, 0))
            dog = build_dog(dog_spec, r6, coll, dog_face, origin=dog_origin, name_prefix=f"{char_id}_dog")
            dog_rig = dog.rig(f"RIG_{char_id}_dog")
            dog_rig.parent = rig  # the dog walks with her
            leash = build_leash(ch, rig, dog_origin, prop, r6)
            objects += [o for o, _ in dog.parts] + [leash]
            for hexc in dog.palette + [prop["color"].upper()]:
                if hexc not in palette:
                    palette.append(hexc)

    if spec["signature_color"].upper() not in palette:
        raise ValueError(f"{char_id}: signature color {spec['signature_color']} is not in the built palette {palette}")

    stills = render_turnaround(scene, objects, face_obj, char_dir)
    # Keep the saved master clean: the still cameras are not part of the rig file.
    for cam in [o for o in scene.objects if o.name.startswith("STILL_")]:
        bpy.data.objects.remove(cam, do_unlink=True)
    blend = os.path.join(char_dir, f"{char_id}.blend")
    C.save_blend(blend)

    files = [blend] + stills + [face_png] + [os.path.join(char_dir, "faces", f"{e}.png")
                                             for e in ("neutral", "happy", "angry", "shocked", "sad")]
    entry = {
        "id": char_id,
        "name": spec["name"],
        "signature_color": spec["signature_color"],
        "palette": palette,
        "rig": f"RIG_{char_id}",
        "collection": f"CHAR_{char_id}",
        "files": [os.path.relpath(f, out) for f in files],
    }
    C.write_fragment(fragments, "character", char_id, entry)
    C.log(f"{char_id}: built ({len(objects)} objects, palette {palette})")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--spec", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--only", default="")
    p.add_argument("--fragments", required=True)
    args = p.parse_args(C.script_args())
    spec = C.load_spec(args.spec)
    C.configure(spec["look"])
    specs = {c["id"]: c for c in spec["characters"]}
    only = [x for x in args.only.split(",") if x] or list(specs)
    # The dog goes first: Willa's turnaround instances it.
    only.sort(key=lambda c: 0 if specs[c].get("kind") == "dog" else 1)
    for char_id in only:
        if char_id not in specs:
            raise KeyError(f"--only names '{char_id}', which is not in {args.spec}")
        build_one(specs[char_id], specs, spec["r6"], args.out, args.fragments)


if __name__ == "__main__":
    main()
