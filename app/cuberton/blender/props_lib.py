"""Episode props, graphics and the poof (Paste 8 Step C, Episode 8 kit). Runs inside Blender.

Shared by the pack builder (build_props.py, which saves each prop's .blend and
previews) and the shot stager (stage_shot.py, which builds the same props in
a shot), so a prop in a shot is exactly the prop in the pack.

TEXT EXCEPTION (deliberate): the role-system graphics (pct_tag, chance_button,
role_title) are physical 3D objects in the world, so they are built as
extruded 3D text. These prop ids are the only text allowed in any model;
every other kind of lettering stays in post (see STYLE.md and style_rules.py).
"""

import math
import os
import random

import bpy
from mathutils import Vector

import common as C
import kit as K

TEXT_PROPS = ("pct_tag", "chance_button", "role_title")
ROLE_COLORS = {"INNOCENT": "#48C45C", "SHERIFF": "#347AEB", "MURDERER": "#EB4034", "SPIN": "#8A8D93"}
FONT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "resource", "fonts",
                         "cuberton", "LilitaOne-Regular.ttf")
POOF_SECONDS = 0.6
POOF_SEED = 20261204  # never change: Episode 7's reveal depends on the poof matching exactly
POOF_CUBES = 22

_font = None


def _font_data():
    global _font
    try:
        alive = _font is not None and _font.name in bpy.data.fonts
    except ReferenceError:  # the file was reloaded (new .blend), the cached font is gone
        alive = False
    if not alive:
        path = os.path.abspath(FONT_FILE)
        _font = bpy.data.fonts.load(path, check_existing=True) if os.path.isfile(path) else None
    return _font


def _coll(coll):
    return coll or bpy.context.scene.collection


def _group(name, objs, coll, loc=(0, 0, 0)):
    root = bpy.data.objects.new(name, None)
    root.empty_display_type = "PLAIN_AXES"
    _coll(coll).objects.link(root)
    for o in objs:
        if o.parent is None:
            o.parent = root
    root.location = Vector(loc)
    return root


def text_obj(name, body, size, hexc, coll, extrude=0.15, bevel=0.03, outline=True, stretch=1.6):
    """Extruded chunky text centered on its origin, facing -Y; a dark backing copy is the outline."""
    objs = []
    layers = [("", hexc, 0.0, 0.0)]
    if outline:
        layers.insert(0, ("_outline", "#111111", 0.045, 0.06))
    for suffix, color, offset, back in layers:
        curve = bpy.data.curves.new(name + suffix, "FONT")
        curve.body = body
        f = _font_data()
        if f:
            curve.font = f
        curve.size = size
        curve.extrude = extrude
        curve.bevel_depth = bevel
        curve.offset = offset
        curve.align_x = "CENTER"
        curve.align_y = "CENTER"
        obj = bpy.data.objects.new(name + suffix, curve)
        obj.data.materials.append(K.mat(color))
        obj.rotation_euler = (math.radians(90), 0, 0)
        obj.scale = (stretch, 1.0, 1.0)
        obj.location = (0, back, 0)
        _coll(coll).objects.link(obj)
        objs.append(obj)
    return objs


# ---------------------------------------------------------------- role system

def make_pct_tag(value, coll=None, loc=(0, 0, 0)):
    """The fat, wide percentage over a head. A separate object (never fused to a rig),
    so it can be lifted, stacked, snipped, ticketed, sweatered and faded out."""
    objs = text_obj(f"PRP_pct_tag_{value}", f"{value}%", 1.0, "#FFFFFF", coll)
    return _group(f"PCT_{value}", objs, coll, loc)


def make_chance_button(state="SPIN", coll=None, loc=(0, 0, 0)):
    """A chunky bevelled cube button; its face shows the locked role as extruded text."""
    state = state.upper()
    color = ROLE_COLORS[state]
    objs = [K.box("PRP_chance_button_body", (2.6, 0.9, 1.0), (0, 0, 0), color, bevel=0.18)]
    label = "?" if state == "SPIN" else state
    for t in text_obj(f"PRP_chance_button_{state.lower()}", label, 0.42, "#FFFFFF", coll, extrude=0.04,
                      bevel=0.01, outline=False, stretch=1.0):
        t.location = (0, -0.47, 0)
        objs.append(t)
    return _group(f"BTN_{state.lower()}", objs, coll, loc)


