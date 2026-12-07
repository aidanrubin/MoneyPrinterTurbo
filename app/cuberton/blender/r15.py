"""R15 blocky character kit (Character-Kit-Specs.md, Dec 4). Runs inside Blender.

Classic blocky silhouette, about 5.2 units tall, built from 15 parts that bend at the
elbows and knees, wearing:
- 2D base clothes: textured shirts and pants (fabric weave, seams, prints as decals)
- 3D layered pieces on top: hoodie, open jacket, knit sweater, sweats, chunky sneakers
- new-style hair: 15-40 tapered locks with bangs and volume, darker at the roots
- a simple classic face decal (eyes open)

Everything is an original build: no Roblox meshes, textures or logos.
"""

import math
import os
import random
import tempfile

import bpy
import bmesh
from mathutils import Matrix, Vector

import common as C

# ---------------------------------------------------------------- body layout (feet at z=0)
FOOT_H = 0.32
LEG_W, LEG_D = 0.98, 1.0
LOWER_LEG_H, UPPER_LEG_H = 0.84, 0.84  # with the foot: legs are 2.0
TORSO_W, TORSO_D = 2.0, 1.0
LOWER_TORSO_H, UPPER_TORSO_H = 0.75, 1.25
ARM_W, ARM_D = 0.98, 1.0
UPPER_ARM_H, LOWER_ARM_H, HAND_H = 0.9, 0.8, 0.3
HEAD = 1.2
HIP_Z = FOOT_H + LOWER_LEG_H + UPPER_LEG_H  # 2.0
WAIST_Z = HIP_Z + LOWER_TORSO_H
SHOULDER_Z = WAIST_Z + UPPER_TORSO_H  # 4.0
NECK_Z = SHOULDER_Z + 0.06


