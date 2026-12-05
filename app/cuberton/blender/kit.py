"""Cuberton modular kit (Paste 13 Step B, Paste 15 Step B). Runs inside Blender.

Every function builds a named group of chunky toy-block parts to the STYLE.md
rules (boxes, cylinders and wedges only, small bevels, flat palette colors,
no text) and returns the list of objects it made. Objects are named
<TYPE>_<id>_<part>, TYPE in BLD STR INT CHR PRP SET CAM MARK.

Units: 1 Blender unit = 1 stud. Ground at z = 0. A building's front faces -Y
(toward the cameras). Characters are about 5.2 studs tall.
"""

import math
import random

import bpy
from mathutils import Vector

import common as C

# The Paste 8 palette (the whole palette; new colors get a name here).
PALETTE = {
    "grass": "#6CCB5F", "road": "#4A4E5A", "road_line": "#FFD84D", "sidewalk": "#D9D4C7",
    "bakery_wall": "#F6C9A0", "bakery_trim": "#E85D75", "vern_wall": "#A7D8F0", "vern_trim": "#E8433F",
    "police": "#3B6FD8", "townhall_wall": "#EDE6D6", "townhall_roof": "#2F6F8F", "narrator_house": "#9AA0A6",
    "narrator_roof": "#26282E", "opal_house": "#C9B6F2", "willa_house": "#FFE29A", "jett_house": "#FFB38A",
    "house_mint": "#A8E6CF", "house_pink": "#FFD3E0", "house_blue": "#B5D8FF", "house_cream": "#FFF1C1",
    "roof_red": "#C4473A", "roof_blue": "#3B5B8C", "leaves": "#3FA34D", "wood": "#8B5A3C",
    # Named additions (requests and the role-system props).
    "white": "#FFFFFF", "ink": "#111111", "window": "#2B3440", "glass": "#8FC9E8", "trunk": "#6B4A2E",
    "innocent": "#48C45C", "sheriff": "#347AEB", "murderer": "#EB4034", "spin_grey": "#8A8D93",
    "knife_blade": "#C9CDD2", "knife_handle": "#3A2A20", "wand_rod": "#5C3A21", "toy_orange": "#FF8C1A",
    "water": "#7EC8F2", "lamp_bulb": "#FFF4C2", "metal": "#8E949C", "doghouse": "#E85D75",
    "bowl": "#3B6FD8", "pond_rim": "#C9CDD2", "cream": "#F5E6C8", "paper": "#F4F1E8", "clock_face": "#FAFAF7",
    "sandwich_bread": "#E8C27A", "sandwich_green": "#9DBF5A", "pillow": "#F2EEF8", "book_red": "#B23A3A",
    "card_table": "#C18B5A", "empty_bubble": "#B9BDC4", "whistle": "#F5C542", "pie": "#E8A65A",
    "diner_red": "#E8433F",
}
HOUSE_COLORS = ("#A8E6CF", "#FFD3E0", "#B5D8FF", "#FFF1C1")
ROOF_COLORS = ("#C4473A", "#3B5B8C")
STOREY = 9.0
DOOR_H, DOOR_W = 6.5, 3.0
BEVEL = 0.04

_coll = None


def use_collection(coll):
    global _coll
    _coll = coll


def _c():
    return _coll or bpy.context.scene.collection


def mat(hexc, emissive=0.0):
    return C.material(hexc, 0.4, emissive)


def box(name, size, loc, hexc, rot=(0, 0, 0), bevel=BEVEL, emissive=0.0):
    obj = C.make_block(name, size, loc, mat(hexc, emissive), _c(), bevel)
    obj.rotation_euler = rot
    return obj


def cyl(name, radius, depth, loc, hexc, rot=(0, 0, 0), segments=24, emissive=0.0):
    return C.make_cylinder(name, radius, depth, loc, mat(hexc, emissive), _c(), segments=segments, rotation=rot)


