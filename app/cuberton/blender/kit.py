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


# ---------------------------------------------------------------- buildings

def kit_wall(id_, w, h, color, loc=(0, 0, 0), d=0.6):
    return [box(f"BLD_{id_}_wall", (w, d, h), (loc[0], loc[1], loc[2] + h / 2), color)]


def kit_window(id_, style="square", loc=(0, 0, 0), size=(2.0, 2.0)):
    w, h = size
    x, y, z = loc
    if style == "tall":
        h *= 1.6
    objs = [box(f"BLD_{id_}_window", (w, 0.12, h), (x, y, z), PALETTE["window"], bevel=0.02),
            box(f"BLD_{id_}_sill", (w + 0.4, 0.3, 0.2), (x, y - 0.1, z - h / 2 - 0.1), PALETTE["white"], bevel=0.02)]
    if style == "round_top":
        objs.append(cyl(f"BLD_{id_}_window_top", w / 2, 0.12, (x, y, z + h / 2), PALETTE["window"],
                        rot=(math.radians(90), 0, 0)))
    return objs


def kit_door(id_, style="plain", loc=(0, 0, 0), color="#7A4A21", open_=False):
    x, y, z = loc
    w = DOOR_W * (1.6 if style == "double" else 1.0)
    objs = [box(f"BLD_{id_}_door_frame", (w + 0.5, 0.16, DOOR_H + 0.3), (x, y, z + DOOR_H / 2 + 0.1), PALETTE["white"],
                bevel=0.02)]
    if open_:
        objs.append(box(f"BLD_{id_}_door_gap", (w, 0.2, DOOR_H), (x, y - 0.02, z + DOOR_H / 2), "#3A3F47", bevel=0))
    else:
        objs.append(box(f"BLD_{id_}_door", (w, 0.2, DOOR_H), (x, y - 0.03, z + DOOR_H / 2), color, bevel=0.02))
        objs.append(cyl(f"BLD_{id_}_knob", 0.15, 0.15, (x + w * 0.35, y - 0.18, z + DOOR_H * 0.48), PALETTE["whistle"],
                        rot=(math.radians(90), 0, 0), segments=12))
    if style == "shop":
        objs.append(box(f"BLD_{id_}_door_glass", (w * 0.6, 0.22, DOOR_H * 0.4), (x, y - 0.05, z + DOOR_H * 0.68),
                        PALETTE["glass"], bevel=0.01))
    return objs


def kit_roof(id_, style, w, d, color, z):
    if style == "flat":
        return [box(f"BLD_{id_}_roof", (w + 0.6, d + 0.6, 0.6), (0, 0, z + 0.3), color)]
    if style == "hip":
        return [box(f"BLD_{id_}_roof", (w + 0.6, d + 0.6, 0.6), (0, 0, z + 0.3), color),
                box(f"BLD_{id_}_roof_top", (w * 0.6, d * 0.6, 1.6), (0, 0, z + 1.4), color)]
    return [wedge(f"BLD_{id_}_roof", w + 1.0, d + 1.0, min(w, d) * 0.45, (0, 0, z), color)]


def kit_awning(id_, w, color, stripes=True, loc=(0, 0, 0)):
    x, y, z = loc
    n = max(2, int(w / 0.9))
    objs = []
    for i in range(n):
        hexc = color if (i % 2 == 0 or not stripes) else PALETTE["white"]
        objs.append(box(f"BLD_{id_}_awning{i}", (w / n + 0.01, 2.0, 0.12),
                        (x - w / 2 + (i + 0.5) * w / n, y - 0.9, z), hexc, rot=(math.radians(-20), 0, 0), bevel=0.01))
    return objs


def kit_sign_board(id_, w, h, loc, color="#FFFFFF"):
    """BLANK: lettering is post, never modeled."""
    return [box(f"BLD_{id_}_sign_board", (w, 0.25, h), loc, color, bevel=0.06)]