def _mat(name, base_hex, kind="fabric", rough=0.6):
    """A shaded material: fabric weave, knit rib, denim, skin grain, rubber or plain plastic,
    darker toward the bottom of each part (painted shade) plus ambient occlusion."""
    key = f"R15_{kind}_{base_hex}_{name}"
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    base = C.hex_to_linear(base_hex)
    N = nt.nodes.new
    tc = N("ShaderNodeTexCoord")
    sep = N("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    grad = N("ShaderNodeValToRGB")
    grad.color_ramp.elements[0].position, grad.color_ramp.elements[1].position = 0.0, 0.8
    grad.color_ramp.elements[0].color = tuple(c * 0.72 for c in base[:3]) + (1.0,)
    grad.color_ramp.elements[1].color = tuple(min(1.0, c * 1.05) for c in base[:3]) + (1.0,)
    nt.links.new(sep.outputs["Z"], grad.inputs["Fac"])
    color_out = grad.outputs["Color"]
    height = None
    if kind in ("fabric", "knit", "denim", "skin", "hair"):
        if kind == "knit":
            tex = N("ShaderNodeTexWave")
            tex.wave_type = "BANDS"
            tex.bands_direction = "X"
            tex.inputs["Scale"].default_value = 14.0
            amt = 0.35
        elif kind == "denim":
            tex = N("ShaderNodeTexWave")
            tex.bands_direction = "DIAGONAL"
            tex.inputs["Scale"].default_value = 70.0
            tex.inputs["Distortion"].default_value = 3.0
            amt = 0.3
        elif kind == "hair":
            tex = N("ShaderNodeTexWave")
            tex.bands_direction = "Z"
            tex.inputs["Scale"].default_value = 3.0
            tex.inputs["Distortion"].default_value = 2.0
            amt = 0.12
        elif kind == "skin":
            tex = N("ShaderNodeTexNoise")
            tex.inputs["Scale"].default_value = 25.0
            amt = 0.06
        else:
            tex = N("ShaderNodeTexWave")
            tex.inputs["Scale"].default_value = 55.0
            tex.inputs["Distortion"].default_value = 1.5
            amt = 0.18
        nt.links.new(tc.outputs["Object"], tex.inputs["Vector"])
        mix = N("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = amt
        nt.links.new(color_out, mix.inputs[6])
        nt.links.new(tex.outputs["Color"], mix.inputs[7])
        color_out = mix.outputs[2]
        height = tex.outputs["Fac"]
    if kind == "hair":  # roots darker than the tips
        tcz = N("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Generated"], tcz.inputs[0])
        root = N("ShaderNodeValToRGB")
        root.color_ramp.elements[0].color = (0.45, 0.45, 0.45, 1)
        root.color_ramp.elements[1].color = (1.15, 1.15, 1.15, 1)
        nt.links.new(tcz.outputs["Z"], root.inputs["Fac"])
        mul = N("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        nt.links.new(color_out, mul.inputs[6])
        nt.links.new(root.outputs["Color"], mul.inputs[7])
        color_out = mul.outputs[2]
    ao = N("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = 0.5
    nt.links.new(color_out, ao.inputs["Color"])
    nt.links.new(ao.outputs["Color"], bsdf.inputs["Base Color"])
    if height is not None:
        bump = N("ShaderNodeBump")
        bump.inputs["Strength"].default_value = {"knit": 0.35, "denim": 0.2, "skin": 0.03, "hair": 0.3}.get(kind, 0.12)
        nt.links.new(height, bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = {"skin": 0.45, "rubber": 0.7, "plastic": 0.35, "hair": 0.5}.get(kind, rough)
    for nm, val in (("Sheen Weight", 0.3 if kind in ("fabric", "knit", "denim") else 0.0),
                    ("Specular IOR Level", 0.5 if kind in ("skin", "plastic", "hair") else 0.3)):
        if nm in bsdf.inputs:
            bsdf.inputs[nm].default_value = val
    return m


def _box(name, size, loc, mat, coll, bevel=0.05, segs=3):
    o = C.make_block(name, size, loc, mat, coll, bevel=0)
    if bevel:
        b = o.modifiers.new("bevel", "BEVEL")
        b.width, b.segments, b.limit_method = bevel, segs, "ANGLE"
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def _decal(name, png, size, loc, coll, rot=(math.pi / 2, 0, 0)):
    m = C.decal_material(name + "_mat", png)
    o = C.make_plane(name, size[0], size[1], loc, m, coll, rotation=rot)
    return o


# ---------------------------------------------------------------- 2D prints (PIL, original designs)

def _hex_rgba(h, a=1.0):
    h = (h or "#FFFFFF").lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)] + [a]


def _print_png(kind: str, color: str, accent: str, out: str) -> str:
    """Original 2D prints, drawn with numpy masks (Blender's Python has no PIL)."""
    import numpy as np

    W = H = 256
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    yy = H - 1 - yy  # image rows go bottom-up in Blender
    img = np.zeros((H, W, 4), dtype=np.float32)
    black = np.array([0.03, 0.03, 0.04, 1.0], dtype=np.float32)

    def paint(mask, rgba):
        img[mask] = rgba

    if kind == "zip":
        paint((abs(xx - 128) < 5), _hex_rgba(accent))
        paint((abs(xx - 128) < 10) & ((yy.astype(int) % 14) < 5), _hex_rgba(accent))
    elif kind == "star":
        cx, cy = 128, 110
        ang = np.arctan2(yy - cy, xx - cx) + np.pi / 2
        r = np.hypot(xx - cx, yy - cy)
        k = np.cos(np.pi / 5) / np.cos((ang % (2 * np.pi / 5)) - np.pi / 5)
        edge = 60 * (0.5 + 0.5 * k ** 6)
        paint(r < edge + 5, black)
        paint(r < edge, _hex_rgba(accent))
    elif kind == "stripes":
        paint(((yy.astype(int) // 26) % 2) == 0, _hex_rgba(accent))
    elif kind == "face":
        for ex in (82, 174):
            paint(((xx - ex) / 17) ** 2 + ((yy - 100) / 27) ** 2 < 1, black)
            paint(((xx - ex + 5) / 6) ** 2 + ((yy - 90) / 6) ** 2 < 1, [1, 1, 1, 1])
            paint((abs(xx - ex) < 22) & (abs(yy - 56) < 4), black)
        r = np.hypot(xx - 128, yy - 150)
        paint((abs(r - 36) < 5) & (yy > 160), black)
    im = bpy.data.images.new(os.path.basename(out), W, H, alpha=True)
    im.pixels.foreach_set(img.ravel())
    im.filepath_raw = out
    im.file_format = "PNG"
    im.save()
    return out


# ---------------------------------------------------------------- hair (tapered locks)

def _lock(name, root, direction, length, width, mat, coll, curl=0.25, flat=0.5, wave=0.0):
    """A tapered, slightly curved lock: a 6-sided cone, flattened into a ribbon, bent along its length."""
    bm = bmesh.new()
    segs, rings = 6, 5
    verts = []
    for r in range(rings + 1):
        t = r / rings
        rad = width * 1.45 * (1 - t) ** 0.55 + 0.01
        ring = []
        for s in range(segs):
            a = 2 * math.pi * s / segs
            x, y = rad * math.cos(a), rad * math.sin(a) * flat
            z = t * length
            x += curl * length * t * t  # bend toward +x as it grows
            x += wave * 0.08 * math.sin(t * math.pi * 2.5)
            ring.append(bm.verts.new((x, y, z)))
        verts.append(ring)
    for r in range(rings):
        for s in range(segs):
            bm.faces.new((verts[r][s], verts[r][(s + 1) % segs], verts[r + 1][(s + 1) % segs], verts[r + 1][s]))
    bm.faces.new(list(reversed(verts[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    coll.objects.link(o)
    o.data.materials.append(mat)
    d = Vector(direction).normalized()
    rot = d.to_track_quat("Z", "Y")
    o.matrix_world = Matrix.Translation(root) @ rot.to_matrix().to_4x4()
    return o


HAIR_STYLES = ("messy_fringe", "wolf_cut", "fluffy", "spiky", "long_wavy", "layered_bob", "buzz", "ponytail")


def build_hair(style, color, head_c, coll, seed=3, under_hat=False):
    """15-40 locks around the head top, bangs at the brow, volume at the sides."""
    rnd = random.Random(seed)
    mat = _mat("hair", color, "hair")
    objs = []
    h = HEAD / 2
    # scalp shell so no skin shows between locks
    cap_h = 0.45 if style != "buzz" else 0.3
    cap = _box("hair_cap", (HEAD + 0.1, HEAD + 0.1, cap_h), head_c + Vector((0, 0.03, h - cap_h / 2 + 0.06)), mat,
               coll, bevel=0.2, segs=4)
    objs.append(cap)
    if style == "buzz":
        return objs
    # volume mass: rounded shells behind and beside the head so no scalp shows between locks
    drop = {"messy_fringe": 0.75, "wolf_cut": 1.0, "fluffy": 0.6, "spiky": 0.55, "long_wavy": 1.9,
            "layered_bob": 1.05, "ponytail": 0.55}[style]
    objs.append(_box("hair_back", (HEAD + 0.22, 0.42, drop), head_c + Vector((0, h - 0.08, h - drop / 2 + 0.02)), mat,
                     coll, bevel=0.18, segs=4))
    if style in ("layered_bob", "long_wavy", "wolf_cut"):
        for sx in (-1, 1):
            objs.append(_box(f"hair_sidemass{sx}", (0.28, HEAD * 0.75, drop * 0.85),
                             head_c + Vector((sx * (h + 0.08), 0.12, h - drop * 0.85 / 2)), mat, coll, bevel=0.12,
                             segs=4))
    L = {"messy_fringe": 0.75, "wolf_cut": 0.95, "fluffy": 0.6, "spiky": 0.85, "long_wavy": 2.2,
         "layered_bob": 1.15, "ponytail": 0.55}[style]
    crown = {"messy_fringe": 0.8, "wolf_cut": 0.85, "fluffy": 0.55, "spiky": 0.75, "long_wavy": 0.9,
             "layered_bob": 0.85, "ponytail": 0.7}[style]
    n_top = {"spiky": 22, "fluffy": 26}.get(style, 20)
    top_z = head_c.z + h + 0.05
    for i in range(n_top):  # crown: locks that hug the head and fall outward and down
        a = 2 * math.pi * i / n_top + rnd.uniform(-0.15, 0.15)
        r = rnd.uniform(0.05, 0.35)
        root = Vector((head_c.x + r * math.cos(a), head_c.y + r * math.sin(a), top_z + 0.02))
        out = Vector((math.cos(a), math.sin(a), 0))
        if style == "spiky":
            dirv = out * 0.9 + Vector((0, 0, 0.6))
        elif style == "fluffy":
            dirv = out + Vector((0, 0, -0.2))
        elif style == "ponytail":  # pulled back toward the tie
            dirv = out * 0.35 + Vector((0, 1.0, -0.15))
        else:
            dirv = out * 0.9 + Vector((0, 0, -0.55))
        objs.append(_lock(f"hair_top{i}", root, dirv, crown * rnd.uniform(0.8, 1.1), rnd.uniform(0.2, 0.28), mat, coll,
                          curl=rnd.uniform(-0.15, 0.15)))
    # sides and back: hang down past the ears (layered: two rows)
    rows = 2 if style in ("wolf_cut", "layered_bob", "long_wavy") else 1
    for row in range(rows):
        n = 14
        for i in range(n):
            a = math.pi * 0.15 + (math.pi * 1.7) * i / (n - 1)  # skip the face (front = -y)
            a += math.pi / 2
            if abs(math.atan2(math.sin(a), math.cos(a)) + math.pi / 2) < 1.0:
                continue
            ring_r = h + 0.06 + row * 0.05
            root = Vector((head_c.x + ring_r * math.cos(a), head_c.y + ring_r * math.sin(a),
                           head_c.z + h - 0.1 - row * 0.25))
            out = Vector((math.cos(a), math.sin(a), 0))
            side_len = {"long_wavy": L, "layered_bob": L * 0.85, "wolf_cut": L * 0.9}.get(style, L * 0.7)
            if style == "ponytail":
                side_len = 0.35
            dirv = out * (0.35 if style != "fluffy" else 0.8) + Vector((0, 0, -1))
            objs.append(_lock(f"hair_side{row}_{i}", root, dirv, side_len * rnd.uniform(0.8, 1.05),
                              rnd.uniform(0.2, 0.27), mat, coll, curl=rnd.uniform(-0.3, 0.3),
                              wave=1.0 if style == "long_wavy" else 0.0))
    if style == "ponytail":
        # hair tie at the back of the crown, then a thick tail of locks swinging down the back
        tie = head_c + Vector((0, h + 0.05, h + 0.12))
        objs.append(_box("hair_tie", (0.34, 0.3, 0.34), tie, _mat("hair_tie", "#E85D75", "plastic"), coll, bevel=0.12,
                         segs=3))
        objs.append(_box("hair_knot", (0.5, 0.42, 0.5), tie + Vector((0, 0.18, 0)), mat, coll, bevel=0.2, segs=4))
        for i in range(11):
            a = 2 * math.pi * i / 11
            root = tie + Vector((0.14 * math.cos(a), 0.3, 0.14 * math.sin(a)))
            objs.append(_lock(f"hair_tail{i}", root, Vector((0.15 * math.cos(a), 0.28, -1)), rnd.uniform(1.8, 2.1),
                              rnd.uniform(0.3, 0.36), mat, coll, curl=rnd.uniform(-0.2, 0.2), wave=0.5))
        return objs
    # bangs over the forehead
    n_b = {"messy_fringe": 7, "layered_bob": 8, "fluffy": 6, "spiky": 5}.get(style, 6)
    for i in range(n_b):
        x = (i / (n_b - 1) - 0.5) * (HEAD * 0.95)
        root = Vector((head_c.x + x, head_c.y - h + 0.05, head_c.z + h + 0.02))
        dirv = Vector((x * 0.5, -0.8, -1))
        bl = {"messy_fringe": 0.42, "layered_bob": 0.32, "fluffy": 0.3, "spiky": 0.35}.get(style, 0.32)
        objs.append(_lock(f"hair_bang{i}", root, dirv, bl * rnd.uniform(0.85, 1.15), rnd.uniform(0.15, 0.2), mat, coll,
                          curl=rnd.uniform(-0.2, 0.2), flat=0.35))
    return objs


# ---------------------------------------------------------------- body + clothes

def build_character(spec: dict, coll, tmp_dir=None):
    """spec: {id, skin, shirt, shirt_print, pants, pants_kind, shoes, hair, hair_color, layer: hoodie|jacket|sweater|none,
    layer_color, hat}. Returns {part_name: object}. Bones come later (one per part, R15 names)."""
    tmp_dir = tmp_dir or tempfile.mkdtemp(prefix="r15_")
    sid = spec["id"]
    P = {}
    skin = _mat("skin", spec.get("skin", "#F2C9A0"), "skin")
    shirt = _mat("shirt", spec.get("shirt", "#FFFFFF"), "fabric")
    pants = _mat("pants", spec.get("pants", "#3B5B8C"), spec.get("pants_kind", "denim"))
    lean = math.radians(spec.get("elbow_bend", 12))

    # legs: upper, lower, foot (shoe color on the foot when there are no 3D sneakers)
    for side, sx in (("Left", -0.5), ("Right", 0.5)):
        P[f"{side}UpperLeg"] = _box(f"{sid}_{side}UpperLeg", (LEG_W, LEG_D, UPPER_LEG_H),
                                   (sx, 0, FOOT_H + LOWER_LEG_H + UPPER_LEG_H / 2), pants, coll)
        P[f"{side}LowerLeg"] = _box(f"{sid}_{side}LowerLeg", (LEG_W * 0.98, LEG_D * 0.98, LOWER_LEG_H),
                                   (sx, 0, FOOT_H + LOWER_LEG_H / 2), pants, coll)
        shoe_mat = _mat("shoe", spec.get("shoes", "#26282E"), "plastic")
        P[f"{side}Foot"] = _box(f"{sid}_{side}Foot", (LEG_W, LEG_D * 1.05, FOOT_H), (sx, -0.02, FOOT_H / 2), shoe_mat,
                                coll)
    # torso
    P["LowerTorso"] = _box(f"{sid}_LowerTorso", (TORSO_W, TORSO_D, LOWER_TORSO_H), (0, 0, HIP_Z + LOWER_TORSO_H / 2),
                           shirt, coll)
    P["UpperTorso"] = _box(f"{sid}_UpperTorso", (TORSO_W, TORSO_D, UPPER_TORSO_H), (0, 0, WAIST_Z + UPPER_TORSO_H / 2),
                           shirt, coll)
    # arms: upper, lower (bent a little at the elbow so the R15 joint reads), hand
    for side, sx in (("Left", -1.5), ("Right", 1.5)):
        up = _box(f"{sid}_{side}UpperArm", (ARM_W, ARM_D, UPPER_ARM_H), (sx, 0, SHOULDER_Z - UPPER_ARM_H / 2), shirt,
                  coll)
        elbow = Vector((sx, 0, SHOULDER_Z - UPPER_ARM_H))
        lo = _box(f"{sid}_{side}LowerArm", (ARM_W * 0.97, ARM_D * 0.97, LOWER_ARM_H),
                  (sx, 0, elbow.z - LOWER_ARM_H / 2), shirt if spec.get("long_sleeves", True) else skin, coll)
        hand = _box(f"{sid}_{side}Hand", (ARM_W * 0.9, ARM_D * 0.9, HAND_H),
                    (sx, 0, elbow.z - LOWER_ARM_H - HAND_H / 2 + 0.02), skin, coll, bevel=0.08)
        rot = Matrix.Translation(elbow) @ Matrix.Rotation(-lean, 4, "X") @ Matrix.Translation(-elbow)
        for o in (lo, hand):
            o.matrix_basis = rot @ o.matrix_basis
        P[f"{side}UpperArm"], P[f"{side}LowerArm"], P[f"{side}Hand"] = up, lo, hand
    # head: classic soft box, heavily rounded
    head_c = Vector((0, 0, NECK_Z + HEAD / 2))
    P["Head"] = _box(f"{sid}_Head", (HEAD, HEAD, HEAD), head_c, skin, coll, bevel=0.3, segs=6)
    face_png = spec.get("face_png") or _print_png("face", "", "", os.path.join(tmp_dir, f"{sid}_face.png"))
    fw, fh = spec.get("face_size", (1.0, 1.0))
    P["Face"] = _decal(f"{sid}_face", face_png, (fw, fh), head_c + Vector((0, -HEAD / 2 - 0.012, -0.05)), coll)

    # 2D shirt print on the chest
    pr = spec.get("shirt_print")
    if pr:
        png = _print_png(pr, spec.get("shirt"), spec.get("print_color", "#FFFFFF"),
                         os.path.join(tmp_dir, f"{sid}_{pr}.png"))
        P["ShirtPrint"] = _decal(f"{sid}_print", png, (1.4, 1.4), (0, -TORSO_D / 2 - 0.015, WAIST_Z + 0.55), coll)

    # 3D layered piece
    layer = spec.get("layer", "none")
    lc = spec.get("layer_color", "#3B6FD8")
    if layer in ("hoodie", "sweater", "jacket"):
        kind = "knit" if layer == "sweater" else "fabric"
        lm = _mat(layer, lc, kind)
        cuff = _mat(layer + "_rib", lc, "knit")
        t = 0.09
        P["LayerTorso"] = _box(f"{sid}_{layer}_torso", (TORSO_W + t * 2, TORSO_D + t * 2, UPPER_TORSO_H + LOWER_TORSO_H - 0.05),
                               (0, 0, HIP_Z + (UPPER_TORSO_H + LOWER_TORSO_H) / 2 + 0.05), lm, coll, bevel=0.12)
        P["LayerHem"] = _box(f"{sid}_{layer}_hem", (TORSO_W + t * 2 + 0.04, TORSO_D + t * 2 + 0.04, 0.2),
                             (0, 0, HIP_Z + 0.12), cuff, coll, bevel=0.06)
        for side, sx in (("Left", -1.5), ("Right", 1.5)):
            P[f"Layer{side}Upper"] = _box(f"{sid}_{layer}_{side}_upper", (ARM_W + t * 2, ARM_D + t * 2, UPPER_ARM_H + 0.08),
                                         (sx, 0, SHOULDER_Z - UPPER_ARM_H / 2 + 0.04), lm, coll, bevel=0.12)
            elbow = Vector((sx, 0, SHOULDER_Z - UPPER_ARM_H))
            lo = _box(f"{sid}_{layer}_{side}_lower", (ARM_W + t * 2 - 0.02, ARM_D + t * 2 - 0.02, LOWER_ARM_H - 0.12),
                      (sx, 0, elbow.z - LOWER_ARM_H / 2 + 0.06), lm, coll, bevel=0.1)
            cf = _box(f"{sid}_{layer}_{side}_cuff", (ARM_W + t * 2, ARM_D + t * 2, 0.16),
                      (sx, 0, elbow.z - LOWER_ARM_H + 0.08), cuff, coll, bevel=0.05)
            rot = Matrix.Translation(elbow) @ Matrix.Rotation(-lean, 4, "X") @ Matrix.Translation(-elbow)
            for o in (lo, cf):
                o.matrix_basis = rot @ o.matrix_basis
            P[f"Layer{side}Lower"], P[f"Layer{side}Cuff"] = lo, cf
        if layer == "hoodie":
            hood = _mat("hood", lc, "fabric")
            P["Hood"] = _box(f"{sid}_hood", (1.5, 0.55, 0.75), (0, TORSO_D / 2 + 0.2, SHOULDER_Z + 0.15), hood, coll,
                             bevel=0.25, segs=5)
            P["HoodRim"] = _box(f"{sid}_hood_rim", (1.7, 0.5, 0.28), (0, 0.15, SHOULDER_Z + 0.08), hood, coll,
                                bevel=0.12, segs=4)
            P["Pocket"] = _box(f"{sid}_pocket", (1.3, 0.08, 0.55), (0, -TORSO_D / 2 - t - 0.03, HIP_Z + 0.55),
                               _mat("pocket", lc, "fabric"), coll, bevel=0.04)
            string = _mat("string", "#FFFFFF", "plastic")
            for sx in (-0.25, 0.25):
                P[f"String{sx}"] = C.make_cylinder(f"{sid}_string{sx}", 0.035, 0.6, (sx, -TORSO_D / 2 - t - 0.04,
                                                   SHOULDER_Z - 0.35), string, coll, segments=8, bevel=0)
        if layer == "jacket":  # open front: a dark gap shows the 2D shirt
            P["Collar"] = _box(f"{sid}_collar", (TORSO_W + 0.3, TORSO_D + 0.3, 0.25), (0, 0.02, SHOULDER_Z + 0.02),
                               lm, coll, bevel=0.1)
            P["LayerTorso"].scale.x = 1.0
    # baggy sweats bunch at the ankle
    if spec.get("pants_kind") == "sweats":
        for side, sx in (("Left", -0.5), ("Right", 0.5)):
            P[f"{side}Bunch"] = _box(f"{sid}_{side}_bunch", (LEG_W + 0.14, LEG_D + 0.14, 0.22), (sx, 0, FOOT_H + 0.16),
                                     pants, coll, bevel=0.09)
    # chunky sneakers
    if spec.get("sneakers"):
        sole = _mat("sole", "#F4F4F0", "rubber")
        up = _mat("upper", spec["sneakers"], "fabric")
        lace = _mat("lace", "#FFFFFF", "plastic")
        for side, sx in (("Left", -0.5), ("Right", 0.5)):
            P[f"{side}Sole"] = _box(f"{sid}_{side}_sole", (LEG_W + 0.14, LEG_D + 0.36, 0.16), (sx, -0.12, 0.08), sole,
                                    coll, bevel=0.06)
            P[f"{side}Upper"] = _box(f"{sid}_{side}_upper", (LEG_W + 0.08, LEG_D + 0.3, 0.34), (sx, -0.1, 0.32), up,
                                     coll, bevel=0.12)
            for k in range(3):
                P[f"{side}Lace{k}"] = _box(f"{sid}_{side}_lace{k}", (0.5, 0.05, 0.05),
                                           (sx, -0.1 - (LEG_D + 0.3) / 2 - 0.01, 0.26 + k * 0.1), lace, coll, bevel=0)
    # hair
    if spec.get("hair") != "none":
        for o in build_hair(spec.get("hair", "messy_fringe"), spec.get("hair_color", "#5C3A21"), head_c, coll,
                            seed=len(sid)):
            o.name = f"{sid}_{o.name}"
            P[o.name] = o
    return P