def make_role_title(role, coll=None, loc=(0, 0, 0)):
    role = role.upper()
    objs = text_obj(f"PRP_role_title_{role.lower()}", role, 1.1, ROLE_COLORS[role], coll, stretch=1.2)
    return _group(f"ROLE_{role.lower()}", objs, coll, loc)


# ---------------------------------------------------------------- items

def make_knife(coll=None, loc=(0, 0, 0), wand=False):
    """Big floppy foam-toy knife: blade 2.2 x 0.6 x 0.18 in 3 segments on a 3-bone chain
    (droops, bends and springs back). The handle is its own object. wand=True: the
    Episode 7 variant, same handle plus a thin rod."""
    name = "WAND" if wand else "KNIFE"
    root = bpy.data.objects.new(name, None)
    _coll(coll).objects.link(root)
    handle = K.box(f"PRP_{name.lower()}_handle", (0.75, 0.32, 0.32), (-0.375, 0, 0), "#3A2A20", bevel=0.08)
    guard = K.box(f"PRP_{name.lower()}_guard", (0.14, 0.4, 0.75), (0.02, 0, 0), "#3A2A20", bevel=0.05)
    for o in (handle, guard):
        o.parent = root
    if wand:
        rod = K.cyl("PRP_wand_rod", 0.07, 2.2, (1.1, 0, 0), "#5C3A21", rot=(0, math.radians(90), 0), segments=10)
        rod.parent = root
        root.location = Vector(loc)
        return root
    arm = bpy.data.armatures.new("KNIFE_chain")
    rig = bpy.data.objects.new("KNIFE_rig", arm)
    _coll(coll).objects.link(rig)
    rig.parent = root
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    seg = 2.2 / 3
    prev = None
    for i in range(3):
        b = arm.edit_bones.new(f"B{i + 1}")
        b.head = (0.1 + i * seg, 0, 0)
        b.tail = (0.1 + (i + 1) * seg, 0, 0)
        if prev:
            b.parent = prev
            b.use_connect = True
        prev = b
    bpy.ops.object.mode_set(mode="OBJECT")
    for i in range(3):
        tip = i == 2
        size = (seg + 0.02, 0.18, 0.6 if not tip else 0.5)
        blade = K.box(f"PRP_knife_blade{i + 1}", size, (0.1 + (i + 0.5) * seg, 0, 0.0 if not tip else -0.03),
                      "#C9CDD2", bevel=0.07)
        if tip:
            nose = K.cyl("PRP_knife_tip", 0.25, 0.18, (0.1 + 3 * seg, 0, -0.03), "#C9CDD2",
                         rot=(math.radians(90), 0, 0), segments=16)
            nose.parent = rig
            nose.parent_type = "BONE"
            nose.parent_bone = "B3"
            bone = arm.bones["B3"]
            nose.matrix_parent_inverse = (rig.matrix_world @ bone.matrix_local @
                                          __import__("mathutils").Matrix.Translation((0, bone.length, 0))).inverted()
        bone = arm.bones[f"B{i + 1}"]
        blade.parent = rig
        blade.parent_type = "BONE"
        blade.parent_bone = bone.name
        blade.matrix_parent_inverse = (rig.matrix_world @ bone.matrix_local @
                                       __import__("mathutils").Matrix.Translation((0, bone.length, 0))).inverted()
    set_knife_bend(rig, 0.0)
    root.location = Vector(loc)
    return root


REST_DROOP = 4.0  # degrees per bone: the slight rest droop


def set_knife_bend(rig, amount: float, frame: int | None = None):
    """amount 0 = rest droop; 1 = full bend (bonk); -0.5 = springing back past rest."""
    for i in range(3):
        pb = rig.pose.bones[f"B{i + 1}"]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0, 0, 0)
        # Bones run along +X; bending down is rotation about the bone's local Z.
        pb.rotation_euler.z = -math.radians(REST_DROOP + amount * 22.0 * (1 + i * 0.3))
        if frame is not None:
            pb.keyframe_insert("rotation_euler", frame=frame)


def knife_bone_rotations(rig) -> list[float]:
    return [round(math.degrees(rig.pose.bones[f"B{i + 1}"].rotation_euler.z), 2) for i in range(3)]


