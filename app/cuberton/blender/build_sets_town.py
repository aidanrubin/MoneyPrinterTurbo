"""Build the bigger-town standing sets (Paste 8 Step B, Paste 9 plates). Runs inside Blender.

blender --background --python build_sets_town.py -- --spec build_spec.json --out <assets_dir>
        --only main_street,... --fragments <dir>

Same conventions as build_sets.py: flat colors, small bevels, BLANK signs,
CAM_wide + CAM_medium + MARK_1..3, two empty plates at 1080x1920, write-once.
Every set's wide shot shows the town continuing behind it (kit.town_backdrop).
Each set also carries its Paste 9 plate camera CAM_<plate_id> and renders
plates/<plate_id>.png.

Town layout shared by every set: Main St runs left-right, 1st Ave front-back,
crossing at The Corner. Crumb & Sons on the back-right block, Vern's on the
back-left, the narrator's grey house front-left between Grandma Opal (nearest
The Corner) and Willa, Cuberton Green front-right, Town Hall at the far end of
1st Ave behind The Corner.
"""

import argparse
import math
import random
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import common as C  # noqa: E402
import kit as K  # noqa: E402
from plates import PLATE_CAMERAS, SET_MARKS  # noqa: E402

PLATE_W, PLATE_H = 1080, 1920
P = K.PALETTE


def _townhall(origin, scale=1.0):
    """Town Hall (mold TOWN_HALL): cream stone body on a base, cornice, six columns under a portico with a
    front pediment, rows of framed windows, a clock tower whose clock is stopped at 9:00 (no numerals), a tiled
    spire. Front faces -Y; origin is the middle of the body at ground level."""
    s = scale
    x, cy, z = origin
    W, D, H = 30 * s, 14 * s, 14 * s
    y = cy - D / 2  # the front wall
    wall, roof = P["townhall_wall"], "#3B7F94"
    objs = [K.mbox("BLD_townhall_far_body", (W, D, H), (x, cy, z + H / 2), wall),
            K.mbox("BLD_townhall_far_base", (W + 0.8 * s, D + 0.8 * s, 1.4 * s), (x, cy, z + 0.7 * s), "#C9C3B8"),
            K.mbox("BLD_townhall_far_cornice", (W + 1.2 * s, D + 1.2 * s, 0.9 * s), (x, cy, z + H), "#FFFFFF"),
            K.mbox("BLD_townhall_far_roof", (W + 0.4 * s, D + 0.4 * s, 1.0 * s), (x, cy, z + H + 0.9 * s), roof)]
    for row in range(2):
        for i in range(6):
            wx = x - W / 2 + 2.5 * s + i * (W - 5 * s) / 5
            if row == 0 and abs(wx - x) < 5 * s:
                continue
            objs += K.kit_window(f"townhall_far_r{row}w{i}", "tall", (wx, y - 0.05, z + (4.0 + row * 6.5) * s),
                                 (1.8 * s, 2.2 * s))
    # Portico: columns, beam, pediment.
    pw = 14 * s
    for i in range(6):
        cx = x - pw / 2 + 0.8 * s + i * (pw - 1.6 * s) / 5
        objs += [K.soft(K.cyl(f"BLD_townhall_far_col{i}", 0.6 * s, 10 * s, (cx, y - 3.5 * s, z + 5.4 * s),
                              P["white"], segments=20)),
                 K.mbox(f"BLD_townhall_far_colbase{i}", (1.6 * s, 1.6 * s, 0.5 * s), (cx, y - 3.5 * s, z + 0.25 * s),
                        "#E6E2D8"),
                 K.mbox(f"BLD_townhall_far_colcap{i}", (1.6 * s, 1.6 * s, 0.5 * s), (cx, y - 3.5 * s, z + 10.6 * s),
                        "#E6E2D8")]
    objs += [K.mbox("BLD_townhall_far_beam", (pw + 1.0 * s, 5.0 * s, 1.0 * s), (x, y - 2.0 * s, z + 11.3 * s),
                    "#FFFFFF"),
             K.wedge("BLD_townhall_far_pediment", 5.0 * s, pw + 1.6 * s, 3.4 * s, (x, y - 2.0 * s, z + 11.8 * s), wall,
                     rot=(0, 0, math.radians(90))),
             K.mbox("BLD_townhall_far_pediment_trim", (pw + 1.8 * s, 0.4 * s, 0.4 * s), (x, y - 4.6 * s, z + 11.9 * s),
                    "#FFFFFF")]
    # Clock tower and spire.
    tz = z + H + 1.4 * s
    objs += [K.mbox("BLD_townhall_far_tower", (8 * s, 8 * s, 12 * s), (x, cy, tz + 6 * s), wall),
             K.mbox("BLD_townhall_far_tower_trim", (8.8 * s, 8.8 * s, 0.7 * s), (x, cy, tz + 12 * s), "#FFFFFF"),
             K.soft(K.cyl("BLD_townhall_far_clock_rim", 3.2 * s, 0.4 * s, (x, cy - 4.1 * s, tz + 7 * s), "#F5C542",
                          rot=(math.radians(90), 0, 0))),
             K.soft(K.cyl("BLD_townhall_far_clock", 2.8 * s, 0.5 * s, (x, cy - 4.15 * s, tz + 7 * s), P["clock_face"],
                          rot=(math.radians(90), 0, 0))),
             # Hands stopped at 9:00: hour hand to the left, minute hand straight up.
             K.mbox("BLD_townhall_far_hand_h", (1.8 * s, 0.12 * s, 0.3 * s), (x - 0.9 * s, cy - 4.45 * s, tz + 7 * s),
                    "#26282E", bevel=0.03),
             K.mbox("BLD_townhall_far_hand_m", (0.25 * s, 0.12 * s, 2.3 * s), (x, cy - 4.5 * s, tz + 8.15 * s),
                    "#26282E", bevel=0.03),
             K.wedge("BLD_townhall_far_spire", 9.4 * s, 9.4 * s, 6.5 * s, (x, cy, tz + 12.3 * s), roof),
             K.blob("BLD_townhall_far_finial", 0.5 * s, (x, cy, tz + 19.2 * s), "#F5C542")]
    return objs


def build_main_street():
    K.kit_road("main", 170, 12, (0, 70, 0), along="y")
    K.kit_sidewalk("main_l", (6, 170), (-9, 70, 0))
    K.kit_sidewalk("main_r", (6, 170), (9, 70, 0))
    walls = ["#F6C9A0", "#A7D8F0", "#FFF1C1", "#FFD3E0", "#A8E6CF", "#B5D8FF", "#FFE29A"]
    trims = ["#E85D75", "#E8433F", "#3B5B8C", "#C4473A", "#3B6FD8", "#E85D75", "#3FA34D"]
    for side, sx in (("l", -17.5), ("r", 17.5)):
        for i in range(7):
            y = 10 + i * 13
            k = (i + (3 if side == "r" else 0)) % len(walls)
            K.kit_building({"id": f"shop_{side}{i}", "footprint": (11, 10), "storeys": 1 + (i % 3 == 1),
                            "wall": walls[k], "trim": trims[k], "roof": "flat", "roof_color": trims[k],
                            "door": "shop", "awning": trims[k], "sign": True, "window_xs": [-3.2, 3.2]},
                           origin=(sx, y, 0), rot_z=-90 if side == "l" else 90)
    for i in range(6):
        for sx in (-11.6, 11.6):
            K.kit_lamp_post(f"main_lamp_{i}_{int(sx)}", (sx, 6 + i * 16, 0))
    for i, (x, y, c) in enumerate(((-4.0, 18, "#E8433F"), (4.0, 34, "#3B6FD8"), (-4.0, 52, "#FFD84D"), (4.0, 70, "#3FA34D"))):
        K.kit_car(f"main_car{i}", (x, y, 0), c)
    _townhall((0, 135, 0))
    K.town_backdrop("main_street", y_from=-10, y_to=160, x_half=90, seed=11, clear=[(-30, 30, -20, 200)])
    return {"wide": ((0, -16, 7.5), (0, 40, 3.5), 24), "medium": ((9.0, -7.0, 2.6), (0, 2.0, 2.4), 30)}


TW_WATER = "#2F86D6"  # deeper lake blue (review 3)


def _tw_dress_green(key, cx, cy, block, rnd):
    """Paths, benches, flower beds and bushes so an open green never reads as an empty lawn from the air."""
    K.box(f"STR_tw_{key}_path_x", (block - 2, 1.6, 0.06), (cx, cy - 1, 0.14), "#E6D3A3", bevel=0)
    K.box(f"STR_tw_{key}_path_y", (1.6, block - 2, 0.06), (cx - 1, cy, 0.14), "#E6D3A3", bevel=0)
    for k in range(4):
        K.kit_bench(f"tw_{key}_bench{k}", (cx - 6 + k * 4, cy - 2.6, 0.1), rot_z=0)
    for k in range(6):
        K.kit_bush(f"tw_{key}_bush{k}", (cx + rnd.uniform(-10, 10), cy + rnd.uniform(-10, 10), 0.1), 0.9,
                   flowers=rnd.choice(("#E8433F", "#FFD84D", "#FFD3E0", None)))
    for k in range(3):
        K.kit_flower_bed(f"tw_{key}_bed{k}", (cx - 8 + k * 8, cy + 9.5, 0.1), w=3.5)


