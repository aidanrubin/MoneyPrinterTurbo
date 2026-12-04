"""Set dressing at render time (Town-Look-Specs.md section 3: every street shot shows 6+ props). Runs in Blender.

Original low-poly props, placed deterministically per set so the same place looks the same in every shot:
rounded trees, bushes, planters and flower boxes, benches, hydrants, trash cans, mailboxes, cones,
bikes and parked cars. Every spot is checked with a downward ray (only ground or sidewalk, never inside a
building), kept clear of the actors' marks and of the line from the camera to the subject.
"""

import math
import random

import bpy
from mathutils import Vector

import common as C
import kit as K

CAR_COLORS = ("#E8433F", "#3B6FD8", "#FFD84D", "#3FA34D", "#FFFFFF", "#26282E", "#FF8C1A", "#A8E6CF")
FLOWER_COLORS = ("#E8433F", "#FFD84D", "#FFD3E0", "#7C3AED", "#FFFFFF", "#FF8C1A")
LEAF_COLORS = ("#3FA34D", "#4CB050", "#2F8F3E", "#5BBF4A")


def _blob(name, r, loc, hexc, subdiv=3):
    """A rounded low-poly ball (leaves, bushes, flowers): an icosphere, flat shaded for the toy look."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=r, location=loc)
    o = bpy.context.object
    o.name = name
    for c in o.users_collection:
        c.objects.unlink(o)
    K._c().objects.link(o)
    o.data.materials.append(K.mat(hexc))
    for poly in o.data.polygons:  # smooth round blobs (Drizzle look), never faceted
        poly.use_smooth = True
    return o


def tree(n, p, rnd):
    h = rnd.uniform(4.0, 6.5)
    K.cyl(f"DRS_{n}_trunk", 0.35, h, (p.x, p.y, h / 2), "#6B4A2E", segments=10)
    col = rnd.choice(LEAF_COLORS)
    for k in range(rnd.randint(3, 5)):
        off = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.4, 0.8)))
        _blob(f"DRS_{n}_leaves{k}", rnd.uniform(1.3, 2.0), p + Vector((0, 0, h)) + off, col)


def bush(n, p, rnd):
    col = rnd.choice(LEAF_COLORS)
    for k in range(3):
        _blob(f"DRS_{n}_leaves{k}", rnd.uniform(0.6, 0.9), p + Vector((rnd.uniform(-0.6, 0.6), rnd.uniform(-0.4, 0.4), 0.6)),
              col)


def planter(n, p, rnd):
    K.box(f"DRS_{n}_planter_board", (2.4, 1.0, 0.8), (p.x, p.y, 0.4), "#8B5A3C")
    K.box(f"DRS_{n}_soil", (2.2, 0.8, 0.1), (p.x, p.y, 0.82), "#5C3A21", bevel=0)
    for k in range(6):
        x = p.x - 0.9 + k * 0.36
        K.cyl(f"DRS_{n}_stem{k}", 0.04, 0.5, (x, p.y, 1.05), "#3FA34D", segments=6)
        _blob(f"DRS_{n}_flower{k}", 0.13, (x, p.y, 1.3), rnd.choice(FLOWER_COLORS), subdiv=2)


def bench(n, p, rnd, yaw=0.0):
    rot = (0, 0, yaw)
    for k, (dz, dy) in enumerate(((0.9, 0.0), (0.9, 0.35), (1.6, 0.6), (1.95, 0.6))):
        off = Vector((0, dy, 0))
        off.rotate(__import__("mathutils").Euler(rot))
        K.box(f"DRS_{n}_bench_plank{k}", (2.6, 0.3, 0.12), (p.x + off.x, p.y + off.y, dz), "#A86B3C", rot=rot)
    for sx in (-1.1, 1.1):
        off = Vector((sx, 0.2, 0))
        off.rotate(__import__("mathutils").Euler(rot))
        K.box(f"DRS_{n}_bench_leg{sx}", (0.15, 0.8, 0.85), (p.x + off.x, p.y + off.y, 0.42), "#33373D", rot=rot)


def hydrant(n, p, rnd):
    K.cyl(f"DRS_{n}_hydrant", 0.3, 1.1, (p.x, p.y, 0.55), "#E8433F", segments=14)
    _blob(f"DRS_{n}_hydrant_cap", 0.3, (p.x, p.y, 1.1), "#E8433F", subdiv=2)
    K.cyl(f"DRS_{n}_hydrant_nub", 0.14, 0.9, (p.x, p.y, 0.75), "#C4473A", rot=(0, math.pi / 2, 0), segments=10)


def trashcan(n, p, rnd):
    K.cyl(f"DRS_{n}_can", 0.45, 1.3, (p.x, p.y, 0.65), "#3F6F4F", segments=16)
    K.cyl(f"DRS_{n}_can_lid", 0.5, 0.12, (p.x, p.y, 1.35), "#2F5A3F", segments=16)


def mailbox(n, p, rnd):
    K.box(f"DRS_{n}_mail_post", (0.2, 0.2, 1.2), (p.x, p.y, 0.6), "#6B4A2E")
    K.box(f"DRS_{n}_mailbox", (0.6, 1.0, 0.55), (p.x, p.y, 1.45), "#3B6FD8")
    K.box(f"DRS_{n}_mail_flag", (0.05, 0.3, 0.3), (p.x + 0.33, p.y, 1.6), "#E8433F", bevel=0.01)


def cone(n, p, rnd):
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.35, radius2=0.06, depth=0.9, location=(p.x, p.y, 0.5))
    o = bpy.context.object
    o.name = f"DRS_{n}_cone"
    for c in o.users_collection:
        c.objects.unlink(o)
    K._c().objects.link(o)
    o.data.materials.append(K.mat("#FF8C1A"))
    K.box(f"DRS_{n}_cone_base", (0.8, 0.8, 0.08), (p.x, p.y, 0.04), "#FF8C1A", bevel=0.02)
    K.cyl(f"DRS_{n}_cone_band", 0.24, 0.12, (p.x, p.y, 0.55), "#FFFFFF", segments=12)


def bike(n, p, rnd):
    col = rnd.choice(CAR_COLORS)
    for k, dx in enumerate((-0.7, 0.7)):
        K.cyl(f"DRS_{n}_bike_wheel{k}", 0.45, 0.08, (p.x + dx, p.y, 0.45), "#1E2024", rot=(math.pi / 2, 0, 0))
    K.box(f"DRS_{n}_bike_frame", (1.4, 0.08, 0.1), (p.x, p.y, 0.75), col, bevel=0.02)
    K.box(f"DRS_{n}_bike_seat", (0.35, 0.18, 0.08), (p.x - 0.35, p.y, 1.0), "#26282E", bevel=0.02)
    K.box(f"DRS_{n}_bike_bar", (0.08, 0.6, 0.06), (p.x + 0.6, p.y, 1.05), "#33373D", bevel=0.01)


def flowerbed(n, p, rnd):
    K.box(f"DRS_{n}_bed_board", (3.0, 1.2, 0.25), (p.x, p.y, 0.12), "#6B4A2E")
    for k in range(9):
        fx, fy = p.x - 1.2 + (k % 5) * 0.6, p.y - 0.3 + (k // 5) * 0.6
        _blob(f"DRS_{n}_leaves{k}", 0.22, (fx, fy, 0.32), "#3FA34D", subdiv=2)
        _blob(f"DRS_{n}_flower{k}", 0.13, (fx, fy, 0.55), rnd.choice(FLOWER_COLORS), subdiv=2)


def car(n, p, rnd, yaw=0.0):
    col = rnd.choice(CAR_COLORS)
    rot = (0, 0, yaw)
    body = K.box(f"DRS_{n}_car_body", (5.2, 2.4, 1.2), (p.x, p.y, 1.0), col, rot=rot, bevel=0.25)
    cab = K.box(f"DRS_{n}_car_cabin", (2.8, 2.2, 1.0), (p.x, p.y, 2.05), col, rot=rot, bevel=0.25)
    glass = K.box(f"DRS_{n}_car_glass", (2.6, 2.25, 0.7), (p.x, p.y, 2.05), "#8FC9E8", rot=rot, bevel=0.15)
    del body, cab, glass
    import mathutils

    for k, (dx, dy) in enumerate(((-1.7, -1.2), (1.7, -1.2), (-1.7, 1.2), (1.7, 1.2))):
        off = Vector((dx, dy, 0))
        off.rotate(mathutils.Euler(rot))
        K.cyl(f"DRS_{n}_car_wheel{k}", 0.55, 0.4, (p.x + off.x, p.y + off.y, 0.55), "#1E2024",
              rot=(math.pi / 2, 0, yaw))


def _is_green(obj):
    """Only lawns get grass: the hit object's first material is clearly green."""
    m = obj.material_slots[0].material if obj.material_slots else None
    if m is None or not m.use_nodes:
        return False
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b is None:
        return False
    r, g, bl = tuple(b.inputs["Base Color"].default_value)[:3]
    return g > r * 1.25 and g > bl * 1.15