def kit_building(spec: dict, origin=(0, 0, 0), rot_z=0.0) -> list:
    """{id, footprint [w, d], storeys, wall, trim, roof (flat|gable|hip), roof_color, door, windows, awning,
    sign, rooftop_prop, open_door}. Front faces -Y."""
    id_ = spec["id"]
    w, d = spec.get("footprint", (10, 8))
    storeys = spec.get("storeys", 1)
    h = storeys * STOREY
    wall, trim = spec.get("wall", "#FFF1C1"), spec.get("trim", "#FFFFFF")
    objs = [box(f"BLD_{id_}_body", (w, d, h), (0, 0, h / 2), wall),
            box(f"BLD_{id_}_trim", (w + 0.3, d + 0.3, 0.5), (0, 0, h - 0.25), trim)]
    front = -d / 2 - 0.05
    door = spec.get("door", "plain")
    door_x = spec.get("door_x", 0.0)
    if door:
        objs += kit_door(id_, door, (door_x, front, 0), spec.get("door_color", "#7A4A21"), spec.get("open_door", False))
    for s in range(storeys):
        for i, wx in enumerate(spec.get("window_xs", [-w * 0.3, w * 0.3])):
            if s == 0 and door and abs(wx - door_x) < 2.5:
                continue
            objs += kit_window(f"{id_}_s{s}w{i}", spec.get("windows", "square"),
                               (wx, front, s * STOREY + (4.2 if s == 0 else 4.8)),
                               spec.get("window_size", (2.4, 2.4) if s == 0 else (2.0, 2.0)))
    if spec.get("awning"):
        objs += kit_awning(id_, w * 0.8, spec["awning"], spec.get("stripes", True), (0, front, DOOR_H + 0.6))
    if spec.get("sign", False):
        objs += kit_sign_board(id_, w * 0.6, 1.6, (0, front - 0.2, DOOR_H + 2.4), spec.get("sign_color", "#FFFFFF"))
    objs += kit_roof(id_, spec.get("roof", "flat"), w, d, spec.get("roof_color", "#C4473A"), h)
    if spec.get("rooftop_prop"):
        p = spec["rooftop_prop"]
        objs += kit_prop(dict(p, id=f"{id_}_rooftop"), origin=(0, 0, h + 0.6))
    _place(objs, origin, rot_z)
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
    return objs


def kit_crosswalk(id_, width, loc, along="x"):
    x, y, z = loc
    objs = []
    for i in range(6):
        off = -width / 2 + (i + 0.5) * width / 6
        size = (0.7, 3.2, 0.03) if along == "x" else (3.2, 0.7, 0.03)
        pos = (x + off, y, z + 0.03) if along == "x" else (x, y + off, z + 0.03)
        objs.append(box(f"STR_{id_}_stripe{i}", size, pos, PALETTE["white"], bevel=0))
    return objs


def kit_sidewalk(id_, size, loc):
    return [box(f"STR_{id_}_sidewalk", (size[0], size[1], 0.25), (loc[0], loc[1], 0.125), PALETTE["sidewalk"], bevel=0.02)]


def kit_lamp_post(id_, loc):
    x, y, z = loc
    return [cyl(f"STR_{id_}_pole", 0.15, 6.0, (x, y, 3.0), "#33373D", segments=12),
            box(f"STR_{id_}_head", (0.9, 0.9, 0.6), (x, y, 6.2), "#33373D"),
            box(f"STR_{id_}_bulb", (0.6, 0.6, 0.35), (x, y, 5.8), PALETTE["lamp_bulb"], emissive=1.5)]


def kit_bench(id_, loc, rot_z=0.0):
    objs = [box(f"STR_{id_}_seat", (3.0, 1.0, 0.25), (0, 0, 1.1), PALETTE["wood"]),
            box(f"STR_{id_}_back", (3.0, 0.25, 1.0), (0, 0.45, 1.8), PALETTE["wood"]),
            box(f"STR_{id_}_leg0", (0.25, 0.9, 1.0), (-1.2, 0, 0.5), "#33373D"),
            box(f"STR_{id_}_leg1", (0.25, 0.9, 1.0), (1.2, 0, 0.5), "#33373D")]
    _place(objs, loc, rot_z)
    return objs


def kit_trash_can(id_, loc):
    return [cyl(f"STR_{id_}_can", 0.6, 1.6, (loc[0], loc[1], 0.8), "#3F7F5A", segments=16)]


def kit_hydrant(id_, loc):
    return [cyl(f"STR_{id_}_hydrant", 0.35, 1.2, (loc[0], loc[1], 0.6), "#E8433F", segments=12),
            box(f"STR_{id_}_cap", (0.5, 0.5, 0.3), (loc[0], loc[1], 1.3), "#E8433F")]


def kit_mailbox(id_, loc, color="#26282E"):
    """Plain: nothing written on it."""
    return [box(f"STR_{id_}_post", (0.25, 0.25, 2.4), (loc[0], loc[1], 1.2), PALETTE["wood"]),
            box(f"STR_{id_}_box", (0.7, 1.2, 0.7), (loc[0], loc[1], 2.6), color)]