def _tw_playground(key, x, y):
    """A small toy playground: red tower with a yellow slide, a blue swing frame, a sandbox (aerial scale)."""
    K.box(f"PRP_tw_{key}_mat", (11, 9, 0.1), (x, y, 0.13), "#E8826B", bevel=0)
    K.box(f"PRP_tw_{key}_tower", (2.6, 2.6, 3.2), (x - 2.5, y, 1.7), "#E8433F")
    K.box(f"PRP_tw_{key}_roof", (3.0, 3.0, 0.6), (x - 2.5, y, 3.6), "#FFD84D")
    K.box(f"PRP_tw_{key}_slide", (1.4, 4.2, 0.3), (x - 2.5, y - 3.2, 1.5), "#FFD84D", rot=(math.radians(-35), 0, 0))
    for k, dx in enumerate((1.5, 5.0)):
        K.box(f"PRP_tw_{key}_swing_post{k}", (0.3, 0.3, 3.4), (x + dx, y, 1.8), "#3B6FD8")
    K.box(f"PRP_tw_{key}_swing_bar", (3.9, 0.3, 0.3), (x + 3.25, y, 3.5), "#3B6FD8")
    for k, dx in enumerate((2.4, 4.1)):
        K.box(f"PRP_tw_{key}_seat{k}", (0.9, 0.5, 0.15), (x + dx, y, 1.2), "#26282E")
    K.box(f"PRP_tw_{key}_sand", (3.2, 3.2, 0.25), (x + 2.5, y + 3.2, 0.2), "#EED9A6")


def _tw_plaza(key, cx, cy, block, rnd):
    """Town plaza: paved square, a fountain, benches round it, planter trees at the corners, lamps."""
    K.box(f"STR_tw_{key}_paving", (block + 2.4, block + 2.4, 0.14), (cx, cy, 0.05), "#E3DCCB", bevel=0)
    K.grid_slabs(f"STR_tw_{key}_tiles", (block - 2, block - 2), (cx, cy, 0.12), 3.0, "#D6CDB8", gap=0.25, height=0.05,
                 bevel=0.0)
    K.kit_fountain(f"tw_{key}", (cx, cy, 0.15), r=3.6)
    for k, (dx, dy, rz) in enumerate(((0, -6.5, 0), (0, 6.5, 180), (-6.5, 0, 90), (6.5, 0, -90))):
        K.kit_bench(f"tw_{key}_bench{k}", (cx + dx, cy + dy, 0.15), rot_z=rz)
    for k, (dx, dy) in enumerate(((-9, -9), (9, -9), (-9, 9), (9, 9))):
        K.kit_tree(f"tw_{key}_tree{k}", 1.2, (cx + dx, cy + dy, 0.15))
        K.kit_lamp_post(f"tw_{key}_lamp{k}", (cx + dx * 0.6, cy + dy * 0.6, 0.15))


def _tw_shops(key, cx, cy, block, rnd):
    """A Main Street block: two or three 2-3 storey shops shoulder to shoulder facing the front road, with
    striped awnings and blank sign boards, and a sidewalk with planters."""
    K.box(f"STR_tw_walk{key}", (block + 2.4, block + 2.4, 0.12), (cx, cy, 0.04), P["sidewalk"], bevel=0)
    n = rnd.choice((2, 3))
    w = (block - 1) / n
    for k in range(n):
        x = cx - (block - 1) / 2 + w * (k + 0.5)
        spec = {"id": f"tw_shop{key}_{k}", "footprint": (w - 0.4, 12), "storeys": rnd.choice((2, 2, 3)),
                "wall": rnd.choice(("#F6C9A0", "#FFD3E0", "#B5D8FF", "#FFF1C1", "#C9B6F2", "#A8E6CF")),
                "trim": "#FFFFFF", "roof": "flat", "roof_color": rnd.choice(TW_ROOFS), "door": "plain",
                "door_x": 0.0, "window_xs": [-(w - 0.4) * 0.3, (w - 0.4) * 0.3], "window_size": (1.8, 2.0),
                "awning": rnd.choice(("#E8433F", "#3B6FD8", "#3FA34D", "#FF8C1A")), "sign": True}
        K.kit_building(spec, origin=(x, cy - 4.5, 0.1))
    for k in range(4):
        K.kit_planter_tree(f"tw_shop{key}_pt{k}", (cx - 9 + k * 6, cy - block / 2 - 0.4, 0.1))


TW_WALLS = ("#A8E6CF", "#FFD3E0", "#B5D8FF", "#FFF1C1", "#C9B6F2", "#FFB38A", "#F6C9A0", "#BDE3A8")
TW_ROOFS = ("#C4473A", "#3B5B8C", "#E0763A", "#5A8F3E", "#7A4A9C")


