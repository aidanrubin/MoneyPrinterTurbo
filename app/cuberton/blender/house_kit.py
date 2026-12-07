"""Joe's house porch and yard kit (Aidan, Dec 7: "Yes, for every episode"). Runs in Blender at stage time.

Part1-Set-Fixes.md items 2, 3 and 3b, built on the narrator_house set as it is on disk (the shared .blend is never
saved): two white porch posts under the eave with short side railings, a second step, a round planter beside the
mat, a white picket fence along the sidewalk with a gate, and a stepping-stone path from the gate to the steps.
Soft lawn clumps replace the spiky grass on this set (dressing.scatter_grass, soft=True). The only front window
sits behind Dice's doghouse, so it gets no window box (the box would sit inside the doghouse roof).

Positions come from the set: door centre x -4.0, step slab x -6.3..-1.7 / y 1.5..2.9 / top 0.35, eave fascia at
y 1.9, sidewalk curb at y -7.22. Every piece is named KIT_* so guards and reviews can find it.
"""

import math
import random

import bpy
from mathutils import Vector

import common as C
import kit as K

WHITE, STEP, STONE = "#FFFFFF", "#C9C3B8", "#B9B2A6"
POT, SOIL = "#C8643B", "#5C3A21"
LEAF = ("#3FA34D", "#4CB050")
FLOWERS = ("#E8433F", "#FFD84D", "#FFD3E0")
STEP_TOP = 0.35
POSTS_X = (-6.15, -1.85)  # left and right of the door; both inside the 28-30 mm mat frame (3b)
POST_Y = 1.85  # under the eave fascia (y 1.9)
FENCE_Y, FENCE_H = -6.85, 1.8  # just inside the sidewalk curb
GATE_X, GATE_W = -4.0, 2.4
PLANTER = (-5.65, 2.62)  # on the step slab, left of the mat, clear of a Guest sitting at x -4.8


def _blob(name, r, loc, hexc):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=r, location=loc)
    o = bpy.context.object
    o.name = name
    for c in o.users_collection:
        c.objects.unlink(o)
    K._c().objects.link(o)
    o.data.materials.append(K.mat(hexc))
    for poly in o.data.polygons:
        poly.use_smooth = True
    return o


def porch():
    for side, x in zip("lr", POSTS_X):
        K.box(f"KIT_porch_post_{side}", (0.3, 0.3, 8.45), (x, POST_Y, STEP_TOP + 8.45 / 2), WHITE)
        K.box(f"KIT_porch_cap_{side}", (0.42, 0.42, 0.16), (x, POST_Y, STEP_TOP + 0.08), WHITE)
        # a side railing (1 tall) from the post back to the wall: top and bottom rail plus balusters
        K.box(f"KIT_porch_rail_{side}", (0.16, 1.0, 0.14), (x, 2.4, STEP_TOP + 1.0), WHITE)
        K.box(f"KIT_porch_railb_{side}", (0.16, 1.0, 0.12), (x, 2.4, STEP_TOP + 0.2), WHITE)
        for k, y in enumerate((2.15, 2.45, 2.75)):
            K.box(f"KIT_porch_baluster_{side}{k}", (0.15, 0.15, 0.8), (x, y, STEP_TOP + 0.6), WHITE)
    K.box("KIT_porch_step2", (2.4, 0.6, 0.18), (-4.0, 1.2, 0.09), STEP)  # the second step


def planter():
    x, y = PLANTER
    K.cyl("KIT_planter_pot", 0.3, 0.55, (x, y, STEP_TOP + 0.275), POT, segments=20)
    K.cyl("KIT_planter_rim", 0.33, 0.1, (x, y, STEP_TOP + 0.55), POT, segments=20)
    K.cyl("KIT_planter_soil", 0.27, 0.04, (x, y, STEP_TOP + 0.58), SOIL, segments=20)
    for k, (dx, dy, r) in enumerate(((0, 0, 0.3), (0.14, 0.05, 0.22), (-0.13, -0.04, 0.22))):
        _blob(f"KIT_planter_leaves{k}", r, (x + dx, y + dy, STEP_TOP + 0.78 + 0.08 * (k == 0)), LEAF[k % 2])
    for k, a in enumerate((0.4, 2.2, 4.1)):
        _blob(f"KIT_planter_flower{k}", 0.08, (x + 0.24 * math.cos(a), y + 0.24 * math.sin(a), STEP_TOP + 0.92),
              FLOWERS[k])