def scatter_grass(coll, cam, look, right, up, vfov, hfov, dg, rnd, n_rays=900):
    """Grass tufts, pebbles and tiny flowers on every visible lawn (shared meshes, so cheap)."""
    tuft_src = None
    pebble_src = None
    flower_srcs = []
    count = 0
    for _ in range(n_rays):
        u = rnd.uniform(-1, 1) * math.tan(hfov / 2) * 1.1
        v = rnd.uniform(-1, 0.2) * math.tan(vfov / 2)
        d = (look + right * u + up * v).normalized()
        hit, loc, nrm, _i, obj, _m = bpy.context.scene.ray_cast(dg, cam, d)
        if not hit or nrm.z < 0.8 or loc.z > 0.6 or (loc - cam).length > 45:
            continue
        if (loc - cam).length < 7:
            continue  # right under the lens a tuft looks huge
        if not _is_green(obj):
            continue
        roll = rnd.random()
        if roll < 0.75:
            if tuft_src is None:
                bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=0.12, radius2=0.0, depth=0.45)
                tuft_src = bpy.context.object.data
                tuft_src.materials.append(K.mat("#4CB050"))
                bpy.data.objects.remove(bpy.context.object)
            for k in range(3):
                o = bpy.data.objects.new("DRS_grass_tuft", tuft_src)
                o.location = loc + Vector((rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15), 0.2))
                o.rotation_euler = (rnd.uniform(-0.4, 0.4), rnd.uniform(-0.4, 0.4), rnd.uniform(0, 3))
                coll.objects.link(o)
        elif roll < 0.93:
            if pebble_src is None:
                bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.18)
                pebble_src = bpy.context.object.data
                pebble_src.materials.append(K.mat("#9AA0A6"))
                bpy.data.objects.remove(bpy.context.object)
            o = bpy.data.objects.new("DRS_pebble", pebble_src)
            o.location = loc + Vector((0, 0, 0.05))
            o.scale = (1.0, 0.8, 0.5)
            coll.objects.link(o)
        else:
            if not flower_srcs:
                for col in FLOWER_COLORS:
                    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.12)
                    me = bpy.context.object.data
                    me.materials.append(K.mat(col))
                    for poly in me.polygons:
                        poly.use_smooth = True
                    flower_srcs.append(me)
                    bpy.data.objects.remove(bpy.context.object)
            o = bpy.data.objects.new("DRS_flower", rnd.choice(flower_srcs))
            o.location = loc + Vector((0, 0, 0.3))
            coll.objects.link(o)
        count += 1
    return count