def _tw_block(key, cx, cy, block, rnd):
    """One town_wide house block from the mold kit (molded houses face the nearer street)."""
    K.box(f"STR_tw_walk{key}", (block + 2.4, block + 2.4, 0.12), (cx, cy, 0.04), P["sidewalk"], bevel=0)
    K.box(f"SET_tw_lawn{key}", (block - 1.2, block - 1.2, 0.14), (cx, cy, 0.08), P["grass"], bevel=0)
    for q in range(4):
        sx, sy = (-1 if q % 2 == 0 else 1), (-1 if q < 2 else 1)
        qx, qy = cx + sx * 5.9, cy + sy * 5.4
        if rnd.random() < 0.12:  # a pocket park instead of a house
            K.kit_tree(f"tw_pk{key}{q}", rnd.uniform(1.0, 1.3), (qx, qy, 0))
            K.kit_bush(f"tw_pkb{key}{q}", (qx + 2.5, qy - 2.5, 0), 1.0, flowers=rnd.choice(("#E8433F", "#FFD84D", None)))
            continue
        storeys = rnd.choice((1, 1, 2))
        spec = {"id": f"tw_h{key}{q}", "footprint": (9.6, 7.4), "storeys": storeys,
                "wall": rnd.choice(TW_WALLS), "trim": "#FFFFFF", "roof": rnd.choice(("gable", "gable", "hip")),
                "roof_color": rnd.choice(TW_ROOFS), "door": "plain", "door_x": -2.2, "window_xs": [2.4],
                "window_size": (2.2, 2.2), "shutters": rnd.choice((None, "#3B5B8C", "#FFFFFF", "#7A4A21")),
                "flower_boxes": rnd.random() < 0.5, "chimney": rnd.random() < 0.35}
        # face the street on this house's side: front is -Y, so turn by the side's angle
        rot = 0.0 if sy < 0 else 180.0  # kit rotations are in degrees
        K.kit_building(spec, origin=(qx, qy, 0.1), rot_z=rot)
        K.kit_bush(f"tw_hb{key}{q}", (qx + sx * 3.4, qy + sy * 4.0, 0.1), 0.8,
                   flowers=rnd.choice(("#E8433F", "#FFD84D", "#FFD3E0", None)))
    K.kit_tree(f"tw_mid{key}", rnd.uniform(1.1, 1.4), (cx + rnd.uniform(-1, 1), cy + rnd.uniform(-1, 1), 0.1))
    for k, (dx, dy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        if rnd.random() < 0.55:
            K.kit_lamp_post(f"tw_lp{key}{k}", (cx + dx * (block / 2 + 0.6), cy + dy * (block / 2 + 0.6), 0.1))


def build_town_wide():
    """The high aerial: about 30 blocks around The Corner, named places in their spots."""
    block, road = 24.0, 6.0
    span = 6
    half = span * (block + road) / 2
    K.box("SET_town_wide_ground", (half * 2 + 120, half * 2 + 120, 0.1), (0, 0, -0.06), P["grass"], bevel=0)
    for i in range(span + 1):
        off = -half + i * (block + road)
        K.box(f"STR_tw_road_x{i}", (half * 2, road, 0.08), (0, off, 0.0), P["road"], bevel=0)
        K.box(f"STR_tw_road_y{i}", (road, half * 2, 0.08), (off, 0, 0.01), P["road"], bevel=0)
    K.kit_crosswalk("tw_corner", 6, (0, -4.2, 0.02))
    named = {  # noqa: F841 (block layout notes)
        (1, 0): ("crumb", "#F6C9A0", "#E85D75", 9), (-1, 0): ("vern", "#A7D8F0", "#E8433F", 9),
        (-1, -1): ("homes", None, None, 0), (1, -1): ("green", None, None, 0), (0, 2): ("townhall", None, None, 0),
    }

    rnd = random.Random(3)
    for bx in range(-3, 3):
        for by in range(-3, 3):
            cx = -half + (bx + 3) * (block + road) + road / 2 + block / 2
            cy = -half + (by + 3) * (block + road) + road / 2 + block / 2
            _key = (bx if bx < 0 else bx + 1 - 1, by)
            if (bx, by) == (0, -1):
                # Cuberton Green (front-right of The Corner): park + pond.
                K.box("SET_tw_green", (block, block, 0.15), (cx, cy, 0.05), "#5DBB52", bevel=0)
                K.cyl("SET_tw_pond", 4.0, 0.12, (cx + 3, cy - 2, 0.1), P["water"])
                for t in range(5):
                    K.kit_tree(f"tw_green_t{t}", 1.1, (cx - 8 + t * 4, cy + 7, 0))
                _tw_dress_green("green", cx, cy, block, rnd)
                continue
            if (bx, by) == (-1, -1):
                # Front-left block: Opal (lilac), the narrator (grey, black roof), Willa (yellow); Jett behind.
                K.box(f"STR_tw_walk{bx}{by}", (block + 2.4, block + 2.4, 0.12), (cx, cy, 0.04), P["sidewalk"], bevel=0)
                K.box(f"SET_tw_lawn{bx}{by}", (block - 1.2, block - 1.2, 0.14), (cx, cy, 0.08), P["grass"], bevel=0)
                homes = ((P["willa_house"], "#C4473A", cx - 7.6, cy - 5, 0.0), (P["narrator_house"], P["narrator_roof"], cx, cy - 5, 0.0),
                         (P["opal_house"], "#3B5B8C", cx + 7.6, cy - 5, 0.0), (P["jett_house"], "#C4473A", cx, cy + 6, 180.0))
                for j, (wall, roofc, hx, hy, rz) in enumerate(homes):
                    K.kit_building({"id": f"tw_home{j}", "footprint": (6.8, 7.0), "storeys": 1, "wall": wall,
                                    "trim": "#FFFFFF", "roof": "gable", "roof_color": roofc, "door": "plain",
                                    "door_x": -1.4, "window_xs": [1.7], "window_size": (1.8, 2.0),
                                    "flower_boxes": True}, origin=(hx, hy, 0.1), rot_z=rz)
                continue
            if (bx, by) == (0, 0):
                K.kit_building({"id": "tw_crumb", "footprint": (14, 12), "storeys": 2, "wall": "#F6C9A0",
                                "trim": "#E85D75", "roof": "flat", "roof_color": "#E85D75", "door": None},
                               origin=(cx, cy, 0))
                continue
            if (bx, by) == (-1, 0):
                K.kit_building({"id": "tw_vern", "footprint": (12, 12), "storeys": 1, "wall": "#A7D8F0",
                                "trim": "#E8433F", "roof": "flat", "roof_color": "#E8433F", "door": None},
                               origin=(cx, cy, 0))
                for k in range(4):
                    K.cyl(f"BLD_tw_pole{k}", 0.6, 1.0, (cx - 7, cy - 7, 1 + k), "#E8433F" if k % 2 else P["white"])
                continue
            if (bx, by) == (-1, 1) or (bx, by) == (0, 1):
                if (bx, by) == (0, 1):
                    continue
                _townhall((cx + (block + road) / 2, cy + 2, 0), scale=0.75)
                continue
            if (bx, by) == (2, 1):
                K.cyl("BLD_tw_tower_tank", 5.5, 7, (cx, cy, 22), "#B5D8FF")  # water tower, blank tank
                K.wedge("BLD_tw_tower_cap", 11, 11, 3, (cx, cy, 25.5), "#3B5B8C")
                for k, (dx, dy) in enumerate(((-3.5, -3.5), (3.5, -3.5), (-3.5, 3.5), (3.5, 3.5))):
                    K.box(f"BLD_tw_tower_leg{k}", (0.8, 0.8, 18.5), (cx + dx, cy + dy, 9.25), "#8E949C")
                continue
            if (bx, by) == (-3, 2):
                K.box("SET_tw_park", (block, block, 0.12), (cx, cy, 0.05), "#5DBB52", bevel=0)
                K.cyl("SET_tw_park_pond", 4.5, 0.12, (cx + 5, cy + 5, 0.1), TW_WATER)
                _tw_playground("park", cx - 4, cy - 4)
                _tw_dress_green("park", cx, cy, block, rnd)
                continue
            if (bx, by) == (1, 1):
                _tw_plaza("plaza", cx, cy, block, rnd)
                continue
            if by == -2 and bx in (-2, -1, 0, 1):
                _tw_shops(f"{bx}{by}", cx, cy, block, rnd)  # Main Street: shops face the front road
                continue
            # Generic blocks (goopie review, Opal-cottage mold everywhere): a sidewalk ring, then four molded
            # houses facing their street (windows, shutters, door, tiled gable roof), with trees, bushes and
            # flower beds in the gaps so no lawn is empty from the air.
            _tw_block(f"{bx}{by}", cx, cy, block, rnd)
    # Traffic: parked and driving cars along the roads (the aerial reads as a living town).
    for i in range(span + 1):
        off = -half + i * (block + road)
        for k in range(5):
            t = -half + 10 + k * (2 * half - 20) / 4 + rnd.uniform(-4, 4)
            if rnd.random() < 0.6:
                K.kit_car(f"tw_cx{i}_{k}", (t, off + rnd.choice((-1.4, 1.4)), 0.05), rnd.choice(K.HOUSE_COLORS + ("#E8433F", "#26282E")), 90.0)
            if rnd.random() < 0.5:
                K.kit_car(f"tw_cy{i}_{k}", (off + rnd.choice((-1.4, 1.4)), t, 0.05), rnd.choice(K.HOUSE_COLORS + ("#3B6FD8", "#FFFFFF")), 0.0)
    # The lake strip (deeper blue) with a sand shoreline band and a short pier at the front edge.
    K.box("SET_tw_lake", (half * 2 + 120, 30, 0.12), (0, -half - 22, 0.05), TW_WATER, bevel=0)
    K.box("SET_tw_shore", (half * 2 + 120, 3.0, 0.16), (0, -half - 7.2, 0.06), "#EED9A6", bevel=0)
    K.box("SET_tw_pier", (4, 14, 0.6), (10, -half - 12, 0.5), P["wood"])
    # Tree walls on the three land sides: dense clustered rows, big trees in front (goopie's forest edge).
    r3 = random.Random(9)
    for row in range(3):
        for k in range(26):
            t = -half - 10 + k * (2 * half + 20) / 25 + r3.uniform(-2, 2)
            size = r3.uniform(1.8, 2.6) - row * 0.2
            off = half + 9 + row * 6 + r3.uniform(-1.5, 1.5)
            K.kit_tree(f"tw_wall_n{row}_{k}", size, (t, off, 0))
            K.kit_tree(f"tw_wall_w{row}_{k}", size, (-off, t + 8, 0))
            K.kit_tree(f"tw_wall_e{row}_{k}", size, (off, t + 8, 0))
    import random as _r

    r2 = _r.Random(5)
    for i in range(40):
        a = 2 * math.pi * i / 40
        rad = half + 16 + r2.uniform(0, 8)
        x, y = rad * math.cos(a), rad * math.sin(a) * 1.0
        if y < -half - 5:
            continue
        K.kit_tree(f"tw_ring{i}", r2.uniform(1.5, 2.3), (x, y, 0))
    cam = PLATE_CAMERAS["overhead"]
    return {"wide": (cam["loc"], cam["target"], cam["lens"]), "medium": ((20, -60, 60), (0, 0, 2), 30)}


def build_barbershop():
    K.box("SET_barbershop_ground", (80, 40, 0.1), (0, 0, -0.06), P["sidewalk"], bevel=0)
    K.kit_road("barbershop", 80, 10, (0, -12, 0), along="x")
    # Storefront: light blue, red trim, door OPEN so the chair shows inside.
    K.box("BLD_barbershop_left", (6, 1, 11), (-5.5, 5, 5.5), P["vern_wall"])
    K.box("BLD_barbershop_right", (6, 1, 11), (5.5, 5, 5.5), P["vern_wall"])
    K.box("BLD_barbershop_top", (5, 1, 4), (0, 5, 9.0), P["vern_wall"])
    K.box("BLD_barbershop_trim", (17.4, 1.3, 0.8), (0, 5, 11.3), P["vern_trim"])
    K.box("BLD_barbershop_doorframe_l", (0.4, 1.2, 7.0), (-2.6, 4.9, 3.5), P["vern_trim"])
    K.box("BLD_barbershop_doorframe_r", (0.4, 1.2, 7.0), (2.6, 4.9, 3.5), P["vern_trim"])
    K.box("BLD_barbershop_doorframe_t", (5.6, 1.2, 0.4), (0, 4.9, 7.0), P["vern_trim"])
    K.kit_sign_board("barbershop", 9, 1.8, (0, 4.3, 12.8))  # BLANK
    # Interior: back wall, floor checks, the barber chair facing the door, a mirror.
    K.box("INT_barbershop_back", (17, 1, 11), (0, 14, 5.5), "#DDEFF8")
    K.box("INT_barbershop_side_l", (1, 9, 11), (-8.5, 9.5, 5.5), "#DDEFF8")
    K.box("INT_barbershop_side_r", (1, 9, 11), (8.5, 9.5, 5.5), "#DDEFF8")
    K.box("INT_barbershop_ceiling", (17, 9, 0.5), (0, 9.5, 11.2), "#F4F1E8")
    for i in range(6):
        for j in range(4):
            K.box(f"INT_barbershop_tile{i}_{j}", (2.4, 2.0, 0.04), (-6 + i * 2.4, 6.5 + j * 2.0, 0.02),
                  "#FFFFFF" if (i + j) % 2 else "#26282E", bevel=0)
    K.box("INT_barbershop_chair_seat", (2.0, 2.0, 0.6), (0, 10, 2.2), "#E8433F")
    K.box("INT_barbershop_chair_back", (2.0, 0.5, 2.6), (0, 11, 3.4), "#E8433F")
    K.cyl("INT_barbershop_chair_base", 0.4, 1.9, (0, 10, 0.95), "#8E949C")
    K.box("INT_barbershop_mirror", (4, 0.2, 3), (0, 13.4, 5.5), P["glass"])
    # Barber pole: stacked thin red and white boxes beside the door.
    for k in range(10):
        K.box(f"BLD_barbershop_pole{k}", (0.8, 0.8, 0.5), (3.9, 4.1, 2.0 + k * 0.5),
              P["vern_trim"] if k % 2 else P["white"], rot=(0, 0, math.radians(k * 12)), bevel=0.02)
    K.box("BLD_barbershop_pole_cap", (1.0, 1.0, 0.4), (3.9, 4.1, 7.2), "#8E949C")
    K.kit_building({"id": "barb_nb_l", "footprint": (12, 10), "storeys": 2, "wall": P["house_cream"],
                    "roof": "flat", "roof_color": "#3B5B8C", "door": "plain"}, origin=(-16, 9, 0))
    K.kit_building({"id": "barb_nb_r", "footprint": (12, 10), "storeys": 1, "wall": P["house_mint"],
                    "roof": "flat", "roof_color": "#C4473A", "door": "shop", "awning": "#3FA34D", "sign": True},
                   origin=(16, 9, 0))
    K.kit_lamp_post("barb_lamp", (-9, -3, 0))
    K.town_backdrop("barbershop", y_from=22, y_to=150, x_half=80, seed=21)
    return {"wide": ((0, -20, 7), (0, 5, 4), 24), "medium": ((0, -9.5, 3.0), (0, 2, 2.6), 30)}


def _rocker(origin, cushion="#E85D9A", wood=None):
    """Rocking chair mold: two curved runners, four legs, a seat with an accent cushion, a spindle back
    with a top rail, and armrests. Chunky (goopie rulebook: min detail 0.15)."""
    wood = wood or P["wood"]
    x, y, z = origin
    for k, sx in enumerate((-0.85, 0.85)):
        for j in range(7):  # the runner: short slats along an arc, ends curling up
            t_ = (j - 3) / 3.0
            ang = t_ * 0.5
            K.mbox(f"PRP_rocker_runner{k}_{j}", (0.22, 0.5, 0.2),
                   (x + sx, y + math.sin(ang) * 1.5, z + 0.12 + (1 - math.cos(ang)) * 1.5),
                   P["wood"] if wood is None else wood, rot=(ang, 0, 0))
        for fy in (-0.6, 0.6):
            K.mbox(f"PRP_rocker_leg{k}_{int(fy * 10)}", (0.2, 0.2, 0.6), (x + sx, y + fy, z + 0.45), wood)
        K.mbox(f"PRP_rocker_arm{k}", (0.24, 1.7, 0.18), (x + sx, y - 0.05, z + 1.6), wood)
        K.mbox(f"PRP_rocker_armpost{k}", (0.18, 0.18, 0.7), (x + sx, y - 0.75, z + 1.2), wood)
    K.mbox("PRP_rocker_seat", (1.9, 1.7, 0.2), (x, y, z + 0.78), wood)
    K.mbox("PRP_rocker_cushion", (1.6, 1.4, 0.12), (x, y - 0.05, z + 0.94), cushion)
    for j, sx in enumerate((-0.6, -0.2, 0.2, 0.6)):
        K.mbox(f"PRP_rocker_backspindle{j}", (0.16, 0.16, 1.9), (x + sx, y + 0.82, z + 1.85), wood)
    K.mbox("PRP_rocker_backpost_l", (0.22, 0.22, 2.4), (x - 0.88, y + 0.82, z + 1.9), wood)
    K.mbox("PRP_rocker_backpost_r", (0.22, 0.22, 2.4), (x + 0.88, y + 0.82, z + 1.9), wood)
    K.mbox("PRP_rocker_backtop", (2.1, 0.3, 0.3), (x, y + 0.82, z + 3.05), wood)


def build_opal_porch():
    K.box("SET_opal_ground", (80, 40, 0.1), (0, 0, -0.06), P["grass"], bevel=0)
    K.kit_sidewalk("opal", (80, 4), (0, -9, 0))
    K.kit_road("opal", 80, 10, (0, -16, 0), along="x")
    K.box("STR_opal_path", (3, 8, 0.1), (0, -3, 0.05), P["sidewalk"], bevel=0)
    K.kit_building({"id": "opal_house", "footprint": (16, 10), "storeys": 1, "wall": P["opal_house"],
                    "roof": "gable", "roof_color": "#3B7F94", "door": "plain", "door_color": "#8B5A3C",
                    "window_xs": [-5, 5.6], "shutters": "#7E5BC4", "flower_boxes": True, "chimney": True},
                   origin=(0, 8, 0))
    K.kit_porch("opal", 15, 5, (0, 0.6, 0), roof_color="#3B7F94")
    # The rocking chair: between the right window and the porch corner, against plain siding.
    _rocker((2.9, 0.9, 0.9), cushion="#E85D9A")
    K.kit_fence("opal_l", 13, (-8.5, -7, 0))
    K.kit_fence("opal_r", 13, (8.5, -7, 0))
    K.kit_flower_bed("opal", (-4.5, -1.5, 0))
    K.kit_building({"id": "opal_nb", "footprint": (14, 10), "storeys": 1, "wall": P["narrator_house"],
                    "roof": "gable", "roof_color": P["narrator_roof"], "shutters": "#5A5F66"}, origin=(-20, 8, 0))
    K.kit_building({"id": "opal_nb2", "footprint": (14, 10), "storeys": 1, "wall": P["house_cream"],
                    "roof": "gable", "roof_color": "#E0763A", "flower_boxes": True}, origin=(21, 8, 0))
    K.kit_tree("opal_tree", 1.3, (12, 1, 0))
    K.kit_tree("opal_tree2", 1.1, (-11, 1, 0))
    K.kit_mailbox("opal", (-3, -6.4, 0), "#7E5BC4")
    K.kit_flower_bed("opal_r", (4.5, -1.5, 0))
    K.kit_lamp_post("opal_lamp", (-10, -10.2, 0))
    K.kit_lamp_post("opal_lamp2", (14, -10.2, 0))
    K.kit_bench("opal_bench", (8, -9.6, 0), rot_z=180)
    K.kit_hedge("opal_hedge", 6, (-19, -7, 0))
    K.town_backdrop("opal_porch", y_from=22, y_to=150, x_half=80, seed=31)
    return {"wide": ((4, -18, 6), (0, 3, 3), 24), "medium": ((1.5, -9.5, 3.4), (0, 1.0, 3.0), 30)}


def build_narrator_house():
    K.box("SET_narrator_ground", (80, 40, 0.1), (0, 0, -0.06), P["grass"], bevel=0)
    K.kit_sidewalk("narrator", (80, 4), (0, -9, 0))
    K.kit_road("narrator", 80, 10, (0, -16, 0), along="x")
    K.box("STR_narrator_path", (3, 8, 0.1), (-4, -3, 0.05), P["sidewalk"], bevel=0)
    # The only grey house in town, black roof.
    K.kit_building({"id": "narrator_house", "footprint": (16, 10), "storeys": 1, "wall": P["narrator_house"],
                    "roof": "gable", "roof_color": P["narrator_roof"], "door": "plain", "door_x": -4,
                    "door_color": "#5A5F66", "window_xs": [-4, 4]}, origin=(0, 8, 0))
    # Dice's doghouse, bowl, and a plain black mailbox with nothing on it.
    K.box("PRP_doghouse_body", (3.0, 3.0, 2.6), (5.5, 1.5, 1.3), P["doghouse"])
    K.wedge("PRP_doghouse_roof", 3.6, 3.6, 1.4, (5.5, 1.5, 2.6), "#C4473A", rot=(0, 0, math.radians(90)))
    K.box("PRP_doghouse_door", (1.2, 0.1, 1.5), (5.5, -0.02, 0.8), "#26282E", bevel=0)
    K.cyl("PRP_dog_bowl", 0.5, 0.3, (3.6, -0.8, 0.15), P["bowl"])
    K.kit_mailbox("narrator", (-8, -6.5, 0), "#26282E")
    K.kit_fence("narrator_l", 10, (-14, -7, 0))
    K.kit_building({"id": "nh_opal", "footprint": (14, 10), "storeys": 1, "wall": P["opal_house"],
                    "roof": "gable", "roof_color": "#3B5B8C"}, origin=(20, 8, 0))
    K.kit_building({"id": "nh_willa", "footprint": (14, 10), "storeys": 1, "wall": P["willa_house"],
                    "roof": "gable", "roof_color": "#C4473A"}, origin=(-20, 8, 0))
    K.town_backdrop("narrator_house", y_from=22, y_to=150, x_half=80, seed=41)
    return {"wide": ((2, -18, 6), (0, 3, 3), 24), "medium": ((0, -10, 3.0), (0, 1.0, 2.6), 30)}


def build_townhall_clock():
    K.box("BLD_clock_tower", (16, 6, 30), (0, 3.2, 10), P["townhall_wall"])
    K.box("BLD_clock_trim", (16.6, 6.6, 0.8), (0, 3.2, 24.6), P["townhall_roof"])
    K.wedge("BLD_clock_spire", 17, 7, 6, (0, 3.2, 25), P["townhall_roof"], rot=(0, 0, 0))
    K.cyl("PRP_clock_face", 5.0, 0.4, (0, 0.0, 14.0), P["clock_face"], rot=(math.radians(90), 0, 0), segments=48)
    C.make_torus("PRP_clock_rim", 5.0, 0.3, (0, -0.15, 14.0), K.mat(P["townhall_roof"]), K._c(),
                 rotation=(math.radians(90), 0, 0))
    # Hands as separate objects (animatable), pivot at the center. NO numerals, only 12 blank ticks.
    for k in range(12):
        a = 2 * math.pi * k / 12
        K.box(f"PRP_clock_tick{k}", (0.3, 0.1, 0.8 if k % 3 == 0 else 0.5),
              (4.1 * math.sin(a), -0.25, 14.0 + 4.1 * math.cos(a)), P["ink"], rot=(0, a, 0), bevel=0.02)
    for name, length, width, angle in (("hour", 2.6, 0.45, -90.0), ("minute", 3.8, 0.3, 0.0)):
        hand = K.box(f"CLOCK_{name}_mesh", (width, 0.12, length), (0, 0, length / 2 - 0.3), P["ink"], bevel=0.03)
        pivot = bpy.data.objects.new(f"CLOCK_{name}", None)
        pivot.location = (0, -0.35 - (0.05 if name == "minute" else 0), 14.0)
        K._c().objects.link(pivot)
        hand.parent = pivot
        pivot.rotation_euler = (0, math.radians(angle), 0)  # hour at 9, minute at 12
    K.cyl("PRP_clock_pin", 0.35, 0.3, (0, -0.5, 14.0), P["ink"], rot=(math.radians(90), 0, 0), segments=16)
    K.box("SET_clock_ground", (60, 40, 0.1), (0, 0, -4.06), P["sidewalk"], bevel=0)
    K.town_backdrop("townhall_clock", y_from=30, y_to=150, x_half=80, seed=51)
    nine = PLATE_CAMERAS["clock_nine"]
    return {"wide": ((0, -20, 10), (0, 0, 13), 24), "medium": (nine["loc"], nine["target"], 35)}


# ---------------------------------------------------------------- Dec 4 molds for the four Paste 4 sets
# Rebuilt at town scale with the Drizzle-style kit (Set-Mold-Library.md). Marks stay at the origin so every
# plate camera and stage rule keeps working; the slab top is SLAB_Z.

SLAB_Z = 0.28


def _shop(id_, x, wall, trim, awning=None, storeys=2, roof="flat", roof_color="#C4473A", y=25.0, w=14):
    return K.kit_building({"id": id_, "footprint": (w, 10), "storeys": storeys, "wall": wall, "trim": trim,
                           "roof": roof, "roof_color": roof_color, "door": "shop", "awning": awning, "sign": True,
                           "window_xs": [-w * 0.28, w * 0.28], "door_x": 0.0, "ground_windows": False},
                          origin=(x, y, 0)) + K.kit_storefront(f"{id_}_sf", w * 0.32, (x - w * 0.3, y - 5.05, 0)) + \
        K.kit_storefront(f"{id_}_sf2", w * 0.32, (x + w * 0.3, y - 5.05, 0), goods=("cake",))


def build_corner():
    """The Corner (Main & 1st): wide slab sidewalk, Main St behind with a crosswalk whose paint stops halfway at a
    hedge, a traffic light, shops across the street, 1st Ave running off to the town hall."""
    K.box("SET_corner_ground", (160, 120, 0.1), (0, 30, -0.06), P["grass"], bevel=0)
    K.kit_sidewalk("corner_main", (90, 10), (0, 0.5, 0))
    K.kit_road("corner_main", 90, 10, (0, 10.5, 0), along="x")
    K.kit_sidewalk("corner_far", (90, 5), (0, 18, 0))
    K.kit_road("corner_1st", 70, 10, (24, 55.5, 0), along="y")
    # The crosswalk paint stops halfway, at a hedge in the middle of the road.
    for i in range(3):
        K.box(f"STR_corner_stripe{i}", (3.4, 0.8, 0.04), (-6, 6.6 + i * 1.4, 0.03), P["white"], bevel=0.01)
    K.kit_hedge("corner_median", 4, (-6, 11, 0), rot_z=90)
    K.kit_traffic_light("corner", (4.5, 4.8, SLAB_Z))
    _shop("corner_shop_a", -30, "#C9B8A3", "#FFFFFF", "#3B7F94")
    _shop("corner_shop_b", -13, "#A9B7C6", "#FFFFFF", "#E8433F", storeys=3)
    K.kit_building({"id": "corner_house_c", "footprint": (12, 10), "storeys": 2, "wall": "#D8C8A8",
                    "roof": "gable", "roof_color": "#E0763A", "shutters": "#3B7F94", "flower_boxes": True},
                   origin=(4, 25, 0))
    _shop("corner_shop_d", 40, "#B9A6B8", "#FFFFFF", "#F5C542")
    for k, x in enumerate((-22, -8, 12, 30)):
        K.kit_lamp_post(f"corner_lamp{k}", (x, 4.8, SLAB_Z))
    for k, x in enumerate((-36, -20, -2, 34)):
        K.kit_tree(f"corner_far_tree{k}", 0.8, (x, 18.5, SLAB_Z))
    K.kit_bench("corner_bench", (-15, 3.5, SLAB_Z))
    K.kit_trash_can("corner_can", (-11.5, 3.6, SLAB_Z))
    K.kit_hydrant("corner_hydrant", (8, 4.5, SLAB_Z))
    K.kit_mailbox("corner_mail", (-25, 4.4, SLAB_Z), "#3B6FD8")
    K.kit_planter_tree("corner_pl1", (14, -3.0, SLAB_Z))
    K.kit_planter_tree("corner_pl2", (-18, -3.0, SLAB_Z))
    K.kit_bike("corner_bike", (20, 2.5, SLAB_Z), "#E8433F", rot_z=80)
    K.kit_car("corner_car1", (-28, 8.2, 0), "#E85D75", rot_z=90)
    K.kit_car("corner_car2", (30, 12.8, 0), "#F5C542", rot_z=-90)
    K.kit_car("corner_car3", (16, 8.2, 0), "#7EC8F2", rot_z=90)
    _townhall((24, 104, 0), scale=0.6)
    K.town_backdrop("corner", y_from=36, y_to=170, x_half=90, seed=13, street_x=24,
                    clear=[(10, 40, 90, 120)])
    return {"wide": ((0, -22, 8), (0, 8, 3), 24), "medium": ((0, -12, 3.2), (0, 0, 2.8), 30)}


def build_bakery():
    """Crumb & Sons (mold BAKERY_SHOP, exterior): two-storey shop with a striped awning, blank sign, display
    windows full of bread and cakes, a delivery cart, bistro table, A-frame board, planters."""
    K.box("SET_bakery_ground", (160, 120, 0.1), (0, 30, -0.06), P["grass"], bevel=0)
    K.kit_sidewalk("bakery", (90, 14), (0, -2.5, 0))
    K.kit_road("bakery", 90, 10, (0, -14.5, 0), along="x")
    K.kit_building({"id": "bakery", "footprint": (18, 10), "storeys": 2, "wall": P["bakery_wall"],
                    "trim": "#FFFFFF", "roof": "gable", "roof_color": "#E0763A", "door": "shop", "door_x": 5.0,
                    "door_color": P["bakery_trim"], "awning": P["bakery_trim"], "sign": True,
                    "window_xs": [-5, 5], "ground_windows": False, "flower_boxes": True, "chimney": True},
                   origin=(0, 9.6, 0))
    K.kit_storefront("bakery_display", 7.0, (-3.2, 4.55, 0))
    _shop("bakery_nb_l", -19, "#A7D8F0", "#FFFFFF", "#3B7F94", y=9.6)
    _shop("bakery_nb_r", 19, "#C9B6F2", "#FFFFFF", "#F5C542", y=9.6, storeys=1, roof="gable", roof_color="#3B7F94")
    # The delivery cart, parked at an angle beside the front.
    cart = [K.mbox("PRP_cart_body", (1.8, 1.2, 1.0), (0, 0, 0.9), "#B07D4F"),
            K.soft(K.cyl("PRP_cart_wheel0", 0.45, 0.18, (-0.95, 0, 0.45), "#33333A", rot=(0, math.radians(90), 0))),
            K.soft(K.cyl("PRP_cart_wheel1", 0.45, 0.18, (0.95, 0, 0.45), "#33333A", rot=(0, math.radians(90), 0))),
            K.mbox("PRP_cart_handle", (1.6, 0.12, 0.12), (0, 1.1, 1.6), "#33333A", bevel=0.03)]
    for k in range(4):
        cart.append(C.make_sphere(f"PRP_cart_loaf{k}", (0.7, 0.4, 0.35), (-0.5 + (k % 2) * 0.9, -0.2 + (k // 2) * 0.4,
                                                                          1.55), K.mat("#D9A05B"), K._coll))
    pivot = bpy.data.objects.new("bakery_cart", None)
    K._coll.objects.link(pivot)
    for obj in cart:
        obj.parent = pivot
    pivot.location = (7.6, 1.6, SLAB_Z)
    pivot.rotation_euler = (0, 0, math.radians(28))
    K.kit_bistro_set("bakery_bistro", (-8.5, 1.5, SLAB_Z))
    K.kit_aframe_sign("bakery_board", (2.8, 2.6, SLAB_Z))
    K.kit_planter_tree("bakery_pl1", (-12.5, 3.2, SLAB_Z), 0.5)
    K.kit_planter_tree("bakery_pl2", (12.0, 3.2, SLAB_Z), 0.5)
    K.kit_flower_bed("bakery_fb", (-3.2, 3.4, SLAB_Z), w=6.0)
    for k, x in enumerate((-22, 22)):
        K.kit_lamp_post(f"bakery_lamp{k}", (x, -8.0, SLAB_Z))
    K.kit_bench("bakery_bench", (-16, -6.5, SLAB_Z), rot_z=180)
    K.kit_trash_can("bakery_can", (16, -7.5, SLAB_Z))
    K.kit_bike("bakery_bike", (-27, 2.8, SLAB_Z), "#3FA34D", rot_z=80)
    K.kit_car("bakery_car", (-10, -12.2, 0), "#3B6FD8", rot_z=90)
    K.town_backdrop("bakery", y_from=22, y_to=160, x_half=90, seed=17)
    return {"wide": ((0, -20, 6), (0, 4, 3.2), 24), "medium": ((0, -12, 3.0), (0, 0, 2.8), 30)}


def build_green():
    """Cuberton Green (mold PARK): grass, a path, the small pond with a stone rim and lily pads, the bench, blob
    trees, flower beds, lamps, a picnic table, hedges, mountains behind (stage_shot)."""
    K.box("SET_green_ground", (160, 140, 0.1), (0, 40, -0.06), P["grass"], bevel=0)
    K.box("STR_green_path", (3.0, 60, 0.08), (0, 12, 0.04), "#E6D3A3", bevel=0.02)
    K.box("STR_green_path_cross", (50, 3.0, 0.08), (0, 14, 0.04), "#E6D3A3", bevel=0.02)
    # The pond (small and round, as the bible says) with a stone rim and lily pads.
    K.soft(K.cyl("STR_green_pond", 1.8, 0.06, (3.6, 2.4, 0.04), P["water"], segments=32))
    rnd = K._rnd("green_pond")
    for k in range(14):
        a = k * 2 * math.pi / 14
        K.blob(f"STR_green_pond_stone{k}", rnd.uniform(0.32, 0.42),
               (3.6 + math.cos(a) * 2.0, 2.4 + math.sin(a) * 2.0, 0.12), rnd.choice(("#C9CDD2", "#B7BCC3", "#D5D8DC")),
               squash=0.6)
    for k, (dx, dy) in enumerate(((-0.6, 0.4), (0.7, -0.3), (0.2, 0.9))):
        K.soft(K.cyl(f"STR_green_lily{k}", 0.3, 0.04, (3.6 + dx, 2.4 + dy, 0.09), "#3FA34D", segments=16))
    K.blob("STR_green_lily_flower", 0.12, (4.3, 2.1, 0.18), "#FFD3E0")
    K.kit_bench("green_bench", (-4.2, 3.7, 0))
    K.kit_trash_can("green_can", (-6.6, 3.8, 0))
    for k, (x, y, sz) in enumerate(((9, 9, 1.2), (-10, 10, 1.4), (14, 18, 1.1), (-16, 22, 1.3), (7, 28, 1.5),
                                    (-6, 30, 1.2), (18, 32, 1.3), (-20, 8, 1.0))):
        K.kit_tree(f"green_tree{k}", sz, (x, y, 0), kind="pine" if k % 4 == 3 else "round")
    for k, (x, y) in enumerate(((-3.5, 9.5), (5.5, 11.5), (-9, 15.8))):
        K.kit_flower_bed(f"green_fb{k}", (x, y, 0), w=3.5)
    for k, (x, y) in enumerate(((-9, -7), (2.6, 20), (-2.6, 34))):
        K.kit_lamp_post(f"green_lamp{k}", (x, y, 0))
    # Picnic table.
    K.mbox("PRP_green_picnic_top", (4.0, 1.6, 0.25), (11, 5, 1.9), P["wood"])
    for k, dy in enumerate((-1.2, 1.2)):
        K.mbox(f"PRP_green_picnic_bench{k}", (4.0, 0.6, 0.2), (11, 5 + dy, 1.2), P["wood"])
    for k, dx in enumerate((-1.6, 1.6)):
        K.mbox(f"PRP_green_picnic_leg{k}", (0.25, 2.8, 1.8), (11 + dx, 5, 0.9), P["wood"])
    K.kit_hedge("green_hedge_l", 10, (-22, 18, 0), rot_z=90)
    K.kit_hedge("green_hedge_r", 10, (24, 18, 0), rot_z=90)
    K.kit_fence("green_fence", 24, (0, 40, 0))
    K.town_backdrop("green", y_from=44, y_to=170, x_half=90, seed=23)
    return {"wide": ((0, -16, 6), (0, 4, 1.5), 24), "medium": ((0, -12, 2.8), (0, 0, 2.4), 30)}


def build_townhall():
    """Town Hall front (mold TOWN_HALL): the five wide steps (left of center) up to the platform and podium, the
    raised base on the right with the dark recess and the locked green door, the columned hall and clock tower
    behind, a checker-paved plaza with planters, flags, a fountain and lamps."""
    K.box("SET_townhall_ground", (160, 140, 0.1), (0, 40, -0.06), P["grass"], bevel=0)
    K.grid_slabs("STR_townhall_plaza", (56, 20), (0, -3, 0), 2.4, "#E9E2D3")
    K.grid_slabs("STR_townhall_plaza_inlay", (16, 6), (-14, -6, 0.02), 2.0, "#C9B8A3")
    K.grid_slabs("STR_townhall_plaza_inlay2", (16, 6), (16, -6, 0.02), 2.0, "#C9B8A3")
    step_h, depth = 0.45, 1.0
    for i in range(5):
        top = (i + 1) * step_h
        K.mbox(f"BLD_townhall_steps{i}", (8.0, 6 - i * depth, top), (-2.5, 3.0 + i * depth + (6 - i * depth) / 2.0,
                                                                   top / 2.0), "#D9D4CC", bevel=0.05)
    platform_top = 5 * step_h
    K.mbox("BLD_townhall_platform", (16.0, 5.0, platform_top), (0, 10.5, platform_top / 2.0), "#D9D4CC")
    K.mbox("PRP_townhall_podium", (1.4, 0.9, 1.3), (0, 9.4, platform_top + 0.65), "#7A4A21")
    K.mbox("BLD_townhall_base", (4.5, 7.0, platform_top), (3.75, 6.5, platform_top / 2.0), "#C9C3B8")
    K.box("BLD_townhall_recess", (1.5, 0.3, 1.95), (3.75, 2.92, 0.98), "#1E2024", bevel=0)
    K.mbox("BLD_townhall_green_door", (1.25, 0.1, 1.75), (3.75, 2.82, 0.9), "#2E9E5B", bevel=0.02)
    K.box("PRP_townhall_lock", (0.16, 0.08, 0.2), (3.35, 2.74, 0.9), "#F5C542", bevel=0.01)
    _townhall((0, 23, platform_top - 0.2))
    for k, x in enumerate((-9, 9)):
        K.kit_flagpole(f"townhall_flag{k}", (x, 8.5, platform_top), ("#3B6FD8", "#E8433F")[k])
    K.kit_fountain("townhall", (-17, -4, SLAB_Z))
    for k, x in enumerate((-24, -10, 10, 24)):
        K.kit_lamp_post(f"townhall_lamp{k}", (x, -11, SLAB_Z))
    for k, x in enumerate((-12, 12, 20)):
        K.kit_planter_tree(f"townhall_pl{k}", (x, 2.5, SLAB_Z), 0.55)
    K.kit_bench("townhall_bench", (17, -2, SLAB_Z), rot_z=-90)
    K.kit_flower_bed("townhall_fb", (8.5, 2.6, SLAB_Z), w=3.0)
    K.kit_road("townhall", 90, 10, (0, -18, 0), along="x")
    K.town_backdrop("townhall", y_from=40, y_to=170, x_half=90, seed=29, clear=[(-20, 20, 30, 60)])
    return {"wide": ((0, -18, 6.5), (0, 6, 2.6), 24), "medium": ((0, -12, 3.0), (0, 0, 2.6), 30)}


def _swing_set(x, y):
    red, yel = "#E8433F", "#FFD84D"
    for k, sx in enumerate((-4.5, 4.5)):
        for j, d in enumerate((-1, 1)):
            K.mbox(f"PRP_play_swing_leg{k}{j}", (0.35, 0.35, 7.6), (x + sx, y + d * 1.3, 3.6), red,
                   rot=(math.radians(d * -10), 0, 0))
    K.soft(K.cyl("PRP_play_swing_beam", 0.28, 9.6, (x, y, 7.3), yel, rot=(0, math.radians(90), 0), segments=16))
    for k, sx in enumerate((-2.0, 2.0)):
        for j, cx in enumerate((-0.6, 0.6)):
            K.box(f"PRP_play_swing_chain{k}{j}", (0.06, 0.06, 5.0), (x + sx + cx, y, 4.8), "#8E949C", bevel=0)
        K.mbox(f"PRP_play_swing_seat{k}", (1.6, 0.7, 0.18), (x + sx, y, 2.25), ("#3B6FD8", "#3FA34D")[k], bevel=0.06)


def _slide_tower(x, y):
    blue, yel, red = "#3B6FD8", "#FFD84D", "#E8433F"
    for k, (dx, dy) in enumerate(((-1.6, -1.6), (1.6, -1.6), (-1.6, 1.6), (1.6, 1.6))):
        K.mbox(f"PRP_play_tower_post{k}", (0.4, 0.4, 8.0), (x + dx, y + dy, 4.0), blue)
    K.mbox("PRP_play_tower_deck", (3.8, 3.8, 0.35), (x, y, 4.0), yel)
    for k in range(2):
        K.mbox(f"PRP_play_tower_rail{k}", (3.6, 0.2, 0.25), (x, y + (k * 2 - 1) * 1.6, 5.2), red, bevel=0.05)
    K.wedge("PRP_play_tower_roof", 4.6, 4.6, 1.8, (x, y, 8.0), red)
    for k in range(6):  # ladder on the right side
        K.mbox(f"PRP_play_tower_rung{k}", (0.2, 1.4, 0.18), (x + 2.6, y, 0.6 + k * 0.62), yel, bevel=0.04)
    for k, dy in enumerate((-0.75, 0.75)):
        K.mbox(f"PRP_play_tower_ladder{k}", (0.22, 0.2, 4.2), (x + 2.6, y + dy, 2.1), blue, bevel=0.05)
    ang = math.radians(32)
    L = 6.5
    cx, cz = x - 1.9 - math.cos(ang) * L / 2, 4.0 - math.sin(ang) * L / 2 + 0.2
    K.mbox("PRP_play_slide_chute", (L, 1.6, 0.2), (cx, y, cz), yel, rot=(0, -ang, 0), bevel=0.06)
    for k, dy in enumerate((-0.85, 0.85)):
        K.mbox(f"PRP_play_slide_side{k}", (L, 0.18, 0.55), (cx, y + dy, cz + 0.25), red, rot=(0, -ang, 0), bevel=0.05)
    K.mbox("PRP_play_slide_foot", (1.2, 1.6, 0.25), (x - 1.9 - math.cos(ang) * L - 0.5, y, 0.35), yel, bevel=0.06)


def build_playground():
    """Cuberton Playground (mold PLAYGROUND, Aidan Dec 4): a park corner with a slide tower, swings, a seesaw, a
    merry-go-round, a sandbox, a soft play mat, benches, a picnic table, lamps, trees and a low fence."""
    K.box("SET_playground_ground", (160, 140, 0.1), (0, 40, -0.06), P["grass"], bevel=0)
    K.box("STR_playground_path", (60, 3.2, 0.08), (0, 1, 0.04), "#E6D3A3", bevel=0.02)
    K.box("STR_playground_path_in", (3.2, 6, 0.08), (2, 5, 0.04), "#E6D3A3", bevel=0.02)
    K.grid_slabs("PRP_playground_mat", (30, 14), (0, 15, 0), 2.0, "#E8826B", gap=0.05, height=0.12, bevel=0.03)
    _slide_tower(-6, 15)
    _swing_set(8, 16)
    # Seesaw
    K.mbox("PRP_play_seesaw_pivot", (0.8, 0.8, 1.0), (-11, 9.5, 0.6), "#3B6FD8")
    K.mbox("PRP_play_seesaw_plank", (7.0, 0.7, 0.2), (-11, 9.5, 1.2), "#FFD84D", rot=(0, math.radians(10), 0))
    for k, dx in enumerate((-3.1, 3.1)):
        K.mbox(f"PRP_play_seesaw_handle{k}", (0.15, 0.6, 0.7), (-11 + dx, 9.5, 1.6 + (0.55 if k == 0 else -0.55)),
               "#E8433F", bevel=0.04)
    # Merry-go-round
    K.soft(K.cyl("PRP_play_merry_base", 2.6, 0.4, (11, 9, 0.5), "#3FA34D", segments=32))
    K.soft(K.cyl("PRP_play_merry_post", 0.25, 2.0, (11, 9, 1.5), "#E6E2D8", segments=12))
    for k in range(4):
        a = k * math.pi / 2
        K.mbox(f"PRP_play_merry_bar{k}", (2.2, 0.15, 0.15), (11 + math.cos(a) * 1.1, 9 + math.sin(a) * 1.1, 2.0),
               "#FFD84D", rot=(0, 0, a), bevel=0.04)
    # Sandbox with a bucket and a shovel
    for k, (sx, sy, px, py) in enumerate(((6, 0.5, 0, -2.75), (6, 0.5, 0, 2.75), (0.5, 6, -2.75, 0), (0.5, 6, 2.75, 0))):
        K.mbox(f"PRP_play_sandbox{k}", (sx, sy, 0.6), (-17 + px, 18 + py, 0.3), P["wood"])
    K.box("PRP_play_sand", (5.5, 5.5, 0.3), (-17, 18, 0.2), "#EAD3A0", bevel=0)
    K.soft(K.cyl("PRP_play_bucket", 0.4, 0.6, (-16.2, 17.4, 0.6), "#E8433F", segments=16))
    K.blob("PRP_play_sandcastle", 0.6, (-17.8, 18.6, 0.45), "#E0C48A", squash=0.8)
    for k, x in enumerate((-8, 6)):
        K.kit_bench(f"playground_bench{k}", (x, 4.2, 0), rot_z=180)
    K.kit_trash_can("playground_can", (-3.5, 4.4, 0))
    K.kit_fence("playground_fence_l", 12, (-14, 7.6, 0))
    K.kit_fence("playground_fence_r", 10, (12, 6.6, 0))
    for k, x in enumerate((-20, 0, 20)):
        K.kit_lamp_post(f"playground_lamp{k}", (x, -1.6, 0))
    for k, (x, y, sz) in enumerate(((-22, 12, 1.3), (22, 14, 1.4), (-14, 28, 1.2), (4, 30, 1.5), (18, 28, 1.1),
                                    (-26, 26, 1.0), (26, 4, 1.1))):
        K.kit_tree(f"playground_tree{k}", sz, (x, y, 0), kind="pine" if k % 3 == 2 else "round")
    K.mbox("PRP_playground_picnic_top", (4.0, 1.6, 0.25), (17, 22, 1.9), P["wood"])
    for k, dy in enumerate((-1.2, 1.2)):
        K.mbox(f"PRP_playground_picnic_bench{k}", (4.0, 0.6, 0.2), (17, 22 + dy, 1.2), P["wood"])
    K.town_backdrop("playground", y_from=40, y_to=170, x_half=90, seed=37)
    return {"wide": ((6, -16, 5.5), (0, 10, 3), 24), "medium": ((0, -12, 3.0), (0, 0, 2.8), 30)}


def build_gym():
    """Cuberton Gym (Ep 10, mold GYM): an open-front filming set. Rubber floor tiles, brick back wall with a big
    mirror, windows on the left, a bench press, a dumbbell rack, plate tree, punching bag, kettlebells, a
    treadmill, a water cooler, a red-light sauna corner with a steam puff, and a door that can slam. No logos,
    no words anywhere (posters are blank color blocks)."""
    K.box("SET_gym_ground", (160, 140, 0.1), (0, 40, -0.06), P["grass"], bevel=0)
    K.grid_slabs("STR_gym_floor", (32, 22), (0, 4, 0), 2.0, "#3A3D44", gap=0.06, height=0.12, bevel=0.03)
    K.grid_slabs("STR_gym_mat", (8, 6), (0, 4.5, 0.02), 2.0, "#2B6FB0", gap=0.05, height=0.12, bevel=0.03)
    wall = "#E6E1D6"
    K.mbox("BLD_gym_wall_back", (32, 0.8, 12), (0, 15.4, 6), "#C4473A")  # brick (texture by name)
    K.mbox("BLD_gym_wall_left", (0.8, 22, 12), (-16.4, 4, 6), wall)
    K.mbox("BLD_gym_wall_right", (0.8, 22, 12), (16.4, 4, 6), wall)
    K.mbox("BLD_gym_trim", (33.6, 23.6, 0.5), (0, 4, 12.2), "#FFFFFF")
    K.mbox("BLD_gym_base_back", (32, 1.0, 0.8), (0, 14.9, 0.4), "#26282E")
    # Mirror wall and blank color posters.
    K.box("BLD_gym_mirror_glass", (14, 0.1, 5), (-3, 14.9, 4.2), "#D8EEF8", bevel=0)
    K.mbox("BLD_gym_mirror_frame", (14.6, 0.2, 5.6), (-3, 15.0, 4.2), "#26282E", bevel=0.05)
    for k, (x, c) in enumerate(((7.5, "#F5C542"), (11.5, "#3FA34D"))):
        K.mbox(f"BLD_gym_poster{k}", (2.6, 0.12, 3.6), (x, 14.95, 6.5), c, bevel=0.04)
    for k, y in enumerate((-1, 7)):
        K.kit_window(f"gym_win{k}", "tall", (-15.95, y, 5.5), (3.0, 2.6))
    # Bench press: bench, uprights, bar with plates.
    K.mbox("PRP_gym_bench_pad", (1.3, 4.0, 0.5), (0, 4.6, 1.6), "#1E2024", bevel=0.12)
    K.mbox("PRP_gym_bench_leg0", (0.3, 0.3, 1.4), (0, 3.2, 0.8), "#8E949C")
    K.mbox("PRP_gym_bench_leg1", (0.3, 0.3, 1.4), (0, 6.0, 0.8), "#8E949C")
    for k, x in enumerate((-1.4, 1.4)):
        K.mbox(f"PRP_gym_upright{k}", (0.3, 0.3, 3.6), (x, 6.3, 1.9), "#8E949C")
    K.soft(K.cyl("PRP_gym_bar", 0.09, 6.4, (0, 6.3, 3.6), "#C9CDD2", rot=(0, math.radians(90), 0), segments=12))
    for k, x in enumerate((-2.6, -2.25, 2.25, 2.6)):
        K.soft(K.cyl(f"PRP_gym_plate{k}", 0.9 - (0.2 if abs(x) > 2.4 else 0), 0.28, (x, 6.3, 3.6), "#1E2024",
                     rot=(0, math.radians(90), 0), segments=24))
    # Dumbbell rack along the back wall.
    K.mbox("PRP_gym_rack", (9, 1.4, 0.3), (-8, 12.6, 1.6), "#26282E")
    K.mbox("PRP_gym_rack_leg0", (0.3, 1.2, 1.6), (-12.3, 12.6, 0.8), "#26282E")
    K.mbox("PRP_gym_rack_leg1", (0.3, 1.2, 1.6), (-3.7, 12.6, 0.8), "#26282E")
    for k in range(7):
        x = -11.6 + k * 1.2
        sz = 0.22 + k * 0.03
        K.soft(K.cyl(f"PRP_gym_db_bar{k}", 0.06, 0.9, (x, 12.6, 1.95), "#C9CDD2", rot=(math.radians(90), 0, 0)))
        for j, dy in enumerate((-0.45, 0.45)):
            K.mbox(f"PRP_gym_db{k}_{j}", (sz * 2, 0.3, sz * 2), (x, 12.6 + dy, 1.95), ("#E8433F", "#3B6FD8",
                   "#1E2024")[k % 3], bevel=0.06)
    # Punching bag, kettlebells, treadmill, water cooler.
    K.mbox("PRP_gym_bag_chain", (0.08, 0.08, 2.0), (-11, 4, 10.8), "#8E949C", bevel=0)
    K.soft(K.cyl("PRP_gym_punching_bag", 0.9, 4.0, (-11, 4, 7.6), "#E8433F", segments=24))
    for k, (x, c) in enumerate(((-6, "#F5C542"), (-5, "#3FA34D"), (-4, "#3B6FD8"))):
        K.blob(f"PRP_gym_kettlebell{k}", 0.4, (x, 9.5, 0.5), c)
        C.make_torus(f"PRP_gym_kettle_handle{k}", 0.22, 0.06, (x, 9.5, 0.95), K.mat("#26282E"), K._coll,
                     rotation=(math.radians(90), 0, 0))
    K.mbox("PRP_gym_treadmill_base", (2.2, 5.0, 0.5), (8, 6, 0.4), "#26282E", bevel=0.1)
    K.mbox("PRP_gym_treadmill_belt", (1.8, 4.6, 0.1), (8, 6, 0.68), "#1E2024", bevel=0.03)
    for k, x in enumerate((7.1, 8.9)):
        K.mbox(f"PRP_gym_treadmill_arm{k}", (0.2, 0.2, 3.2), (x, 8.2, 2.0), "#8E949C")
    K.mbox("PRP_gym_treadmill_panel", (2.2, 0.6, 1.0), (8, 8.4, 3.6), "#26282E", bevel=0.08)
    K.mbox("PRP_gym_cooler_base", (1.2, 1.2, 2.6), (14.6, 12.8, 1.3), "#FFFFFF")
    K.soft(K.cyl("PRP_gym_cooler_water", 0.5, 1.4, (14.6, 12.8, 3.3), P["water"], segments=20))
    # Red-light sauna corner: a small booth with a glowing red panel and a steam puff.
    K.mbox("BLD_gym_sauna_wall", (0.4, 5, 7), (10.2, 10.5, 3.5), "#8B5A3C")
    K.mbox("BLD_gym_sauna_roof", (6.0, 5.4, 0.4), (13.2, 10.5, 7.2), "#8B5A3C")
    K.mbox("PRP_gym_redlight_panel", (5.2, 0.3, 5.0), (13.2, 13.0, 3.6), "#FF3B30", emissive=4.0)
    K.mbox("PRP_gym_sauna_bench", (5.0, 1.4, 0.4), (13.2, 11.8, 1.6), "#A9744A")
    for k in range(3):
        K.blob(f"PRP_gym_steam{k}", 0.9 + k * 0.2, (12.4 + k * 0.7, 10.4, 4.5 + k * 0.6), "#F4F1E8")
    # The door that slams (right wall, near the front).
    K.mbox("BLD_gym_door_frame", (0.5, 4.0, 7.2), (16.1, -2, 3.6), "#FFFFFF")
    K.mbox("BLD_gym_door", (0.3, 3.3, 6.6), (15.9, -2, 3.3), "#3B6FD8", bevel=0.05)
    K.blob("BLD_gym_door_knob", 0.18, (15.65, -0.7, 3.2), "#F5C542")
    K.kit_trash_can("gym_can", (-14.5, -4, 0.12))
    K.kit_bench("gym_side_bench", (-13.5, 9.5, 0.12), rot_z=90)
    K.town_backdrop("gym", y_from=24, y_to=160, x_half=90, seed=43)
    return {"wide": ((0, -20, 7), (0, 6, 3), 24), "medium": ((0, -12, 3.2), (0, 2, 2.8), 30)}


BUILDERS = {
    "main_street": build_main_street,
    "town_wide": build_town_wide,
    "barbershop": build_barbershop,
    "opal_porch": build_opal_porch,
    "narrator_house": build_narrator_house,
    "townhall_clock": build_townhall_clock,
    "corner": build_corner,
    "bakery": build_bakery,
    "green": build_green,
    "townhall": build_townhall,
    "playground": build_playground,
    "gym": build_gym,
}
MARK_Z = {"townhall_clock": -4.0, "opal_porch": 1.0, "gym": 0.12, "corner": SLAB_Z, "bakery": SLAB_Z, "townhall": SLAB_Z}


MERGE_SETS = ("town_wide",)  # aerial-only sets: no one stands in them, so their statics can be joined


def merge_static(coll):
    """Join still meshes that share materials and surface into one object each: the aerial had 9,685
    objects and EEVEE paid for every one per frame (about 30 s a frame at 540x960, 17 s after joining).
    The joined object keeps a member's name, so stage_shot.surface_of() still picks the same surface."""
    import collections

    from stage_shot import surface_of

    groups = collections.defaultdict(list)
    for o in coll.all_objects:
        if (o.type != "MESH" or o.animation_data or o.parent or o.children or not o.data.materials
                or o.name.startswith(("MARK", "CAM", "SET_ground"))):
            continue
        key = (tuple(m.name if m else "" for m in o.data.materials), surface_of(o.name), o.users_collection[0].name)
        groups[key].append(o)
    for objs in groups.values():
        if len(objs) < 2:
            continue
        for o in objs:
            if o.data.users > 1:
                o.data = o.data.copy()
        with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs):
            bpy.ops.object.join()


def build_one(set_id: str, spec: dict, out: str, fragments: str):
    C.reset_scene()
    scene = bpy.context.scene
    C.setup_look(scene)
    coll = bpy.data.collections.new(f"SET_{set_id}")
    scene.collection.children.link(coll)
    K.use_collection(coll)
    cams = BUILDERS[set_id]()
    if set_id in MERGE_SETS:
        merge_static(coll)
    if set_id not in ("town_wide", "townhall_clock"):
        # Keep the action area and the camera corridor clear; fill every other bit of open lawn.
        clear = [(-9, 9, -30, 7)]
        locs = [c[0] for c in cams.values()] + [c["loc"] for c in PLATE_CAMERAS.values() if c["set"] == set_id]
        clear += [(lx - 6, lx + 6, ly - 6, ly + 14) for lx, ly, _lz in locs]
        K.fill_open_grass(set_id, keep_clear=clear, seed=len(set_id))
    K.marks(coll, SET_MARKS.get(set_id, [(-1.7, 0.0), (1.7, 0.0), (0.0, 2.2)]), z=MARK_Z.get(set_id, 0.0))
    made = {}
    for name in ("wide", "medium"):
        loc, target, lens = cams[name]
        made[name] = C.make_camera(f"CAM_{name}", loc, target, lens=lens, collection=coll)
    for pid, cam in PLATE_CAMERAS.items():
        if cam["set"] == set_id:
            made[pid] = C.make_camera(f"CAM_{pid}", cam["loc"], cam["target"], lens=cam["lens"], collection=coll)
    files = []
    for name in ("wide", "medium"):
        path = os.path.join(out, "plates", f"{set_id}_{name}.png")
        C.render_still(scene, made[name], path, PLATE_W, PLATE_H)
        files.append(path)
    for pid in [p for p in made if p in PLATE_CAMERAS]:
        path = os.path.join(out, "plates", f"{pid}.png")
        C.render_still(scene, made[pid], path, PLATE_W, PLATE_H)
        files.append(path)
    scene.camera = made["medium"]
    scene.render.resolution_x, scene.render.resolution_y = PLATE_W, PLATE_H
    blend = os.path.join(out, "sets", f"{set_id}.blend")
    C.save_blend(blend)
    files.insert(0, blend)
    palette = sorted({m.name.split("_")[0] for m in bpy.data.materials if m.name.startswith("#")})
    C.write_fragment(fragments, "location", set_id, {"id": set_id, "palette": palette,
                                                    "files": [os.path.relpath(f, out) for f in files]})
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
    for set_id in [x for x in args.only.split(",") if x] or list(BUILDERS):
        build_one(set_id, spec, args.out, args.fragments)


if __name__ == "__main__":
    main()