def _picket_mesh():
    """One picket with a pointed top, shared by every fence object (cheap to render)."""
    import bmesh

    bm = bmesh.new()
    w, t, h, tip = 0.22, 0.09, FENCE_H - 0.18, 0.18
    pts = [(-w / 2, 0), (w / 2, 0), (w / 2, h), (0, h + tip), (-w / 2, h)]
    for y in (-t / 2, t / 2):
        for x, z in pts:
            bm.verts.new((x, y, z))
    bm.verts.ensure_lookup_table()
    n = len(pts)
    bm.faces.new([bm.verts[i] for i in range(n)])
    bm.faces.new([bm.verts[n + i] for i in reversed(range(n))])
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new([bm.verts[i], bm.verts[j], bm.verts[n + j], bm.verts[n + i]])
    me = bpy.data.meshes.new("KIT_picket")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(K.mat(WHITE))
    return me


def fence(x0=-40.0, x1=40.0, gap=0.46):
    """A white picket fence along the sidewalk with a closed gate in front of the path."""
    me = _picket_mesh()
    g0, g1 = GATE_X - GATE_W / 2, GATE_X + GATE_W / 2
    n = 0
    x = x0
    while x <= x1:
        if not (g0 - 0.2 < x < g1 + 0.2):
            o = bpy.data.objects.new(f"KIT_fence_picket{n}", me)
            o.location = (x, FENCE_Y, 0.0)
            K._c().objects.link(o)
            n += 1
        x += gap
    for z in (0.45, FENCE_H - 0.55):  # rails behind the pickets, split at the gate
        for k, (a, b) in enumerate(((x0, g0 - 0.25), (g1 + 0.25, x1))):
            K.box(f"KIT_fence_rail{k}_{z:.2f}", (b - a, 0.08, 0.14), ((a + b) / 2, FENCE_Y + 0.09, z), WHITE, bevel=0)
    for side, gx in (("l", g0 - 0.2), ("r", g1 + 0.2)):  # gate posts
        K.box(f"KIT_fence_gatepost_{side}", (0.3, 0.3, FENCE_H + 0.3), (gx, FENCE_Y, (FENCE_H + 0.3) / 2), WHITE)
    gx = g0 + 0.15
    k = 0
    while gx < g1 - 0.1:  # the gate: tighter pickets on a frame with a diagonal brace
        o = bpy.data.objects.new(f"KIT_fence_gate_picket{k}", me)
        o.location = (gx, FENCE_Y, 0.05)
        o.scale = (1.0, 1.0, 0.92)
        K._c().objects.link(o)
        gx += 0.36
        k += 1
    for z in (0.45, FENCE_H - 0.6):
        K.box(f"KIT_fence_gate_rail_{z:.2f}", (GATE_W - 0.2, 0.08, 0.14), (GATE_X, FENCE_Y + 0.09, z), WHITE, bevel=0)
    br = K.box("KIT_fence_gate_brace", (math.hypot(GATE_W - 0.4, FENCE_H - 1.3), 0.08, 0.12),
               (GATE_X, FENCE_Y + 0.1, (0.45 + FENCE_H - 0.6) / 2), WHITE, bevel=0)
    br.rotation_euler = (0.0, -math.atan2(FENCE_H - 1.3, GATE_W - 0.4), 0.0)
    return n + k