def make_toy_gun(coll=None, loc=(0, 0, 0)):
    """A tiny pixelated toy gun of about 8 cubes, about 0.5 long: far too small in the hand."""
    c = 0.1
    cells = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0), (0, 0, -1), (0, 0, -2), (1, 0, -1), (4, 0, 0)]
    objs = []
    for i, (x, y, z) in enumerate(cells):
        color = "#FF8C1A" if (x, z) == (4, 0) else "#347AEB"
        objs.append(K.box(f"PRP_toy_gun_px{i}", (c, c, c), (x * c, y * c, z * c), color, bevel=0.01))
    return _group("TOYGUN", objs, coll, loc)


def make_ticket_pad(coll=None, loc=(0, 0, 0)):
    objs = [K.box("PRP_ticket_pad", (0.5, 0.12, 0.7), (0, 0, 0), "#F4F1E8", bevel=0.02),
            K.box("PRP_ticket_pad_band", (0.52, 0.13, 0.12), (0, 0, 0.3), "#3B6FD8", bevel=0.01)]
    return _group("TICKETPAD", objs, coll, loc)


def make_ticket(coll=None, loc=(0, 0, 0)):
    return _group("TICKET", [K.box("PRP_ticket", (0.45, 0.03, 0.6), (0, 0, 0), "#FFF1C1", bevel=0.01)], coll, loc)


def make_sweater(coll=None, loc=(0, 0, 0)):
    """A tiny knitted sweater sized for a pct_tag."""
    objs = [K.box("PRP_sweater_body", (2.9, 0.5, 0.9), (0, 0, -0.2), "#E85D75", bevel=0.12)]
    for i in range(5):
        objs.append(K.box(f"PRP_sweater_rib{i}", (0.1, 0.52, 0.85), (-1.2 + i * 0.6, 0, -0.2), "#C4473A", bevel=0.02))
    objs.append(K.box("PRP_sweater_collar", (1.0, 0.52, 0.2), (0, 0, 0.3), "#C4473A", bevel=0.05))
    return _group("SWEATER", objs, coll, loc)


def make_needles(coll=None, loc=(0, 0, 0)):
    objs = []
    for i, a in enumerate((25, -25)):
        objs.append(K.cyl(f"PRP_needle{i}", 0.04, 1.4, (0, 0, 0), "#C9CDD2", rot=(0, math.radians(a), 0), segments=8))
        objs.append(C.make_sphere(f"PRP_needle_knob{i}", (0.12, 0.12, 0.12),
                                  (0.6 * math.sin(math.radians(a)), 0, 0.65), K.mat("#E85D75"), _coll(coll)))
    return _group("NEEDLES", objs, coll, loc)


# Episode 8: One Word Each.
def make_word_bubble(coll=None, loc=(0, 0, 0), empty=False):
    """A blank white blocky speech bubble (no text). empty=True: grey, deflated, drooping (the price)."""
    color = "#B9BDC4" if empty else "#FFFFFF"
    name = "EMPTYBUBBLE" if empty else "BUBBLE"
    objs = [K.box(f"PRP_{name.lower()}_body", (1.8, 0.35, 1.1), (0, 0, 0), color, bevel=0.25),
            K.box(f"PRP_{name.lower()}_tail", (0.35, 0.3, 0.35), (-0.45, 0, -0.62), color,
                  rot=(0, math.radians(45), 0), bevel=0.06),
            K.box(f"PRP_{name.lower()}_edge", (1.86, 0.3, 1.16), (0, 0.04, 0), "#111111", bevel=0.25)]
    g = _group(name, objs, coll, loc)
    if empty:
        objs[0].scale = (0.9, 1.0, 0.55)
        objs[2].scale = (0.9, 1.0, 0.55)
        g.rotation_euler = (0, math.radians(-18), 0)
    return g


def make_thesaurus(coll=None, loc=(0, 0, 0)):
    objs = [K.box("PRP_thesaurus_cover", (2.4, 1.8, 0.9), (0, 0, 0), "#B23A3A", bevel=0.06),
            K.box("PRP_thesaurus_pages", (2.3, 1.7, 0.75), (0.06, 0, 0), "#F4F1E8", bevel=0.02)]
    return _group("THESAURUS", objs, coll, loc)