def wedge(name, w, d, h, loc, hexc, rot=(0, 0, 0)):
    """A gable roof prism: ridge along X, slopes toward +/-Y."""
    import bmesh

    bm = bmesh.new()
    pts = [(-w / 2, -d / 2, 0), (w / 2, -d / 2, 0), (w / 2, d / 2, 0), (-w / 2, d / 2, 0), (-w / 2, 0, h), (w / 2, 0, h)]
    v = [bm.verts.new(p) for p in pts]
    for f in ((0, 1, 2, 3), (0, 4, 5, 1), (3, 2, 5, 4), (0, 3, 4), (1, 5, 2)):
        bm.faces.new([v[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat(hexc))
    obj.location = Vector(loc)
    obj.rotation_euler = rot
    _c().objects.link(obj)
    return obj


# ---------------------------------------------------------------- Drizzle-style helpers (Dec 4 remodel)
# Set-Mold-Library.md: every block beveled 0.04-0.06 with weighted normals, chunky rounded toy look,
# pastel colors, textures come from stage_shot.texture_set_materials (by object name).

MOLD_BEVEL = 0.06
TILE_ROOFS = ("#E0763A", "#C4473A", "#3B7F94", "#5B6E8C", "#D9893F")
LEAF_TONES = ("#3FA34D", "#4CB050", "#5BBF4A", "#2F8F3E")
FLOWER_TONES = ("#E8433F", "#FFD84D", "#FFD3E0", "#7C3AED", "#FFFFFF", "#FF8C1A")


def _rnd(id_):
    import zlib

    return random.Random(zlib.crc32(str(id_).encode()))


def soft(obj):
    """Smooth shading plus a weighted-normal modifier so bevels catch soft highlights."""
    if obj.type != "MESH":
        return obj
    for poly in obj.data.polygons:
        poly.use_smooth = True
    try:
        wn = obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        wn.keep_sharp = True
    except (RuntimeError, TypeError):
        pass
    return obj


def mbox(name, size, loc, hexc, rot=(0, 0, 0), bevel=MOLD_BEVEL, emissive=0.0):
    """A mold block: beveled 0.04-0.06 (never more than a third of its thinnest side), weighted normals."""
    return soft(box(name, size, loc, hexc, rot, min(bevel, min(size) * 0.3), emissive))


def blob(name, r, loc, hexc, squash=1.0):
    """A smooth round canopy / bush / flower ball."""
    o = C.make_sphere(name, (2 * r, 2 * r, 2 * r * squash), loc, mat(hexc), _c())
    return o


def grid_slabs(name, size, loc, tile, hexc, gap=0.08, height=0.18, bevel=0.05):
    """One mesh of beveled slabs with visible joints (sidewalks, plazas)."""
    import bmesh

    sx, sy = size
    nx, ny = max(1, round(sx / tile)), max(1, round(sy / tile))
    tx, ty = sx / nx, sy / ny
    bm = bmesh.new()
    for i in range(nx):
        for j in range(ny):
            r = bmesh.ops.create_cube(bm, size=1.0)
            cx, cy = -sx / 2 + (i + 0.5) * tx, -sy / 2 + (j + 0.5) * ty
            for v in r["verts"]:
                v.co = Vector((cx + v.co.x * (tx - gap), cy + v.co.y * (ty - gap), v.co.z * height))
    obj = C._new_object(name, bm, _c(), mat(hexc), (loc[0], loc[1], loc[2] + height / 2))
    C._bevel(obj, bevel, segments=2)
    return soft(obj)


# ---------------------------------------------------------------- buildings (frame-piece modules)

def kit_wall(id_, w, h, color, loc=(0, 0, 0), d=0.6):
    return [mbox(f"BLD_{id_}_wall", (w, d, h), (loc[0], loc[1], loc[2] + h / 2), color),
            mbox(f"BLD_{id_}_wall_base", (w + 0.2, d + 0.2, 0.7), (loc[0], loc[1], loc[2] + 0.35), "#B9B2A6")]


def kit_window(id_, style="square", loc=(0, 0, 0), size=(2.0, 2.0), frame="#FFFFFF", shutters=None,
               flower_box=False):
    """Framed window: glass with a sky reflection (stage_shot), a chunky frame, 4-pane muntins, a deep sill,
    optional shutters and a flower box."""
    w, h = size
    x, y, z = loc
    if style == "tall":
        h *= 1.6
    ft = 0.32
    objs = [box(f"BLD_{id_}_window", (w, 0.1, h), (x, y + 0.04, z), PALETTE["glass"], bevel=0.0)]
    objs += [mbox(f"BLD_{id_}_wframe_t", (w + 2 * ft, 0.34, ft), (x, y - 0.05, z + h / 2 + ft / 2), frame, bevel=0.05),
             mbox(f"BLD_{id_}_wframe_l", (ft, 0.34, h), (x - w / 2 - ft / 2, y - 0.05, z), frame, bevel=0.05),
             mbox(f"BLD_{id_}_wframe_r", (ft, 0.34, h), (x + w / 2 + ft / 2, y - 0.05, z), frame, bevel=0.05),
             mbox(f"BLD_{id_}_sill", (w + 0.9, 0.55, 0.28), (x, y - 0.2, z - h / 2 - 0.14), frame, bevel=0.06),
             mbox(f"BLD_{id_}_muntin_v", (0.13, 0.2, h), (x, y - 0.02, z), frame, bevel=0.03),
             mbox(f"BLD_{id_}_muntin_h", (w, 0.2, 0.13), (x, y - 0.02, z), frame, bevel=0.03)]
    if style == "round_top":
        objs.append(cyl(f"BLD_{id_}_window_top", w / 2, 0.1, (x, y + 0.04, z + h / 2), PALETTE["glass"],
                        rot=(math.radians(90), 0, 0)))
    if shutters:
        for k, sx in enumerate((-1, 1)):
            objs.append(mbox(f"BLD_{id_}_shutter{k}", (w * 0.42, 0.18, h + 0.3),
                             (x + sx * (w / 2 + ft + w * 0.21 + 0.05), y - 0.02, z), shutters, bevel=0.05))
            for r in range(4):
                objs.append(box(f"BLD_{id_}_shutter{k}_slat{r}", (w * 0.34, 0.06, 0.08),
                                (x + sx * (w / 2 + ft + w * 0.21 + 0.05), y - 0.13, z - h / 2 + (r + 1) * h / 5),
                                shutters, bevel=0.0))
    if flower_box:
        rnd = _rnd(id_)
        objs.append(mbox(f"BLD_{id_}_planter_box", (w + 0.6, 0.7, 0.6), (x, y - 0.55, z - h / 2 - 0.6), PALETTE["wood"]))
        for k in range(5):
            objs.append(blob(f"BLD_{id_}_box_leaves{k}", 0.32, (x - w / 2 + (k + 0.5) * w / 5, y - 0.55, z - h / 2 - 0.15),
                             rnd.choice(LEAF_TONES)))
            objs.append(blob(f"BLD_{id_}_box_flower{k}", 0.16, (x - w / 2 + (k + 0.5) * w / 5 + 0.1, y - 0.85,
                                                              z - h / 2 + 0.05), rnd.choice(FLOWER_TONES)))
    return objs


def kit_door(id_, style="plain", loc=(0, 0, 0), color="#7A4A21", open_=False):
    """Panel door with a chunky frame and lintel, knob, a step, and a small porch light."""
    x, y, z = loc
    w = DOOR_W * (1.6 if style == "double" else 1.0)
    objs = [mbox(f"BLD_{id_}_door_frame_l", (0.4, 0.4, DOOR_H + 0.2), (x - w / 2 - 0.2, y - 0.05, z + DOOR_H / 2 + 0.1),
                 PALETTE["white"], bevel=0.05),
            mbox(f"BLD_{id_}_door_frame_r", (0.4, 0.4, DOOR_H + 0.2), (x + w / 2 + 0.2, y - 0.05, z + DOOR_H / 2 + 0.1),
                 PALETTE["white"], bevel=0.05),
            mbox(f"BLD_{id_}_door_lintel", (w + 1.4, 0.5, 0.45), (x, y - 0.1, z + DOOR_H + 0.4), PALETTE["white"]),
            mbox(f"BLD_{id_}_steps", (w + 1.6, 1.4, 0.35), (x, y - 0.75, z + 0.17), "#C9C3B8")]
    if open_:
        objs.append(box(f"BLD_{id_}_door_gap", (w, 0.2, DOOR_H), (x, y - 0.02, z + DOOR_H / 2), "#3A3F47", bevel=0))
    else:
        objs.append(mbox(f"BLD_{id_}_door", (w, 0.22, DOOR_H), (x, y - 0.03, z + DOOR_H / 2), color, bevel=0.05))
        for r, (pz, ph) in enumerate(((0.28, 0.36), (0.72, 0.36))):
            if style == "shop" and r == 1:
                continue
            for c in ((-0.22, 0.22) if style != "double" else (-0.33, -0.11, 0.11, 0.33)):
                objs.append(mbox(f"BLD_{id_}_door_panel{r}{int(c * 100)}", (w * 0.32, 0.1, DOOR_H * ph * 0.8),
                                 (x + c * w, y - 0.17, z + DOOR_H * pz), color, bevel=0.04))
        objs.append(blob(f"BLD_{id_}_knob", 0.17, (x + w * 0.36, y - 0.25, z + DOOR_H * 0.48), PALETTE["whistle"]))
    if style == "shop":
        objs.append(box(f"BLD_{id_}_door_glass", (w * 0.62, 0.24, DOOR_H * 0.38), (x, y - 0.05, z + DOOR_H * 0.7),
                        PALETTE["glass"], bevel=0.01))
    lx = x + w / 2 + 1.0
    objs += [mbox(f"BLD_{id_}_lamp_plate", (0.4, 0.2, 0.6), (lx, y - 0.1, z + DOOR_H * 0.82), "#33373D", bevel=0.04),
             mbox(f"BLD_{id_}_lamp_bulb", (0.36, 0.36, 0.46), (lx, y - 0.35, z + DOOR_H * 0.8), PALETTE["lamp_bulb"],
                  bevel=0.05, emissive=1.2)]
    return objs


def _gable_tiles(id_, w, d, h, color, z):
    """Rows of chunky overlapping tiles laid on both slopes of a gable (ridge along X)."""
    objs = []
    slope = math.atan2(h, d / 2)
    run = math.hypot(d / 2, h)
    rows = max(3, int(run / 1.1))
    dark = _shade(color, 0.86)
    for side in (-1, 1):
        for r in range(rows):
            t = (r + 0.5) / rows
            cy = side * (d / 2) * (1 - t)
            cz = z + h * t + 0.12
            objs.append(mbox(f"BLD_{id_}_roof_tiles{'ab'[side > 0]}{r}", (w + 0.1, run / rows + 0.12, 0.26),
                             (0, cy, cz), color if r % 2 == 0 else dark, rot=(side * slope, 0, 0), bevel=0.08))
    objs.append(mbox(f"BLD_{id_}_roof_ridge", (w + 0.3, 0.7, 0.5), (0, 0, z + h + 0.2), dark, bevel=0.12))
    return objs


def _shade(hexc, f):
    h = hexc.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % (int(r * f), int(g * f), int(b * f))


def kit_roof(id_, style, w, d, color, z, chimney=None, trim="#FFFFFF"):
    """flat: parapet + cap; hip: tiered; gable: tiled slopes, ridge cap, fascia, chimney on about 1 in 3."""
    if style == "flat":
        objs = [mbox(f"BLD_{id_}_roof", (w + 0.2, d + 0.2, 0.5), (0, 0, z + 0.25), _shade(color, 0.9))]
        for k, (sx, sy, px, py) in enumerate(((w + 0.8, 0.6, 0, -d / 2), (w + 0.8, 0.6, 0, d / 2),
                                              (0.6, d + 0.8, -w / 2, 0), (0.6, d + 0.8, w / 2, 0))):
            objs.append(mbox(f"BLD_{id_}_parapet{k}", (sx, sy, 1.0), (px, py, z + 0.5), trim))
        return objs
    if style == "hip":
        return [mbox(f"BLD_{id_}_roof", (w + 1.0, d + 1.0, 0.7), (0, 0, z + 0.35), color),
                mbox(f"BLD_{id_}_roof_mid", (w * 0.8, d * 0.8, 1.0), (0, 0, z + 1.2), _shade(color, 0.92)),
                mbox(f"BLD_{id_}_roof_top", (w * 0.55, d * 0.55, 1.0), (0, 0, z + 2.1), color)]
    hgt = min(w, d) * 0.45
    ov = 1.2
    objs = [wedge(f"BLD_{id_}_roof", w + 0.6, d + ov * 2, hgt, (0, 0, z), _shade(color, 0.75))]
    objs += _gable_tiles(id_, w + 0.8, d + ov * 2, hgt, color, z)
    objs.append(mbox(f"BLD_{id_}_fascia", (w + 1.2, 0.35, 0.45), (0, -(d / 2 + ov) + 0.1, z - 0.05), trim))
    objs.append(mbox(f"BLD_{id_}_fascia_b", (w + 1.2, 0.35, 0.45), (0, d / 2 + ov - 0.1, z - 0.05), trim))
    if chimney is None:
        chimney = _rnd(id_).random() < 0.34
    if chimney:
        cx = w * 0.28
        objs += [mbox(f"BLD_{id_}_chimney", (1.4, 1.4, hgt + 1.4), (cx, d * 0.18, z + (hgt + 1.4) / 2 + 0.4),
                      "#B5553F"),
                 mbox(f"BLD_{id_}_chimney_cap", (1.8, 1.8, 0.35), (cx, d * 0.18, z + hgt + 1.95), "#5A5F66")]
    return objs


def kit_awning(id_, w, color, stripes=True, loc=(0, 0, 0)):
    """Striped awning sloping out, with a scalloped valance and side brackets."""
    x, y, z = loc
    n = max(2, int(w / 0.9))
    objs = []
    for i in range(n):
        hexc = color if (i % 2 == 0 or not stripes) else PALETTE["white"]
        cx = x - w / 2 + (i + 0.5) * w / n
        objs.append(box(f"BLD_{id_}_awning{i}", (w / n + 0.01, 2.2, 0.14), (cx, y - 1.0, z), hexc,
                        rot=(math.radians(-22), 0, 0), bevel=0.02))
        objs.append(soft(C.make_cylinder(f"BLD_{id_}_awning_scallop{i}", w / n * 0.42, 0.12,
                                         (cx, y - 2.03, z - 0.55), mat(hexc), _c(), segments=16,
                                         rotation=(math.radians(90), 0, 0))))
    for k, sx in enumerate((-1, 1)):
        objs.append(box(f"BLD_{id_}_awning_arm{k}", (0.1, 2.2, 0.1), (x + sx * w / 2, y - 1.0, z - 0.1), "#33373D",
                        rot=(math.radians(-22), 0, 0), bevel=0.0))
    return objs


def kit_sign_board(id_, w, h, loc, color="#FFFFFF"):
    """BLANK: lettering is post, never modeled. Chunky board with a darker frame."""
    x, y, z = loc
    return [mbox(f"BLD_{id_}_sign_board", (w, 0.3, h), loc, color, bevel=0.08),
            mbox(f"BLD_{id_}_sign_frame", (w + 0.4, 0.22, h + 0.4), (x, y + 0.08, z), _shade(color, 0.6), bevel=0.08)]


def kit_building(spec: dict, origin=(0, 0, 0), rot_z=0.0) -> list:
    """{id, footprint [w, d], storeys, wall, trim, roof (flat|gable|hip), roof_color, door, windows, awning,
    sign, rooftop_prop, open_door, shutters, flower_boxes, chimney}. Front faces -Y.
    Drizzle-style: stone base band, corner boards, storey bands, eave trim, framed windows."""
    id_ = spec["id"]
    w, d = spec.get("footprint", (10, 8))
    storeys = spec.get("storeys", 1)
    h = storeys * STOREY
    wall, trim = spec.get("wall", "#FFF1C1"), spec.get("trim", "#FFFFFF")
    objs = [mbox(f"BLD_{id_}_body", (w, d, h), (0, 0, h / 2), wall),
            mbox(f"BLD_{id_}_trim", (w + 0.5, d + 0.5, 0.55), (0, 0, h - 0.27), trim),
            mbox(f"BLD_{id_}_base", (w + 0.4, d + 0.4, 1.0), (0, 0, 0.5), spec.get("base", "#B9B2A6"))]
    for k, (cx, cy) in enumerate(((-w / 2, -d / 2), (w / 2, -d / 2), (-w / 2, d / 2), (w / 2, d / 2))):
        objs.append(mbox(f"BLD_{id_}_corner{k}", (0.6, 0.6, h - 0.8), (cx, cy, h / 2 + 0.2), trim))
    for s in range(1, storeys):
        objs.append(mbox(f"BLD_{id_}_band{s}", (w + 0.3, d + 0.3, 0.4), (0, 0, s * STOREY), trim))
    front = -d / 2 - 0.05
    door = spec.get("door", "plain")
    door_x = spec.get("door_x", 0.0)
    if door:
        objs += kit_door(id_, door, (door_x, front, 0), spec.get("door_color", "#7A4A21"), spec.get("open_door", False))
    for s in range(storeys):
        for i, wx in enumerate(spec.get("window_xs", [-w * 0.3, w * 0.3])):
            if s == 0 and door and abs(wx - door_x) < 3.0:
                continue
            if s == 0 and not spec.get("ground_windows", True):
                continue
            objs += kit_window(f"{id_}_s{s}w{i}", spec.get("windows", "square"),
                               (wx, front, s * STOREY + (4.4 if s == 0 else 4.8)),
                               spec.get("window_size", (2.4, 2.6) if s == 0 else (2.2, 2.4)), frame=trim,
                               shutters=spec.get("shutters"), flower_box=spec.get("flower_boxes", False) and s == 0)
    if spec.get("awning"):
        objs += kit_awning(id_, w * 0.8, spec["awning"], spec.get("stripes", True), (0, front, DOOR_H + 0.9))
    if spec.get("sign", False):
        objs += kit_sign_board(id_, w * 0.6, 1.6, (0, front - 0.25, DOOR_H + 2.6), spec.get("sign_color", "#FFFFFF"))
    objs += kit_roof(id_, spec.get("roof", "flat"), w, d, spec.get("roof_color", "#C4473A"), h,
                     chimney=spec.get("chimney"), trim=trim)
    if spec.get("rooftop_prop"):
        p = spec["rooftop_prop"]
        objs += kit_prop(dict(p, id=f"{id_}_rooftop"), origin=(0, 0, h + 0.6))
    _place(objs, origin, rot_z)
    return objs


def kit_porch(id_, w=14.0, d=5.0, loc=(0, 0, 0), roof_color="#E0763A", rail=True):
    """Deck on a stone skirt, posts, railings with balusters, front steps, and a little roof."""
    x, y, z = loc
    objs = [mbox(f"BLD_{id_}_porch_skirt", (w, d, 0.8), (x, y, 0.4), "#B9B2A6"),
            grid_slabs(f"BLD_{id_}_porch_deck", (w + 0.2, d + 0.2), (x, y, 0.8), 0.9, "#A9744A", gap=0.06, height=0.2,
                       bevel=0.03),
            mbox(f"BLD_{id_}_porch_steps0", (6.6, 1.0, 0.5), (x, y - d / 2 - 0.5, 0.25), "#C9C3B8"),
            mbox(f"BLD_{id_}_porch_steps1", (6.6, 0.9, 0.3), (x, y - d / 2 - 0.2, 0.65), "#C9C3B8"),
            mbox(f"BLD_{id_}_porch_roof", (w + 1.0, d + 1.0, 0.45), (x, y, 8.2), roof_color)]
    for k, px in enumerate((-w / 2 + 0.4, w / 2 - 0.4)):
        objs.append(mbox(f"BLD_{id_}_porch_post{k}", (0.55, 0.55, 7.2), (x + px, y - d / 2 + 0.4, 4.6), PALETTE["white"]))
    if rail:
        # Low, chunky rail (top 0.85 above the deck) with a wide opening at the steps, so people standing
        # on the porch read head to feet from the street (goopie readability beats real porch height).
        for k, (a, b) in enumerate(((-w / 2 + 0.4, -3.6), (3.6, w / 2 - 0.4))):
            L = b - a
            objs.append(mbox(f"BLD_{id_}_porch_rail{k}", (L, 0.3, 0.22), (x + (a + b) / 2, y - d / 2 + 0.4, 1.75),
                             PALETTE["white"]))
            for j in range(int(L / 0.7)):
                objs.append(box(f"BLD_{id_}_porch_baluster{k}_{j}", (0.18, 0.18, 0.75),
                                (x + a + (j + 0.5) * L / int(L / 0.7), y - d / 2 + 0.4, 1.3), PALETTE["white"], bevel=0.03))
    return objs


def _place(objs, origin, rot_z=0.0):
    pivot = Vector(origin)
    rz = math.radians(rot_z) if rot_z else 0.0
    for o in objs:
        if rz:
            o.location = Vector((o.location.x * math.cos(rz) - o.location.y * math.sin(rz),
                                 o.location.x * math.sin(rz) + o.location.y * math.cos(rz), o.location.z))
            o.rotation_euler.z += rz
        o.location += pivot


# ---------------------------------------------------------------- street

def kit_road(id_, length, width=10.0, loc=(0, 0, 0), along="y", lines=True):
    """Speckled asphalt (stage_shot), white edge lines, yellow dashes."""
    x, y, z = loc
    size = (width, length, 0.1) if along == "y" else (length, width, 0.1)
    objs = [box(f"STR_{id_}_road", size, (x, y, z - 0.04), PALETTE["road"], bevel=0)]
    if lines:
        n = int(length / 6)
        for i in range(n):
            off = -length / 2 + (i + 0.5) * length / n
            dash = (0.35, 2.4, 0.03) if along == "y" else (2.4, 0.35, 0.03)
            pos = (x, y + off, z + 0.02) if along == "y" else (x + off, y, z + 0.02)
            objs.append(box(f"STR_{id_}_line{i}", dash, pos, PALETTE["road_line"], bevel=0))
        for k, e in enumerate((-1, 1)):
            edge = (0.25, length, 0.03) if along == "y" else (length, 0.25, 0.03)
            pos = (x + e * (width / 2 - 0.7), y, z + 0.02) if along == "y" else (x, y + e * (width / 2 - 0.7), z + 0.02)
            objs.append(box(f"STR_{id_}_edge_line{k}", edge, pos, "#F4F4F2", bevel=0))
    return objs


def kit_crosswalk(id_, width, loc, along="x"):
    x, y, z = loc
    objs = []
    for i in range(6):
        off = -width / 2 + (i + 0.5) * width / 6
        size = (0.8, 3.4, 0.04) if along == "x" else (3.4, 0.8, 0.04)
        pos = (x + off, y, z + 0.03) if along == "x" else (x, y + off, z + 0.03)
        objs.append(box(f"STR_{id_}_stripe{i}", size, pos, PALETTE["white"], bevel=0.01))
    return objs


def kit_sidewalk(id_, size, loc):
    """Grout bed, beveled 2x2 slabs with joints, and a raised curb on both long edges."""
    sx, sy = size
    along_x = sx >= sy
    objs = [box(f"STR_{id_}_sidewalk_bed", (sx, sy, 0.12), (loc[0], loc[1], 0.06), "#9C978C", bevel=0),
            grid_slabs(f"STR_{id_}_sidewalk", (sx - 0.1, sy - (0.9 if along_x else 0)) if along_x
                       else (sx - 0.9, sy - 0.1), (loc[0], loc[1], 0.1), 2.2, PALETTE["sidewalk"])]
    for k, e in enumerate((-1, 1)):
        if along_x:
            objs.append(mbox(f"STR_{id_}_curb{k}", (sx, 0.45, 0.38), (loc[0], loc[1] + e * (sy / 2 - 0.22), 0.19),
                             "#E6E2D8", bevel=0.06))
        else:
            objs.append(mbox(f"STR_{id_}_curb{k}", (0.45, sy, 0.38), (loc[0] + e * (sx / 2 - 0.22), loc[1], 0.19),
                             "#E6E2D8", bevel=0.06))
    return objs


def kit_lamp_post(id_, loc):
    """Dark green post: plinth, fluted pole, curled arm, lantern with glowing glass and a cap."""
    x, y, z = loc
    g = "#2F4A3A"
    return [mbox(f"STR_{id_}_lamp_plinth", (0.9, 0.9, 0.6), (x, y, 0.3), g),
            soft(cyl(f"STR_{id_}_pole", 0.17, 6.4, (x, y, 3.6), g, segments=16)),
            soft(cyl(f"STR_{id_}_pole_ring", 0.26, 0.25, (x, y, 1.0), g, segments=16)),
            mbox(f"STR_{id_}_lamp_arm", (0.18, 1.3, 0.18), (x, y - 0.55, 6.7), g, bevel=0.05),
            mbox(f"STR_{id_}_lamp_cap", (1.0, 1.0, 0.3), (x, y - 1.1, 6.95), g, bevel=0.08),
            mbox(f"STR_{id_}_bulb", (0.7, 0.7, 0.9), (x, y - 1.1, 6.35), PALETTE["lamp_bulb"], bevel=0.08, emissive=1.5),
            mbox(f"STR_{id_}_lamp_bottom", (0.8, 0.8, 0.2), (x, y - 1.1, 5.85), g, bevel=0.05)]


def kit_bench(id_, loc, rot_z=0.0):
    """Park bench: wooden slats on dark iron sides."""
    objs = []
    for k in range(3):
        objs.append(mbox(f"STR_{id_}_bench_seat{k}", (3.2, 0.32, 0.18), (0, -0.4 + k * 0.38, 1.1), PALETTE["wood"],
                         bevel=0.04))
    for k in range(2):
        objs.append(mbox(f"STR_{id_}_bench_back{k}", (3.2, 0.16, 0.36), (0, 0.55, 1.6 + k * 0.5), PALETTE["wood"],
                         rot=(math.radians(-10), 0, 0), bevel=0.04))
    for k, x in enumerate((-1.35, 1.35)):
        objs += [mbox(f"STR_{id_}_leg{k}", (0.22, 1.1, 0.22), (x, 0, 1.0), "#33373D", bevel=0.04),
                 mbox(f"STR_{id_}_legf{k}", (0.22, 0.22, 1.0), (x, -0.45, 0.5), "#33373D", bevel=0.04),
                 mbox(f"STR_{id_}_legb{k}", (0.22, 0.22, 2.0), (x, 0.55, 1.0), "#33373D", bevel=0.04)]
    _place(objs, loc, rot_z)
    return objs


def kit_trash_can(id_, loc):
    return [soft(cyl(f"STR_{id_}_can", 0.6, 1.6, (loc[0], loc[1], 0.8), "#3F7F5A", segments=20)),
            soft(cyl(f"STR_{id_}_can_lid", 0.68, 0.18, (loc[0], loc[1], 1.65), "#2F6F4A", segments=20)),
            soft(cyl(f"STR_{id_}_can_ring", 0.64, 0.12, (loc[0], loc[1], 1.1), "#2F6F4A", segments=20))]


def kit_hydrant(id_, loc):
    return [soft(cyl(f"STR_{id_}_hydrant", 0.35, 1.2, (loc[0], loc[1], 0.6), "#E8433F", segments=16)),
            blob(f"STR_{id_}_cap", 0.38, (loc[0], loc[1], 1.25), "#E8433F", squash=0.7),
            soft(cyl(f"STR_{id_}_nozzle", 0.14, 0.9, (loc[0], loc[1], 0.75), "#C9302C", rot=(0, math.radians(90), 0)))]


def kit_mailbox(id_, loc, color="#26282E"):
    """Plain: nothing written on it."""
    return [mbox(f"STR_{id_}_post", (0.28, 0.28, 2.4), (loc[0], loc[1], 1.2), PALETTE["wood"]),
            mbox(f"STR_{id_}_box", (0.75, 1.3, 0.6), (loc[0], loc[1], 2.55), color),
            soft(cyl(f"STR_{id_}_box_top", 0.375, 1.3, (loc[0], loc[1], 2.85), color, rot=(math.radians(90), 0, 0))),
            mbox(f"STR_{id_}_flag", (0.06, 0.3, 0.6), (loc[0] + 0.42, loc[1] + 0.2, 2.9), "#E8433F", bevel=0.02)]


def kit_car(id_, loc, color="#3B6FD8", rot_z=0.0):
    """Rounded toy car: body, cabin, glass band, bumpers, lights, chunky wheels with hubs."""
    objs = [mbox(f"STR_{id_}_body", (2.7, 5.2, 1.3), (0, 0, 1.05), color, bevel=0.3),
            mbox(f"STR_{id_}_cabin", (2.4, 2.7, 1.2), (0, 0.3, 2.2), color, bevel=0.3),
            box(f"STR_{id_}_glass", (2.46, 2.3, 0.75), (0, 0.3, 2.25), PALETTE["glass"], bevel=0.1),
            mbox(f"STR_{id_}_bumper_f", (2.8, 0.35, 0.4), (0, -2.65, 0.7), "#D9D9D9", bevel=0.12),
            mbox(f"STR_{id_}_bumper_b", (2.8, 0.35, 0.4), (0, 2.65, 0.7), "#D9D9D9", bevel=0.12)]
    for k, sx in enumerate((-0.9, 0.9)):
        objs.append(mbox(f"STR_{id_}_headlight{k}", (0.5, 0.1, 0.3), (sx, -2.62, 1.2), PALETTE["lamp_bulb"],
                         bevel=0.04, emissive=0.6))
        objs.append(mbox(f"STR_{id_}_taillight{k}", (0.5, 0.1, 0.3), (sx, 2.62, 1.2), "#E8433F", bevel=0.04))
    for i, (dx, dy) in enumerate(((-1.3, -1.6), (1.3, -1.6), (-1.3, 1.6), (1.3, 1.6))):
        objs.append(soft(cyl(f"STR_{id_}_wheel{i}", 0.6, 0.5, (dx, dy, 0.6), "#1E2024", rot=(0, math.radians(90), 0),
                             segments=20)))
        objs.append(soft(cyl(f"STR_{id_}_hub{i}", 0.3, 0.52, (dx * 1.01, dy, 0.6), "#C9CDD2",
                             rot=(0, math.radians(90), 0), segments=16)))
    _place(objs, loc, rot_z)
    return objs


def kit_fence(id_, length, loc, rot_z=0.0):
    """White picket fence in 2-unit sections: posts with caps, two rails, pointed pickets."""
    n = max(2, int(length / 0.75))
    objs = [mbox(f"STR_{id_}_fence_rail0", (length, 0.16, 0.22), (0, 0.1, 0.55), PALETTE["white"], bevel=0.04),
            mbox(f"STR_{id_}_fence_rail1", (length, 0.16, 0.22), (0, 0.1, 1.25), PALETTE["white"], bevel=0.04)]
    for i in range(n):
        px = -length / 2 + (i + 0.5) * length / n
        objs.append(mbox(f"STR_{id_}_fence_picket{i}", (0.36, 0.14, 1.45), (px, 0, 0.75), PALETTE["white"], bevel=0.04))
        objs.append(box(f"STR_{id_}_fence_tip{i}", (0.255, 0.14, 0.255), (px, 0, 1.48), PALETTE["white"],
                        rot=(0, math.radians(45), 0), bevel=0.02))
    for k in range(int(length / 2.4) + 1):
        px = -length / 2 + k * length / max(1, int(length / 2.4))
        objs.append(mbox(f"STR_{id_}_fence_post{k}", (0.42, 0.42, 1.8), (px, 0.05, 0.9), PALETTE["white"], bevel=0.05))
        objs.append(mbox(f"STR_{id_}_fence_postcap{k}", (0.55, 0.55, 0.16), (px, 0.05, 1.86), PALETTE["white"],
                         bevel=0.04))
    _place(objs, loc, rot_z)
    return objs


def kit_hedge(id_, length, loc, rot_z=0.0):
    """Rounded hedge with soft bumps along the top."""
    rnd = _rnd(id_)
    objs = [mbox(f"STR_{id_}_hedge", (length, 1.4, 1.5), (0, 0, 0.75), "#2F8F46", bevel=0.45)]
    for k in range(max(2, int(length / 1.3))):
        objs.append(blob(f"STR_{id_}_hedge_bush{k}", rnd.uniform(0.6, 0.85),
                         (-length / 2 + (k + 0.5) * length / max(2, int(length / 1.3)), rnd.uniform(-0.2, 0.2), 1.45),
                         rnd.choice(("#2F8F46", "#3FA34D", "#358F45"))))
    _place(objs, loc, rot_z)
    return objs


def kit_tree(id_, size, loc, kind="round"):
    """Round 'blob' tree (Drizzle look): tapered trunk, 4-6 smooth canopy balls in 2-3 greens. kind='pine': stacked
    rounded cones."""
    x, y, z = loc
    s = size
    rnd = _rnd(id_)
    trunk = C.make_tapered_block(f"STR_{id_}_trunk", 0.5 * s, 0.8 * s, 0.65 * s, 3.2 * s, (x, y, z + 1.6 * s),
                                 mat(PALETTE["trunk"]), _c(), bevel=0.1)
    objs = [soft(trunk)]
    if kind == "pine":
        for k in range(3):
            r = (1.9 - k * 0.5) * s
            o = C.make_cylinder(f"STR_{id_}_leaves{k}", r, 2.0 * s, (x, y, z + (3.2 + k * 1.3) * s),
                                mat("#2F7F45" if k % 2 else "#358F4C"), _c(), segments=12, bevel=0.2)
            bm_scale_top(o, 0.25)
            objs.append(o)
        return objs
    base = z + 3.4 * s
    tones = rnd.sample(LEAF_TONES, 3)
    objs.append(blob(f"STR_{id_}_leaves", 1.9 * s, (x, y, base + 1.2 * s), tones[0]))
    for k in range(rnd.randint(4, 6)):
        a = k * 2 * math.pi / 5 + rnd.uniform(-0.3, 0.3)
        r = rnd.uniform(0.9, 1.3) * s
        objs.append(blob(f"STR_{id_}_leaves{k}", rnd.uniform(1.1, 1.5) * s,
                         (x + math.cos(a) * r, y + math.sin(a) * r, base + rnd.uniform(0.2, 1.6) * s), tones[k % 3]))
    return objs


def bm_scale_top(obj, f):
    """Shrink the top ring of a cylinder mesh to make a rounded cone."""
    zs = [v.co.z for v in obj.data.vertices]
    top = max(zs)
    for v in obj.data.vertices:
        if v.co.z > top - 1e-4:
            v.co.x *= f
            v.co.y *= f


def kit_bush(id_, loc, size=1.0, flowers=None):
    """A round bush of 3-4 smooth blobs, sometimes dotted with flowers."""
    rnd = _rnd(id_)
    x, y, z = loc
    col = rnd.choice(LEAF_TONES)
    objs = []
    for k in range(rnd.randint(3, 4)):
        objs.append(blob(f"STR_{id_}_bush_leaves{k}", rnd.uniform(0.7, 1.0) * size,
                         (x + rnd.uniform(-0.8, 0.8) * size, y + rnd.uniform(-0.5, 0.5) * size, z + 0.7 * size), col))
    if flowers or (flowers is None and rnd.random() < 0.4):
        fc = rnd.choice(FLOWER_TONES)
        for k in range(5):
            objs.append(blob(f"STR_{id_}_bush_flower{k}", 0.14 * size,
                             (x + rnd.uniform(-0.9, 0.9) * size, y - 0.8 * size, z + rnd.uniform(0.6, 1.3) * size), fc))
    return objs


def kit_flower_bed(id_, loc, w=3.0):
    """Wooden bed with soil, leafy clumps and round flowers in 3+ colors."""
    rnd = _rnd(id_)
    objs = [mbox(f"STR_{id_}_bed", (w, 1.3, 0.55), (loc[0], loc[1], 0.27), PALETTE["wood"]),
            box(f"STR_{id_}_soil", (w - 0.2, 1.1, 0.1), (loc[0], loc[1], 0.56), "#5C3A21", bevel=0)]
    n = max(3, int(w / 0.5))
    for i in range(n):
        fx = loc[0] - w / 2 + (i + 0.5) * w / n
        objs.append(blob(f"STR_{id_}_bed_leaves{i}", 0.3, (fx, loc[1] + rnd.uniform(-0.25, 0.25), 0.8),
                         rnd.choice(LEAF_TONES)))
        objs.append(blob(f"STR_{id_}_flower{i}", 0.17, (fx + 0.1, loc[1] + rnd.uniform(-0.35, 0.1), 1.08),
                         FLOWER_TONES[i % len(FLOWER_TONES)]))
    return objs


# ---------------------------------------------------------------- interiors

def kit_counter(id_, loc, w=5.0):
    return [box(f"INT_{id_}_counter", (w, 1.4, 2.2), (loc[0], loc[1], 1.1), PALETTE["wood"]),
            box(f"INT_{id_}_counter_top", (w + 0.2, 1.6, 0.2), (loc[0], loc[1], 2.3), PALETTE["cream"])]


def kit_shelf(id_, loc, w=4.0):
    objs = [box(f"INT_{id_}_shelf_back", (w, 0.3, 5.0), (loc[0], loc[1], 2.5), PALETTE["wood"])]
    for i in range(3):
        objs.append(box(f"INT_{id_}_shelf{i}", (w, 1.0, 0.15), (loc[0], loc[1] - 0.4, 1.2 + i * 1.5), PALETTE["wood"]))
    return objs


def kit_table(id_, loc, w=3.0, d=2.0):
    return [box(f"INT_{id_}_table_top", (w, d, 0.2), (loc[0], loc[1], 2.0), PALETTE["card_table"]),
            box(f"INT_{id_}_table_leg", (0.4, 0.4, 2.0), (loc[0], loc[1], 1.0), PALETTE["wood"])]


def kit_booth(id_, loc, color="#E8433F"):
    return [box(f"INT_{id_}_booth_seat", (3.0, 1.4, 1.2), (loc[0], loc[1], 0.6), color),
            box(f"INT_{id_}_booth_back", (3.0, 0.4, 2.6), (loc[0], loc[1] + 0.6, 1.3), color)]


def kit_chair(id_, loc, color="#8B5A3C"):
    return [box(f"INT_{id_}_chair_seat", (1.4, 1.4, 0.25), (loc[0], loc[1], 1.2), color),
            box(f"INT_{id_}_chair_back", (1.4, 0.25, 1.4), (loc[0], loc[1] + 0.6, 2.0), color),
            box(f"INT_{id_}_chair_leg", (0.3, 0.3, 1.2), (loc[0], loc[1], 0.6), color)]


def kit_bed(id_, loc):
    return [box(f"INT_{id_}_bed", (3.0, 5.0, 1.2), (loc[0], loc[1], 0.6), PALETTE["white"]),
            box(f"INT_{id_}_blanket", (3.05, 3.2, 0.3), (loc[0], loc[1] - 0.8, 1.3), PALETTE["house_blue"])]


def kit_rug(id_, loc, w=4.0, d=3.0, color="#E85D75"):
    return [box(f"INT_{id_}_rug", (w, d, 0.05), (loc[0], loc[1], 0.03), color, bevel=0)]


# ---------------------------------------------------------------- props

def kit_prop(spec: dict, origin=(0, 0, 0)) -> list:
    """{id, parts: [{shape: box|cylinder|sphere|wedge, size, color, offset, rotation}], held, grip_offset}."""
    objs = []
    for i, part in enumerate(spec["parts"]):
        size = part.get("size", (1, 1, 1))
        off = Vector(part.get("offset", (0, 0, 0))) + Vector(origin)
        rot = tuple(math.radians(a) for a in part.get("rotation", (0, 0, 0)))
        name = f"PRP_{spec['id']}_{part.get('name', i)}"
        shape = part.get("shape", "box")
        if shape == "cylinder":
            objs.append(cyl(name, size[0] / 2, size[2], off, part["color"], rot=rot))
        elif shape == "sphere":
            o = C.make_sphere(name, size, off, mat(part["color"]), _c())
            o.rotation_euler = rot
            objs.append(o)
        elif shape == "wedge":
            objs.append(wedge(name, size[0], size[1], size[2], off, part["color"], rot=rot))
        else:
            objs.append(box(name, size, off, part["color"], rot=rot, bevel=min(BEVEL, min(size) * 0.25)))
    return objs


# ---------------------------------------------------------------- the town around every set

def town_backdrop(id_, y_from=18.0, y_to=150.0, x_half=70.0, seed=7, clear=None, street_x=None):
    """Rows of simple house boxes and cube trees running to the horizon, so a set's
    wide shot shows the town continuing behind it (never an empty void).
    clear: list of (xmin, xmax, ymin, ymax) boxes to keep empty."""
    rnd = random.Random(seed)
    clear = clear or []
    # Starts just behind the set (never under it, so the set's own ground never z-fights).
    objs = [box(f"SET_{id_}_far_ground", (x_half * 2 + 160, y_to - y_from + 62, 0.1),
                (0, (y_from - 2 + y_to + 60) / 2, -0.09), PALETTE["grass"], bevel=0)]
    y = y_from
    row = 0
    while y < y_to:
        x = -x_half
        while x < x_half:
            w = rnd.uniform(7, 12)
            if street_x is not None and abs(x + w / 2 - street_x) < 9:
                x += w + 2
                continue
            cx, cy = x + w / 2, y + 5
            if not any(a <= cx <= b and c <= cy <= d for a, b, c, d in clear):
                if rnd.random() < 0.22:
                    objs += kit_tree(f"{id_}_bt{row}_{int(x)}", rnd.uniform(0.9, 1.5), (cx, cy, 0),
                                     kind="pine" if rnd.random() < 0.25 else "round")
                else:
                    objs += _backdrop_house(f"{id_}_b{row}_{int(x)}", w, cx, cy, rnd)
                    if rnd.random() < 0.75:  # front-yard bushes
                        objs += kit_bush(f"{id_}_byb{row}_{int(x)}", (cx + rnd.uniform(-w / 3, w / 3), cy - 5.6, 0),
                                         rnd.uniform(0.8, 1.2))
            gap = rnd.uniform(2.0, 4.0)
            gx = x + w + gap / 2
            if rnd.random() < 0.55 and not any(a <= gx <= b and c <= cy <= d for a, b, c, d in clear) and \
                    (street_x is None or abs(gx - street_x) > 7):
                objs += kit_tree(f"{id_}_bg{row}_{int(x)}", rnd.uniform(0.6, 0.9), (gx, cy + rnd.uniform(-3, 3), 0),
                                 kind="pine" if rnd.random() < 0.3 else "round")
            x += w + gap
        y += 16
        row += 1
    # A green belt between the set and the town behind it (Aidan: fill open areas with trees and such).
    x = -x_half - 10
    while x < x_half + 10:
        gy = y_from - 4 + rnd.uniform(-2, 2)
        if not any(a <= x <= b and c <= gy <= d for a, b, c, d in clear) and \
                (street_x is None or abs(x - street_x) > 8):
            if rnd.random() < 0.45:
                objs += kit_tree(f"{id_}_belt{int(x)}", rnd.uniform(0.8, 1.3), (x, gy, 0),
                                 kind="pine" if rnd.random() < 0.25 else "round")
            else:
                objs += kit_bush(f"{id_}_beltb{int(x)}", (x, gy, 0), rnd.uniform(0.9, 1.4))
        x += rnd.uniform(4.5, 7.5)
    # A wall of round and pine trees on the horizon.
    for i in range(26):
        x = -x_half - 10 + i * (2 * x_half + 20) / 25
        objs += kit_tree(f"{id_}_ring{i}", rnd.uniform(1.6, 2.4), (x, y_to + 6 + rnd.uniform(0, 6), 0),
                         kind="pine" if i % 3 == 0 else "round")
    return objs


def _backdrop_house(n, w, cx, cy, rnd):
    """A low-detail cottage for the town behind a set: walls, tiled or flat roof, framed windows, a door."""
    h = rnd.choice((7, 8, 9, 11, 14))
    wall = rnd.choice(HOUSE_COLORS + ("#F2E3C6", "#F6C9A0"))
    roofc = rnd.choice(TILE_ROOFS)
    bw = w - 1.5
    objs = [mbox(f"SET_{n}_bh", (bw, 8, h), (cx, cy, h / 2), wall),
            mbox(f"SET_{n}_bh_trim", (bw + 0.3, 8.3, 0.4), (cx, cy, h - 0.2), "#FFFFFF")]
    if rnd.random() < 0.65:
        objs.append(wedge(f"SET_{n}_br", bw + 1.2, 9.6, 3.4, (cx, cy, h), roofc))
    else:
        objs.append(mbox(f"SET_{n}_br", (bw + 0.4, 8.4, 0.7), (cx, cy, h + 0.35), _shade(roofc, 0.9)))
    nwin = 2 if bw > 7 else 1
    for k in range(nwin):
        wx = cx + (k - (nwin - 1) / 2) * bw * 0.45
        objs.append(box(f"SET_{n}_bwindow{k}", (1.7, 0.1, 1.9), (wx, cy - 4.05, h * 0.62), PALETTE["glass"], bevel=0))
        objs.append(mbox(f"SET_{n}_bwf{k}", (2.2, 0.15, 2.4), (wx, cy - 4.0, h * 0.62), "#FFFFFF", bevel=0.05))
    objs.append(mbox(f"SET_{n}_bd", (1.8, 0.2, 3.2), (cx + bw * 0.25 if nwin == 1 else cx, cy - 4.05, 1.6),
                     rnd.choice(("#8B5A3C", "#3B6FD8", "#E85D75")), bevel=0.05))
    return objs


def marks(coll, positions, z=0.0):
    out = []
    for i, (x, y) in enumerate(positions, start=1):
        e = bpy.data.objects.new(f"MARK_{i}", None)
        e.empty_display_type = "SINGLE_ARROW"
        e.location = (x, y, z)
        coll.objects.link(e)
        out.append(e)
    return out


# ---------------------------------------------------------------- molds: storefront, street furniture extras

def kit_storefront(id_, w, loc, frame="#FFFFFF", goods=("bread", "cake")):
    """Shop display window (front faces -Y): stone kick plate, big framed glass with muntins, a shelf of goods
    behind the glass."""
    x, y, z = loc
    gh = 3.6
    objs = [mbox(f"BLD_{id_}_kick", (w + 0.6, 0.5, 1.4), (x, y - 0.2, z + 0.7), "#B9B2A6"),
            box(f"BLD_{id_}_window", (w, 0.1, gh), (x, y + 0.1, z + 1.4 + gh / 2), PALETTE["glass"], bevel=0.0),
            mbox(f"BLD_{id_}_sframe_t", (w + 0.8, 0.45, 0.4), (x, y - 0.1, z + 1.4 + gh + 0.2), frame),
            mbox(f"BLD_{id_}_sframe_l", (0.4, 0.45, gh), (x - w / 2 - 0.2, y - 0.1, z + 1.4 + gh / 2), frame),
            mbox(f"BLD_{id_}_sframe_r", (0.4, 0.45, gh), (x + w / 2 + 0.2, y - 0.1, z + 1.4 + gh / 2), frame)]
    for k in range(1, 3):
        objs.append(mbox(f"BLD_{id_}_smuntin{k}", (0.16, 0.25, gh), (x - w / 2 + k * w / 3, y - 0.02, z + 1.4 + gh / 2),
                         frame, bevel=0.03))
    objs.append(mbox(f"BLD_{id_}_shelf", (w - 0.4, 1.2, 0.2), (x, y + 0.9, z + 2.0), PALETTE["wood"]))
    rnd = _rnd(id_)
    n = max(3, int(w / 1.1))
    for k in range(n):
        gx = x - w / 2 + 0.6 + k * (w - 1.2) / max(1, n - 1)
        kind = goods[k % len(goods)]
        if kind == "bread":
            objs.append(C.make_sphere(f"PRP_{id_}_loaf{k}", (0.9, 0.5, 0.45), (gx, y + 0.9, z + 2.3),
                                      mat(rnd.choice(("#D9A05B", "#C98A45", "#E8C27A"))), _c()))
        else:
            objs.append(soft(cyl(f"PRP_{id_}_cake{k}", 0.4, 0.5, (gx, y + 0.9, z + 2.35), "#FFD3E0", segments=20)))
            objs.append(blob(f"PRP_{id_}_cherry{k}", 0.1, (gx, y + 0.9, z + 2.68), "#E8433F"))
    return objs


def kit_traffic_light(id_, loc, rot_z=0.0):
    objs = [mbox(f"STR_{id_}_tl_base", (0.7, 0.7, 0.4), (0, 0, 0.2), "#33373D"),
            soft(cyl(f"STR_{id_}_tl_pole", 0.16, 6.0, (0, 0, 3.2), "#33373D", segments=16)),
            mbox(f"STR_{id_}_tl_head", (0.9, 0.7, 2.3), (0, -0.1, 6.6), "#2A2C30", bevel=0.12)]
    for i, (hexc, dz) in enumerate((("#FF3B30", 0.65), ("#FFCC00", 0.0), ("#34C759", -0.65))):
        objs.append(soft(cyl(f"STR_{id_}_tl_lamp{i}", 0.25, 0.1, (0, -0.47, 6.6 + dz), hexc,
                             rot=(math.radians(90), 0, 0), emissive=2.5 if i == 0 else 0.4)))
        objs.append(mbox(f"STR_{id_}_tl_visor{i}", (0.6, 0.35, 0.08), (0, -0.62, 6.88 + dz), "#2A2C30", bevel=0.02))
    _place(objs, loc, rot_z)
    return objs


def kit_planter_tree(id_, loc, size=0.6):
    """Square wooden planter with a small round tree (sidewalks, plazas)."""
    x, y, z = loc
    return [mbox(f"STR_{id_}_planter", (1.8, 1.8, 1.0), (x, y, z + 0.5), PALETTE["wood"]),
            box(f"STR_{id_}_soil", (1.6, 1.6, 0.1), (x, y, z + 1.0), "#5C3A21", bevel=0)] + \
        kit_tree(f"{id_}_t", size, (x, y, z + 1.0))


def kit_bistro_set(id_, loc):
    x, y, z = loc
    objs = [soft(cyl(f"STR_{id_}_table_top", 0.8, 0.12, (x, y, z + 2.3), "#FFFFFF", segments=20)),
            soft(cyl(f"STR_{id_}_table_leg", 0.1, 2.2, (x, y, z + 1.15), "#33373D", segments=10)),
            soft(cyl(f"STR_{id_}_table_foot", 0.45, 0.1, (x, y, z + 0.05), "#33373D", segments=16))]
    for k, sx in enumerate((-1.3, 1.3)):
        objs += [mbox(f"STR_{id_}_chair_seat{k}", (0.9, 0.9, 0.15), (x + sx, y, z + 1.4), "#E85D75", bevel=0.04),
                 mbox(f"STR_{id_}_chair_back{k}", (0.15, 0.9, 1.0), (x + sx * 1.35, y, z + 2.0), "#E85D75", bevel=0.04),
                 mbox(f"STR_{id_}_chair_leg{k}", (0.12, 0.12, 1.4), (x + sx, y, z + 0.7), "#33373D", bevel=0.02)]
    return objs


def kit_aframe_sign(id_, loc, color="#2B3440"):
    """Blank A-frame board (no writing)."""
    x, y, z = loc
    return [mbox(f"STR_{id_}_aframe_f", (1.2, 0.12, 1.8), (x, y - 0.3, z + 0.9), color, rot=(math.radians(-12), 0, 0),
                 bevel=0.04),
            mbox(f"STR_{id_}_aframe_b", (1.2, 0.12, 1.8), (x, y + 0.3, z + 0.9), PALETTE["wood"],
                 rot=(math.radians(12), 0, 0), bevel=0.04),
            mbox(f"STR_{id_}_aframe_trim", (1.35, 0.14, 0.15), (x, y - 0.34, z + 1.75), PALETTE["wood"], bevel=0.03)]


def kit_bike(id_, loc, color="#3B6FD8", rot_z=0.0):
    objs = []
    for k, dy in enumerate((-0.9, 0.9)):
        objs.append(C.make_torus(f"STR_{id_}_bike_wheel{k}", 0.55, 0.08, (0, dy, 0.6), mat("#1E2024"), _c(),
                                 rotation=(0, math.radians(90), 0)))
    objs += [mbox(f"STR_{id_}_bike_frame", (0.12, 1.8, 0.12), (0, 0, 0.9), color, bevel=0.03),
             mbox(f"STR_{id_}_bike_post", (0.12, 0.12, 0.7), (0, -0.2, 1.2), color, bevel=0.03),
             mbox(f"STR_{id_}_bike_seat", (0.3, 0.6, 0.12), (0, -0.2, 1.6), "#26282E", bevel=0.04),
             mbox(f"STR_{id_}_bike_bars", (0.9, 0.1, 0.1), (0, 0.8, 1.6), "#26282E", bevel=0.03),
             mbox(f"STR_{id_}_bike_fork", (0.1, 0.1, 0.9), (0, 0.85, 1.1), color, bevel=0.03)]
    _place(objs, loc, rot_z)
    return objs


def kit_flagpole(id_, loc, flag="#3B6FD8"):
    x, y, z = loc
    return [soft(cyl(f"STR_{id_}_flagpole", 0.12, 12.0, (x, y, z + 6.0), "#E6E2D8", segments=12)),
            blob(f"STR_{id_}_flagpole_top", 0.22, (x, y, z + 12.1), "#F5C542"),
            mbox(f"STR_{id_}_flag", (2.6, 0.08, 1.6), (x + 1.35, y, z + 11.0), flag, bevel=0.03)]


def kit_fountain(id_, loc, r=3.0):
    x, y, z = loc
    return [soft(cyl(f"STR_{id_}_fountain_rim", r, 1.0, (x, y, z + 0.5), "#D9D4CC", segments=32)),
            soft(cyl(f"STR_{id_}_fountain_water", r - 0.35, 0.1, (x, y, z + 0.92), PALETTE["water"], segments=32)),
            soft(cyl(f"STR_{id_}_fountain_column", 0.5, 2.6, (x, y, z + 1.6), "#D9D4CC", segments=16)),
            soft(cyl(f"STR_{id_}_fountain_bowl", 1.3, 0.4, (x, y, z + 2.9), "#D9D4CC", segments=24)),
            blob(f"STR_{id_}_fountain_spray", 0.6, (x, y, z + 3.4), "#BFE6FA", squash=1.4)]


def fill_open_grass(id_, area=(-60, 60, -24, 40), step=5.0, keep_clear=None, seed=5, tree_share=0.4):
    """Fill empty lawn inside a set with trees, bushes and flower clumps (Aidan, Dec 4: replicate trees and such
    in open areas so every shot is as dense as Opal's cottage). A spot is used only when a ring of downward rays
    all land on a grass ground object (so nothing is built there) and it is outside keep_clear boxes
    [(xmin, xmax, ymin, ymax)] such as the marks and the camera corridor."""
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    rnd = random.Random(seed)
    keep_clear = keep_clear or []
    objs = []

    def lawn(px, py):
        hit, _loc, _n, _i, obj, _m = scene.ray_cast(dg, Vector((px, py, 60)), Vector((0, 0, -1)))
        return hit and obj is not None and ("ground" in obj.name.lower() or "lawn" in obj.name.lower())

    x0, x1, y0, y1 = area
    y = y0
    while y <= y1:
        x = x0
        while x <= x1:
            px, py = x + rnd.uniform(-1.5, 1.5), y + rnd.uniform(-1.5, 1.5)
            if not any(a <= px <= b and c <= py <= d for a, b, c, d in keep_clear):
                r = 2.6
                if all(lawn(px + dx, py + dy) for dx, dy in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r))):
                    roll = rnd.random()
                    n = f"{id_}_fill{int(px)}_{int(py)}"
                    if roll < tree_share:
                        objs += kit_tree(n, rnd.uniform(0.8, 1.3), (px, py, 0),
                                         kind="pine" if rnd.random() < 0.2 else "round")
                    elif roll < 0.85:
                        objs += kit_bush(n, (px, py, 0), rnd.uniform(0.8, 1.2))
                    else:
                        objs += kit_flower_bed(n, (px, py, 0), w=2.6)
            x += step
        y += step
    return objs