def path(rnd):
    """Stepping stones from the gate to the second step."""
    y, k = FENCE_Y + 0.9, 0
    while y < 0.6:
        x = GATE_X + rnd.uniform(-0.18, 0.18)
        o = K.cyl(f"KIT_path_stone{k}", rnd.uniform(0.42, 0.5), 0.07, (x, y, 0.035), STONE, segments=14)
        o.scale = (1.0, rnd.uniform(0.75, 0.9), 1.0)
        y += 1.0
        k += 1
    return k


def build(scene, job):
    """Add the kit to the narrator_house set. Returns a short report for the shot log."""
    if job.get("set_id") != "narrator_house":
        return {}
    coll = bpy.data.collections.new("HOUSE_KIT")
    scene.collection.children.link(coll)
    K.use_collection(coll)
    rnd = random.Random(1207)
    porch()
    planter()
    # the porch lamp moves onto the front of the right post: on the wall it sat behind the post or at the frame
    # edge in the mat frame (set thread, Dec 7); same height, plate against the post, bulb in front
    for nm, dy in (("BLD_narrator_house_lamp_plate", 0.0), ("BLD_narrator_house_lamp_bulb", -0.25)):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.location.x, ob.location.y = POSTS_X[1], POST_Y - 0.25 + dy
    pickets = fence()
    stones = path(rnd)
    K.use_collection(None)
    for o in coll.all_objects:
        o.visible_shadow = o.name.startswith(("KIT_porch", "KIT_planter"))  # fence/path shadows stay out of faces
    C.log(f"house kit: porch posts, planter, {pickets} fence pickets, {stones} path stones")
    return {"pickets": pickets, "stones": stones}


def clear_near_lens(scene, cam, frames, r=4.5):
    """The fence runs right under some cameras (20.1 starts 1.1 units behind it): a picket or rail within r units
    of the lens on any sampled frame is hidden for the shot, so it never fills the bottom of the frame."""
    pos = []
    for f in sorted({1, frames // 2 or 1, frames}):
        scene.frame_set(f)
        pos.append(cam.matrix_world.translation.copy())
    scene.frame_set(1)
    hidden = 0
    for o in bpy.data.objects:
        if not o.name.startswith("KIT_fence"):
            continue
        lo = o.matrix_world.translation
        half = o.dimensions.x / 2 if "rail" in o.name else 0.2
        for p in pos:
            dx = max(0.0, abs(p.x - lo.x) - half)
            if math.hypot(dx, p.y - lo.y) < r:
                o.hide_render = True
                hidden += 1
                break
    return hidden


def soft_tuft_meshes():
    """Soft lawn clumps (Part1-Set-Fixes 3, revised Dec 6): 3-5 thick blades, each at least 0.15 wide and 0.3-0.5
    tall with a rounded tip, in two greens. Returns a list of shared meshes."""
    out = []
    rnd = random.Random(36)
    for v, col in enumerate(("#5CC93B", "#48A82E", "#5CC93B", "#48A82E")):
        verts, faces = [], []
        for b in range(rnd.randint(3, 5)):
            h = rnd.uniform(0.18, 0.28)  # set thread: half the first height, so no blade reads as a spike
            w = rnd.uniform(0.18, 0.24)
            a = b / 5 * 2 * math.pi + rnd.uniform(-0.3, 0.3)
            lean = rnd.uniform(0.12, 0.3)
            base = Vector((math.cos(a) * 0.06, math.sin(a) * 0.06, 0))
            d = Vector((math.cos(a), math.sin(a), 0))
            side = Vector((-d.y, d.x, 0)) * (w / 2)
            tip = base + d * lean * h + Vector((0, 0, h))
            mid = base + d * lean * h * 0.4 + Vector((0, 0, h * 0.6))
            i = len(verts)
            verts += [base - side, base + side, mid + side * 0.95, tip + side * 0.75, tip - side * 0.75, mid - side * 0.95]
            faces.append(tuple(range(i, i + 6)))
        me = bpy.data.meshes.new(f"KIT_soft_tuft{v}")
        me.from_pydata([tuple(p) for p in verts], [], faces)
        me.materials.append(K.mat(col))
        out.append(me)
    return out