def make_word_cards(coll=None, loc=(0, 0, 0)):
    objs = K.kit_table("cards", (0, 0, 0), 4.0, 2.4)
    for i in range(6):
        objs.append(K.box(f"PRP_word_card{i}", (0.6, 0.85, 0.12 + 0.05 * (i % 3)),
                          (-1.4 + i * 0.56, (i % 2) * 0.4 - 0.2, 2.2), "#FFFFFF", bevel=0.02))
    return _group("WORDCARDS", objs, coll, loc)


def make_old_sandwich(coll=None, loc=(0, 0, 0)):
    objs = [K.box("PRP_sandwich_bottom", (0.9, 0.7, 0.18), (0, 0, 0), "#E8C27A", bevel=0.05),
            K.box("PRP_sandwich_fill", (0.95, 0.72, 0.12), (0, 0, 0.14), "#9DBF5A", bevel=0.03),
            K.box("PRP_sandwich_top", (0.9, 0.7, 0.18), (0, 0, 0.28), "#C9B06A", bevel=0.05),
            K.box("PRP_sandwich_mold", (0.3, 0.2, 0.05), (0.2, -0.3, 0.38), "#7FA34D", bevel=0.01)]
    return _group("SANDWICH", objs, coll, loc)


def make_pillow(coll=None, loc=(0, 0, 0), color="#F2EEF8"):
    return _group("PILLOW", [K.box("PRP_pillow", (1.8, 1.2, 0.5), (0, 0, 0), color, bevel=0.22)], coll, loc)


def make_whistle(coll=None, loc=(0, 0, 0)):
    objs = [K.box("PRP_whistle_body", (0.35, 0.22, 0.22), (0, 0, 0), "#F5C542", bevel=0.05),
            K.cyl("PRP_whistle_bulb", 0.14, 0.22, (0.12, 0, -0.04), "#F5C542", rot=(math.radians(90), 0, 0), segments=12)]
    return _group("WHISTLE", objs, coll, loc)


def make_mailbox(coll=None, loc=(0, 0, 0)):
    """A street mailbox (original, toy-like): a rounded blue box on a post, a red flag, a slot. Chest high on
    a townsperson, so extras can duck behind it."""
    objs = [K.box("PRP_mailbox_post", (0.3, 0.3, 1.4), (0, 0, 0.7), "#3A3F4A", bevel=0.04),
            K.box("PRP_mailbox_body", (1.1, 0.9, 1.3), (0, 0, 2.0), "#2F6FD6", bevel=0.22),
            K.box("PRP_mailbox_lid", (1.16, 0.96, 0.18), (0, 0, 2.72), "#2A5FB8", bevel=0.08),
            K.box("PRP_mailbox_slot", (0.6, 0.05, 0.08), (0, -0.47, 2.3), "#1B1D24", bevel=0.01),
            K.box("PRP_mailbox_flag", (0.06, 0.4, 0.22), (0.6, 0.0, 2.45), "#E63946", bevel=0.02)]
    return _group("MAILBOX", objs, coll, loc)


def make_welcome_mat(coll=None, loc=(0, 0, 0)):
    """Joe's plain doormat (Everyone Is a Guest): wood-brown with a cream border stripe, no letters."""
    objs = [K.box("PRP_mat_border", (2.0, 1.2, 0.08), (0, 0, 0.04), "#EFE3C8", bevel=0.04),
            K.box("PRP_mat_body", (1.8, 1.0, 0.1), (0, 0, 0.05), "#7A4E2D", bevel=0.04)]
    return _group("WELCOME_MAT", objs, coll, loc)


def load_kit_prop(blend: str, pid: str, coll=None, loc=(0, 0, 0)):
    """An approved kit prop (Town Request build, registry version): its PRP_ meshes under one empty."""
    with bpy.data.libraries.load(blend, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n.startswith("PRP_")]
    objs = [o for o in dst.objects if o is not None and o.type == "MESH"]
    return _group(pid.upper(), objs, coll, loc)


# ---------------------------------------------------------------- the poof (ONE, never changed)