def kit_car(id_, loc, color="#3B6FD8", rot_z=0.0):
    objs = [box(f"STR_{id_}_body", (2.6, 5.0, 1.4), (0, 0, 1.1), color),
            box(f"STR_{id_}_cabin", (2.3, 2.6, 1.2), (0, 0.3, 2.3), color),
            box(f"STR_{id_}_glass", (2.35, 2.2, 0.8), (0, 0.3, 2.35), PALETTE["glass"], bevel=0.02)]
    for i, (dx, dy) in enumerate(((-1.25, -1.6), (1.25, -1.6), (-1.25, 1.6), (1.25, 1.6))):
        objs.append(cyl(f"STR_{id_}_wheel{i}", 0.55, 0.4, (dx, dy, 0.55), "#1E2024", rot=(0, math.radians(90), 0),
                        segments=16))
    _place(objs, loc, rot_z)
    return objs


def kit_fence(id_, length, loc, rot_z=0.0):
    n = max(2, int(length / 1.2))
    objs = [box(f"STR_{id_}_rail", (length, 0.15, 0.25), (0, 0, 1.0), PALETTE["white"])]
    for i in range(n):
        objs.append(box(f"STR_{id_}_picket{i}", (0.3, 0.15, 1.4), (-length / 2 + (i + 0.5) * length / n, 0, 0.7),
                        PALETTE["white"]))
    _place(objs, loc, rot_z)
    return objs


def kit_hedge(id_, length, loc, rot_z=0.0):
    objs = [box(f"STR_{id_}_hedge", (length, 1.2, 1.4), (0, 0, 0.7), "#2F8F46", bevel=0.08)]
    _place(objs, loc, rot_z)
    return objs


def kit_tree(id_, size, loc):
    x, y, z = loc
    s = size
    return [cyl(f"STR_{id_}_trunk", 0.35 * s, 2.6 * s, (x, y, z + 1.3 * s), PALETTE["trunk"], segments=10),
            box(f"STR_{id_}_leaves", (3.0 * s, 3.0 * s, 3.0 * s), (x, y, z + 2.6 * s + 1.4 * s), PALETTE["leaves"],
                bevel=0.12)]


def kit_flower_bed(id_, loc, w=3.0):
    objs = [box(f"STR_{id_}_bed", (w, 1.2, 0.5), (loc[0], loc[1], 0.25), PALETTE["wood"])]
    for i, hexc in enumerate(("#E85D75", "#FFD84D", "#C9B6F2", "#FFFFFF")):
        objs.append(box(f"STR_{id_}_flower{i}", (0.4, 0.4, 0.4), (loc[0] - w / 2 + 0.5 + i * (w - 1) / 3, loc[1], 0.7),
                        hexc, bevel=0.06))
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
                    objs += kit_tree(f"{id_}_bt{row}_{int(x)}", rnd.uniform(0.9, 1.5), (cx, cy, 0))
                else:
                    h = rnd.choice((7, 8, 9, 11, 14))
                    wall = rnd.choice(HOUSE_COLORS)
                    roofc = rnd.choice(ROOF_COLORS)
                    objs.append(box(f"SET_{id_}_bh{row}_{int(x)}", (w - 1.5, 8, h), (cx, cy, h / 2), wall))
                    if rnd.random() < 0.6:
                        objs.append(wedge(f"SET_{id_}_br{row}_{int(x)}", w - 0.8, 8.8, 3.2, (cx, cy, h), roofc))
                    else:
                        objs.append(box(f"SET_{id_}_br{row}_{int(x)}", (w - 1.0, 8.5, 0.6), (cx, cy, h + 0.3), roofc))
                    objs.append(box(f"SET_{id_}_bw{row}_{int(x)}", (1.8, 0.1, 1.8), (cx, cy - 4.05, h * 0.6),
                                    PALETTE["window"], bevel=0))
            x += w + rnd.uniform(1.0, 3.0)
        y += 16
        row += 1
    # A ring of cube trees on the horizon.
    for i in range(18):
        x = -x_half - 10 + i * (2 * x_half + 20) / 17
        objs += kit_tree(f"{id_}_ring{i}", rnd.uniform(1.6, 2.4), (x, y_to + 6 + rnd.uniform(0, 6), 0))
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