SIDEWALK_KIT = (tree, planter, bench, hydrant, trashcan, mailbox, bush, bike, cone, flowerbed)
OPEN_KIT = (tree, bush, flowerbed, bench, planter, tree, trashcan, bike, bush, mailbox)


def _ground_at(p, dg, max_top=0.6):
    """True when straight down at p hits ground or sidewalk (not a building, a prop or a fence)."""
    hit, loc, _n, _i, obj, _m = bpy.context.scene.ray_cast(dg, Vector((p.x, p.y, 40.0)), Vector((0, 0, -1)))
    if not hit:
        return True
    return loc.z <= max_top


def _clear_of(p, keep_out, cam_seg, r=2.2):
    for q in keep_out:
        if (Vector((q.x, q.y)) - Vector((p.x, p.y))).length < r + 0.8:
            return False
    a, b = cam_seg
    if (Vector((p.x, p.y)) - a).length < 7.0:  # never a big prop filling the bottom of the frame
        return False
    ab = b - a
    if ab.length > 1e-3:
        t = max(0.0, min(1.0, (Vector((p.x, p.y)) - a).dot(ab) / ab.length_squared))
        if (a + ab * t - Vector((p.x, p.y))).length < r + 0.4:
            return False
    return True


def dress(scene, job, budget=70):
    """Add original street props around the shot. Returns the number placed."""
    coll = bpy.data.collections.new("DRESSING")
    scene.collection.children.link(coll)
    K.use_collection(coll)
    rnd = random.Random(sum(map(ord, job.get("set_id", "set"))))
    dg = bpy.context.evaluated_depsgraph_get()
    marks = [o.matrix_world.translation.copy() for o in bpy.data.objects if o.name.startswith("MARK_")]
    plate = job.get("plate", {})
    cam = Vector(plate.get("loc", (0, -12, 2)))
    tgt = Vector(plate.get("target", (0, 0, 2)))
    cam_seg = (Vector((cam.x, cam.y)), Vector((tgt.x, tgt.y)))
    spots = []
    # 1) along sidewalks: the outer edge (away from the road), every ~4.5 units, nearest the camera first
    for o in [o for o in bpy.data.objects if o.type == "MESH" and "sidewalk" in o.name.lower()]:
        d = o.dimensions
        c = o.matrix_world.translation
        along_y = d.y > d.x
        length = d.y if along_y else d.x
        width = d.x if along_y else d.y
        road = next((r for r in bpy.data.objects if r.type == "MESH" and "road" in r.name.lower()), None)
        rc = road.matrix_world.translation if road else c
        out_sign = (1 if (c.x - rc.x) >= 0 else -1) if along_y else (1 if (c.y - rc.y) >= 0 else -1)
        edge = width / 2 - 0.9
        steps = int(length / 4.5)
        for k in range(steps):
            t = -length / 2 + 2.25 + k * 4.5
            p = Vector((c.x + out_sign * edge, c.y + t, 0)) if along_y else Vector((c.x + t, c.y + out_sign * edge, 0))
            spots.append(("walk", p, rnd.random()))
        # parked cars along the road edge on this side
        if road:
            rd = road.dimensions
            r_along_y = rd.y > rd.x
            r_w = rd.x if r_along_y else rd.y
            for k in range(int(length / 11)):
                t = -length / 2 + 6 + k * 11 + rnd.uniform(-1.5, 1.5)
                if rnd.random() < 0.35:
                    continue
                if r_along_y:
                    p = Vector((rc.x + out_sign * (r_w / 2 - 1.6), c.y + t, 0))
                else:
                    p = Vector((c.x + t, rc.y + out_sign * (r_w / 2 - 1.6), 0))
                spots.append(("car", p, 0.0 if not r_along_y else math.pi / 2))
    # 2) open ground the plate camera can actually see: rays through a grid over the frame
    look = (tgt - cam).normalized()
    right = look.cross(Vector((0, 0, 1)))
    right = right.normalized() if right.length > 1e-3 else Vector((1, 0, 0))
    up = right.cross(look).normalized()
    vfov = 2 * math.atan(18.0 / float(plate.get("lens", 24)))
    hfov = 2 * math.atan(math.tan(vfov / 2) * 9 / 16)
    for gu in range(11):
        for gv in range(9):
            u = (gu / 10 - 0.5) * 2 * math.tan(hfov / 2) * 1.15
            v = (gv / 8 - 0.5) * 2 * math.tan(vfov / 2)
            d = (look + right * u + up * v).normalized()
            hit, loc, nrm, _i, obj, _m = bpy.context.scene.ray_cast(dg, cam, d)
            if hit and loc.z < 0.6 and nrm.z > 0.7 and 4.0 < (loc - cam).length < 60:
                jitter = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), 0))
                spots.append(("open", Vector((loc.x, loc.y, 0)) + jitter, rnd.random()))
    rnd.shuffle(spots)
    tgt2 = Vector((tgt.x, tgt.y))
    # what the camera sees first, then cars, then the sidewalk nearest the subject
    spots.sort(key=lambda s: (0, 0) if s[0] == "open" else
               ((1, 0) if s[0] == "car" else (2, (Vector((s[1].x, s[1].y)) - tgt2).length)))
    placed, used = 0, []
    import os
    if os.environ.get("CUBERTON_CAM_DEBUG"):
        C.log(f"dressing spots: {sum(1 for x in spots if x[0] == 'open')} open, {len(spots)} total")
    for i, (kind, p, extra) in enumerate(spots):
        if placed >= budget:
            break
        if (Vector((p.x, p.y)) - Vector((cam.x, cam.y))).length > 70:
            continue
        r = 3.2 if kind == "car" else 1.2
        if not _clear_of(p, marks, cam_seg, r) or any((p - q).length < r + 1.0 for q in used):
            continue
        if kind == "car":
            # a car needs its whole footprint on the road
            if not all(_ground_at(p + Vector((dx, dy, 0)), dg, 0.3) for dx in (-2.4, 2.4) for dy in (-1.1, 1.1)):
                continue
            car(f"c{i}", p, rnd, yaw=extra)
        else:
            if not all(_ground_at(p + Vector((dx, dy, 0)), dg) for dx in (-0.7, 0, 0.7) for dy in (-0.5, 0.5)):
                continue
            kit = SIDEWALK_KIT if kind == "walk" else OPEN_KIT
            fn = kit[(i + int(extra * 10)) % len(kit)]
            # nothing may cover the subject: in front of it only short props, never in the middle of the frame
            rel = Vector((p.x - cam.x, p.y - cam.y, 0))
            depth = rel.dot(Vector((look.x, look.y, 0)).normalized())
            lateral = abs(rel.dot(Vector((right.x, right.y, 0)).normalized())) / max(depth, 0.1)
            t_depth = (Vector((tgt.x - cam.x, tgt.y - cam.y, 0))).length
            if depth < t_depth + 2 and lateral < 0.3:
                continue
            if fn is tree and depth < max(16.0, t_depth + 4):
                fn = bush if depth < t_depth else tree
                if depth < t_depth and lateral < 0.45:
                    fn = flowerbed
            fn(f"p{i}", p, rnd)
        used.append(p)
        placed += 1
        if os.environ.get("CUBERTON_CAM_DEBUG") and placed <= 6:
            C.log(f"dressing put {kind} at {tuple(round(x, 1) for x in p)}")
    tufts = scatter_grass(coll, cam, look, right, up, vfov, hfov, dg, rnd)
    K.use_collection(None)
    C.log(f"dressing: {placed} props, {tufts} grass bits on {job.get('set_id')}")
    return placed