def make_poof(coll=None, loc=(0, 0, 0), frame_start=1, fps=30, scale=1.0):
    """A white cloud burst of chunky cube particles that expands and fades over 0.6 s.
    Fixed seed: every poof in every episode is the same poof."""
    rnd = random.Random(POOF_SEED)
    root = bpy.data.objects.new("POOF", None)
    _coll(coll).objects.link(root)
    frames = max(2, int(round(POOF_SECONDS * fps)))
    for i in range(POOF_CUBES):
        d = Vector((rnd.uniform(-1, 1), rnd.uniform(-0.5, 0.5), rnd.uniform(-0.6, 1))).normalized()
        size = rnd.uniform(0.35, 0.8)
        speed = rnd.uniform(1.2, 2.2)
        spin = rnd.uniform(-1, 1)
        cube = K.box(f"FX_poof_cube{i}", (size, size, size), (0, 0, 0), "#FFFFFF", bevel=0.08)
        cube.parent = root
        for k, t in ((0, 0.0), (1, 0.25), (2, 0.6), (3, 1.0)):
            f = frame_start + int(round(t * frames))
            reach = (1 - (1 - t) ** 2) * speed * scale
            cube.location = d * reach
            s = scale * (0.2 + 1.0 * min(1.0, t * 4)) * (1 - t) ** 0.7 if t < 1 else 0.0
            cube.scale = (s, s, s)
            cube.rotation_euler = (spin * t * 2, spin * t, -spin * t * 2)
            cube.keyframe_insert("location", frame=f)
            cube.keyframe_insert("scale", frame=f)
            cube.keyframe_insert("rotation_euler", frame=f)
        cube.scale = (0, 0, 0)
        cube.keyframe_insert("scale", frame=frame_start - 1)
    root.location = Vector(loc)
    return root


def pop_in(obj, frame_start, fps=30, final_scale=1.0):
    """POP_IN: scale 0 -> 1.1 -> 1.0 over 0.3 s."""
    s0 = Vector(obj.scale) * 0 if final_scale == 1.0 else Vector(obj.scale) * 0
    obj.scale = s0
    obj.keyframe_insert("scale", frame=frame_start)
    obj.scale = (final_scale * 1.1,) * 3
    obj.keyframe_insert("scale", frame=frame_start + int(round(0.2 * fps)))
    obj.scale = (final_scale,) * 3
    obj.keyframe_insert("scale", frame=frame_start + int(round(0.3 * fps)))
    obj.scale = (0, 0, 0)
    obj.keyframe_insert("scale", frame=max(0, frame_start - 1))


BUILDERS = {
    "pct_tag": lambda coll=None, loc=(0, 0, 0), value=7, **kw: make_pct_tag(value, coll, loc),
    "chance_button": lambda coll=None, loc=(0, 0, 0), state="SPIN", **kw: make_chance_button(state, coll, loc),
    "role_title": lambda coll=None, loc=(0, 0, 0), role="SHERIFF", **kw: make_role_title(role, coll, loc),
    "knife": lambda coll=None, loc=(0, 0, 0), **kw: make_knife(coll, loc),
    "wand": lambda coll=None, loc=(0, 0, 0), **kw: make_knife(coll, loc, wand=True),
    "toy_gun": lambda coll=None, loc=(0, 0, 0), **kw: make_toy_gun(coll, loc),
    "ticket_pad": lambda coll=None, loc=(0, 0, 0), **kw: make_ticket_pad(coll, loc),
    "ticket": lambda coll=None, loc=(0, 0, 0), **kw: make_ticket(coll, loc),
    "sweater": lambda coll=None, loc=(0, 0, 0), **kw: make_sweater(coll, loc),
    "needles": lambda coll=None, loc=(0, 0, 0), **kw: make_needles(coll, loc),
    "word_bubble": lambda coll=None, loc=(0, 0, 0), **kw: make_word_bubble(coll, loc),
    "empty_bubble": lambda coll=None, loc=(0, 0, 0), **kw: make_word_bubble(coll, loc, empty=True),
    "thesaurus": lambda coll=None, loc=(0, 0, 0), **kw: make_thesaurus(coll, loc),
    "word_cards": lambda coll=None, loc=(0, 0, 0), **kw: make_word_cards(coll, loc),
    "old_sandwich": lambda coll=None, loc=(0, 0, 0), **kw: make_old_sandwich(coll, loc),
    "pillows": lambda coll=None, loc=(0, 0, 0), **kw: make_pillow(coll, loc),
    "whistle": lambda coll=None, loc=(0, 0, 0), **kw: make_whistle(coll, loc),
    "mailbox": lambda coll=None, loc=(0, 0, 0), **kw: make_mailbox(coll, loc),
    "doormat": lambda coll=None, loc=(0, 0, 0), **kw: make_welcome_mat(coll, loc),
}
PROP_IDS = tuple(BUILDERS)
