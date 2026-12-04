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
    """Town Hall front: cream wall, blue roof, a clock tower (no numerals)."""
    s = scale
    x, y, z = origin
    objs = [K.box("BLD_townhall_far_body", (30 * s, 14 * s, 14 * s), (x, y, 7 * s), P["townhall_wall"]),
            K.box("BLD_townhall_far_roof", (31 * s, 15 * s, 1.2 * s), (x, y, 14.6 * s), P["townhall_roof"]),
            K.box("BLD_townhall_far_tower", (8 * s, 8 * s, 14 * s), (x, y, 21 * s), P["townhall_wall"]),
            K.wedge("BLD_townhall_far_spire", 9 * s, 9 * s, 6 * s, (x, y, 28 * s), P["townhall_roof"]),
            K.cyl("BLD_townhall_far_clock", 2.8 * s, 0.3 * s, (x, y - 4.1 * s, 22 * s), P["clock_face"],
                  rot=(math.radians(90), 0, 0))]
    for i in range(4):
        objs.append(K.cyl(f"BLD_townhall_far_col{i}", 0.7 * s, 10 * s, (x - 9 * s + i * 6 * s, y - 7.5 * s, 5 * s),
                          P["white"], segments=16))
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
    import random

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
                continue
            if (bx, by) == (-1, -1):
                # Front-left block: Opal (lilac), the narrator (grey, black roof), Willa (yellow); Jett behind.
                for j, (wall, roofc) in enumerate(((P["willa_house"], "#C4473A"), (P["narrator_house"], P["narrator_roof"]),
                                                   (P["opal_house"], "#3B5B8C"))):
                    hx = cx - 7.5 + j * 7.5
                    K.box(f"BLD_tw_home{j}", (6, 7, 6), (hx, cy - 5, 3), wall)
                    K.wedge(f"BLD_tw_home{j}_roof", 6.8, 7.8, 3, (hx, cy - 5, 6), roofc)
                K.box("BLD_tw_jett", (6, 7, 6), (cx, cy + 6, 3), P["jett_house"])
                K.wedge("BLD_tw_jett_roof", 6.8, 7.8, 3, (cx, cy + 6, 6), "#C4473A")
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
                K.cyl("SET_tw_park_pond", 6.0, 0.12, (cx, cy, 0.1), P["water"])
                continue
            # Generic blocks: houses with gable roofs, a few shops, trees.
            for q in range(4):
                qx = cx + (-5.5 if q % 2 == 0 else 5.5)
                qy = cy + (-5.5 if q < 2 else 5.5)
                if rnd.random() < 0.2:
                    K.kit_tree(f"tw_t{bx}{by}{q}", 1.2, (qx, qy, 0))
                    continue
                h = rnd.choice((6, 7, 8, 10))
                K.box(f"BLD_tw_h{bx}{by}{q}", (8, 8, h), (qx, qy, h / 2), rnd.choice(K.HOUSE_COLORS))
                K.wedge(f"BLD_tw_h{bx}{by}{q}_roof", 8.8, 8.8, 3.2, (qx, qy, h), rnd.choice(K.ROOF_COLORS))
    # The lake strip with a short pier at the front edge, and the ring of trees.
    K.box("SET_tw_lake", (half * 2 + 120, 30, 0.12), (0, -half - 22, 0.05), P["water"], bevel=0)
    K.box("SET_tw_pier", (4, 14, 0.6), (10, -half - 12, 0.5), P["wood"])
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


def build_opal_porch():
    K.box("SET_opal_ground", (80, 40, 0.1), (0, 0, -0.06), P["grass"], bevel=0)
    K.kit_sidewalk("opal", (80, 4), (0, -9, 0))
    K.kit_road("opal", 80, 10, (0, -16, 0), along="x")
    K.box("STR_opal_path", (3, 8, 0.1), (0, -3, 0.05), P["sidewalk"], bevel=0)
    K.kit_building({"id": "opal_house", "footprint": (16, 10), "storeys": 1, "wall": P["opal_house"],
                    "roof": "gable", "roof_color": "#3B7F94", "door": "plain", "door_color": "#8B5A3C",
                    "window_xs": [-5, 5], "shutters": "#7E5BC4", "flower_boxes": True, "chimney": True},
                   origin=(0, 8, 0))
    K.kit_porch("opal", 15, 5, (0, 0.6, 0), roof_color="#3B7F94")
    # The rocking chair (screen right of the door).
    K.mbox("PRP_rocker_seat", (2.0, 2.0, 0.3), (4.0, 0.6, 2.2), P["wood"])
    K.mbox("PRP_rocker_back", (2.0, 0.3, 2.4), (4.0, 1.5, 3.4), P["wood"])
    for k, x in enumerate((3.1, 4.9)):
        K.mbox(f"PRP_rocker_runner{k}", (0.25, 2.6, 0.25), (x, 0.6, 0.95), P["wood"], rot=(math.radians(8), 0, 0))
        K.mbox(f"PRP_rocker_leg{k}", (0.25, 0.25, 1.2), (x, 0.6, 1.5), P["wood"])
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


BUILDERS = {
    "main_street": build_main_street,
    "town_wide": build_town_wide,
    "barbershop": build_barbershop,
    "opal_porch": build_opal_porch,
    "narrator_house": build_narrator_house,
    "townhall_clock": build_townhall_clock,
}


def build_one(set_id: str, spec: dict, out: str, fragments: str):
    C.reset_scene()
    scene = bpy.context.scene
    C.setup_look(scene)
    coll = bpy.data.collections.new(f"SET_{set_id}")
    scene.collection.children.link(coll)
    K.use_collection(coll)
    cams = BUILDERS[set_id]()
    K.marks(coll, SET_MARKS[set_id], z=0.0 if set_id != "townhall_clock" else -4.0)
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
