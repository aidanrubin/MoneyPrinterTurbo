"""Blender (bpy) renderer for "In this town" shorts.

Runs inside Blender's Python (the free ``bpy`` wheel or ``blender -b -P``):

    python blender_scene.py --timeline timeline.json --out frames/ [--fps 15]
        [--res 720x1280] [--samples 16] [--times 1.0,5.5] [--start N --end M]

Builds a small, original blocky-cartoon town (invented names only), a hero
and neighbors made of rounded boxes, and a puffy cloud. Every frame is posed
directly from the timeline (shots, hits, reactions), then rendered with
Cycles on the CPU. Existing frames are skipped, so a render can be resumed.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

FONT_DIR = Path(__file__).resolve().parents[2] / "resource" / "fonts"
SIGN_FONT = FONT_DIR / "LuckiestGuy-Regular.ttf"

SKIN = (1.0, 0.80, 0.18)
HERO_POS = Vector((0.0, 4.3, 0.15))
DOOR_POS = Vector((0.0, 6.4, 0.15))


# ---------------------------------------------------------------- helpers
def hex_rgb(h: str):
    h = h.lstrip("#")
    srgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


_mats: dict = {}


def mat(name, color, rough=0.5, emit=None, strength=0.0):
    key = (name, color, rough, emit, strength)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    _mats[key] = m
    return m


def _finish(o, material, parent, bevel, segments=3):
    if material is not None:
        o.data.materials.append(material)
    if bevel:
        mod = o.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = "NONE"
    if parent is not None:
        o.parent = parent
    return o


def box(name, size, loc, material, parent=None, bevel=0.05, rot=(0, 0, 0), segments=3):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.object.shade_smooth()
    return _finish(o, material, parent, bevel, segments)


def sphere(name, radius, loc, material, parent=None, subdiv=2, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=radius, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = scale
    bpy.ops.object.shade_smooth()
    return _finish(o, material, parent, 0)


def cyl(name, radius, depth, loc, material, parent=None, rot=(0, 0, 0), verts=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.shade_smooth()
    return _finish(o, material, parent, 0)


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    if parent is not None:
        o.parent = parent
    return o


def text(name, body, size, loc, material, parent=None, max_width=None, rot=(math.pi / 2, 0, 0)):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    if SIGN_FONT.is_file():
        cu.font = bpy.data.fonts.load(str(SIGN_FONT), check_existing=True)
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.size = size
    cu.extrude = 0.03
    o = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(o)
    o.data.materials.append(material)
    o.location = loc
    o.rotation_euler = rot
    if parent is not None:
        o.parent = parent
    if max_width:
        bpy.context.view_layer.update()
        w = o.dimensions.x
        if w > max_width:
            cu.size = size * max_width / w
    return o


def smile(name, parent, loc, width, material, open_mouth=False):
    """Half-torus smile on the face (front is -Y)."""
    bpy.ops.mesh.primitive_torus_add(
        major_radius=width / 2, minor_radius=0.035, major_segments=24, minor_segments=8,
        location=(0, 0, 0), rotation=(math.pi / 2, 0, 0),
    )
    o = bpy.context.active_object
    o.name = name
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y > 0.005 * width], context="VERTS")
    bm.to_mesh(o.data)
    bm.free()
    bpy.ops.object.shade_smooth()
    _finish(o, material, parent, 0)
    o.location = loc
    if open_mouth:
        o.scale = (1, 1, 1.5)
    return o


def look_at(obj, target: Vector):
    d = target - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def ease_out_back(x, s=1.6):
    x = min(1.0, max(0.0, x)) - 1
    return 1 + (s + 1) * x**3 + s * x**2


def lerp(a, b, x):
    return a + (b - a) * x


# ---------------------------------------------------------------- characters
class Char:
    def __init__(self, name, shirt, pants, pos, skin=SKIN, hair=None, hat=None):
        self.name = name
        self.home = Vector(pos)
        self.root = empty(f"{name}_root", pos)
        m_shirt = mat(f"{name}_shirt", hex_rgb(shirt))
        m_pants = mat(f"{name}_pants", hex_rgb(pants))
        m_skin = mat("skin", skin, 0.45)
        m_black = mat("black", (0.01, 0.01, 0.01), 0.3)
        self.hips = empty(f"{name}_hips", (0, 0, 1.0), self.root)
        box(f"{name}_torso", (1.0, 0.52, 1.0), (0, 0, 0.5), m_shirt, self.hips, 0.07)
        self.legs = []
        for side in (-1, 1):
            p = empty(f"{name}_hip{side}", (0.25 * side, 0, 1.0), self.root)
            box(f"{name}_leg{side}", (0.48, 0.5, 1.0), (0, 0, -0.5), m_pants, p, 0.06)
            self.legs.append(p)
        self.arms = {}
        for side in (-1, 1):
            p = empty(f"{name}_sh{side}", (0.75 * side, 0, 0.92), self.hips)
            box(f"{name}_arm{side}", (0.46, 0.48, 1.0), (0, 0, -0.42), m_shirt, p, 0.06)
            # skin hands
            box(f"{name}_hand{side}", (0.47, 0.49, 0.28), (0, 0, -0.80), m_skin, p, 0.08)
            self.arms[side] = p
        self.neck = empty(f"{name}_neck", (0, 0, 1.0), self.hips)
        self.head = box(f"{name}_head", (0.78, 0.72, 0.72), (0, 0, 0.42), m_skin, self.neck, 0.2, segments=5)
        self.eyes = []
        for side in (-1, 1):
            e = sphere(f"{name}_eye{side}", 0.1, (0.15 * side, -0.37, 0.52), m_black, self.neck, 2, (0.6, 0.35, 1.0))
            self.eyes.append(e)
        self.mouth = smile(f"{name}_smile", self.neck, (0, -0.37, 0.33), 0.26, m_black)
        if hair:
            box(f"{name}_hair", (0.84, 0.78, 0.2), (0, 0.02, 0.84), mat(f"{name}_hairm", hex_rgb(hair), 0.7), self.neck, 0.08)
        if hat:
            hm = mat(f"{name}_hatm", hex_rgb(hat), 0.6)
            box(f"{name}_hat", (0.86, 0.8, 0.26), (0, 0.0, 0.9), hm, self.neck, 0.06)
            box(f"{name}_brim", (0.86, 0.45, 0.06), (0, -0.45, 0.8), hm, self.neck, 0.02)
        # yart (rounded pod) in the right hand
        self.yart = empty(f"{name}_yart", (0, -0.18, -0.95), self.arms[1])
        box(f"{name}_yartbody", (0.16, 0.1, 0.36), (0, 0, 0), mat("yart", hex_rgb("#7a3cff"), 0.25), self.yart, 0.04)
        self.tip_mat = mat(f"{name}_tip", (1, 1, 1), 0.3, emit=(1.0, 0.25, 0.6), strength=0.0)
        box(f"{name}_tip", (0.12, 0.08, 0.06), (0, 0, 0.2), self.tip_mat, self.yart, 0.02)
        self.puff = None

    def reset_pose(self):
        self.root.location = self.home.copy()
        self.root.rotation_euler = Euler((0, 0, 0))
        self.root.hide_render = False
        self.hips.location = (0, 0, 1.0)
        self.hips.rotation_euler = Euler((0, 0, 0))
        self.neck.rotation_euler = Euler((0, 0, 0))
        for side, a in self.arms.items():
            a.rotation_euler = Euler((0, 0.08 * side, 0))
        for leg in self.legs:
            leg.rotation_euler = Euler((0, 0, 0))
        self.set_glow(0.0)

    # shoulder -> just in front of the mouth, in hips space
    _AIM = (Vector((0, -0.62, 1.33)) - Vector((0.75, 0, 0.92))).normalized()
    _AIM_EULER = Vector((0, 0, -1)).rotation_difference(_AIM).to_euler()

    def arm_to_mouth(self, x):
        """x 0..1: right hand from hip to mouth."""
        a = self.arms[1]
        e = self._AIM_EULER
        a.rotation_euler = Euler((lerp(0, e.x, x), lerp(0.08, e.y, x), lerp(0, e.z, x)))

    def wave(self, phase):
        a = self.arms[-1]
        a.rotation_euler = Euler((0, 0, 0))
        a.rotation_euler = Euler((-0.3, 2.6 + 0.45 * math.sin(phase), 0))

    def walk(self, phase, amp=0.6):
        for i, leg in enumerate(self.legs):
            leg.rotation_euler = Euler((amp * math.sin(phase + math.pi * i), 0, 0))
        for side, a in self.arms.items():
            if side == 1 and a.rotation_euler.x < -1:
                continue
            a.rotation_euler = Euler((-amp * math.sin(phase + math.pi * (side > 0)), 0.08 * side, 0))

    def set_glow(self, v):
        self.tip_mat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = v

    def mouth_pos(self) -> Vector:
        bpy.context.view_layer.update()
        return self.neck.matrix_world @ Vector((0, -0.45, 0.33))


# ---------------------------------------------------------------- cloud
class Cloud:
    def __init__(self, name, n=34, seed=3, color=(0.93, 0.92, 0.99)):
        self.root = empty(name)
        rnd = random.Random(seed)
        m = mat(f"{name}_m", color, 0.95, emit=color, strength=0.18)
        self.balls = []
        for i in range(n):
            # flattened puffy layout inside a unit dome
            ang = rnd.uniform(0, 2 * math.pi)
            rad = rnd.uniform(0, 0.75) ** 0.7
            x, y = math.cos(ang) * rad, math.sin(ang) * rad * 0.8
            z = rnd.uniform(-0.1, 0.55) * (1 - rad * 0.6)
            r = rnd.uniform(0.32, 0.55) * (1.15 - rad * 0.4)
            b = sphere(f"{name}_b{i}", 1.0, (x, y, z), m, self.root, 2)
            b.scale = (r, r, r * 0.85)
            self.balls.append((b, r, rnd.uniform(0, 6.28)))
        self.root.hide_render = True

    def set(self, center, radius, t, spin=0.0):
        if radius < 0.03:
            self.root.hide_render = True
            for b, _, _ in self.balls:
                b.hide_render = True
            return
        self.root.hide_render = False
        for b, r, ph in self.balls:
            b.hide_render = False
            w = 1 + 0.06 * math.sin(t * 2.3 + ph)
            b.scale = (r * w, r * w, r * 0.85 * w)
        self.root.location = center
        self.root.scale = (radius, radius, radius)
        self.root.rotation_euler = Euler((0, 0, spin))


# ---------------------------------------------------------------- town
def build_town(tl):
    shops = list(tl["town"].get("shops") or [])
    town_name = tl["town"]["name"]
    grass = mat("grass", hex_rgb("#6cc24a"), 0.8)
    road = mat("road", hex_rgb("#3b3f4a"), 0.85)
    walk = mat("walk", hex_rgb("#c9c9cf"), 0.8)
    yellow = mat("yellow", hex_rgb("#ffd43b"), 0.6)
    white = mat("white", hex_rgb("#ffffff"), 0.6)
    glass = mat("glass", hex_rgb("#9fd8ff"), 0.15, emit=hex_rgb("#bfe6ff"), strength=0.25)
    dark = mat("door", hex_rgb("#5a3a22"), 0.6)
    roofm = mat("roof", hex_rgb("#c0392b"), 0.6)

    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
    g = bpy.context.active_object
    g.data.materials.append(grass)
    box("road", (300, 6, 0.1), (0, 0, 0.05), road, bevel=0)
    for x in range(-60, 61, 4):
        box(f"dash{x}", (1.8, 0.22, 0.02), (x, 0, 0.11), yellow, bevel=0)
    box("walkN", (300, 3.4, 0.3), (0, 4.6, 0.0), walk, bevel=0.03)
    box("walkS", (300, 3.4, 0.3), (0, -4.6, 0.0), walk, bevel=0.03)

    # shop strip on the north side, fronts at y=6.3, facing -Y
    palette = ["#ff8fab", "#74c0fc", "#ffd8a8", "#b2f2bb", "#d0bfff", "#ffe066"]
    awn = ["#e64980", "#1c7ed6", "#f76707", "#2f9e44", "#7048e8", "#f59f00"]
    # Yart Mart goes behind the hero at x=0; the rest fan out.
    order = sorted(shops, key=lambda s: 0 if "yart" in s.lower() else 1)
    xs = [0, 6.5, -6.5, -13, 13, -19.5]
    for i, name in enumerate(order[:6]):
        x = xs[i]
        w, h = 6.0, 5.2 + (i % 2) * 1.2
        body = mat(f"shop{i}", hex_rgb(palette[i % 6]), 0.7)
        box(f"shop{i}", (w, 6, h), (x, 9.3, h / 2), body, bevel=0.08)
        box(f"door{i}", (1.3, 0.2, 2.3), (x, 6.25, 1.3), dark, bevel=0.04)
        for wx in (-1.9, 1.9):
            box(f"win{i}{wx}", (1.6, 0.15, 1.5), (x + wx, 6.25, 1.9), glass, bevel=0.03)
        box(f"awning{i}", (w + 0.2, 1.2, 0.18), (x, 5.8, 3.05), mat(f"awn{i}", hex_rgb(awn[i % 6]), 0.6), bevel=0.05, rot=(-0.25, 0, 0))
        box(f"sign{i}", (w * 0.9, 0.2, 1.1), (x, 6.2, 3.95), white, bevel=0.05)
        text(f"signtxt{i}", name.upper(), 0.62, (x, 6.07, 3.95), mat(f"signink{i}", hex_rgb(awn[i % 6]), 0.5), max_width=w * 0.82)
    # fill the rest of the strip with houses
    for x in (-26, 19.5, 26):
        house(x, 9.3, 0, palette, roofm, dark, glass)
    # rooftop billboard with the town name
    box("board", (13, 0.4, 2.6), (-3.25, 11.5, 8.6), white, bevel=0.1)
    for px in (-8, 1.5):
        box(f"pole{px}", (0.3, 0.3, 3.0), (px, 11.6, 6.6), mat("pole", hex_rgb("#868e96"), 0.5), bevel=0)
    text("townname", town_name.upper(), 1.35, (-3.25, 11.27, 8.6), mat("townink", hex_rgb("#7048e8"), 0.5), max_width=12)

    # south side: houses facing +Y, trees and lamps
    for i, x in enumerate(range(-30, 31, 8)):
        house(x, -24.0, math.pi, palette[i % 6:] + palette[: i % 6], roofm, dark, glass)
    # greenery: street trees, a tree line peeking over the shop roofs, yard trees
    rnd = random.Random(21)
    for x in (-30, -24, -18, -11, 11, 18, 24, 30):
        tree(x + rnd.uniform(-0.6, 0.6), -7.3, rnd)
    for x in (-19.5, 17.0, 22.5, 28.0):
        tree(x, 5.7, rnd, scale=0.9)
    for x in range(-34, 35, 5):
        tree(x + rnd.uniform(-1.5, 1.5), 15.5 + rnd.uniform(0, 3), rnd, scale=rnd.uniform(1.4, 1.9))
    for x in range(-30, 31, 8):
        tree(x + 3.6, -19.5, rnd, scale=1.1)
    # flower planters along the shop fronts (kept clear of the hero spot)
    soil = mat("planter", hex_rgb("#8d5524"), 0.7)
    flowers = [mat(f"flower{c}", hex_rgb(c), 0.5) for c in ("#ff6b9a", "#ffd43b", "#ff922b", "#cc5de8", "#ffffff")]
    for x in (-15.6, -10.4, -8.6, -4.4, 4.4, 8.6, 10.4):
        box(f"planter{x}", (1.3, 0.55, 0.45), (x, 5.95, 0.38), soil, bevel=0.06)
        sphere(f"bush{x}", 0.42, (x, 5.95, 0.75), mat("bush", hex_rgb("#37b24d"), 0.8), scale=(1.5, 0.7, 0.7))
        for k in range(4):
            sphere(f"fl{x}{k}", 0.11, (x - 0.5 + k * 0.33, 5.75, 0.95 + 0.05 * (k % 2)), flowers[(k + int(x)) % 5], subdiv=1)
    # parked cars, away from where the cast stands
    for i, (x, y, rot) in enumerate([(-9.5, -2.25, 0), (8.5, -2.25, math.pi), (15.5, -2.25, 0),
                                     (-18.5, 2.25, math.pi), (12.5, 2.25, 0), (-25, -2.25, math.pi)]):
        car(f"parked{i}", CAR_COLORS[(i * 2) % len(CAR_COLORS)], (x, y, 0.1), rot)
    lampm = mat("lamp", hex_rgb("#495057"), 0.4)
    bulb = mat("bulb", (1, 0.95, 0.7), 0.3, emit=(1, 0.9, 0.6), strength=2)
    for x in (-9.75, 9.75, -16.25):
        cyl(f"lamp{x}", 0.09, 4, (x, 3.3, 2.0), lampm)
        sphere(f"bulb{x}", 0.25, (x, 3.3, 4.1), bulb)
    # hydrant + bench props
    red = mat("hydrant", hex_rgb("#e03131"), 0.4)
    cyl("hydrant", 0.22, 0.8, (-3.0, 3.4, 0.55), red)
    box("bench", (2.2, 0.7, 0.18), (10.5, 5.2, 0.75), mat("bench", hex_rgb("#a0522d"), 0.7), bevel=0.04)


CAR_COLORS = ["#fa5252", "#228be6", "#fab005", "#12b886", "#7950f2", "#fd7e14", "#f06595", "#e9ecef"]


def tree(x, y, rnd, scale=1.0):
    trunk = mat("trunk", hex_rgb("#8d5524"), 0.8)
    greens = ["#40c057", "#51cf66", "#2f9e44", "#69db7c"]
    root = empty(f"tree{x:.1f}_{y:.1f}", (x, y, 0))
    root.scale = (scale, scale, scale)
    cyl(f"trunk{x:.1f}{y:.1f}", 0.25, 2.4, (0, 0, 1.2), trunk, root)
    for k in range(3):
        g = mat(f"leaf{greens[(k + int(x)) % 4]}", hex_rgb(greens[(k + int(x)) % 4]), 0.75)
        sphere(f"leaf{x:.1f}{y:.1f}{k}", rnd.uniform(0.9, 1.25), (rnd.uniform(-0.5, 0.5), rnd.uniform(-0.4, 0.4), 2.7 + 0.6 * k), g, root, 2)


def car(name, color, loc, rot=0.0):
    """Blocky cartoon car along the X axis; returns its root empty."""
    root = empty(name, loc)
    root.rotation_euler = (0, 0, rot)
    body = mat(f"car{color}", hex_rgb(color), 0.3)
    glassm = mat("carglass", hex_rgb("#a5d8ff"), 0.1, emit=hex_rgb("#d0ebff"), strength=0.15)
    tire = mat("tire", hex_rgb("#212529"), 0.8)
    hub = mat("hub", hex_rgb("#ced4da"), 0.4)
    head = mat("headlight", (1, 1, 0.8), 0.2, emit=(1, 0.95, 0.7), strength=1.5)
    box(f"{name}_body", (3.6, 1.7, 0.75), (0, 0, 0.62), body, root, 0.22)
    box(f"{name}_cab", (2.0, 1.5, 0.7), (-0.2, 0, 1.3), body, root, 0.2)
    box(f"{name}_wf", (0.08, 1.3, 0.5), (0.82, 0, 1.3), glassm, root, 0.03, rot=(0, -0.35, 0))
    for side in (-1, 1):
        box(f"{name}_ws{side}", (1.6, 0.06, 0.45), (-0.2, 0.76 * side, 1.32), glassm, root, 0.03)
        for wx in (-1.15, 1.15):
            cyl(f"{name}_t{side}{wx}", 0.38, 0.3, (wx, 0.78 * side, 0.38), tire, root, rot=(math.pi / 2, 0, 0))
            cyl(f"{name}_h{side}{wx}", 0.18, 0.32, (wx, 0.78 * side, 0.38), hub, root, rot=(math.pi / 2, 0, 0), verts=10)
        box(f"{name}_hl{side}", (0.06, 0.32, 0.18), (1.8, 0.55 * side, 0.72), head, root, 0.02)
    return root


def house(x, y, rot, palette, roofm, dark, glass):
    root = empty(f"house{x}{y}", (x, y, 0))
    root.rotation_euler = (0, 0, rot)
    w, d, h = 6.0, 5.0, 4.0
    box(f"hb{x}{y}", (w, d, h), (0, 0, h / 2), mat(f"house{palette[0]}", hex_rgb(palette[0]), 0.75), root, 0.08)
    bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=w * 0.78, depth=2.4, location=(0, 0, h + 1.2), rotation=(0, 0, math.pi / 4))
    r = bpy.context.active_object
    r.scale = (1, d / w, 1)
    r.data.materials.append(roofm)
    r.parent = root
    box(f"hd{x}{y}", (1.2, 0.2, 2.1), (0, -d / 2, 1.05), dark, root, 0.04)
    for wx in (-1.8, 1.8):
        box(f"hw{x}{y}{wx}", (1.1, 0.15, 1.1), (wx, -d / 2, 2.2), glass, root, 0.03)


# ---------------------------------------------------------------- the show
class Show:
    def __init__(self, tl):
        self.tl = tl
        self.shots = tl["shots"]
        self.stats = tl["stats"]
        self.T = tl["duration"]
        build_town(tl)
        hero = tl["hero"]
        self.hero = Char("hero", hero.get("shirt", "#2f7de1"), hero.get("pants", "#2b3550"), HERO_POS, hair="#3b2a1a")
        self.neighbors = {}
        spots = {
            "waver": Vector((-3.3, 4.2, 0.15)),
            "geeked": Vector((3.4, 4.0, 0.15)),
        }
        extra = [Vector((-10.2, 4.4, 0.15)), Vector((-6.8, 3.9, 0.15)), Vector((-13.8, 4.2, 0.15)), Vector((7.4, 4.3, 0.15))]
        hats = {"Mailman": "#1c3d8c", "Grandma": "#dee2e6"}
        for nb in tl.get("neighbors", []):
            role = nb.get("role", "")
            pos = spots.pop(role, None) if role in spots else None
            if pos is None:
                pos = extra.pop(0)
            c = Char(nb["name"].replace(" ", "").replace(".", ""), nb.get("shirt", "#888888"), nb.get("pants", "#333333"), pos,
                     hair="#e9ecef" if role == "grandma" else ("#2b2b2b" if role != "geeked" else "#6b4226"),
                     hat=hats.get(nb["name"]))
            c.role = role
            self.neighbors[nb["name"]] = c
        self.gary = next((c for c in self.neighbors.values() if c.role == "geeked"), None)
        self.waver = next((c for c in self.neighbors.values() if c.role == "waver"), None)
        if self.gary:
            self._geek_face(self.gary)
        self.cloud = Cloud("bigcloud", 40, seed=5)
        self.puffs = {}
        for c in [self.hero, *self.neighbors.values()]:
            self.puffs[c.name] = Cloud(f"puff_{c.name}", 9, seed=hash(c.name) % 97)
        self.fog = Cloud("fog", 30, seed=11, color=(0.9, 0.88, 0.97))
        self.traffic = []
        for i, (lane, direction, phase) in enumerate([(-1.4, 1, 0.0), (1.4, -1, 0.35), (-1.4, 1, 0.55), (1.4, -1, 0.8)]):
            c = car(f"traffic{i}", CAR_COLORS[(i * 3 + 1) % len(CAR_COLORS)], (0, lane, 0.1), 0 if direction > 0 else math.pi)
            self.traffic.append((c, lane, direction, phase))
        laps = max(1, round(self.T / 12.0))
        self.traffic_period = self.T / laps
        # light + world
        bpy.ops.object.light_add(type="SUN", location=(0, 0, 30))
        sun = bpy.context.active_object
        sun.data.energy = 3.2
        sun.data.angle = math.radians(8)
        sun.data.color = (1.0, 0.96, 0.88)
        sun.rotation_euler = Euler((math.radians(50), math.radians(-12), math.radians(-35)))
        world = bpy.data.worlds.new("sky")
        bpy.context.scene.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes["Background"]
        bg.inputs["Color"].default_value = (*hex_rgb("#7cc8ff"), 1)
        bg.inputs["Strength"].default_value = 1.1
        self.sky = bg
        cam_data = bpy.data.cameras.new("cam")
        cam_data.sensor_fit = "VERTICAL"
        cam_data.sensor_height = 36
        self.cam = bpy.data.objects.new("cam", cam_data)
        bpy.context.scene.collection.objects.link(self.cam)
        bpy.context.scene.camera = self.cam
        self.ambient_period = self._ambient_period()

    def _geek_face(self, c):
        white = mat("bloodshot", (1.0, 0.82, 0.82), 0.4, emit=(1, 0.2, 0.2), strength=0.12)
        red = mat("pupil", hex_rgb("#c92a2a"), 0.3)
        lid = mat("skin", SKIN, 0.45)
        vein = mat("vein", hex_rgb("#e03131"), 0.4, emit=hex_rgb("#ff0000"), strength=0.4)
        c.geek = []
        for side in (-1, 1):
            e = sphere(f"geekeye{side}", 0.16, (0.17 * side, -0.33, 0.5), white, c.neck, 3, (1.0, 0.45, 0.85))
            p = sphere(f"geekpupil{side}", 0.05, (0.17 * side + 0.02 * side, -0.4, 0.47), red, c.neck, 2, (1, 0.4, 1))
            lidb = box(f"geeklid{side}", (0.36, 0.1, 0.13), (0.17 * side, -0.4, 0.6), lid, c.neck, 0.04, rot=(0, 0, -0.18 * side))
            for k in range(3):
                v = box(f"vein{side}{k}", (0.11, 0.02, 0.014), (0.17 * side + (k - 1) * 0.06 * side * 0.7, -0.405, 0.46 + (k - 1) * 0.04),
                        vein, c.neck, 0, rot=(0, 0.5 * (k - 1), 0))
                c.geek.append(v)
            c.geek += [e, p, lidb]
        c.geek.append(smile("geekgrin", c.neck, (0, -0.37, 0.3), 0.36, mat("black", (0.01, 0.01, 0.01), 0.3), open_mouth=True))
        self.set_geek(False)

    def set_geek(self, on):
        if not self.gary:
            return
        for o in self.gary.geek:
            o.hide_render = not on
        for e in self.gary.eyes:
            e.hide_render = on
        self.gary.mouth.hide_render = on

    def _ambient_period(self):
        n = max(1, round(self.T / 1.6))
        return self.T / n

    # ---------------------------------------------------------- time helpers
    def shot_at(self, t):
        if t < self.shots[0]["start"]:
            return self.shots[0]
        for s in self.shots:
            if s["start"] <= t < s["end"]:
                return s
        return self.shots[-1]

    def radius_for(self, level):
        return 0 if level <= 0 else 0.55 * level**0.6

    def cloud_radius(self, t):
        r = 0.0
        prev = 0.0
        for st in self.stats:
            if t < st["start"]:
                break
            x = (t - st["start"]) / 0.75
            r = lerp(self.radius_for(prev), self.radius_for(st["level"]), ease_out_back(x))
            prev = st["level"]
        return r

    def cloud_center(self, r):
        head_top = 3.15
        k = max(0.0, min(1.0, (r - 3.5) / 7))
        bottom = lerp(head_top, -0.6 * r, k)
        return Vector((HERO_POS.x + 0.35 * r + 0.3, HERO_POS.y - 0.5 - 0.25 * r * (1 + k), bottom + 0.62 * r))

    def react_state(self, t):
        cur = None
        for s in self.shots:
            if s["kind"] == "react" and s["start"] <= t:
                cur = s
            if s["kind"] == "outro" and s["start"] <= t:
                return None
        return cur

    # ---------------------------------------------------------- posing
    def pose(self, t):
        shot = self.shot_at(t)
        hero = self.hero
        chars = [hero, *self.neighbors.values()]
        for c in chars:
            c.reset_pose()
        self.set_geek(False)
        self.fog.set(Vector((0, 0, 0)), 0, t)
        P = self.ambient_period
        kind = shot["kind"]
        # background traffic (cut away during hero/Gary close shots so nothing blocks them)
        hide_cars = kind in ("hit", "closeup", "charge", "line") or (
            kind == "react" and shot.get("react") in ("none", "glance", "wave", "lost")
        )
        for c, lane, direction, phase in self.traffic:
            u = (t / self.traffic_period + phase) % 1.0
            c.location = Vector((direction * (-50 + 100 * u), lane, 0.1))
            c.hide_render = hide_cars
            for ch in c.children:
                ch.hide_render = hide_cars
        outro = next((s for s in self.shots if s["kind"] == "outro"), None)

        # ---- ambient: everyone puffing (opening, shop strip, outro)
        ambient = kind in ("open", "line", "outro")
        for i, c in enumerate(chars):
            puff = self.puffs[c.name]
            puff.set(Vector((0, 0, 0)), 0, t)
            if ambient and not (c is hero and kind == "line"):
                ph = ((t / P) + i * 0.37) % 1.0
                arm = ease(ph / 0.25) if ph < 0.25 else (1.0 if ph < 0.45 else 1 - ease((ph - 0.45) / 0.25))
                c.arm_to_mouth(arm)
                c.set_glow(4.0 if 0.2 < ph < 0.45 else 0.0)
                if 0.45 < ph < 0.95:
                    k = (ph - 0.45) / 0.5
                    m = c.mouth_pos()
                    puff.set(m + Vector((0.15, -0.3 - 0.4 * k, 0.4 * k)), 0.45 * math.sin(math.pi * k) + 0.05, t)

        # ---- the hero walking out of Yart Mart
        if kind == "line" and shot.get("name") == "yart_mart" or (kind == "line" and self._line_index(shot) == 2):
            x = (t - shot["start"]) / max(0.1, shot["end"] - shot["start"])
            hero.root.location = DOOR_POS.lerp(HERO_POS, ease(x / 0.6))
            hero.walk(t * 9, 0.5 * (1 - ease((x - 0.5) / 0.15)))
            hero.arm_to_mouth(0.35 * ease((x - 0.6) / 0.3))
        elif kind == "line" and self._line_index(shot) == 1:
            hero.root.location = DOOR_POS  # hidden inside the shop

        # ---- big cloud
        r = self.cloud_radius(t)
        center = self.cloud_center(r)
        if outro and t >= outro["start"]:
            x = (t - outro["start"]) / (outro["end"] - outro["start"])
            k = ease(x / 0.8)
            center = center + Vector((70 * k, 30 * k, 25 * k))
            r = r * (1 - ease(x / 0.85))
        self.cloud.set(center, r, t, spin=0.05 * t)

        # ---- hit choreography
        if kind == "hit":
            s0, t1, t2 = shot["start"], shot["inhale_start"], shot["shout_start"]
            if t < t1:
                hero.arm_to_mouth(0.6 * ease((t - s0) / max(0.2, t1 - s0)))
            elif t < t2:
                x = (t - t1) / (t2 - t1)
                hero.arm_to_mouth(0.6 + 0.4 * ease(x * 3))
                hero.neck.rotation_euler = Euler((0.25 * ease(x), 0, 0))
                hero.hips.rotation_euler = Euler((0.12 * ease(x), 0, 0))
                hero.set_glow(6 * x + 1)
            else:
                x = (t - t2) / 0.6
                hero.arm_to_mouth(1 - 0.7 * ease(x))
                hero.neck.rotation_euler = Euler((-0.35 * (1 - ease((t - t2) / 1.2)), 0, 0))
                hero.hips.location = (0, 0, 1.0 + 0.25 * math.sin(math.pi * min(1, x * 1.5)))
                hero.hips.rotation_euler = Euler((-0.2 * (1 - ease(x)), 0, 0))
        if kind == "charge":
            hero.arm_to_mouth(0.55)
            blink = int(t * (4 + 6 * (t - shot["start"]) / (shot["end"] - shot["start"]))) % 2
            hero.set_glow(12 if blink else 0.3)
            hero.root.location = HERO_POS + Vector((0.03 * math.sin(t * 61), 0, 0))
        if kind in ("react", "news", "closeup"):
            hero.arm_to_mouth(0.3)

        # ---- neighbor reactions (state persists until the outro)
        st = self.react_state(t)
        if st is not None:
            self.apply_reaction(st, t)
        if kind == "closeup" and self.gary:
            g = self.gary
            g.root.location = g.home
            g.root.hide_render = False
            self.set_geek(True)
            g.neck.rotation_euler = Euler((0.1, 0.25 * math.sin(t * 1.3), 0.12 * math.sin(t * 0.9)))
            g.hips.rotation_euler = Euler((0, 0.06 * math.sin(t * 1.7), 0))
            self.cloud.set(Vector((0, 0, 0)), 0, t)
            self.fog.set(g.home + Vector((0, 3.2, 1.6)), 3.6, t, spin=0.1 * t)


    def _line_index(self, shot):
        lines = [s for s in self.shots if s["kind"] == "line"]
        for i, s in enumerate(lines):
            if s is shot:
                return i + 1
        return 0

    def apply_reaction(self, st, t):
        react = st["react"]
        dt = t - st["start"]
        nbs = list(self.neighbors.values())
        order = ["glance", "wave", "cough", "cough_hard", "lost", "flee", "gone"]
        lvl = order.index(react) if react in order else -1
        for i, c in enumerate(nbs):
            if c is self.gary and lvl >= order.index("lost"):
                continue
            towards = 1 if c.home.x < HERO_POS.x else -1
            if lvl >= order.index("glance"):
                c.neck.rotation_euler = Euler((0, 0, -0.6 * towards))
            if lvl >= order.index("cough"):
                amp = 0.35 if lvl >= order.index("cough_hard") else 0.2
                c.hips.rotation_euler = Euler((amp * (0.5 + 0.5 * math.sin(t * 9 + i)), 0, 0))
                c.arms[-1].rotation_euler = Euler((-1.9, -0.4, 0))
            if lvl >= order.index("flee"):
                run = min(dt, 3.0) * 4.5 + (3 if react == "gone" else 0)
                c.root.location = c.home + Vector((-towards * run, -0.6, 0))
                c.root.rotation_euler = Euler((0, 0, -towards * math.pi / 2))
                c.walk(t * 14, 0.8)
                c.hips.rotation_euler = Euler((0.25, 0, 0))
        if self.waver and react in ("wave",):
            self.waver.wave(t * 12)
        if self.waver and react in ("cough", "cough_hard"):
            self.waver.wave(t * 16)
        if self.gary:
            g = self.gary
            if react == "lost":
                x = ease(dt / max(0.5, st["end"] - st["start"]))
                c_r = self.cloud_radius(t)
                target = self.cloud_center(c_r)
                target.z = g.home.z
                g.root.location = g.home.lerp(target, x * 0.55)
                g.root.rotation_euler = Euler((0, 0, math.atan2(target.x - g.home.x, -(target.y - g.home.y)) * 0.6))
                g.walk(t * 7, 0.45)
                g.arms[-1].rotation_euler = Euler((-1.5, 0, 0))
                g.arms[1].rotation_euler = Euler((-1.5, 0, 0))
            elif order.index(react) > order.index("lost") if react in order else False:
                g.root.hide_render = True

    # ---------------------------------------------------------- camera
    def camera(self, t):
        shot = self.shot_at(t)
        kind = shot["kind"]
        dur = max(0.1, shot["end"] - shot["start"])
        x = (t - shot["start"]) / dur
        r = self.cloud_radius(t)
        hero_head = HERO_POS + Vector((0, 0, 2.4))
        lens = 26
        shake = 0.0
        if kind in ("open", "outro"):
            # outro ends on the exact framing the opening starts with
            A = (Vector((-1.2, -11.0, 5.2)), Vector((-0.6, 5, 3.4)))
            B = (Vector((-0.6, -8.8, 4.2)), Vector((-0.3, 5, 3.1)))
            k = ease(x) if kind == "open" else 1 - ease((x - 0.35) / 0.65)
            loc, tgt = A[0].lerp(B[0], k), A[1].lerp(B[1], k)
            lens = 24
        elif kind == "line" and self._line_index(shot) == 1:
            loc = Vector((lerp(-15.5, -6.0, ease(x)), -3.2, 2.9))
            tgt = Vector((loc.x + 0.6, 5.0, 2.3))
            lens = 24
        elif kind == "line":
            loc = Vector((1.2, -3.8, 2.6))
            tgt = Vector((0, 5.0, 2.9))
            lens = 26
        elif kind == "hit":
            side = 1 if shot["hit"] % 2 else -1
            rr = max(r, 0.6)
            focus = hero_head.lerp(self.cloud_center(rr), rr / (rr + 2.2)) + Vector((0, 0, 0.25))
            dist = 5.0 + 2.7 * rr
            if rr > 9:
                # aerial: the town is under the cloud
                dist = 8 + 1.7 * rr
                loc = focus + Vector((0.3 * dist * side, -0.75 * dist, 0.65 * dist))
            else:
                loc = focus + Vector((0.28 * dist * side, -dist, 0.1 * dist + 0.2))
            tgt = focus
            lens = 28
            if t >= shot["shout_start"]:
                shake = 0.08 * max(0, 1 - (t - shot["shout_start"]) / 0.5) * (1 + rr / 4)
            # slow push during the line
            loc = loc.lerp(tgt, 0.06 * ease(x))
        elif kind == "react":
            react = shot.get("react", "none")
            rr = max(r, 1)
            if react in ("none", "glance") and rr < 9:
                side = 1 if shot["hit"] % 2 else -1
                focus = hero_head.lerp(self.cloud_center(rr), rr / (rr + 2.2)) + Vector((0, 0, 0.25))
                dist = 6.5 + 2.9 * rr
                loc = focus + Vector((-0.35 * dist * side, -dist, 0.12 * dist))
                tgt = focus
                lens = 28
            elif react == "wave" and self.waver:
                p = self.waver.home + Vector((0, 0, 2.2))
                loc = p + Vector((-1.2, -5.5, 0.3))
                tgt = p + Vector((0.8, 0, 0.6))
            elif react == "lost" and self.gary:
                p = self.gary.home + Vector((0, 0, 2.0))
                c = self.cloud_center(rr)
                tgt = p.lerp(c, 0.35)
                loc = tgt + Vector((9.0 + rr, -6.0 - rr, 2.5))
            elif react in ("flee", "gone") or rr > 9:
                c = self.cloud_center(rr)
                loc = c + Vector((0.4 * rr, -1.5 * rr - 12, 1.1 * rr + 8))
                tgt = c + Vector((0, 0, -0.3 * rr))
                lens = 24
            else:
                loc = Vector((0, -13 - rr, 4 + rr * 0.6))
                tgt = Vector((0, 4.5, 1.8 + rr * 0.35))
                lens = 24
            loc = loc.lerp(tgt, 0.05 * ease(x))
        elif kind == "closeup":
            g = self.gary.home if self.gary else HERO_POS
            p = g + Vector((0, 0, 2.45))
            loc = p + Vector((0.2 + 0.15 * math.sin(t), -4.4 + 0.6 * ease(x), 0.1))
            tgt = p + Vector((0, 0, -0.12))
            lens = 38
        elif kind == "charge":
            p = HERO_POS + Vector((0.15, -0.5, 2.35))
            loc = p + Vector((1.0, -3.6 + 0.8 * ease(x), 0.1))
            tgt = p
            lens = 40
            shake = 0.015 + 0.04 * x
        elif kind == "news":
            c = self.cloud_center(max(r, 1))
            loc = c + Vector((10, -2.2 * r - 15, 1.6 * r + 12))
            tgt = c
            lens = 30
        else:
            loc, tgt = Vector((0, -12, 5)), Vector((0, 4, 2))
        if shake:
            loc = loc + Vector((math.sin(t * 77) * shake, 0, math.cos(t * 91) * shake))
        self.cam.location = loc
        look_at(self.cam, tgt)
        self.cam.data.lens = lens
        # sky dims a little as the cloud takes over, and clears in the outro
        outro = next((s for s in self.shots if s["kind"] == "outro"), None)
        if outro and t >= outro["start"]:
            r *= 1 - ease((t - outro["start"]) / ((outro["end"] - outro["start"]) * 0.7))
        gray = min(1.0, max(0.0, (r - 6) / 14))
        base = Vector(hex_rgb("#7cc8ff"))
        storm = Vector(hex_rgb("#a7a3b8"))
        col = base.lerp(storm, gray)
        self.sky.inputs["Color"].default_value = (*col, 1)


def setup_render(res, samples, threads):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 3
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 1
    sc.cycles.transmission_bounces = 0
    sc.cycles.volume_bounces = 0
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.render.use_persistent_data = True
    if threads:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = threads
    w, h = res
    sc.render.resolution_x = w
    sc.render.resolution_y = h
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.1


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--res", default="720x1280")
    ap.add_argument("--samples", type=int, default=8)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--times", default="", help="comma-separated seconds to render as stills")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=-1)
    ap.add_argument("--every", type=int, default=1, help="render every Nth frame (shard index via --start)")
    a = ap.parse_args(argv)

    tl = json.loads(Path(a.timeline).read_text())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    w, h = (int(v) for v in a.res.split("x"))
    setup_render((w, h), a.samples, a.threads)
    show = Show(tl)

    if a.times:
        jobs = [(float(s), out / f"still_{float(s):07.2f}.png") for s in a.times.split(",")]
    else:
        n = int(math.ceil(tl["duration"] * a.fps))
        end = n if a.end < 0 else min(n, a.end)
        jobs = [(f / a.fps, out / f"f_{f:05d}.png") for f in range(a.start, end, a.every)]

    for t, path in jobs:
        if path.exists() and path.stat().st_size > 0:
            continue
        show.pose(t)
        show.camera(t)
        bpy.context.scene.render.filepath = str(path.with_suffix(".tmp.png"))
        bpy.ops.render.render(write_still=True)
        os.replace(path.with_suffix(".tmp.png"), path)
        print(f"[frame] {path.name} t={t:.2f}", flush=True)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    main(argv)
