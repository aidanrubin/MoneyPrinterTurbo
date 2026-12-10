"""Shot stager (Paste 11 Step B). Runs inside Blender.

blender --background --python stage_shot.py -- --jobs jobs.json

For each job (one shot of a schema 2 beat): open the set .blend read-only
(never saved back), add the town backdrop and the sky where an older set has
none, append the cast rigs from the masters and stand them on MARK_1..3,
pose them with the toy-like action library, place the props (pct tags,
buttons, role titles, items, bubbles, the one poof), frame the camera from
the plate + shot type, and render PNG frames. Writes a per-shot report json
(camera, head projections, render time) next to the frames.
"""

import argparse
import json
import math
import os
import re
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import actions as A  # noqa: E402
import common as C  # noqa: E402
import kit as K  # noqa: E402
import props_lib as PL  # noqa: E402

SKY = "#A9DDF7"
HEAD_SLOT_PROPS = ("pct_tag", "chance_button", "role_title", "word_bubble", "empty_bubble", "sweater")
HAND_SLOT_PROPS = ("knife", "wand", "toy_gun", "ticket_pad", "ticket", "whistle", "old_sandwich", "needles",
                   "thesaurus")


# ---------------------------------------------------------------- scene setup

def add_sky(scene):
    """Camera rays see a light sky; lighting keeps the Paste 4 grey world (same light everywhere)."""
    world = scene.world
    if world is None or not world.use_nodes:
        return
    nt = world.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD")
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    sky = nt.nodes.new("ShaderNodeBackground")
    sky.inputs["Color"].default_value = C.hex_to_linear(SKY)
    sky.inputs["Strength"].default_value = 1.6
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg.outputs["Background"], mix.inputs[1])
    nt.links.new(sky.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


# Look target (Aidan, Dec 4): goopie is the primary style. Crisp and saturated: light haze, small bloom,
# sharp sun shadows, a hint of background blur only on close shots. "drizzle" keeps the softer earlier look.
LOOKS = {
    "goopie": {"haze": 0.12, "bloom": 0.15, "sun_angle": 2.0, "exposure": -0.2, "fstop_close": 4.0,
               "fstop_medium": 8.0, "saturation": 1.18, "clouds": "puffs", "skyline": True,
               "flat_foliage": True},
    "drizzle": {"haze": 0.35, "bloom": 0.35, "sun_angle": 6.0, "exposure": -0.35, "fstop_close": 0.9,
                "fstop_medium": 1.6, "saturation": 1.0, "clouds": "painted", "skyline": False,
                "flat_foliage": False},
}
LOOK = LOOKS[os.environ.get("CUBERTON_LOOK", "goopie")]

SKY_TOP, SKY_HORIZON = "#3E8BFF", "#A8D8FF"  # viral targets: deep blue overhead, pale at the horizon
SKY_PRESETS = {  # one change per episode at the twist (a shot's "sky" field)
    "day": (SKY_TOP, SKY_HORIZON, 1.0, (1.0, 0.96, 0.88), 5.0),
    "sunset": ("#6B3FA0", "#FF8A3D", 0.8, (1.0, 0.62, 0.35), 3.5),
    "night": ("#0B1535", "#24376B", 0.85, (0.55, 0.65, 1.0), 0.8),  # L63: 0.35 left the street at luma 17
    # cinematic director moods (DIRECTOR-SHOT-SPECS-ep011.md): change only at story turns (L12)
    "morning": (SKY_TOP, SKY_HORIZON, 1.0, (1.0, 0.9, 0.74), 4.4),
    "dawn": ("#7FA6D9", "#FFC48A", 0.85, (1.0, 0.8, 0.6), 3.2),
    "still": ("#5E93D6", "#B9D6F0", 0.9, (1.0, 0.97, 0.92), 3.5),
    "uncanny": ("#7F93B3", "#C9CFD8", 0.75, (0.85, 0.9, 1.0), 2.6),  # rev 7: cool gradient + dim clouds (L58)
    # L83 (p2 gate 04, shots 15/16): the sunset sun (1.0, 0.62, 0.35) merged Joe, his hoodie and the wall into one
    # orange; dusk keeps the sunset sky but its sun is 40% less saturated
    "dusk": ("#6B3FA0", "#FF8A3D", 0.8, (1.0, 0.77, 0.61), 3.5),  # ep012 director: sunset sky, low warm sun, lamp on
}
UNITS_PER_M = 2.4  # a Cuberton character is ~4.3 units tall; director heights are given in metres


def sunny_look(scene, preset="day"):
    """The bright, saturated look of the format: gradient sky, warm sun with soft shadows, puffy clouds.
    Replaces the set's grey Paste 4 world (sets were built for neutral turnaround lighting)."""
    top, horizon, strength, sun_rgb, sun_energy = SKY_PRESETS.get(preset, SKY_PRESETS["day"])
    world = bpy.data.worlds.new("CubertonSky")
    world.use_nodes = True
    nt = world.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = C.hex_to_linear(horizon)
    ramp.color_ramp.elements[1].position = 0.22 if preset == "uncanny" else 0.45  # L58: the gradient shows in a slice of sky
    ramp.color_ramp.elements[1].color = C.hex_to_linear(top)
    sky = nt.nodes.new("ShaderNodeBackground")
    sky.inputs["Strength"].default_value = strength
    amb = nt.nodes.new("ShaderNodeBackground")  # what the scene is lit by: a soft sky-tinted fill
    amb.inputs["Color"].default_value = C.hex_to_linear(horizon)
    amb.inputs["Strength"].default_value = 0.6 * strength
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    sky_col = ramp.outputs["Color"]
    if preset != "night" and LOOK["clouds"] == "painted":
        sky_col = add_sky_clouds(nt, tc, sep, sky_col, preset)
    nt.links.new(sky_col, sky.inputs["Color"])
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(amb.outputs["Background"], mix.inputs[1])
    nt.links.new(sky.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    scene.world = world
    for o in [o for o in scene.objects if o.type == "LIGHT" and o.data.type == "SUN"]:
        if o.name.startswith("Fill"):
            o.data.energy = 0.8
        else:
            o.data.energy = sun_energy
            o.data.color = sun_rgb
            try:
                o.data.angle = math.radians(LOOK["sun_angle"])
            except AttributeError:
                pass
    if not any(o.type == "LIGHT" and o.data.type == "SUN" for o in scene.objects):
        sun = bpy.data.lights.new("Sun", type="SUN")
        sun.energy, sun.color = sun_energy, sun_rgb
        so = bpy.data.objects.new("Sun", sun)
        so.rotation_euler = (math.radians(50), 0.0, math.radians(-25))
        scene.collection.objects.link(so)
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = LOOK["exposure"]
    for attr, val in (("use_gtao", True), ("gtao_distance", 1.5), ("use_shadows", True), ("use_soft_shadows", True),
                      ("shadow_ray_count", 2), ("use_raytracing", False), ("fast_gi_method", "GLOBAL_ILLUMINATION")):
        try:
            setattr(scene.eevee, attr, val)
        except (AttributeError, TypeError, ValueError):
            pass
    bpy.data.collections.new("CLOUDS")  # sun disk goes here once the camera is set
    scene.collection.children.link(bpy.data.collections["CLOUDS"])
    if preset != "night" and LOOK["clouds"] == "puffs":
        add_cloud_puffs(scene, bpy.data.collections["CLOUDS"], preset=preset)
    add_horizon(scene)
    texture_set_materials(scene)
    add_post(scene, horizon, preset)


DUSK_SATURATION = 0.75  # L83 (p2 gate 04, shots 15/16): dusk 25% less saturated (0.6 went grey-mauve on test), so Joe, hoodie and wall separate


def add_post(scene, haze_hex, preset="day"):
    """Compositor: distance haze toward the horizon color (mist pass), then a soft bloom on bright parts.
    Blender 5 compositor API; anything missing on another version is skipped (the frame still renders)."""
    try:
        scene.view_layers[0].use_pass_mist = True
        ms = scene.world.mist_settings
        ms.start, ms.depth, ms.falloff = 25.0, 220.0, "QUADRATIC"
        ng = bpy.data.node_groups.new("CubertonPost", "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        out = ng.nodes.new("NodeGroupOutput")
        rl = ng.nodes.new("CompositorNodeRLayers")
        haze = ng.nodes.new("ShaderNodeMix")
        haze.data_type = "RGBA"
        mul = ng.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = LOOK["haze"]
        ng.links.new(rl.outputs["Mist"], mul.inputs[0])
        ng.links.new(mul.outputs[0], haze.inputs["Factor"])
        ng.links.new(rl.outputs["Image"], haze.inputs[6])
        haze.inputs[7].default_value = C.hex_to_linear(haze_hex)
        glare = ng.nodes.new("CompositorNodeGlare")
        glare.inputs["Type"].default_value = "Bloom"
        for k, v in (("Threshold", 0.85), ("Strength", LOOK["bloom"]), ("Size", 0.5)):
            try:
                glare.inputs[k].default_value = v
            except (KeyError, TypeError):
                pass
        ng.links.new(haze.outputs[2], glare.inputs["Image"])
        last = glare.outputs[0]
        sat = LOOK["saturation"] * (DUSK_SATURATION if preset == "dusk" else 1.0)
        if sat != 1.0:
            hs = ng.nodes.new("CompositorNodeHueSat")
            try:
                hs.inputs["Saturation"].default_value = sat
            except (KeyError, TypeError):
                hs.color_saturation = sat
            ng.links.new(last, hs.inputs["Image"])
            last = hs.outputs[0]
        ng.links.new(last, out.inputs[0])
        scene.compositing_node_group = ng
        scene.render.use_compositing = True
    except (AttributeError, KeyError, TypeError, RuntimeError) as e:
        C.log(f"post effects skipped: {e}")


SURFACE_RULES = (  # (name words, surface): first match wins; everything else gets a soft grain
    (("window", "glass", "pond", "water"), "glass"),
    (("awning",), "awning"),
    (("road", "asphalt", "street_bw", "parking"), "asphalt"),
    (("sidewalk", "curb", "path", "plaza", "steps", "platform"), "tile"),
    (("ground", "grass", "lawn", "hedge", "field", "park"), "grass"),
    (("leaves", "leave", "foliage", "bush", "lea"), "leaves"),
    (("roof", "_br"), "shingles"),
    (("trunk", "door", "porch", "deck", "plank", "bench", "fence", "chair", "floor", "board", "podium", "tru",
      "planter"), "wood"),
    (("body", "wall", "facade", "storefront", "_bh", "_bd", "house", "shop", "tower", "base"), "wall"),
)


def surface_of(name: str) -> str:
    n = name.lower()
    for words, surf in SURFACE_RULES:
        if any(w in n for w in words):
            return surf
    return "grain"


def _plane_uv(nt):
    """World-space (u, v) on any face: walls use (x or y, z), floors use (x, y), so patterns stay square."""
    N = nt.nodes.new
    geo = N("ShaderNodeNewGeometry")
    pos = N("ShaderNodeSeparateXYZ")
    nrm = N("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], pos.inputs[0])
    nt.links.new(geo.outputs["Normal"], nrm.inputs[0])

    def absgt(sock):
        a = N("ShaderNodeMath")
        a.operation = "ABSOLUTE"
        nt.links.new(sock, a.inputs[0])
        g = N("ShaderNodeMath")
        g.operation = "GREATER_THAN"
        g.inputs[1].default_value = 0.5
        nt.links.new(a.outputs[0], g.inputs[0])
        return g.outputs[0]

    ax, az = absgt(nrm.outputs["X"]), absgt(nrm.outputs["Z"])

    def mix(f, a, b):
        m = N("ShaderNodeMix")
        m.data_type = "FLOAT"
        nt.links.new(f, m.inputs["Factor"])
        nt.links.new(a, m.inputs["A"])
        nt.links.new(b, m.inputs["B"])
        return m.outputs["Result"]

    u = mix(ax, pos.outputs["X"], pos.outputs["Y"])
    v = mix(az, pos.outputs["Z"], pos.outputs["Y"])
    comb = N("ShaderNodeCombineXYZ")
    nt.links.new(u, comb.inputs["X"])
    nt.links.new(v, comb.inputs["Y"])
    return comb.outputs[0], pos


def _shade(base, k):
    return tuple(max(0.0, min(1.0, c * k)) for c in base[:3]) + (1.0,)


def surface_material(src, surf):
    """A copy of src with an original procedural texture for its surface kind."""
    m = src.copy()
    m.name = f"{src.name}~{surf}"
    nt = m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None or bsdf.inputs["Base Color"].is_linked:
        return m
    base = tuple(bsdf.inputs["Base Color"].default_value)
    N = nt.nodes.new
    uv, pos = _plane_uv(nt)
    color, height, rough = None, None, None
    if surf == "glass":
        bsdf.inputs["Roughness"].default_value = 0.06
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 1.0
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.6
        sep = N("ShaderNodeSeparateXYZ")
        nt.links.new(uv, sep.inputs[0])
        ramp = N("ShaderNodeValToRGB")  # a fake sky reflection streak
        ramp.color_ramp.elements[0].color = _shade(base, 0.8)
        ramp.color_ramp.elements[1].color = (0.75, 0.88, 1.0, 1.0)
        wave = N("ShaderNodeTexWave")
        wave.bands_direction = "DIAGONAL"
        wave.inputs["Scale"].default_value = 0.6
        nt.links.new(uv, wave.inputs["Vector"])
        nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        return m
    if surf in ("wall", "shingles", "tile", "wood"):
        brick = N("ShaderNodeTexBrick")
        nt.links.new(uv, brick.inputs["Vector"])
        brick.inputs["Scale"].default_value = 1.0
        if surf == "wall":
            # alternate brick and lap siding by color so neighbours differ
            if (int(sum(base[:3]) * 100) % 2) == 0:
                dims = (0.9, 0.32, 0.035, 1.25)
            else:
                dims = (40.0, 0.42, 0.03, 0.82)  # long boards = siding
        elif surf == "shingles":
            dims = (0.7, 0.3, 0.03, 0.7)
        elif surf == "tile":
            dims = (1.6, 1.6, 0.05, 1.25)
        else:
            dims = (5.0, 0.32, 0.02, 0.6)
        bw, rh, mortar, mortar_k = dims
        brick.inputs["Brick Width"].default_value = bw
        brick.inputs["Row Height"].default_value = rh
        brick.inputs["Mortar Size"].default_value = mortar
        brick.inputs["Color1"].default_value = _shade(base, 1.0)
        brick.inputs["Color2"].default_value = _shade(base, 0.84)
        brick.inputs["Mortar"].default_value = _shade(base, mortar_k)
        brick.offset = 0.5
        color, height = brick.outputs["Color"], brick.outputs["Fac"]
        if surf == "wood":
            grain = N("ShaderNodeTexWave")
            grain.bands_direction = "X"
            grain.inputs["Scale"].default_value = 2.0
            grain.inputs["Distortion"].default_value = 6.0
            nt.links.new(uv, grain.inputs["Vector"])
            mx = N("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.blend_type = "MULTIPLY"
            mx.inputs["Factor"].default_value = 0.25
            nt.links.new(color, mx.inputs[6])
            nt.links.new(grain.outputs["Color"], mx.inputs[7])
            color = mx.outputs[2]
        rough = 0.8 if surf != "tile" else 0.6
    elif surf == "awning":
        sep = N("ShaderNodeSeparateXYZ")
        nt.links.new(uv, sep.inputs[0])
        mul = N("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = 1.4
        nt.links.new(sep.outputs["X"], mul.inputs[0])
        fr = N("ShaderNodeMath")
        fr.operation = "FRACT"
        nt.links.new(mul.outputs[0], fr.inputs[0])
        ramp = N("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].color = base
        ramp.color_ramp.elements[1].position = 0.5
        ramp.color_ramp.elements[1].color = (0.95, 0.95, 0.93, 1.0)
        nt.links.new(fr.outputs[0], ramp.inputs["Fac"])
        color = ramp.outputs["Color"]
    elif surf in ("grass", "leaves") and LOOK.get("flat_foliage"):
        # goopie review: foliage in two clean flat greens (big soft patches), no mottled fine noise
        noise = N("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = {"grass": 0.18, "leaves": 0.9}[surf]
        noise.inputs["Detail"].default_value = 0.0
        nt.links.new(uv, noise.inputs["Vector"])
        ramp = N("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[1].position = 0.52
        ramp.color_ramp.elements[0].color = _shade(base, 0.93)
        ramp.color_ramp.elements[1].color = _shade(base, 1.05)
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        color = ramp.outputs["Color"]
        rough = 0.8
    elif surf in ("asphalt", "grass", "leaves", "grain"):
        noise = N("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = {"asphalt": 9.0, "grass": 0.35, "leaves": 1.6, "grain": 1.2}[surf]
        noise.inputs["Detail"].default_value = 8.0
        nt.links.new(uv, noise.inputs["Vector"])
        ramp = N("ShaderNodeValToRGB")
        lo_k, hi_k = {"asphalt": (0.78, 1.15), "grass": (0.78, 1.12), "leaves": (0.7, 1.15), "grain": (0.88, 1.03)}[surf]
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.35, 0.65
        ramp.color_ramp.elements[0].color = _shade(base, lo_k)
        ramp.color_ramp.elements[1].color = _shade(base, hi_k)
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        color = ramp.outputs["Color"]
        if surf in ("grass", "leaves", "asphalt"):  # fine detail on top of the big patches
            fine = N("ShaderNodeTexVoronoi" if surf != "asphalt" else "ShaderNodeTexNoise")
            fine.inputs["Scale"].default_value = {"grass": 6.0, "leaves": 5.0, "asphalt": 60.0}[surf]
            nt.links.new(uv, fine.inputs["Vector"])
            mx = N("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.blend_type = "MULTIPLY"
            mx.inputs["Factor"].default_value = {"grass": 0.25, "leaves": 0.35, "asphalt": 0.35}[surf]
            nt.links.new(color, mx.inputs[6])
            nt.links.new(fine.outputs["Color"] if surf == "asphalt" else fine.outputs["Distance"], mx.inputs[7])
            color = mx.outputs[2]
            if surf == "asphalt":  # light speckles (the Drizzle street look)
                vor = N("ShaderNodeTexVoronoi")
                vor.inputs["Scale"].default_value = 7.0
                nt.links.new(uv, vor.inputs["Vector"])
                dots = N("ShaderNodeValToRGB")
                dots.color_ramp.interpolation = "CONSTANT"
                dots.color_ramp.elements[0].color = (1, 1, 1, 1)
                dots.color_ramp.elements[1].position = 0.07
                dots.color_ramp.elements[1].color = (0, 0, 0, 1)
                nt.links.new(vor.outputs["Distance"], dots.inputs["Fac"])
                sp = N("ShaderNodeMix")
                sp.data_type = "RGBA"
                sp.blend_type = "SCREEN"
                sp.inputs["Factor"].default_value = 0.35
                nt.links.new(color, sp.inputs[6])
                nt.links.new(dots.outputs["Color"], sp.inputs[7])
                color = sp.outputs[2]
            height = fine.outputs["Distance"] if surf != "asphalt" else fine.outputs["Fac"]
        else:
            height = noise.outputs["Fac"]
        rough = {"asphalt": 0.9, "grass": 0.85, "leaves": 0.7, "grain": None}[surf]
    if color is not None:
        ao = N("ShaderNodeAmbientOcclusion")
        ao.inputs["Distance"].default_value = 1.0
        nt.links.new(color, ao.inputs["Color"])
        nt.links.new(ao.outputs["Color"], bsdf.inputs["Base Color"])
    if height is not None:
        bump = N("ShaderNodeBump")
        bump.inputs["Strength"].default_value = {"wall": 0.35, "shingles": 0.5, "tile": 0.3, "wood": 0.35,
                                                 "leaves": 0.5, "grass": 0.3}.get(surf, 0.15)
        nt.links.new(height, bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    if rough is not None:
        bsdf.inputs["Roughness"].default_value = rough
    return m


def texture_set_materials(scene):
    """Every set surface gets an original procedural texture for what it is (Town-Look-Specs.md): brick or lap
    siding walls, shingle roofs, asphalt, tiled sidewalks, patchy grass, leafy trees, wood grain, glossy
    windows, striped awnings. Characters, faces, effects and the sky are left alone."""
    made = {}
    for o in scene.objects:
        if o.type != "MESH" or o.name.startswith(("FX_", "PRP_word", "PRP_bubble")) or "_face" in o.name:
            continue
        if _is_character(o):
            continue
        surf = surface_of(o.name)
        for slot in o.material_slots:
            m = slot.material
            if m is None or not m.use_nodes or "emit" in m.name or "~" in m.name:
                continue
            key = (m.name, surf)
            if key not in made:
                made[key] = surface_material(m, surf)
            slot.material = made[key]


SKIN_HINTS = ("_head", "_hand", "head")


def style_characters(scene):
    """Softer, shaded, textured characters (Aidan: "more animated, it's very blocky; add shades and more
    textures"). Render-time only: the master .blend files are untouched.
    - rounder edges: a wider, smoother bevel on every body part
    - shades: each part darkens toward its bottom (a painted-on ambient shade) plus real ambient occlusion
    - textures: a fine fabric weave on clothes, a soft grain on skin, a little sheen"""
    done = set()
    for o in scene.objects:
        if o.type != "MESH" or not _is_character(o) or "_face" in o.name or "blink" in o.name.lower():
            continue
        dims = [d for d in o.dimensions if d > 1e-4]
        if dims:
            bev = next((m for m in o.modifiers if m.type == "BEVEL"), None) or o.modifiers.new("soft", "BEVEL")
            bev.width = min(0.22, max(bev.width, 0.16 * min(dims)))
            bev.segments = max(bev.segments, 4)
            bev.limit_method = "ANGLE"
            try:
                bev.harden_normals = False
            except AttributeError:
                pass
        skin = any(h in o.name.lower() for h in SKIN_HINTS)
        for slot in o.material_slots:
            m = slot.material
            if m is None or not m.use_nodes:
                continue
            key = (m.name, skin)
            if key in done:
                continue
            done.add(key)
            nt = m.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None or bsdf.inputs["Base Color"].is_linked:
                continue
            base = tuple(bsdf.inputs["Base Color"].default_value)
            N = nt.nodes.new
            # shade: object-space height, bottom of each part 30% darker
            tc = N("ShaderNodeTexCoord")
            sep = N("ShaderNodeSeparateXYZ")
            nt.links.new(tc.outputs["Generated"], sep.inputs[0])
            grad = N("ShaderNodeValToRGB")
            grad.color_ramp.elements[0].position, grad.color_ramp.elements[1].position = 0.0, 0.75
            grad.color_ramp.elements[0].color = tuple(c * 0.68 for c in base[:3]) + (1.0,)
            grad.color_ramp.elements[1].color = tuple(min(1.0, c * 1.06) for c in base[:3]) + (1.0,)
            nt.links.new(sep.outputs["Z"], grad.inputs["Fac"])
            # texture: fabric weave on clothes, soft grain on skin
            tex = N("ShaderNodeTexWave") if not skin else N("ShaderNodeTexNoise")
            if skin:
                tex.inputs["Scale"].default_value = 30.0
            else:
                tex.inputs["Scale"].default_value = 60.0
                tex.inputs["Distortion"].default_value = 2.0
            mix = N("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 0.10 if skin else 0.22
            nt.links.new(grad.outputs["Color"], mix.inputs[6])
            nt.links.new(tex.outputs["Color"], mix.inputs[7])
            # real ambient occlusion in the creases (armpits, under the head)
            ao = N("ShaderNodeAmbientOcclusion")
            ao.inputs["Distance"].default_value = 0.6
            nt.links.new(mix.outputs[2], ao.inputs["Color"])
            nt.links.new(ao.outputs["Color"], bsdf.inputs["Base Color"])
            bump = N("ShaderNodeBump")
            bump.inputs["Strength"].default_value = 0.05 if skin else 0.15
            nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
            bsdf.inputs["Roughness"].default_value = 0.45 if skin else 0.6
            for name, val in (("Sheen Weight", 0.25), ("Specular IOR Level", 0.45)):
                if name in bsdf.inputs:
                    bsdf.inputs[name].default_value = val


def add_shadow_pools(scene, rigs):
    """A soft dark pool on the ground under every character (Drizzle look: everyone stands in a contact shadow)."""
    m = bpy.data.materials.new("FX_pool")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], grad.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0, 0, 0, 0)
    ramp.color_ramp.elements[1].position = 0.6
    ramp.color_ramp.elements[1].color = (0, 0, 0, 0.55)
    nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    dark = nt.nodes.new("ShaderNodeEmission")
    dark.inputs["Color"].default_value = (0.02, 0.03, 0.04, 1)
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(ramp.outputs["Alpha"], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(dark.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try:
            setattr(m, attr, val)
        except (AttributeError, TypeError):
            pass
    coll = bpy.data.collections.new("FX_pools")
    scene.collection.children.link(coll)
    for uid, rig in rigs.items():
        meshes = [c for c in rig.children_recursive if c.type == "MESH" and not c.hide_render]
        if not meshes or rig.location.z < -100:
            continue
        xs = [ (c.matrix_world @ Vector(v)).x for c in meshes for v in c.bound_box]
        w = max(1.5, (max(xs) - min(xs)) * 0.9)
        o = C.make_plane(f"FX_pool_{uid}", w * 1.4, w * 1.1, (rig.location.x, rig.location.y, rig.location.z + 0.04),
                         m, coll)
        # L71 (reviewer, walk kit v1): the pool was left at the start mark, so a walker's shadow slid across the
        # empty road ahead of him; it now rides with the rig's root (hops move the Hips bone, so it stays down)
        bpy.context.view_layer.update()
        mw = o.matrix_world.copy()
        o.parent = rig
        o.matrix_parent_inverse = rig.matrix_world.inverted()
        o.matrix_world = mw
        try:
            o.visible_shadow = False
        except AttributeError:
            pass


def add_horizon(scene, seed=11):
    """Layered, modeled background (goopie-style, Goopie-Props-Inventory.md): far faceted mountain ranges
    (jagged low-poly ridges, pale rock with white snow on the upper faces) behind a thick wall of round
    low-poly trees, so every exterior horizon reads as 3D scenery, never a flat backdrop. Cheap: flat
    shading, no shadows, a few thousand faces in total."""
    import bmesh

    rnd = random.Random(seed)
    coll = bpy.data.collections.new("FX_horizon")
    scene.collection.children.link(coll)
    rock = C.material("#AEBBC8", 0.95)
    rock2 = C.material("#93A3B3", 0.95)
    snow = C.material("#F6F8FB", 0.85)

    def link(o):
        coll.objects.link(o)
        try:
            o.visible_shadow = False
        except AttributeError:
            pass
        return o

    # Mountain ranges: each range is a ridge of 6-10 jagged peaks built as one faceted mesh.
    n_ranges = 14
    for ri in range(n_ranges):
        a0 = 2 * math.pi * ri / n_ranges + rnd.uniform(-0.05, 0.05)
        span = 2 * math.pi / n_ranges * rnd.uniform(1.3, 1.7)
        dist = rnd.uniform(300, 360)
        bm = bmesh.new()
        npk = rnd.randint(3, 5)
        base_l, base_r, tops = [], [], []
        for k in range(npk * 2 + 1):
            f = k / (npk * 2)
            a = a0 - span / 2 + span * f
            dirv = Vector((math.cos(a), math.sin(a), 0))
            side = Vector((-dirv.y, dirv.x, 0))
            if k % 2 == 1:  # a peak
                h = rnd.uniform(70, 120) * (0.7 + 0.3 * math.sin(math.pi * f))
                p = dirv * (dist + rnd.uniform(-12, 12)) + Vector((0, 0, h)) + side * rnd.uniform(-6, 6)
                tops.append(bm.verts.new(p))
            else:  # a saddle between peaks
                h = rnd.uniform(30, 55) * (0.6 + 0.4 * math.sin(math.pi * f)) if 0 < k < npk * 2 else -2
                tops.append(bm.verts.new(dirv * dist + Vector((0, 0, h))))
            base_l.append(bm.verts.new(dirv * (dist - rnd.uniform(28, 40)) + Vector((0, 0, -3))))
            base_r.append(bm.verts.new(dirv * (dist + rnd.uniform(28, 40)) + Vector((0, 0, -3))))
        for k in range(len(tops) - 1):  # front and back slopes as triangles: faceted look
            bm.faces.new((base_l[k], base_l[k + 1], tops[k + 1]))
            bm.faces.new((base_l[k], tops[k + 1], tops[k]))
            bm.faces.new((base_r[k + 1], base_r[k], tops[k]))
            bm.faces.new((base_r[k + 1], tops[k], tops[k + 1]))
        bmesh.ops.subdivide_edges(bm, edges=[ed for ed in bm.edges if ed.calc_length() > 30], cuts=1)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        for v in bm.verts:  # rough up the slopes so faces catch light differently
            if v.co.z > 2:
                v.co += Vector((rnd.uniform(-3, 3), rnd.uniform(-3, 3), rnd.uniform(-2.5, 2.5)))
        me = bpy.data.meshes.new(f"FX_range{ri}")
        bm.to_mesh(me)
        bm.free()
        for m in (rock, rock2, snow):
            me.materials.append(m)
        for poly in me.polygons:
            z = poly.center.z
            poly.use_smooth = False
            poly.material_index = 2 if z > rnd.uniform(48, 62) else (0 if rnd.random() < 0.6 else 1)
        link(bpy.data.objects.new(f"FX_range{ri}", me))

    if LOOK.get("skyline"):
        add_skyline(coll, rnd)

    # Forest wall: 2-3 rows of round low-poly trees, tight enough to read as a solid green band.
    greens = [C.material(h, 0.9) for h in ("#2E8B3E", "#3A9E48", "#4FB356", "#287A37")]
    trunk = C.material("#6B4A2E", 0.9)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    ico = bpy.data.meshes.new("FX_tree_ico")
    bm.to_mesh(ico)
    bm.free()
    for poly in ico.polygons:
        poly.use_smooth = False
    for row, (d0, d1, n) in enumerate(((150, 165, 150), (168, 185, 130), (190, 210, 110))):
        for i in range(n):
            a = 2 * math.pi * i / n + rnd.uniform(-0.012, 0.012)
            d = rnd.uniform(d0, d1)
            x, y = d * math.cos(a), d * math.sin(a)
            r = rnd.uniform(5.0, 8.0) * (1 + row * 0.15)
            me = ico.copy()
            me.materials.append(rnd.choice(greens))
            o = link(bpy.data.objects.new(f"FX_ftree{row}_{i}", me))
            o.location = (x, y, r * 1.1 + 4)
            o.scale = (r, r, r * rnd.uniform(0.95, 1.2))
            o.rotation_euler.z = rnd.uniform(0, 3.14)
            if row == 0 and i % 3 == 0:
                tr = C.make_cylinder(f"FX_ftrunk{i}", 0.9, 6, (x, y, 3), trunk, coll, segments=6)
                tr.visible_shadow = False


_BG_SPOTS = {}


SEAT_WORDS = ("seat", "cushion", "bench", "chair", "stool", "sofa", "couch")


def seat_down(rig, reach=10.0):
    """Move a sitting rig onto the nearest seat top within reach. The sit action drops the hips 0.9, so the
    rig goes to seat_top - (hip height - 0.9). False when there is no seat (the caller makes it stand)."""
    hips = rig.pose.bones.get("Hips")
    if hips is None:
        return False
    best = None
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or not any(w in o.name.lower() for w in SEAT_WORDS) or "back" in o.name.lower():
            continue
        if o.name.startswith(("DRS_", "FX_", "CHR_")):
            continue
        top = max((o.matrix_world @ Vector(c)).z for c in o.bound_box)
        if not 0.6 <= top - rig.location.z <= 2.6:  # a seat on the floor she stands on, not a far bench or a roof
            continue
        cen = sum((o.matrix_world @ Vector(c) for c in o.bound_box), Vector()) / 8
        d = (Vector((cen.x, cen.y)) - Vector((rig.location.x, rig.location.y))).length
        if d <= reach and (best is None or d < best[0] - 0.6 or (abs(d - best[0]) <= 0.6 and top > best[2])):
            best = (d, cen, top)  # the nearest seat; on a stack (seat + cushion) the top surface
    if best is None:
        return False
    _d, cen, top = best
    rig.location = Vector((cen.x, cen.y, rig.location.z))
    rig["_seat_top"] = top
    return True


def fit_on_seat(rig, seat_top, frame):
    """In the sitting pose, lower or raise the whole rig so the underside of the thighs rests on the seat."""
    scene = bpy.context.scene
    keep = scene.frame_current
    scene.frame_set(frame)
    thighs = [o for o in rig.children_recursive if o.type == "MESH" and (o.parent_bone or "").startswith("Leg.")]
    if not thighs:
        scene.frame_set(keep)
        return
    low = min((o.matrix_world @ Vector(c)).z for o in thighs for c in o.bound_box)
    rig.location.z += seat_top + 0.02 - low
    C.log(f"fit_on_seat {rig.name}: thighs {low:.2f} -> seat {seat_top:.2f}")
    scene.frame_set(keep)


def floor_z(x, y, hint=0.0, ignore=()):
    """Feet on the floor: the highest walkable surface (upward-facing, at most 3 units above the hint)
    under (x, y). Porches, steps and slabs lift people; nobody stands sunk in a deck again."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    skip = set()
    for r in ignore:
        skip.add(r.name)
        skip.update(c.name for c in r.children_recursive)
    origin = Vector((x, y, hint + 3.0))
    for _ in range(6):
        hit, loc, nrm, _i, obj, _m = bpy.context.scene.ray_cast(dg, origin, Vector((0, 0, -1)))
        if not hit:
            return hint
        if obj.name in skip or nrm.z < 0.7 or obj.name.startswith(("FX_", "CHR_")):
            origin = loc + Vector((0, 0, -0.01))
            continue
        return loc.z if loc.z > hint - 1.5 else hint
    return hint


def background_spot(job, k):
    """The k-th free ground spot behind the subject, as seen from the plate camera (8-18 units beyond the
    target, spread sideways). Checked with downward rays so nobody stands inside a wall."""
    key = job["index"]
    if key not in _BG_SPOTS:
        rnd = random.Random(job["index"] * 13 + 5)
        cam, tgt = Vector(job["plate"]["loc"]), Vector(job["plate"]["target"])
        fwd = Vector((tgt.x - cam.x, tgt.y - cam.y, 0))
        fwd = fwd.normalized() if fwd.length > 1e-3 else Vector((0, 1, 0))
        side = Vector((-fwd.y, fwd.x, 0))
        dg = bpy.context.evaluated_depsgraph_get()
        marks = [o.matrix_world.translation for o in bpy.data.objects if o.name.startswith("MARK_")]
        base = Vector((tgt.x, tgt.y, 0))
        if marks:
            base = sum(marks, Vector()) / len(marks)
            base.z = 0
        spots = []
        for _ in range(200):
            p = base + fwd * rnd.uniform(9.0, 22.0) + side * rnd.uniform(-12.0, 12.0)
            hit, loc, nrm, _i, _o, _m = bpy.context.scene.ray_cast(dg, p + Vector((0, 0, 30)), Vector((0, 0, -1)))
            if hit and (loc.z > 0.6 or nrm.z < 0.7):
                continue
            if any((p - q).length < 2.6 for q in spots) or any((p - Vector((m.x, m.y, 0))).length < 3.5 for m in marks):
                continue
            spots.append(p)
        spots.sort(key=lambda q: (q - base).length)
        _BG_SPOTS[key] = spots
    spots = _BG_SPOTS[key]
    if k < len(spots):
        return spots[k].copy()
    return Vector((0, 0, -500))  # no room: parked out of sight


CLOUD_TINTS = {"day": ("#FFFFFF", "#B9C6DA"), "sunset": ("#FFE2C4", "#A8789A")}


DIM_PUFFS = {"uncanny": ("#E4E8EE", 0.32, "#C8CFD9", 0.22)}  # L58 (director rev 7): desaturated, never frozen-bright


def puff_materials(preset="day"):
    t, te, b, be = DIM_PUFFS.get(preset, ("#FFFFFF", 0.45, "#E6EEF8", 0.3))
    return C.material(t, 0.8, emissive=te), C.material(b, 0.85, emissive=be)


def puff_mesh():
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    ico = bpy.data.meshes.new("FX_puff_ico")
    bm.to_mesh(ico)
    bm.free()
    for poly in ico.polygons:  # set thread: faceted grey lumps read as floating rocks; soft painted puffs
        poly.use_smooth = True
    return ico


def add_puff(coll, ico, name, c, w, a, top, base, rnd):
    """One goopie cloud puff: 3-5 flat-shaded lumps on a flat base, long axis across the view direction a."""
    side = Vector((-math.sin(a), math.cos(a), 0))
    n = rnd.randint(3, 5)
    for k in range(n):
        f = (k / (n - 1)) - 0.5
        r = w * (0.55 - abs(f) * 0.45) * rnd.uniform(0.9, 1.15)
        me = ico.copy()
        me.materials.append(top)
        o = bpy.data.objects.new(f"{name}_{k}", me)
        coll.objects.link(o)
        o.location = c + side * f * w * 1.6 + Vector((0, 0, r * 0.25))
        o.scale = (r, r, r * 0.85)
        o.rotation_euler = (rnd.uniform(0, 3), rnd.uniform(0, 3), rnd.uniform(0, 3))
        o.visible_shadow = False
    me = ico.copy()
    me.materials.append(base)
    o = bpy.data.objects.new(f"{name}_base", me)
    coll.objects.link(o)
    o.location = c - Vector((0, 0, w * 0.12))
    o.rotation_euler.z = a + math.pi / 2
    o.scale = (w * 0.45, w * 1.05, w * 0.22)
    o.visible_shadow = False


def add_view_puffs(scene, coll, preset, frames, n=3):
    """L58 (gate 08 #33): a mood sky that fills a frame (20.1's tilt ends on sky) gets 2-3 dim puffs placed in
    the camera's upper view at the shot's last frame, so it never reads as a flat grey card."""
    cam = scene.camera
    if cam is None or preset not in DIM_PUFFS:
        return 0
    scene.frame_set(frames)
    fwd = cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    flat = Vector((fwd.x, fwd.y, 0))
    if flat.length < 1e-3:
        return 0
    flat.normalize()
    right = Vector((flat.y, -flat.x, 0))
    pitch = math.asin(max(-1.0, min(1.0, fwd.z)))
    vfov = getattr(cam.data, "angle_y", 0.9) or 0.9
    hfov = getattr(cam.data, "angle_x", 0.6) or 0.6
    rnd = random.Random(58)
    top, base = puff_materials(preset)
    ico = puff_mesh()
    a = math.atan2(flat.y, flat.x)
    for i, (sx, sy) in enumerate(((-0.6, 0.72), (0.1, 0.88), (0.62, 0.66))[:n]):
        elev = pitch + vfov / 2 * sy
        d = 180.0
        hz = math.cos(elev) * d
        c = cam.matrix_world.translation + flat * hz + right * math.tan(hfov / 2 * sx) * hz \
            + Vector((0, 0, math.sin(elev) * d))
        add_puff(coll, ico, f"FX_viewpuff{i}", c, hz * math.tan(hfov / 2) * 0.17, a, top, base, rnd)
    scene.frame_set(1)
    return n


def add_cloud_puffs(scene, coll, seed=5, preset="day"):
    """Goopie-style sky: small chunky low-poly cloud puffs (3-5 flat-shaded white lumps on a flat base),
    scattered in a dome at mid distance so every outdoor shot has a few in frame."""
    import bmesh

    rnd = random.Random(seed)
    top, base = puff_materials(preset)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    ico = bpy.data.meshes.new("FX_puff_ico")
    bm.to_mesh(ico)
    bm.free()
    for poly in ico.polygons:
        poly.use_smooth = False
    for i in range(46):
        a = rnd.uniform(0, 2 * math.pi)
        d = rnd.uniform(110, 230)
        c = Vector((math.cos(a) * d, math.sin(a) * d, rnd.uniform(38, 85)))
        w = rnd.uniform(9, 17)
        side = Vector((-math.sin(a), math.cos(a), 0))  # long axis faces the town center
        n = rnd.randint(3, 5)
        for k in range(n):
            f = (k / (n - 1)) - 0.5
            r = w * (0.55 - abs(f) * 0.45) * rnd.uniform(0.9, 1.15)
            me = ico.copy()
            me.materials.append(top)
            o = bpy.data.objects.new(f"FX_puff{i}_{k}", me)
            coll.objects.link(o)
            o.location = c + side * f * w * 1.6 + Vector((0, 0, r * 0.25))
            o.scale = (r, r, r * 0.85)
            o.rotation_euler = (rnd.uniform(0, 3), rnd.uniform(0, 3), rnd.uniform(0, 3))
            o.visible_shadow = False
        me = ico.copy()
        me.materials.append(base)
        o = bpy.data.objects.new(f"FX_puff{i}_base", me)
        coll.objects.link(o)
        o.location = c - Vector((0, 0, w * 0.12))
        o.rotation_euler.z = a + math.pi / 2
        o.scale = (w * 0.45, w * 1.05, w * 0.22)
        o.visible_shadow = False


def add_skyline(coll, rnd):
    """A far city skyline of simple glass towers between the forest wall and the mountains (goopie's
    towns sit in front of a city). Pale blue-grey so haze keeps it in the background."""
    glass = [C.material(h, 0.35) for h in ("#BFD6EA", "#A9C4DE", "#CFE0EE", "#9DB8D2")]
    bands = C.material("#E8EEF4", 0.6)
    for s in range(3):  # three clusters, never a full ring
        a0 = rnd.uniform(0, 2 * math.pi)
        for i in range(rnd.randint(9, 14)):
            a = a0 + rnd.uniform(-0.25, 0.25)
            d = rnd.uniform(230, 270)
            w, h = rnd.uniform(9, 16), rnd.uniform(25, 70)
            x, y = math.cos(a) * d, math.sin(a) * d
            o = C.make_block(f"FX_tower{s}_{i}", (w, w * rnd.uniform(0.7, 1.0), h), (x, y, h / 2), rnd.choice(glass), coll, bevel=0.3)
            o.rotation_euler.z = a
            o.visible_shadow = False
            for b in range(int(h // 9)):  # floor bands catch light like window rows
                bb = C.make_block(f"FX_tower{s}_{i}_b{b}", (w + 0.3, w * 0.75, 0.6), (x, y, 6 + b * 9), bands, coll, bevel=0)
                bb.rotation_euler.z = a
                bb.visible_shadow = False


def add_sky_clouds(nt, tc, sep, sky_col, preset="day"):
    """Painted cumulus in the sky dome, like the reference shorts' skies: big soft clouds with white tops
    and blue-grey bellies, thick toward the horizon, thinning overhead. The view direction is projected
    onto a cloud plane (x/z, y/z) so clouds shrink and bunch up near the horizon like real ones."""
    light, dark = CLOUD_TINTS.get(preset, CLOUD_TINTS["day"])
    N = nt.nodes

    def math_node(op, a, b=None, clamp=False):
        n = N.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    z = math_node("ADD", math_node("MAXIMUM", sep.outputs["Z"], 0.0), 0.28)  # soft dome: big clouds near the horizon too
    u = math_node("DIVIDE", sep.outputs["X"], z)
    v = math_node("DIVIDE", sep.outputs["Y"], z)
    comb = N.new("ShaderNodeCombineXYZ")
    nt.links.new(u, comb.inputs["X"])
    nt.links.new(v, comb.inputs["Y"])
    comb.inputs["Z"].default_value = 0.37
    noise = N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.1
    noise.inputs["Detail"].default_value = 7.0
    noise.inputs["Roughness"].default_value = 0.5
    nt.links.new(comb.outputs["Vector"], noise.inputs["Vector"])
    big = N.new("ShaderNodeTexNoise")  # low-frequency clumping: clear blue gaps between cloud banks
    big.inputs["Scale"].default_value = 0.45
    big.inputs["Detail"].default_value = 1.0
    nt.links.new(comb.outputs["Vector"], big.inputs["Vector"])
    dens = math_node("ADD", noise.outputs["Fac"], math_node("MULTIPLY", math_node("SUBTRACT", big.outputs["Fac"], 0.5), 0.55))
    mask_r = N.new("ShaderNodeMapRange")
    mask_r.inputs["From Min"].default_value = 0.5
    mask_r.inputs["From Max"].default_value = 0.54
    nt.links.new(dens, mask_r.inputs["Value"])
    # Fade out right at the horizon (the hills and haze sit there) and thin out overhead.
    hfade = N.new("ShaderNodeMapRange")
    hfade.inputs["From Min"].default_value = 0.0
    hfade.inputs["From Max"].default_value = 0.08
    nt.links.new(sep.outputs["Z"], hfade.inputs["Value"])
    top = N.new("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.95
    top.inputs["From Max"].default_value = 0.6
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    mask = math_node("MULTIPLY", math_node("MULTIPLY", mask_r.outputs["Result"], hfade.outputs["Result"]),
                     math_node("ADD", math_node("MULTIPLY", top.outputs["Result"], 0.5), 0.5), clamp=True)
    shade_r = N.new("ShaderNodeMapRange")  # dense centers lit white, thin edges and bellies blue-grey
    shade_r.inputs["From Min"].default_value = 0.5
    shade_r.inputs["From Max"].default_value = 0.6
    nt.links.new(dens, shade_r.inputs["Value"])
    ccol = N.new("ShaderNodeMix")
    ccol.data_type = "RGBA"
    nt.links.new(shade_r.outputs["Result"], ccol.inputs["Factor"])
    ccol.inputs[6].default_value = C.hex_to_linear(dark)
    ccol.inputs[7].default_value = C.hex_to_linear(light)
    out = N.new("ShaderNodeMix")
    out.data_type = "RGBA"
    nt.links.new(mask, out.inputs["Factor"])
    nt.links.new(sky_col, out.inputs[6])
    nt.links.new(ccol.outputs[2], out.inputs[7])
    return out.outputs[2]


def add_clouds(scene, seed=7):
    """Puffy cartoon clouds (flat-bottomed lobe clusters) in two rings, so every outdoor angle sees sky
    with clouds in it, plus a visible sun disk with a soft halo placed in the camera's upper sky."""
    rnd = random.Random(seed)
    mat = C.material("#FFFFFF", 0.9, emissive=0.35)
    shade = C.material("#E4ECF7", 0.95, emissive=0.25)  # soft blue-grey cloud bellies
    coll = bpy.data.collections.new("CLOUDS")
    scene.collection.children.link(coll)
    rings = ((18, 150, 200, 48, 80, 1.0), (12, 95, 140, 32, 52, 0.6))
    i = 0
    for n, r0, r1, z0, z1, s in rings:
        for _ in range(n):
            a = i / 30 * 2 * math.pi + rnd.uniform(-0.12, 0.12)
            r = rnd.uniform(r0, r1)
            c = Vector((math.cos(a) * r, math.sin(a) * r, rnd.uniform(z0, z1)))
            w = rnd.uniform(26, 42) * s
            for k in range(rnd.randint(5, 8)):  # top lobes, biggest in the middle
                t_ = rnd.uniform(-0.5, 0.5)
                sz = (1.0 - abs(t_)) * w * rnd.uniform(0.45, 0.6)
                off = Vector((t_ * w * 1.1, rnd.uniform(-3, 3) * s, sz * 0.35))
                o = C.make_sphere(f"FX_cloud{i}_{k}", (sz * 1.2, sz, sz), c + off, mat, coll)
                o.visible_shadow = False
            o = C.make_sphere(f"FX_cloud{i}_belly", (w * 1.05, w * 0.4, w * 0.18), c, shade, coll)
            o.visible_shadow = False
            i += 1


def add_face_fill(scene, cam, preset="day"):
    """A soft shadowless fill from the camera's side (review 3: faces under caps and brims went dark).
    Parented to the camera so it follows every move; it lights what we look at, the way a bounce card does."""
    light = bpy.data.lights.new("FX_face_fill", type="SUN")
    # L47 (gate B6): coloured moods keep a front fill of at least 30% of the key; night and uncanny fill cool
    light.energy = {"night": 0.6, "sunset": 0.55, "dawn": 1.05, "uncanny": 1.1, "dusk": 1.1}.get(preset, 0.8)
    light.color = (0.62, 0.71, 1.0) if preset in ("night", "uncanny") else (1.0, 0.97, 0.92)
    try:
        light.use_shadow = False
        light.angle = math.radians(30)
    except AttributeError:
        pass
    obj = bpy.data.objects.new("FX_face_fill", light)
    scene.collection.objects.link(obj)
    obj.parent = cam
    obj.rotation_euler = (math.radians(-12), math.radians(8), 0)  # from a little above and to the side
    return obj


SPARKLE_SECONDS = 0.45  # keep equal to fx.sparkle_frames' default


def sparkle_boxes(job, scene, cam, rigs, frames):
    """L64 (gate 9, shot 13): sparkles kept off one mid-shot box per named face, so a moving Joe, 802 and their
    tags walked under the stars. Record the screen box of EVERY visible face and tag, named or not, on every frame
    of each sparkle burst; the comp keeps every star off all of them (render.sparkle_avoid)."""
    fps_ = int(job.get("fps", 30))
    pad = float(job.get("pad_seconds", 0))
    wins = []
    for b in job.get("bursts") or []:
        if b.get("kind") == "sparkles":
            f0 = 1 + int(round((pad + float(b.get("at", 0))) * fps_))
            wins += range(max(1, f0 - 1), min(frames, f0 + int(round(SPARKLE_SECONDS * fps_)) + 1) + 1)
    if not wins:
        return []
    objs = []
    for rig in rigs.values():
        objs += [o for o in rig.children_recursive if o.type == "MESH" and re.search(r"_face(\.\d+)?$", o.name)]
    objs += [o for o in bpy.data.objects if o.type == "MESH" and o.parent is not None
             and o.parent.name.startswith("TAG_")]
    out, f_keep = [], scene.frame_current
    for f in sorted(set(wins)):
        scene.frame_set(f)
        for o in objs:
            if o.hide_render or not o.visible_get() or not o.data.vertices:
                continue
            ps = [world_to_camera_view(scene, cam, o.matrix_world @ v.co) for v in o.data.vertices]
            if min(p.z for p in ps) <= 0:
                continue
            b = (min(p.x for p in ps), 1 - max(p.y for p in ps), max(p.x for p in ps), 1 - min(p.y for p in ps))
            if b[2] < 0 or b[0] > 1 or b[3] < 0 or b[1] > 1:
                continue
            if "_face" in o.name:  # the decal is the middle of the head: pad it out to the whole head
                w_, h_ = b[2] - b[0], b[3] - b[1]
                b = (b[0] - 0.35 * w_, b[1] - 0.9 * h_, b[2] + 0.35 * w_, b[3] + 0.9 * h_)
            out.append([round(v, 3) for v in b])
    scene.frame_set(f_keep)
    uniq = sorted({tuple(b) for b in out})
    return [list(b) for b in uniq]


NIGHT_KEY = ("#AFC3FF", 12.0, 35.0)  # L63 (director, gate 9 shot 17): cool moon key, elevation in degrees
NIGHT_RIM = ("#FFD9A0", 5.0, 14.0)  # warm rim from the far end of the street


NIGHT_FACE_FILL = ("#FFE9D2", 0.3)  # L81 (p2 gate 03): warm fill on Joe, share of the moon key's irradiance. L83: softer warm (#FFD9A0 burned the close-up hoodie to S 0.70)
NIGHT_JOE_KEY = 0.4  # L83: Joe's own moon key, share of the street's key (light-linked)
# L82: an over-shoulder frames Joe as big as a close-up; under the front moon key his back blew out pink (hue 15)
NIGHT_CLOSE_SHOTS = ("CLOSE-UP", "REACTION", "INSERT", "OVER-SHOULDER")


def night_lights(scene, cam, preset, subject=None, close=False, receivers=None):
    """L63: the night key came from a fixed sun angle at 0.8, so the midnight wide measured mean luma 17
    (target 45-60). Aim the moon key from behind the camera's left at 35 degrees and add a warm rim from the far
    end of the street, both set from the camera so every night shot gets the same shape of light."""
    if preset not in ("night", "dusk"):
        return None
    scene.frame_set(1)
    fwd = cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    fwd.z = 0
    fwd = fwd.normalized() if fwd.length > 1e-4 else Vector((0, 1, 0))
    left = Vector((0, 0, 1)).cross(fwd).normalized()

    def aim(obj, src_h, elev):
        src = src_h.normalized() * math.cos(math.radians(elev)) + Vector((0, 0, math.sin(math.radians(elev))))
        obj.rotation_euler = (-src).to_track_quat("-Z", "Y").to_euler()

    keys = [o for o in scene.objects if o.type == "LIGHT" and o.data.type == "SUN" and not o.name.startswith("FX_")]
    if not keys:
        sun = bpy.data.lights.new("Sun", type="SUN")
        keys = [bpy.data.objects.new("Sun", sun)]
        scene.collection.objects.link(keys[0])
    if preset == "dusk":  # ep012 director: a low warm sun (6 degrees) from screen-right, no rim
        for i, o in enumerate(keys):
            o.data.energy = 3.5 if i == 0 else 0.0
            aim(o, left * -1.0 + fwd * 0.3, 6.0)
        return {"key": keys[0].name, "key_energy": 3.5, "rim_energy": 0.0}
    key_e = NIGHT_KEY[1] * (0.6 if close else 1.0)
    for i, o in enumerate(keys):
        o.data.color = C.hex_to_linear(NIGHT_KEY[0])[:3]
        o.data.energy = key_e if i == 0 else 0.0
        # L81: on a close shot the moon comes from the side, so a wall facing the lens stays dark (shot 27's wall
        # measured luma 142 under the front key) and the face takes the warm fill
        aim(o, (left + fwd * 0.5) if close else (-fwd + left), NIGHT_KEY[2])
    if subject is not None:
        # L81: under the blue moon alone Joe's tan hoodie and skin went grey-mauve. A warm spot from beside the lens
        # lights only him, at NIGHT_FACE_FILL of the key's irradiance, so he keeps his colours
        co = cam.matrix_world.translation
        d = max(1.0, (subject - co).length)
        sp = bpy.data.lights.new("FX_night_face", type="SPOT")
        sp.color = C.hex_to_linear(NIGHT_FACE_FILL[0])[:3]
        sp.energy = 4 * math.pi * d * d * key_e * NIGHT_FACE_FILL[1]
        sp.spot_size = math.radians(30)
        sp.spot_blend = 0.6
        so = bpy.data.objects.new("FX_night_face", sp)
        scene.collection.objects.link(so)
        so.location = co + left * 0.8 + Vector((0, 0, 0.4))
        so.rotation_euler = (subject - so.location).to_track_quat("-Z", "Y").to_euler()
        # L83 (p2 gate 04, shot 26): a 30-degree cone aimed at the chest missed the hair (near-black) and the hem
        # (a dark band like a vignette) on a close-up. The cone covers Joe's whole height at this distance
        sp.spot_size = max(math.radians(40), 2 * math.atan(3.2 / d))
        sp.spot_blend = 0.3
        if receivers is not None:  # light linking: the fill lights Joe only, so the wall behind stays night-dark
            try:
                so.light_linking.receiver_collection = receivers
            except AttributeError:
                sp.spot_size = math.radians(16)
            # L83 (p2 gate 04, shots 19/29): the full moon key from behind the lens washed his hoodie to skin
            # tone (he read as shirtless). Joe takes the moon at NIGHT_JOE_KEY of the street's key instead
            try:
                ex = bpy.data.collections.new("LL_moon_not_joe")
                ex.children.link(receivers)
                ex.collection_children[0].light_linking.link_state = "EXCLUDE"
                keys[0].light_linking.receiver_collection = ex
                jm = bpy.data.lights.new("FX_night_joe_moon", type="SUN")
                jm.color, jm.energy = keys[0].data.color, key_e * NIGHT_JOE_KEY
                jo = bpy.data.objects.new("FX_night_joe_moon", jm)
                scene.collection.objects.link(jo)
                jo.rotation_euler = keys[0].rotation_euler.copy()
                jo.light_linking.receiver_collection = receivers
            except (AttributeError, IndexError, TypeError) as e:
                print("L83 night joe moon: light linking unavailable:", e)
    rim = bpy.data.lights.new("FX_night_rim", type="SUN")
    rim.color, rim.energy = C.hex_to_linear(NIGHT_RIM[0])[:3], NIGHT_RIM[1]
    ro = bpy.data.objects.new("FX_night_rim", rim)
    scene.collection.objects.link(ro)
    aim(ro, fwd, NIGHT_RIM[2])
    return {"key": keys[0].name, "key_energy": NIGHT_KEY[1], "rim_energy": NIGHT_RIM[1]}


def mood_dressing(scene, preset):
    """L47 (director rev 3, 7.1): at night and dawn the town is lit from inside. Shop windows and door glass glow
    warm (#FFB35C, strength 6 at night, 1.5 at dawn), every lamp bulb glows and throws a warm pool on the ground,
    and Guest tags glow (1.5) so the numbers read at phone size."""
    if preset not in ("night", "dawn", "dusk"):
        return
    night = preset in ("night", "dusk")  # dusk (ep012 6.x): porch lamp on with its warm pool
    glow = C.material("#FFB35C", 0.5, emissive=6.0 if night else 1.5)
    bulb = C.material("#FFE2A8", 0.5, emissive=8.0 if night else 2.0)
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            continue
        n = o.name.lower()
        if n.startswith("bld_") and (re.search(r"_window(\.\d+)?$", n) or "door_glass" in n):
            o.data.materials.clear()
            o.data.materials.append(glow)
        elif "lamp" in n and ("bulb" in n or "head" in n or "globe" in n):
            o.data.materials.clear()
            o.data.materials.append(bulb)
            if night:
                ld = bpy.data.lights.new(f"FX_pool_{o.name}", type="POINT")
                ld.energy, ld.color, ld.shadow_soft_size = 180.0, (1.0, 0.78, 0.5), 0.6
                lo = bpy.data.objects.new(f"FX_pool_{o.name}", ld)
                scene.collection.objects.link(lo)
                lo.location = o.matrix_world.translation + Vector((0, 0, -0.3))
    tag_mat = C.material("#FFFFFF", 0.5, emissive=1.5)
    for o in bpy.data.objects:
        if o.type == "MESH" and o.parent is not None and o.parent.name.startswith("TAG_") and night:
            for slot in o.material_slots:
                if slot.material and slot.material.name.startswith("#FFFFFF"):
                    slot.material = tag_mat


def add_sun_disk(scene, coll):
    """A visible cartoon sun: a bright disk with a soft halo, up and to one side of where the camera
    looks, far behind everything, so wide and low shots show a sun in the sky."""
    cam = scene.camera
    if cam is None:
        return
    fwd = cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    flat = Vector((fwd.x, fwd.y, 0))
    if flat.length < 1e-3 or fwd.z < -0.6:  # looking straight down: no sky in frame
        return
    flat.normalize()
    right = Vector((flat.y, -flat.x, 0))
    pitch = math.asin(max(-1.0, min(1.0, fwd.z)))
    vfov = getattr(cam.data, "angle_y", 0.9) or 0.9
    elev = pitch + vfov * 0.36
    d = 320.0
    hz = math.cos(elev) * d
    pos = cam.location + flat * hz + right * hz * 0.18 + Vector((0, 0, math.sin(elev) * d))
    disk = C.material("#FFF3B0", 0.5, emissive=6.0)
    halo = C.material("#FFE9A0", 0.5, emissive=1.2)
    o = C.make_sphere("FX_sun_disk", (14, 14, 14), pos, disk, coll)
    o.visible_shadow = False
    h = C.make_sphere("FX_sun_halo", (24, 24, 24), pos + (cam.location - pos).normalized() * 30, halo, coll)
    h.visible_shadow = False
    try:
        h.active_material.blend_method = "BLEND"
        h.active_material.surface_render_method = "BLENDED"
    except AttributeError:
        pass
    for n in h.active_material.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Alpha"].default_value = 0.35


def add_backdrop(job):
    coll = bpy.data.collections.new("TOWN_BACKDROP")
    bpy.context.scene.collection.children.link(coll)
    K.use_collection(coll)
    K.town_backdrop(f"bd_{job['set_id']}", y_from=48, y_to=170, x_half=90, seed=hash(job["set_id"]) % 97,
                    clear=[(-34, 34, -30, 47)])
    # Side rows so diagonal plates also see town, not void.
    for side, x0 in (("l", -95), ("r", 35)):
        rnd = random.Random(len(job["set_id"]) + (1 if side == "r" else 0))
        for i in range(5):
            for j in range(3):
                x = x0 + j * 20 + rnd.uniform(-2, 2)
                y = -20 + i * 14
                h = rnd.choice((7, 9, 11))
                K.box(f"SET_bd_{side}{i}{j}", (10, 9, h), (x, y, h / 2), rnd.choice(K.HOUSE_COLORS))
                K.wedge(f"SET_bd_{side}{i}{j}_roof", 10.8, 9.8, 3, (x, y, h), rnd.choice(K.ROOF_COLORS))


def append_character(member: dict):
    coll_name = member["collection"]
    with bpy.data.libraries.load(member["blend"], link=False) as (src, dst):
        if coll_name not in src.collections:
            raise KeyError(f"{member['blend']} has no collection {coll_name}")
        dst.collections = [coll_name]
    coll = dst.collections[0]
    bpy.context.scene.collection.children.link(coll)
    rig = next(o for o in coll.all_objects if o.type == "ARMATURE" and o.name.startswith(member["rig"]))
    return coll, rig


def build_generated(member: dict):
    """Extras, the hidden murderer and new characters: the R15 body (same bones as the cast). Nobody in a
    render is on the old R6 body any more (goopie review: one body style everywhere)."""
    import build_cast as BC

    coll = bpy.data.collections.new(f"CHAR_{member['uid']}")
    bpy.context.scene.collection.children.link(coll)
    spec = dict(member["spec"], id=member["uid"])
    cols = spec.get("colors", {})
    spec.setdefault("signature_color", cols.get("torso", "#FFFFFF"))
    ch = BC.build_r15(spec, member["r6"], coll, member["face_png"])
    rig = ch.rig(f"RIG_{member['uid']}")
    for o in coll.objects:
        if o.name == f"{member['uid']}_face":
            o.name = f"{member['uid']}_face"
    return coll, rig


# ---------------------------------------------------------------- faces

def face_objects(coll):
    return [o for o in coll.all_objects if o.name.endswith("_face") and o.type == "MESH"]


def set_face(face_obj, png):
    if not png or not os.path.isfile(png):
        return
    mat = face_obj.active_material
    if mat is None or not mat.use_nodes:
        return
    tex = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"), None)
    if tex:
        mat = mat.copy()
        face_obj.active_material = mat
        tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE")
        tex.image = bpy.data.images.load(png, check_existing=True)


def face_track(face_obj, png, spans, proud=0.003):
    """A hard face swap (no blend) shown only during spans [(f0, f1), ...]: a copy of the face decal with that
    face, set a hair in front of the base face (and its blinks) so it covers them while shown."""
    if not spans or not png or not os.path.isfile(png):
        return None
    ov = face_obj.copy()
    ov.animation_data_clear()  # a copy shares the base face's action: keying one toggled both (faces blinked out)
    ov.data = face_obj.data.copy()
    ov.name = face_obj.name + "_" + os.path.splitext(os.path.basename(png))[0]
    for c in face_obj.users_collection:
        c.objects.link(ov)
    set_face(ov, png)
    ov.matrix_parent_inverse = face_obj.matrix_parent_inverse.copy()
    if ov.data.polygons:
        n = ov.data.polygons[0].normal.copy()
        for v in ov.data.vertices:
            v.co += n * proud
    ov.hide_render = True
    ov.keyframe_insert("hide_render", frame=1)
    for f0, f1 in spans:
        ov.hide_render = False
        ov.keyframe_insert("hide_render", frame=max(1, f0))
        ov.hide_render = True
        ov.keyframe_insert("hide_render", frame=max(f0 + 1, f1))
    return ov


def flat_face_decals(colls: dict):
    """L29 (gate): black eyes rendered at luma ~55 (texture 17) because the decal kept the BSDF's specular and
    reflected the sky. Face decals are matte with no specular, so their blacks stay black under any light."""
    done = set()
    for o in [o for o in bpy.data.objects if o.type == "MESH" and "_face" in o.name]:  # base, blinks, swaps
        for slot in o.material_slots:
            m = slot.material
            if m is None or not m.use_nodes or m.name in done:
                continue
            done.add(m.name)
            for n in m.node_tree.nodes:
                if n.type != "BSDF_PRINCIPLED":
                    continue
                n.inputs["Roughness"].default_value = 1.0
                for name in ("Specular IOR Level", "Specular", "Coat Weight", "Sheen Weight"):
                    if name in n.inputs:
                        n.inputs[name].default_value = 0.0


def face_gaps(colls: dict, frames: int) -> list:
    """(face, frame) pairs where the base face, its blink and every swap layer are all hidden."""
    scene, out = bpy.context.scene, []
    layers = {}
    for coll in colls.values():
        for fo in face_objects(coll):
            layers[fo.name] = [o for o in coll.all_objects if o.name == fo.name or o.name.startswith(fo.name + "_")]
    seen = {name: [] for name in layers}
    for f in range(1, frames + 1):
        scene.frame_set(f)
        for name, objs in layers.items():
            seen[name].append(any(not o.hide_render for o in objs))
    scene.frame_set(1)
    for name, vis in seen.items():
        if any(vis):  # a face hidden on purpose for the whole shot (hands-only shots) is not a gap
            out += [(name, f + 1) for f, v in enumerate(vis) if not v]
    return out


def add_blinks(face_obj, blink_png, frames, fps, seed, sleeping=False):
    """Every visible character blinks every 2-4 s (randomized) unless sleeping."""
    if sleeping or not blink_png or not os.path.isfile(blink_png):
        return 0
    blink = face_obj.copy()
    blink.data = face_obj.data.copy()  # own mesh: the material slot lives on the mesh, so sharing it closed every eye
    blink.name = face_obj.name + "_blink"
    for c in face_obj.users_collection:
        c.objects.link(blink)
    set_face(blink, blink_png)
    blink.matrix_parent_inverse = face_obj.matrix_parent_inverse.copy()
    rnd = random.Random(seed)
    t = rnd.uniform(0.4, 2.0)
    n = 0
    blink.hide_render = True
    blink.keyframe_insert("hide_render", frame=1)
    face_obj.hide_render = False
    face_obj.keyframe_insert("hide_render", frame=1)
    while t * fps < frames - 3:
        f = int(t * fps) + 1
        for obj, hidden_during in ((blink, False), (face_obj, True)):
            obj.hide_render = hidden_during
            obj.keyframe_insert("hide_render", frame=f)
            obj.hide_render = not hidden_during
            obj.keyframe_insert("hide_render", frame=f + max(2, int(0.12 * fps)))
        n += 1
        t += rnd.uniform(2.0, 4.0)
    return n


# ---------------------------------------------------------------- geometry helpers

def head_point(rig, top=False):
    pb = rig.pose.bones.get("Head")
    if pb is None:
        return rig.matrix_world.translation + Vector((0, 0, 2))
    return rig.matrix_world @ (pb.tail if top else (pb.head + pb.tail) / 2)


def _is_crowd_rig(rig) -> bool:
    n = rig.name.lower()
    return n.startswith(("rig_crowd", "rig_extra"))


def rig_bounds(rig) -> tuple[float, float]:
    """Lowest and highest world z of the meshes the rig carries (body, hair, hat), as posed now."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    zs = []
    for o in rig.children_recursive:
        if o.type != "MESH" or o.name.startswith("FX_") or o.hide_render:
            continue
        ev = o.evaluated_get(dg)
        zs += [(ev.matrix_world @ Vector(c)).z for c in ev.bound_box]
    if not zs:
        h = head_point(rig, top=True).z
        return rig.matrix_world.translation.z, h
    return min(zs), max(zs)


def hand_point(rig, side="R"):
    pb = rig.pose.bones.get(f"Arm.{side}")
    if pb is None:
        return head_point(rig)
    return rig.matrix_world @ pb.tail


def face_camera(rig, cam_loc):
    d = Vector(cam_loc) - rig.location
    rig.rotation_euler = (0, 0, math.atan2(d.x, -d.y))


def place_camera(job, subjects, cam_obj, shot, frames, fps, focus_rig, other_rig):
    """Start from the plate's position and look-at point, then apply the shot type."""
    if shot == "LOOP" and job.get("loop_shot") not in (None, "LOOP"):
        shot = job["loop_shot"]
    P, T = Vector(job["plate"]["loc"]), Vector(job["plate"]["target"])
    lens = job["plate"].get("lens", 24)
    flat = Vector((P.x - T.x, P.y - T.y, 0))
    if flat.length < 1e-3:
        flat = Vector((0, -1, 0))
    flat.normalize()
    if focus_rig is not None:
        face = head_point(focus_rig)
        chest = focus_rig.matrix_world.translation + Vector((0, 0, max(1.2, face.z - focus_rig.location.z - 1.6)))
        # Look from in front of the subject, nudged toward the plate side.
        fwd = focus_rig.matrix_world.to_3x3() @ Vector((0, -1, 0))
        fwd.z = 0
        if fwd.length > 1e-3:
            fwd.normalize()
            flat = (flat * 0.45 + fwd * 0.55).normalized()
    else:
        face = T
        chest = T
    tag_focus = False
    # L49: a hopping focus character's close framing includes its hop apex (2035's head left the top of 11.2)
    focus_hops = any(a.get("who") == job.get("focus") and a.get("act") in ("hop", "circle_jump", "jump", "hop_travel")
                     for a in job.get("actions", []))
    if focus_rig is not None:
        base_z, top_z = rig_bounds(focus_rig)
        body_s = max(0.2, (top_z - base_z) / 5.6)  # 1.0 for a full-size R6 with hair (feet to hair top about 5.6)
        top_z += 0.1 * body_s
        head_top0 = top_z
        tagged = {m.get("uid") for m in job.get("cast", []) if m.get("tag") is not None}
        tag_focus = job.get("focus") in tagged and (not job.get("hide_tags") or job.get("focus") in job.get("show_tags", []))
        if job.get("focus") in tagged and (not job.get("hide_tags") or job.get("focus") in job.get("show_tags", [])):
            top_z += TAG_HEIGHT + 2.3  # the tag is part of the subject: inside the frame even at the hop apex (G3)
        if os.environ.get("CUBERTON_CAM_DEBUG"):
            C.log(f"frame {focus_rig.name}: base {base_z:.2f} top {top_z:.2f} scale {body_s:.2f} face {face.z:.2f}")

    group = [r for r in (subjects or []) if r is not None and hasattr(r, "pose")
             and not r.name.startswith("RIG_bg")]

    def span_frame(flat, lo_z, hi_z, lens, look_down=-0.05, min_span=0.5):
        """Fit the vertical span lo_z..hi_z into the portrait frame (the sensor's 36 mm maps to the height),
        so heads are never cut off at the top. min_span keeps small characters (kids, pets) in their world."""
        fov = 2 * math.atan(18.0 / lens)
        if hi_z - lo_z < min_span:
            lo_z = max(base_z - 0.2, hi_z - min_span)
            hi_z = lo_z + min_span
        span = max(0.5, hi_z - lo_z) * 1.08
        d = (span / 2) / math.tan(fov / 2)
        mid = (lo_z + hi_z) / 2
        tgt = Vector((face.x, face.y, mid))
        return tgt + flat * d + Vector((0, 0, d * look_down)), tgt

    def frame_for(flat):
        lens = job["plate"].get("lens", 24)
        moves = []
        if shot in ("WIDE", "LOOP"):
            # a far plate target (townhall_long looks 150 units up the street) made clear_camera walk the
            # camera back from the far end into a shop wall; aim at a point 24 units ahead instead
            d_pt = T - P
            loc, tgt = P, (P + d_pt.normalized() * min(d_pt.length, 24.0)) if d_pt.length > 1e-3 else T
            if job.get("wide_target"):
                tgt = Vector(job["wide_target"])
            if job.get("wide_loc"):
                loc = Vector(job["wide_loc"])
            elif focus_rig is not None:
                # L26: the creep runs toward the plate's centre line, so a focus character standing off to
                # the side drifts to the frame edge (Joe at x 0.04, shot 3). Pan until the focus sits inside the
                # middle third of the frame width, so the push-in keeps the shoulders off the edge.
                dirn = (tgt - loc).normalized()
                side = dirn.cross(Vector((0, 0, 1))).normalized()
                rel = focus_rig.matrix_world.translation - loc
                depth = rel.dot(dirn)
                fov_w = 2 * math.atan(math.tan(math.atan(18.0 / lens)) * 9 / 16)
                half_w = depth * math.tan(fov_w / 2)
                lat = rel.dot(side)
                if depth > 1 and abs(lat) > 0.35 * half_w:
                    excess = lat - math.copysign(0.35 * half_w, lat)
                    tgt = tgt + side * excess * ((tgt - loc).length / depth)
        elif shot == "MEDIUM" and focus_rig is not None and len(group) >= 2 and _is_crowd_rig(focus_rig):
            # review 5: a group of townsfolk, mid-thigh up, slightly low, every head in frame
            lens = 32
            g_lo = min(rig_bounds(r)[0] for r in group)
            g_hi = max(rig_bounds(r)[1] for r in group)
            xs = [r.matrix_world.translation for r in group]
            ctr = sum(xs, Vector()) / len(xs)
            side = Vector((-flat.y, flat.x, 0))
            width = max(abs((x - ctr).dot(side)) for x in xs) * 2 + 3.0
            fov = 2 * math.atan(18.0 / lens)
            fov_w = 2 * math.atan(math.tan(fov / 2) * 9 / 16)
            lo, hi = g_lo + 1.6 * body_s, g_hi + 0.6 * body_s
            d = max(((hi - lo) * 1.1 / 2) / math.tan(fov / 2), (width / 2) / math.tan(fov_w / 2))
            tgt = Vector((ctr.x, ctr.y, (lo + hi) / 2))
            loc = tgt + flat * d + Vector((0, 0, -0.06 * d))
        elif shot == "MEDIUM" and focus_rig is not None:
            # goopie review: the subject fills 40-55% of the frame width, with set around them
            lens = 28
            loc, tgt = span_frame(flat, base_z - 1.4 * body_s, top_z + 1.8 * body_s, lens, min_span=9.0)
        elif shot == "MEDIUM":
            loc, tgt, lens = chest + flat * 8.0 + Vector((0, 0, 0.8)), chest + Vector((0, 0, 0.4)), 35
        elif shot == "REACTION" and focus_rig is not None:
            # A REACTION must not look like the CLOSE-UP beside it: swing about 35 degrees to the other
            # side, tighter on the face, from a touch lower (head height, tilted up).
            lens = 45
            ang = math.radians(28 if (job.get("index", 0) % 2) else -28)
            rot = Vector((flat.x * math.cos(ang) - flat.y * math.sin(ang),
                          flat.x * math.sin(ang) + flat.y * math.cos(ang), 0)).normalized()
            if tag_focus:  # L46: a tagged Guest reaction is framed like its close-up (tag ~24%, face ~45%)
                loc, tgt = span_frame(rot, head_top0 - 5.1 * body_s, head_top0 + TAG_HEIGHT + 1.4, lens, min_span=2.6)
            else:
                lo_z, hi_z = base_z + 2.63 * body_s, top_z + 0.53 * body_s
                if focus_hops:  # L49 apex room on top; L51: matching room below keeps the resting face off the caption band
                    hi_z += 1.6 * body_s  # L51: in body scale (a flat 1.6 pushed the small dog's face onto the captions)
                    lo_z -= 0.15 * (hi_z - lo_z)
                loc, tgt = span_frame(rot, lo_z, hi_z, lens, look_down=0.02, min_span=3.0)  # review 5: eye level
        elif shot == "CLOSE-UP" and focus_rig is not None:
            # Head and shoulders, with headroom: chest line to just above the hat.
            lens = 40
            # gate G4 / FIX #12: chin well off the frame middle; eye line above centre (was chin at 50%)
            if tag_focus:  # L19/L46: waist to hop apex; resting tag ~24% from the top, face ~45% (both off the caption band)
                loc, tgt = span_frame(flat, head_top0 - 5.1 * body_s, head_top0 + TAG_HEIGHT + 1.4, lens, min_span=2.6)
            else:
                # L9 revised: chin 56-59% from the top (face clear of the fixed caption band, shoulders fill it).
                # L51: 15% wider about the chin line so Joe's hair stays 3%+ inside the side edges (was 2.7..0.1)
                lo_c, hi_c = top_z - 2.88 * body_s, top_z + 0.34 * body_s
                if job.get("joe_tag_flicker") is not None and job.get("focus") == "narrator_extra":
                    # L81 (p2 gate 03, shot 27): Joe's flicker tag is part of the close-up: room for it above the
                    # hair (his hair touched the top edge and the tag was cut). Eyes land about 38-42% from the top
                    lo_c, hi_c = top_z - 3.8 * body_s, top_z + TAG_HEIGHT + 0.75 * body_s
                if job.get("cu_widen"):  # L62: chest-up = a wider span scaled about the chin line (57.5% from the top)
                    k, a = float(job["cu_widen"]), hi_c - 0.575 * (hi_c - lo_c)
                    lo_c, hi_c = a - 0.425 * (hi_c - lo_c) * k, a + 0.575 * (hi_c - lo_c) * k
                loc, tgt = span_frame(flat, lo_c, hi_c, lens, min_span=2.6)
        elif shot in ("CLOSE-UP", "REACTION"):
            loc, tgt, lens = face + flat * 8.5 + Vector((0, 0, 0.3)), face + Vector((0, 0, -0.7)), 50
        elif shot == "INSERT":
            prop = job.get("_insert_point")
            if prop:
                p = Vector(prop)
                loc, tgt, lens = p + flat * 4.5 + Vector((0, 0, 1.2)), p, 40
            else:  # no prop to show: hands and face together, from a little above
                p = (hand_point(focus_rig) + face) / 2 if focus_rig else T
                loc, tgt, lens = p + flat * 6.5 + Vector((0, 0, 1.6)), p, 40
        elif shot == "HIGH ANGLE":
            loc, tgt, lens = chest + flat * 7.0 + Vector((0, 0, 7.0)), chest, 30
        elif shot == "LOW ANGLE":
            loc, tgt, lens = chest + flat * 8.0 + Vector((0, 0, -chest.z + 0.8)), face + Vector((0, 0, 0.2)), 28
        elif shot == "DICE LOW":
            loc, tgt, lens = chest + flat * 4.0, face, 28
            loc.z = 0.9
        elif shot == "TOP-DOWN":
            c = chest if focus_rig else T
            loc, tgt, lens = Vector((c.x, c.y - 0.5, c.z + 26)), Vector((c.x, c.y, 0)), 30
        elif shot == "OVER-SHOULDER":
            if other_rig is not None and focus_rig is not None:
                a = head_point(other_rig)
                b = head_point(focus_rig)
                d = (a - b)
                d.z = 0
                d.normalize()
                side = Vector((-d.y, d.x, 0)) * 0.9
                loc, tgt, lens = a + d * 2.2 + side + Vector((0, 0, 0.5)), b, 40
            else:
                loc, tgt, lens = face + flat * 7.5 + Vector((1.2, 0, 0.8)), face + Vector((0, 0, -0.6)), 35
        elif shot == "PULL-BACK REVEAL":
            start = (face + flat * 6.5, face + Vector((0, 0, -0.55)))
            if tag_focus:  # L8: the opening tight frame keeps the hopping tag inside the top margin
                start = (face + flat * 11.0, face + Vector((0, 0, -0.5)))  # L46: face ~44%, hop tag inside 5%
            # L41: townhall_long's target is 150 units up the street; clear_camera(P, T) then walked the camera
            # back from the far end to the town hall wall (108 units out). Aim 24 units ahead, as WIDE does.
            d_pt = T - P
            end_loc, end_tgt = P, (P + d_pt.normalized() * min(d_pt.length, 24.0)) if d_pt.length > 1e-3 else T
            loc, tgt = end_loc, end_tgt
            moves = [(1, start[0], start[1], 50), (frames, end_loc, end_tgt, job["plate"].get("lens", 24))]
        elif shot == "REVEAL HOLD":
            end_loc = chest + flat * 8.0 + Vector((0, 0, 0.8))
            loc, tgt = P, T
            moves = [(1, P, T, job["plate"].get("lens", 24)), (frames, end_loc, chest + Vector((0, 0, 0.4)), 35)]
        else:
            loc, tgt = P, T
        return loc, tgt, lens, moves

    loc, tgt, lens, moves = frame_for(flat)
    if shot not in ("WIDE", "LOOP", "TOP-DOWN") and focus_rig is not None:
        # Try a few angles around the subject; take the first with nothing between camera and subject.
        paths = rig_paths(frames)
        # Pass 1: from the front half, nobody between us and the subject AND nobody big in the foreground.
        # Pass 2 (as before): any side, only the line to the subject must be clear.
        passes = [(lift, ang, True) for lift in (0.0, 2.5) for ang in (0, 25, -25, 45, -45)] + \
                 [(lift, ang, False) for lift in (0.0, 2.5, 5.0) for ang in (0, 25, -25, 45, -45, 70, -70)]
        for lift, ang, strict in passes:
            r = math.radians(ang)
            f2 = Vector((flat.x * math.cos(r) - flat.y * math.sin(r), flat.x * math.sin(r) + flat.y * math.cos(r), 0))
            cand = list(frame_for(f2))
            cand[0] = Vector(cand[0]) + Vector((0, 0, lift))
            if cand[3]:
                cand[3] = [(f, Vector(cl) + Vector((0, 0, lift)), t, ln) for f, cl, t, ln in cand[3]]
            prop_only = shot == "INSERT" and bool(job.get("_insert_point"))
            free = line_is_free(Vector(cand[0]), Vector(cand[1]), focus_rig, prop_only,
                                job.get("_prop_names", ())) and \
                (not strict or nobody_in_front(Vector(cand[0]), Vector(cand[1]), cand[2], focus_rig, paths))
            if os.environ.get("CUBERTON_CAM_DEBUG"):
                C.log(f"cam try {ang} lift {lift}: {tuple(round(x, 1) for x in cand[0])} free={free}")
            if free:
                loc, tgt, lens, moves = cand
                break
    if shot in ("WIDE", "LOOP", "TOP-DOWN"):
        # A plate camera can sit inside a character standing on a mark: hide that one (else the frame is the
        # inside of a head). Measured at the first frame.
        for rig in [o for o in bpy.data.objects if o.type == "ARMATURE"]:
            for ch in rig.children_recursive:
                if ch.type != "MESH" or ch.hide_render:
                    continue
                pts = [ch.matrix_world @ Vector(c) for c in ch.bound_box]
                lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
                hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
                if all(lo[i] - 1.0 <= loc[i] <= hi[i] + 1.0 for i in range(3)):
                    C.log(f"plate camera is inside {rig.name}; hiding it for this shot")
                    for m in rig.children_recursive:
                        m.hide_render = True
                    break
    loc, tgt = Vector(loc), Vector(tgt)
    if job.get("orbit"):  # director: swing round the focus by yaw (+ = counter-clockwise from above), set height
        yaw, h = job["orbit"]
        off = Matrix.Rotation(math.radians(yaw), 3, "Z") @ (loc - tgt)
        base_z = focus_rig.matrix_world.translation.z if focus_rig is not None else 0.0
        z0 = loc.z
        loc = tgt + off
        loc.z = z0 if h is None else base_z + float(h) * UNITS_PER_M  # L62: null height keeps the framing's own
    if job.get("lens") and not job.get("cam"):  # same framing, new lens: distance scales with the focal length
        loc = tgt + (loc - tgt) * (float(job["lens"]) / lens)
        lens = float(job["lens"])
        moves = []
    if job.get("cam"):  # an exact camera (matched frames: L38 match_cam copies it from another shot)
        loc, tgt, lens = Vector(job["cam"]["loc"]), Vector(job["cam"]["target"]), float(job["cam"]["lens"])
        moves = []
    if job.get("frame_x") is not None and not job.get("cam"):  # director: subject on a third (17.1: x 0.62-0.70)
        d = Vector(tgt) - Vector(loc)
        side = d.normalized().cross(Vector((0, 0, 1))).normalized()  # screen-right
        hfov = 2 * math.atan(math.tan(math.atan(18.0 / lens)) * 9 / 16)
        shift = (float(job["frame_x"]) - 0.5) * 2 * d.length * math.tan(hfov / 2)
        loc, tgt = Vector(loc) - side * shift, Vector(tgt) - side * shift
        moves = []
    if job.get("wide_target_end"):  # director rev 3 (20.1): creep in while the aim tilts up to an empty spot
        dur = max(1, frames - 1) / float(fps)
        end_loc = Vector(loc) + (Vector(tgt) - Vector(loc)) * float(job.get("creep_per_s", CREEP_PER_S)) * dur
        moves = [(1, Vector(loc), Vector(tgt), lens), (frames, end_loc, Vector(job["wide_target_end"]), lens)]
    want = (Vector(loc) - Vector(tgt)).length
    if not job.get("reflection"):  # L80: the reflection's target sits behind the (not yet built) glass, inside the
        # set; clearing pushed the lens up to the glass. The reflection panel hides the set behind it anyway
        loc = clear_camera(Vector(loc), Vector(tgt))
    got = (Vector(loc) - Vector(tgt)).length
    if want > 1e-3 and got < want * 0.9:  # pushed in by a wall: widen the lens to keep the framing
        lens = max(16.0, lens * got / want)
    cam_obj.location = loc
    if os.environ.get("CUBERTON_CAM_DEBUG"):
        dg = bpy.context.evaluated_depsgraph_get()
        for dz in (0.0, 5.0, 15.0):
            d = (Vector(tgt) + Vector((0, 0, dz)) - Vector(loc)).normalized()
            hit = bpy.context.scene.ray_cast(dg, Vector(loc), d)
            C.log(f"cam ray dz {dz}: hit {hit[0]} {hit[4].name if hit[0] else ''} at {tuple(round(x, 1) for x in hit[1])}")
    C.look_at(cam_obj, tgt)
    cam_obj.data.lens = lens
    if focus_rig is not None and shot not in ("WIDE", "LOOP", "TOP-DOWN", "HIGH ANGLE"):
        # Light background blur, focused on the subject's face (the format's look; not on wides).
        cam_obj.data.dof.use_dof = True
        cam_obj.data.dof.focus_distance = max(0.5, (Vector(loc) - face).length)
        # L77 (part 2 gate 01, shot 42): a fixed focus distance stays where the move started, so a pull-back left
        # the foreground crowd sharp and Joe soft. Focus on an empty at the face that rides with the subject.
        fe = bpy.data.objects.new("FOCUS_face", None)
        bpy.context.scene.collection.objects.link(fe)
        fe.location = face
        fe.parent = focus_rig
        fe.matrix_parent_inverse = focus_rig.matrix_world.inverted()
        cam_obj.data.dof.focus_object = fe
        cam_obj.data.dof.aperture_fstop = LOOK["fstop_close"] if shot in ("CLOSE-UP", "REACTION", "INSERT") else LOOK["fstop_medium"]
    if moves:
        for f, ml, t, ln in moves:
            cam_obj.location = clear_camera(Vector(ml), Vector(t))
            C.look_at(cam_obj, t)
            cam_obj.data.lens = ln
            cam_obj.keyframe_insert("location", frame=f)
            cam_obj.keyframe_insert("rotation_euler", frame=f)
            cam_obj.data.keyframe_insert("lens", frame=f)
        for fc in _fcurves(cam_obj) + _fcurves(cam_obj.data):
            for kp in fc.keyframe_points:
                kp.interpolation = "SINE"
    else:
        move_camera(job, cam_obj, Vector(tgt), frames, fps, focus_rig)
    return {"loc": [round(x, 2) for x in loc], "target": [round(x, 2) for x in tgt], "lens": lens}


# ---------------------------------------------------------------- camera moves (Goopie-Motion-Specs v2, section 2)

CREEP_PER_S = 0.05  # 2b: linear 4-6% scale per second, no easing
PULL_PER_S = 0.06
PUNCH_PCT, PUNCH_F30, PUNCH_HOLD_F30 = 0.18, 5, 4  # 2c: +10-30% over 4-7 f (sine bell), then a dead hold


def _key_cam(cam_obj, f, rot=False):
    cam_obj.keyframe_insert("location", frame=f)
    cam_obj.data.keyframe_insert("lens", frame=f)
    if rot:
        cam_obj.keyframe_insert("rotation_euler", frame=f)


def _interp(cam_obj, kind="LINEAR", easing=None):
    for fc in _fcurves(cam_obj) + _fcurves(cam_obj.data):
        for kp in fc.keyframe_points:
            kp.interpolation = kind
            if easing:
                kp.easing = easing



# ---------------------------------------------------------------- Everyone Is a Guest: number tags and poofs

TAG_FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "resource", "fonts", "cuberton",
                        "Fredoka-Bold.ttf")
TAG_HEIGHT = 0.95  # above the top of the head
CHIN_BAND = (0.56, 0.59)  # L9: person close-up/reaction chin, fraction from the top (clears the captions)
CAPTION_BAND = (0.60, 0.72)  # caption band, fraction of the frame height from the top (L19, L46)


def _tag_text(name, body, coll, mat, offset=0.0, z=0.0, bevel=0.0, scale=1.0):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    if os.path.isfile(TAG_FONT):
        cu.font = bpy.data.fonts.load(TAG_FONT, check_existing=True)
    cu.size, cu.align_x, cu.align_y = 0.62, "CENTER", "CENTER"
    cu.extrude, cu.offset = 0.015, offset
    if bevel:  # the black outline: a round bevel around the glyphs (a curve offset tore up small digits: "54°")
        cu.bevel_depth, cu.bevel_resolution = bevel, 3
    ob = bpy.data.objects.new(name, cu)
    ob.data.materials.append(mat)
    ob.location.z = z
    ob.scale = (scale, scale * 1.08 if scale != 1.0 else 1.0, 1.0)  # the outline: a fatter black copy behind
    coll.objects.link(ob)
    return ob


def _tag_frame(name, coll, mat, bevel, z=0.0):
    """The EMPTY tag: a rounded pill outline where the number would be."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", bevel, 2
    sp = cu.splines.new("POLY")
    w, h = 0.55, 0.3
    pts = [(-w, -h), (w, -h), (w, h), (-w, h)]
    sp.points.add(len(pts) - 1)
    for p_, (x, y) in zip(sp.points, pts):
        p_.co = (x, y, 0, 1)
    sp.use_cyclic_u = True
    ob = bpy.data.objects.new(name, cu)
    ob.data.materials.append(mat)
    ob.location.z = z
    coll.objects.link(ob)
    return ob


TAG_UNITS_PER_PX = 0.62 / 256  # tag_cards.EM_PX px = the old 0.62-unit text size


def _tag_card(name, coll, png):
    """L52: the number as a flat card (white digits, true offset black outline) drawn by tag_cards.py."""
    img = bpy.data.images.load(png, check_existing=True)
    w, h = (img.size[0] * TAG_UNITS_PER_PX / 2, img.size[1] * TAG_UNITS_PER_PX / 2)
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for li, co in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = co
    mat = bpy.data.materials.get(f"TAGCARD_{os.path.basename(png)}")
    if mat is None:
        mat = bpy.data.materials.new(f"TAGCARD_{os.path.basename(png)}")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image, tex.interpolation, tex.extension = img, "Linear", "CLIP"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        for name_in in ("Emission Color", "Emission"):
            if name_in in bsdf.inputs:
                nt.links.new(tex.outputs["Color"], bsdf.inputs[name_in])
                break
        bsdf.inputs["Emission Strength"].default_value = 0.6
        bsdf.inputs["Roughness"].default_value = 1.0
        for spec_in in ("Specular IOR Level", "Specular"):  # gate 07: the sheen lifted the black outline to grey
            if spec_in in bsdf.inputs:
                bsdf.inputs[spec_in].default_value = 0.0
                break
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            try:
                setattr(mat, attr, val)
                break
            except (AttributeError, TypeError):
                continue
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def make_tag(uid, rig, value, cam, coll, card_dir=None):
    """A floating number tag over a Guest's head that always faces the camera. value '' = the EMPTY tag."""
    white, black = C.material("#FFFFFF", 0.5, emissive=0.6), C.material("#111214", 0.6)
    root = bpy.data.objects.new(f"TAG_{uid}", None)
    coll.objects.link(root)
    c = root.constraints.new("COPY_LOCATION")
    c.target, c.subtarget, c.head_tail, c.use_offset = rig, "Head", 1.0, True
    root.location = (0, 0, TAG_HEIGHT)
    r = root.constraints.new("COPY_ROTATION")
    r.target = cam
    if card_dir:  # L52: a 2D card; the 3D text outline tore 8s and 9s (gate 06). L59: the EMPTY tag too
        parts = [_tag_card(f"TAG_{uid}_card", coll, os.path.join(card_dir, f"{value or '_empty'}.png"))]
    elif value == "":  # Joe's faint flicker (beat 20) keeps the thin frame
        parts = [_tag_frame(f"TAG_{uid}_out", coll, black, 0.07, -0.02), _tag_frame(f"TAG_{uid}_in", coll, white, 0.035)]
    else:
        parts = [_tag_text(f"TAG_{uid}_out", value, coll, black, 0.0, -0.1, scale=1.16),
                 _tag_text(f"TAG_{uid}_in", value, coll, white)]
    for o in parts:
        o.parent = root
        o.visible_shadow = False  # gate G9 / L24: a floating tag never casts a shadow on the set
    return root, parts


def _hide_all(objs, frame, hidden):
    for o in objs:
        o.hide_render = hidden
        o.keyframe_insert("hide_render", frame=frame)


def _tag_occluded(scene, cam, root) -> bool:
    """Any of the tag card's centre and four inset corners is hidden behind other geometry."""
    card = next((c for c in root.children if c.type == "MESH"), None)
    if card is None:
        return False
    own = {root, *root.children_recursive}
    eye = cam.matrix_world.translation
    ctr = card.matrix_world.translation
    pts = [ctr] + [ctr + (card.matrix_world @ v.co - ctr) * 0.8 for v in card.data.vertices]
    dg = bpy.context.evaluated_depsgraph_get()
    for pt in pts:
        d = pt - eye
        hit, _loc, _n, _i, ob, _m = scene.ray_cast(dg, eye, d.normalized(), distance=d.length - 0.05)
        if hit and ob is not None and ob.original not in own and not ob.hide_render:
            return True
    return False


def drop_crowd_tags(job, rigs, cam, frames):
    """L19: a crowd Guest's tag that lands on the caption band (60-72% from the top) or over a nearer face in any
    sampled frame is removed. Named Guests (g_*) keep theirs; the preflight then fails if a named tag still clashes."""
    scene = bpy.context.scene
    named = {m.get("uid") for m in job["cast"] if str(m.get("uid", "")).startswith("g_")}
    roots = [o for o in bpy.data.objects if o.name.startswith("TAG_") and o.type == "EMPTY"
             and o.name[4:] not in named and o.name != "TAG_joe"]
    bad = set()
    h_px = job.get("resolution", [1080, 1920])[1]
    moving = any(any(fc.data_path == "location" for fc in _fcurves(r)) for r in rigs.values())
    # reviewer (d): a travelling Guest can carry its tag to an edge or the caption band mid-shot, so with movers
    # every frame is checked, not a sample
    for f in (range(1, frames + 1) if moving else sorted({1, *range(1, frames + 1, max(1, frames // 8)), frames})):
        scene.frame_set(f)
        for t in roots:
            ok, p = _in_frame(scene, cam, t.matrix_world.translation)
            if not ok:
                if p.z > 0 and -0.08 <= p.x <= 1.08 and -0.08 <= p.y <= 1.08:  # half out of frame: a cut tag
                    bad.add(t)
                continue
            if not (0.05 <= p.x <= 0.95 and p.y <= 0.95):  # L8: 5% side and top margin
                bad.add(t)
                continue
            top = world_to_camera_view(scene, cam, t.matrix_world.translation + Vector((0, 0, 0.62)))
            if abs(top.y - p.y) * h_px * (1920 / max(1, h_px)) < 40:  # gate G11 / L25: under 40 px is a smudge
                bad.add(t)
                continue
            band = job.get("caption_band", CAPTION_BAND)
            if band[0] - 0.02 <= 1 - p.y <= band[1] + 0.02:
                bad.add(t)
                continue
            if _tag_occluded(scene, cam, t):  # gate 07: a tag half hidden behind a building reads as a stray mark
                bad.add(t)
                continue
            d_tag = (t.matrix_world.translation - cam.matrix_world.translation).length
            for uid, rig in rigs.items():
                hp = head_point(rig)
                ok2, q = _in_frame(scene, cam, hp)
                if t.name != f"TAG_{uid}" and ok2 and (hp - cam.matrix_world.translation).length < d_tag \
                        and abs(q.x - p.x) < 0.06 and abs(q.y - p.y) < 0.05:
                    bad.add(t)
                    break
    for t in bad:
        for c in list(t.children):
            bpy.data.objects.remove(c, do_unlink=True)
        bpy.data.objects.remove(t, do_unlink=True)
    if bad:
        C.log(f"L19: dropped {len(bad)} crowd tags on the caption band or over a face")


def guest_extras(job, rigs, colls, cam, frames, fps, pad):
    gone = set(job.get("invisible") or [])  # framed like the shot before, but not there (beat 12: the empty mat)
    for uid in gone:
        rig = rigs.get(uid)
        objs = list(rig.children_recursive) if rig is not None else []
        objs += [o for o in (face_objects(colls[uid]) if uid in colls else []) if o not in objs]
        for o in objs:  # removed, not hidden: blink keys would switch a hidden face layer back on
            if o.type == "MESH":
                bpy.data.objects.remove(o, do_unlink=True)
    members = [m for m in job["cast"] if m.get("tag") is not None and m.get("uid", m["id"]) not in gone]
    if job.get("hide_tags"):  # review: a close-up that isn't about the number shows no tag (no half-cropped tags)
        members = [m for m in members if m.get("uid") in job.get("show_tags", [])]
    flick = job.get("joe_tag_flicker")
    if not members and flick is None and job.get("poof_all_at") is None and not job.get("poof_far") \
            and not job.get("tag_flash"):
        return
    coll = bpy.data.collections.new("GUEST_FX")
    bpy.context.scene.collection.children.link(coll)
    to_f = lambda t: 1 + int(round((t + pad) * fps))  # noqa: E731
    for pf in job.get("poof_far") or []:  # L10: the "tiny far-off poof" the narration names is on screen
        PL.make_poof(coll, Vector(pf["pos"]), frame_start=to_f(float(pf.get("at", 0))), fps=fps,
                     scale=float(pf.get("scale", 1.5)))
    for m in members:
        uid = m.get("uid", m["id"])
        rig = rigs.get(uid)
        if rig is None:
            continue
        root, parts = make_tag(uid, rig, str(m["tag"]), cam, coll, job.get("tag_card_dir"))
        body = [o for o in colls[uid].all_objects] + parts
        if job.get("poof_in_at") is not None:  # new Guests poof in, tag pops with them
            f = to_f(job["poof_in_at"]) + (hash(uid) % 4)
            _hide_all(body, 1, True)
            _hide_all(body, f, False)
            PL.make_poof(coll, rig.matrix_world.translation + Vector((0, 0, 2.5)), frame_start=f, fps=fps, scale=0.8)
            PL.pop_in(root, f, fps=fps)
        elif m.get("tag_pop") is not None:
            PL.pop_in(root, to_f(m["tag_pop"]), fps=fps)
        if job.get("poof_all_at") is not None and uid not in (job.get("poof_keep") or []):  # midnight: all poof
            f = to_f(job["poof_all_at"]) + (hash(uid) % 5)
            PL.make_poof(coll, rig.matrix_world.translation + Vector((0, 0, 2.5)), frame_start=f, fps=fps, scale=0.9)
            _hide_all(body, f - 1, False)
            _hide_all(body, f + 2, True)
    drop_crowd_tags(job, rigs, cam, frames)
    if flick is not None and "narrator_extra" in rigs:  # beat 20: a faint empty tag over Joe, on 4 / off 4 / on 4
        # L83 (p2 gate 04, shot 28): Joe's flicker tag is the standard EMPTY card, not the old thin frame
        root, parts = make_tag("joe", rigs["narrator_extra"], "", cam, coll, job.get("tag_card_dir"))
        if not job.get("tag_card_dir"):
            faint = C.material("#FFFFFF", 0.5, emissive=0.15)
            for o in parts:
                o.data.materials[0] = faint
        _hide_all(parts, 1, True)
        for f0, pattern in flicker_runs(flick):
            f, on = to_f(f0), False
            for n30 in pattern:  # frame counts at 30 fps, alternating on / off (part 2: never under 4 f, L68)
                on = not on
                _hide_all(parts, f, not on)
                f += max(1, round(n30 * fps / 30))
            _hide_all(parts, f, True)
    for tf in job.get("tag_flash") or []:  # part 2 (15.1): the blank tag shows a number, on/off, then empty again
        rig = rigs.get(tf["uid"])
        if rig is None:
            continue
        root2, parts2 = make_tag(f"{tf['uid']}_flash", rig, str(tf["value"]), cam, coll, job.get("tag_card_dir"))
        empty = [o for o in bpy.data.objects if o.parent is not None and o.parent.name == f"TAG_{tf['uid']}"]
        _hide_all(parts2, 1, True)
        f, on = to_f(float(tf["at"])), False
        for n30 in tf.get("pattern", [8, 4, 4]):
            on = not on
            _hide_all(parts2, f, not on)
            _hide_all(empty, f, on)
            f += max(1, round(n30 * fps / 30))
        _hide_all(parts2, f, True)
        _hide_all(empty, f, False)


def add_mug(rig, coll):
    """ep012 6.x: Joe's mug, held in the right hand (sip_mug). A small original cylinder mug with a handle."""
    pb = rig.pose.bones.get("Forearm.R")
    if pb is None:
        return None
    body = C.make_cylinder("PRP_mug", 0.36, 0.56, (0, 0, 0), C.material("#E2574C", 0.45), coll) \
        if hasattr(C, "make_cylinder") else None
    if body is None:
        bpy.ops.mesh.primitive_cylinder_add(radius=0.36, depth=0.56, vertices=24)
        body = bpy.context.active_object
        body.name = "PRP_mug"
        body.data.materials.append(C.material("#E2574C", 0.45))
        for c in list(body.users_collection):
            c.objects.unlink(body)
        coll.objects.link(body)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.17, minor_radius=0.05)
    handle = bpy.context.active_object
    handle.name = "PRP_mug_handle"
    handle.data.materials.append(C.material("#E2574C", 0.45))
    for c in list(handle.users_collection):
        c.objects.unlink(handle)
    coll.objects.link(handle)
    handle.rotation_euler = (math.radians(90), 0, 0)
    handle.location = (0.38, 0, 0)
    handle.parent = body
    tea = C.make_cylinder("PRP_mug_tea", 0.3, 0.02, (0, 0, 0.27), C.material("#6B3E22", 0.4), coll) \
        if hasattr(C, "make_cylinder") else None
    if tea is not None:
        tea.parent = body
    # L73 (ep12 stills 6.1/6.2): the old bone-space offset added a second forearm length (bone children start at
    # the tail), so the mug floated by Joe's head. Now it sits in the fist, measured from the hand mesh, with its
    # axis along the bone's -Z (upright when the forearm is bent level, as sip_mug holds it).
    bpy.context.view_layer.update()
    hands = [c for c in rig.children_recursive if c.type == "MESH" and c.parent_bone == "Forearm.R"
             and c.name.lower().endswith("hand")]
    bm = rig.matrix_world @ pb.matrix
    if hands:
        h = hands[0]
        centre = sum((h.matrix_world @ Vector(v) for v in h.bound_box), Vector()) / 8
    else:
        centre = rig.matrix_world @ pb.tail
    rot = bm.to_3x3() @ Matrix.Rotation(math.pi, 3, "X")
    fwd = (bm.to_3x3() @ Vector((0, 0, 1))).normalized()
    world = Matrix.Translation(centre - fwd * 0.05) @ rot.to_4x4()
    body.parent = rig
    body.parent_type = "BONE"
    body.parent_bone = "Forearm.R"
    bpy.context.view_layer.update()
    body.matrix_world = world
    return body


REFLECT_WALL = "#566070"  # L76: a mid grey-blue panel; the cream one blew out to white under the night key (ep12 9.1)


def add_reflection(job, rigs, colls, cam, coll):
    """ep012 beat 9 (reviewer audit 3): Joe's reflection in a dark front window, faked. A facade panel with a window
    hole stands where the job says; behind the hole a dark room holds a mirrored duplicate of Joe (mirror across
    the glass), seen through a 35%-opacity dark glass plane. The panel and room cast no shadows, so the moon key
    lights the duplicate like the real Joe. Returns the duplicate rig (for its EMPTY tag)."""
    spec = job["reflection"]
    src = rigs.get(spec.get("who", "narrator_extra"))
    if src is None:
        return None
    wx, wy, wz = spec["window"]
    w, h = float(spec.get("w", 2.4)), float(spec.get("h", 2.2))
    pw, ph = float(spec.get("panel_w", 9.0)), float(spec.get("panel_h", 9.0))
    wall = C.material(spec.get("wall", REFLECT_WALL), 0.8)
    trim = C.material("#FFFFFF", 0.6)
    dark = C.material("#0A0E16", 0.9)
    parts = []

    def box(name, size, loc, mat):
        o = C.make_box(name, size, loc, mat, coll) if hasattr(C, "make_box") else None
        if o is None:
            bpy.ops.mesh.primitive_cube_add(size=1)
            o = bpy.context.active_object
            o.name = name
            o.scale = size
            o.location = loc
            o.data.materials.append(mat)
            for c in list(o.users_collection):
                c.objects.unlink(o)
            coll.objects.link(o)
        o.visible_shadow = False
        parts.append(o)
        return o

    t = 0.2  # panel thickness
    side = (pw - w) / 2
    box("RFL_wall_l", (side, t, ph), (wx - w / 2 - side / 2, wy, ph / 2), wall)
    box("RFL_wall_r", (side, t, ph), (wx + w / 2 + side / 2, wy, ph / 2), wall)
    box("RFL_wall_b", (w, t, wz - h / 2), (wx, wy, (wz - h / 2) / 2), wall)
    box("RFL_wall_t", (w, t, ph - wz - h / 2), (wx, wy, (ph + wz + h / 2) / 2), wall)
    for name, size, loc in (("RFL_trim_t", (w + 0.36, 0.3, 0.18), (wx, wy - 0.1, wz + h / 2 + 0.09)),
                            ("RFL_trim_b", (w + 0.5, 0.42, 0.2), (wx, wy - 0.15, wz - h / 2 - 0.1)),
                            ("RFL_trim_l", (0.18, 0.3, h), (wx - w / 2 - 0.09, wy - 0.1, wz)),
                            ("RFL_trim_r", (0.18, 0.3, h), (wx + w / 2 + 0.09, wy - 0.1, wz))):
        box(name, size, loc, trim)
    depth = float(spec.get("depth", 6.0))  # the dark room behind the glass (deeper than Joe stands in front)
    box("RFL_room_back", (w + 4, 0.1, h + 4), (wx, wy + depth, wz), dark)
    box("RFL_room_l", (0.1, depth, h + 4), (wx - w / 2 - 2, wy + depth / 2, wz), dark)
    box("RFL_room_r", (0.1, depth, h + 4), (wx + w / 2 + 2, wy + depth / 2, wz), dark)
    box("RFL_room_t", (w + 4, depth, 0.1), (wx, wy + depth / 2, wz + h / 2 + 2), dark)
    box("RFL_room_f", (w + 4, depth, 0.1), (wx, wy + depth / 2, wz - h / 2 - 2), dark)
    glass_me = bpy.data.meshes.new("RFL_glass")
    gy = wy - 0.02
    glass_me.from_pydata([(wx - w / 2, gy, wz - h / 2), (wx + w / 2, gy, wz - h / 2), (wx + w / 2, gy, wz + h / 2),
                          (wx - w / 2, gy, wz + h / 2)], [], [(0, 1, 2, 3)])
    glass = bpy.data.objects.new("RFL_glass", glass_me)
    coll.objects.link(glass)
    gm = bpy.data.materials.new("RFL_glass_mat")
    gm.use_nodes = True
    bs = gm.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (0.02, 0.03, 0.05, 1)
    bs.inputs["Alpha"].default_value = float(spec.get("glass_opacity", 0.35))
    bs.inputs["Roughness"].default_value = 0.1
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try:
            setattr(gm, attr, val)
        except (AttributeError, TypeError):
            pass
    glass.data.materials.append(gm)
    glass.visible_shadow = False
    # the mirrored duplicate: a copy of the rig (sharing its action) under a mirror empty at the glass plane
    mirror = bpy.data.objects.new("RFL_mirror", None)
    coll.objects.link(mirror)
    mirror.location = (0, 2 * wy, 0)
    mirror.scale = (1, -1, 1)
    dup = src.copy()
    dup.name = "RFL_joe"
    coll.objects.link(dup)
    dup.parent = mirror
    for o in [o for o in bpy.data.objects if o.parent == src]:
        c = o.copy()
        coll.objects.link(c)
        c.parent = dup
        c.parent_type = o.parent_type
        c.parent_bone = o.parent_bone
        c.matrix_parent_inverse = o.matrix_parent_inverse.copy()
    # L80 (p2 gate 03, shot 22): the set's own house stood inside the fake room, so its white siding, a lit window
    # and the porch lamp showed through the glass and the frame read as the real Joe on his porch. Everything of the
    # set inside the room volume is hidden for this shot
    lo = Vector((wx - w / 2 - 2, wy + 0.05, wz - h / 2 - 2))
    hi = Vector((wx + w / 2 + 2, wy + depth, wz + h / 2 + 2))
    own = set(parts) | {glass, mirror, dup, src} | set(dup.children_recursive) | set(src.children_recursive)
    hidden = []
    for o in bpy.data.objects:
        if o in own or o.type not in ("MESH", "LIGHT", "CURVE", "FONT") or o.hide_render:
            continue
        cs = [o.matrix_world @ Vector(c) for c in o.bound_box] if o.type != "LIGHT" else [o.matrix_world.translation]
        if all(min(c[i] for c in cs) < hi[i] and max(c[i] for c in cs) > lo[i] for i in range(3)):
            o.hide_render = True
            hidden.append(o.name)
    if hidden:
        C.log(f"[cuberton] L80: hid {len(hidden)} set pieces inside the reflection room")
    return dup


def flicker_runs(flick):
    """joe_tag_flicker: a time (part 1: 4 on, 4 off, 4 on), or a list of {"at": s, "pattern": [on, off, on, ...]}."""
    if isinstance(flick, (int, float)):
        return [(float(flick), [4, 4, 4])]
    if isinstance(flick, dict):
        flick = [flick]
    return [(float(r["at"]), list(r.get("pattern", [4, 4, 4]))) for r in flick]

HOUSE_EXPOSURE = 0.25  # L60 (set thread, Dec 7): lightness 162 vs 130-140 on the house, so -0.25 stop
LENS_CONE = 2.5  # L53: no body part within this many units in front of the lens
NEAR_CAR = 4.5  # L83: a set car nearer the lens than this (units) is hidden
EDGE_FACE_DEPTH = 7.0  # L79: a crowd face nearer than this, cut by the side edge, is removed


def clear_fill_blockers(job, scene, cam, rigs, frames, report):
    """L74 (ep12 stills 9.1): a set 'fill' tree stood between the over-shoulder camera and the window, filling half
    the frame. Rays from the lens to the focus character's head and body (first, middle and last frame) that hit a
    fill piece (scenery only: names with '_fill') hide that whole piece (all objects sharing its name stem)."""
    focus = rigs.get(job.get("focus"))
    targets = []
    if focus is None:
        tgt = (job.get("cam") or job["plate"]).get("target")
        if tgt is None:
            return
    hidden = set()
    for f in sorted({1, 1 + frames // 2, frames}):
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        o = cam.matrix_world.translation.copy()
        if focus is not None:
            hp = head_point(focus)
            targets = [hp, hp - Vector((0, 0, 1.2)), focus.matrix_world.translation + Vector((0, 0, 0.6))]
        else:
            targets = [Vector(tgt)]
        for t in targets:
            d = t - o
            hit = scene.ray_cast(dg, o, d.normalized(), distance=max(0.0, d.length - 0.3))
            ob = hit[4] if hit[0] else None
            if ob is None or "_fill" not in ob.name:
                continue
            stem = ob.name.rsplit("_", 1)[0]
            for x in bpy.data.objects:
                if x.name.startswith(stem) and x.name not in hidden:
                    x.hide_render = True
                    x.hide_viewport = True
                    hidden.add(x.name)
    if hidden:
        C.log(f"[cuberton] L74: hid {len(hidden)} fill pieces between the lens and {job.get('focus')}")
    report["fill_hidden"] = sorted(hidden)
    scene.frame_set(1)


def clear_lens_cone(job, scene, cam, rigs, colls, frames, report):
    """L53 (gate 06, shot 38): a crowd mover whose arm or body sweeps within LENS_CONE units of the lens is removed;
    a named character (or the focus) there is recorded for the preflight to fail."""
    keep = {job.get("focus"), "narrator_extra", "dog"}
    near = {}
    for f in range(1, frames + 1):
        scene.frame_set(f)
        for uid, rig in rigs.items():
            if uid in near:
                continue
            # L79 (p2 gate 02, shot 42): bone points missed a block head whose corner came within the zone; check the
            # posed mesh boxes too. And a big crowd face cut by the frame edge reads as a limb entering, not a crowd
            pts = [rig.matrix_world @ v for pb in rig.pose.bones for v in (pb.head, pb.tail)]
            if uid not in keep and not str(uid).startswith("g_"):  # crowd only: named cast stay on the bone test
                pts += [m.matrix_world @ Vector(c) for m in rig.children_recursive if m.type == "MESH" for c in m.bound_box]
            for pt in pts:
                p = world_to_camera_view(scene, cam, pt)
                if 0 < p.z < LENS_CONE and -0.15 <= p.x <= 1.15 and -0.15 <= p.y <= 1.15:
                    near[uid] = (f, round(p.z, 2))
                    break
            if uid not in near and uid not in keep and not str(uid).startswith("g_"):
                hp = world_to_camera_view(scene, cam, head_point(rig))
                if 0 < hp.z < EDGE_FACE_DEPTH and (abs(hp.x - 0.5) > 0.42) and -0.05 <= hp.y <= 1.05:
                    near[uid] = (f, round(hp.z, 2))
    named = []
    for uid, (f, d) in near.items():
        if uid in keep or str(uid).startswith("g_"):
            named.append(f"{uid} (frame {f}, {d} units)")
            continue
        tag = bpy.data.objects.get(f"TAG_{uid}")
        doomed = list(colls[uid].all_objects) if uid in colls else [rigs[uid]]
        if tag is not None:
            doomed += [tag, *tag.children_recursive]
        for o in doomed:  # hidden, not deleted: other lists made earlier may still hold these objects
            ad = o.animation_data
            act = ad.action if ad else None
            for fc in [fc for fc in (_fcurves(o) if act else []) if fc.data_path == "hide_render"]:
                try:
                    act.fcurves.remove(fc)
                except (AttributeError, RuntimeError):
                    ad.action = None
                    break
            o.hide_render = True
        del rigs[uid]
        C.log(f"[cuberton] L53: removed {uid} (within {d} units of the lens on frame {f})")
    report["lens_cone_named"] = named
    # L83 (p2 gate 04, shot 9): a parked set car 3 units from the lens filled the bottom corner as a cut red bonnet.
    # A set car (STR_*_car<N>_*) with any corner nearer than NEAR_CAR in view on frame 1, mid or last is hidden whole
    groups = {}
    for o in scene.objects:
        mt = re.match(r"(STR_\w*?_car\d+)_", o.name)
        if mt and o.type == "MESH" and not o.hide_render:
            groups.setdefault(mt.group(1), []).append(o)
    gone = []
    for g, objs in groups.items():
        hit = False
        for f in sorted({1, max(1, frames // 2), frames}):
            scene.frame_set(f)
            for o in objs:
                for c in o.bound_box:
                    p = world_to_camera_view(scene, cam, o.matrix_world @ Vector(c))
                    if 0 < p.z < NEAR_CAR and -0.05 <= p.x <= 1.05 and -0.05 <= p.y <= 1.05:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            for o in objs:
                o.hide_render = True
            gone.append(g)
    if gone:
        report["near_cars_hidden"] = gone
        C.log(f"[cuberton] L83: hid set cars near the lens: {gone}")


def _in_frame(scene, cam, pt, margin=0.0):
    p = world_to_camera_view(scene, cam, pt)
    return p.z > 0 and margin <= p.x <= 1 - margin and margin <= p.y <= 1 - margin, p


def limb_over_body(scene, cam, rigs, samples) -> list:
    """L75: on any sampled frame, a hand (Forearm tail) of one person that sits inside another person's torso box
    on screen (shrunk 10%) and nearer the lens than that torso is an error."""
    torsos = {u: [c for c in r.children_recursive if c.type == "MESH" and c.parent_bone == "Torso" and not c.hide_render]
              for u, r in rigs.items()}
    out, seen = [], set()
    crowd = lambda uid: re.fullmatch(r"guest\d+", str(uid)) is not None  # noqa: E731
    for f in samples:
        scene.frame_set(f)
        boxes = {}
        for u, ms in torsos.items():
            if not ms:
                continue
            pts = [world_to_camera_view(scene, cam, m.matrix_world @ Vector(v)) for m in ms for v in m.bound_box]
            if any(q.z <= 0 for q in pts):
                continue
            xs, ys = [q.x for q in pts], [q.y for q in pts]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            boxes[u] = (min(xs) + 0.1 * w, max(xs) - 0.1 * w, min(ys) + 0.1 * h, max(ys) - 0.1 * h,
                        sum(q.z for q in pts) / len(pts))
        for u, r in rigs.items():
            for side in ("L", "R"):
                pb = r.pose.bones.get(f"Forearm.{side}")
                if pb is None:
                    continue
                h = world_to_camera_view(scene, cam, r.matrix_world @ pb.tail)
                for v, (x0, x1, y0, y1, z) in boxes.items():
                    if crowd(u) and crowd(v):  # background crowd overlapping in depth is normal staging
                        continue
                    if v != u and x0 < h.x < x1 and y0 < h.y < y1 and 0 < h.z < z and (u, v) not in seen:
                        seen.add((u, v))
                        out.append(f"L75 frame {f}: {u}'s {side} hand crosses in front of {v}'s body")
    return out


def _moving(rig) -> bool:
    """Any pose-bone channel on this rig actually changes value over the shot."""
    for fc in _fcurves(rig):
        if fc.data_path.startswith(("pose.bones", "location", "rotation")) and len(fc.keyframe_points) >= 2:
            vals = [k.co.y for k in fc.keyframe_points]
            if max(vals) - min(vals) > 1e-3:
                return True
    return False


def void_rays(scene, cam, samples, rows=(0.03, 0.12, 0.22), cols=(0.1, 0.3, 0.5, 0.7, 0.9), limit=0.04):
    """L57 (gate 08 #32): rays through the bottom quarter of the frame that point below the horizon must hit
    something. 13.2's lens dolly pulled the camera 65 units back, past the end of the street, and 45% of the
    bottom of the frame was the pale world colour. Returns a short description when too many miss."""
    dg = bpy.context.evaluated_depsgraph_get()
    miss = total = 0
    worst = None
    for f in samples[::2] + [samples[-1]]:
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        mw = cam.matrix_world
        tr, br, bl, tl = [mw @ v for v in cam.data.view_frame(scene=scene)]
        o = mw.translation
        for y in rows:
            for x in cols:
                p = bl.lerp(br, x).lerp(tl.lerp(tr, x), y)
                d = (p - o).normalized()
                if d.z >= -0.01:
                    continue
                total += 1
                if not scene.ray_cast(dg, o, d, distance=2000.0)[0]:
                    miss += 1
                    worst = worst or (f, x, y)
    if total and miss / total > limit:
        return f"{miss}/{total} rays miss, first at frame {worst[0]} x {worst[1]} y {worst[2]}"
    return ""



def _rig_owning(ob, rigset):
    while ob is not None:
        if ob in rigset:
            return ob
        ob = ob.parent
    return None


def cast_reads(job, scene, cam, rigs, frames) -> list:
    """L77: each named (non-crowd) cast member's waist is on screen and its head is not behind another character."""
    errs = []
    if cam.data.dof.use_dof and cam.data.dof.focus_object is None and cam.animation_data is not None:
        errs.append("L77 the camera moves but its focus is a fixed distance (the subject drifts out of focus)")
    if job.get("shot") == "INSERT":
        return errs
    named = {u: r for u, r in rigs.items() if not re.fullmatch(r"guest\d+", u) and not _is_crowd_rig(r)}
    if not named:
        return errs
    rigset = set(rigs.values())
    dg = bpy.context.evaluated_depsgraph_get()
    mid = max(1, (frames + 1) // 2)
    scene.frame_set(mid)
    for u, r in named.items():
        if u == job.get("focus"):
            continue  # the subject of a close-up is framed at the chest on purpose; this is for the others
        pb = r.pose.bones.get("Hips") or r.pose.bones.get("Body")
        waist = r.matrix_world @ pb.head if pb is not None else r.matrix_world.translation + Vector((0, 0, 1.0))
        if not _in_frame(scene, cam, waist)[0] and _in_frame(scene, cam, head_point(r))[0]:
            errs.append(f"L77 {u} is in the cast but only partly on screen (waist out of frame on frame {mid})")
    if len(named) < 2:
        return errs
    for u, r in named.items():
        hidden, seen = 0, 0
        for f in sorted({1, mid, frames}):
            scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            h = head_point(r)
            if not _in_frame(scene, cam, h)[0]:
                continue
            seen += 1
            o = cam.matrix_world.translation
            hit = scene.ray_cast(dg, o, (h - o).normalized(), distance=(h - o).length - 0.05)
            other = _rig_owning(hit[4], rigset) if hit[0] else None
            if other is not None and other is not r:
                hidden += 1
        if seen and hidden * 2 > seen:
            errs.append(f"L77 {u}'s head is hidden behind another character on {hidden} of {seen} checked frames "
                        f"(its tag reads as theirs)")
    return errs


def _hit_material(dg, hit):
    try:
        ob = hit[4].evaluated_get(dg)
        mi = ob.data.polygons[hit[3]].material_index
        m = ob.material_slots[mi].material
        return m.name if m else ""
    except (AttributeError, IndexError):
        return ""


def joe_colour_px(scene, cam, jr, frame):
    """L83: screen points (x, y from top) where the lens sees Joe's tan hoodie (material #C9A27A) and his skin."""
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    co = cam.matrix_world.translation
    right = cam.matrix_world.to_3x3() @ Vector((1, 0, 0))
    tb, hb = jr.pose.bones.get("Torso"), jr.pose.bones.get("Head")
    want = []
    if tb is not None:
        want += [("hoodie_px", jr.matrix_world @ (tb.head * (1 - t) + tb.tail * t) + right * dx)
                 for t in (0.4, 0.6, 0.25, 0.8) for dx in (0.0, -0.3, 0.3)]
    if hb is not None:
        want += [("skin_px", jr.matrix_world @ (hb.head * (1 - t) + hb.tail * t) + right * dx)
                 for t in (0.2, 0.25, 0.3) for dx in (-0.4, 0.4, -0.45, 0.45)]  # lower cheeks, beside the mouth
    out = {}
    for key, q in want:
        if key in out:
            continue
        p = world_to_camera_view(scene, cam, q)
        if not (p.z > 0 and 0.03 < p.x < 0.97 and 0.03 < p.y < 0.97):
            continue
        hit = scene.ray_cast(dg, co, (q - co).normalized(), distance=(q - co).length + 0.6)
        if not hit[0] or _rig_owning(hit[4], {jr}) is not jr:
            continue
        name = _hit_material(dg, hit).upper()
        # the face decal covers the whole front of the head; its cheeks are printed skin
        # L83b (shot 21): only the face counts as skin. From behind, the back of the head sits in the same light as
        # the hoodie's back, so the ratio means nothing there; a shot with no face visible skips the ratio check
        if (key == "hoodie_px" and "C9A27A" in name) or (key == "skin_px" and "FACE" in name):
            out[key] = {"frame": frame, "x": round(p.x, 4), "y": round(1 - p.y, 4)}
    return out


FROZEN_RUN = 24  # L78: frames of under-half-pixel motion (calibrated on p2 gate 02: shot 2 measured 12 and passed the pixel gate, shot 39 measured 35 and failed it)


def preflight(job, scene, cam, rigs, frames, report):
    """Release-gate guards that run BEFORE any frame renders (app/cuberton/LESSONS.md). Each one exists because
    an error shipped to review once; a failure stops the shot with the lesson id. CUBERTON_GATE=warn logs only."""
    errs = []
    samples = sorted({1, *range(1, frames + 1, max(1, frames // 8)), frames})
    is_wide = job.get("shot") in ("WIDE", "LOOP", "TOP-DOWN")
    # L27: a flat move crops the rendered frame in the comp by up to zmax, so edge checks add that crop
    total_s = max(1, frames - 1) / float(job.get("fps", 15))
    zmax = (1.0 + (PULL_PER_S if job.get("camera") == "pull" else float(job.get("creep_per_s", CREEP_PER_S))) * total_s) if job.get("flat_move") else 1.0
    crop = (1.0 - 1.0 / zmax) / 2
    tags = [o for o in bpy.data.objects if o.name.startswith("TAG_") and o.type == "EMPTY" and o.name != "TAG_joe"]
    tg = (job.get("cam") or {}).get("target")
    if job.get("set_id") == "narrator_house" and tg and abs(tg[0] + 4.0) < 0.6 and abs(tg[1] - 2.3) < 0.6:
        # L60 (set fixes 3b): the mat frame always shows both porch posts, the planter and the porch lamp
        scene.frame_set(1)
        for nm in ("KIT_porch_post_l", "KIT_porch_post_r", "KIT_planter_pot", "BLD_narrator_house_lamp_plate",
                   "BLD_narrator_house_lamp_bulb"):
            ob = bpy.data.objects.get(nm)
            ps = [world_to_camera_view(scene, cam, ob.matrix_world @ Vector(c)) for c in ob.bound_box] if ob else []
            if not ps:
                errs.append(f"L60 mat frame: {nm} is missing")
                continue
            if nm.startswith("BLD_"):  # the lamp: its whole box, 3% inside the left/right edges
                ok = all(0.03 <= q.x <= 0.97 and q.z > 0 for q in ps)
            else:  # posts run past the top of the frame; their x and the pot's box stay inside
                ok = all(0.0 <= q.x <= 1.0 and q.z > 0 for q in ps)
            if not ok:
                errs.append(f"L60 mat frame: {nm} is not wholly in frame")
    if "L57" not in (job.get("gate_exempt") or []):
        bad = void_rays(scene, cam, samples)
        if bad:
            errs.append(f"L57 the bottom quarter of the frame looks past the set into the void ({bad}); keep the "
                        "camera over dressed ground (an explicit `cam` instead of a lens dolly)")
    for f in samples:
        scene.frame_set(f)
        # L3 camera never leaves the dressed town (fly start 200 units out = half the frame empty void)
        if (cam.matrix_world.translation - Vector(job.get("_center", (0, 0, 0)))).length > 85:
            errs.append(f"L3 frame {f}: camera {round((cam.matrix_world.translation - Vector(job['_center'])).length)} "
                        "units from the action (past the dressed town)")
        # L8 a Guest's number tag is never cut by the frame edge (5% margin) unless the shot hides tags
        if not is_wide:
            for t in tags:
                parts = [c for c in t.children if not c.hide_render]
                if not parts:
                    continue
                inside, p = _in_frame(scene, cam, t.matrix_world.translation)
                near = p.z > 0 and -0.05 <= p.x <= 1.05 and -0.05 <= p.y <= 1.05
                if near and (not inside or crop > 0) and not (0.05 + crop <= p.y <= 0.95 - crop and 0.05 <= p.x <= 0.95):
                    if 0.0 <= p.x <= 1.0 and p.y > 0.95 - crop:
                        errs.append(f"L8 frame {f}: tag {t.name[4:]} cropped at the top (y {p.y:.2f})")
                # L85 (p2 gate 05, shot 12): the centre test passed a card whose top edge was past the 95% line
                elif near and 0.05 <= p.x <= 0.95:
                    top = max((world_to_camera_view(scene, cam, c.matrix_world @ Vector(v)).y
                               for c in parts if c.type == "MESH" for v in c.bound_box), default=p.y)
                    if top > 0.95 - crop:
                        errs.append(f"L85 frame {f}: tag {t.name[4:]} top edge at {1 - top:.2f} from the top "
                                    f"(inside 5% needed)")
        for t in tags:  # L19 (gate A3): a tag never sits on the caption band or over a face
            if not any(not c.hide_render for c in t.children):
                continue
            ok, p = _in_frame(scene, cam, t.matrix_world.translation)
            if not ok:
                continue
            band = job.get("caption_band", CAPTION_BAND)
            if band[0] <= 1 - p.y <= band[1]:
                errs.append(f"L19 frame {f}: tag {t.name[4:]} on the caption band ({1 - p.y:.2f} from the top)")
            d_tag = (t.matrix_world.translation - cam.matrix_world.translation).length
            for uid, rig in rigs.items():
                if t.name == f"TAG_{uid}":
                    continue
                hp = head_point(rig)
                ok2, q = _in_frame(scene, cam, hp)
                if ok2 and (hp - cam.matrix_world.translation).length < d_tag and abs(q.x - p.x) < 0.045 \
                        and abs(q.y - p.y) < 0.035:
                    errs.append(f"L19 frame {f}: tag {t.name[4:]} over {uid}'s face")
        # L26 (gate G10): the focus character keeps a 5% side margin (sitting Guest cut at the left edge)
        fr = rigs.get(job.get("focus"))
        if fr is not None and fr.pose.bones.get("Arm.L") is not None:
            pts = [head_point(fr)]
            if job.get("shot") not in ("CLOSE-UP", "REACTION", "INSERT", "PULL-BACK REVEAL"):  # tight by design
                pts += [fr.matrix_world @ fr.pose.bones[b].head for b in ("Arm.L", "Arm.R")]
            xs = [world_to_camera_view(scene, cam, q).x for q in pts]
            if _in_frame(scene, cam, pts[0])[0] and (min(xs) < 0.05 + crop or max(xs) > 0.95 - crop):
                errs.append(f"L26 frame {f}: focus {job['focus']} touches the side edge (x {min(xs):.2f}-{max(xs):.2f})")
        # L4 no limb crossing: the hands never swap sides (hop arms crossed through each other)
        for uid, rig in rigs.items():
            if rig.pose.bones.get("Forearm.L") is None or rig.pose.bones.get("Arm.L") is None:
                continue
            hb = rig.pose.bones.get("Hips")  # the body's own frame: a circle_jump turns the hips, not the rig
            inv = (rig.matrix_world @ hb.matrix).inverted() if hb is not None else rig.matrix_world.inverted()
            lx = (inv @ (rig.matrix_world @ rig.pose.bones["Forearm.L"].tail)).x
            rx = (inv @ (rig.matrix_world @ rig.pose.bones["Forearm.R"].tail)).x
            l0 = (inv @ (rig.matrix_world @ rig.pose.bones["Arm.L"].head)).x
            r0 = (inv @ (rig.matrix_world @ rig.pose.bones["Arm.R"].head)).x
            if (l0 - r0) * (lx - rx) < 0 and A.idle_style(rig) != "crossed":  # folded arms are a pose, not a bug
                errs.append(f"L4 frame {f}: {uid}'s hands cross over (arms through each other)")
            # L20 (gate A8): no hand inside the torso block (forearm through the chest)
            tb = rig.pose.bones.get("Torso")
            if tb is not None and A.idle_style(rig) != "crossed":
                half_w = abs(l0 - r0) / 2 * 0.75
                z_lo, z_hi = sorted((tb.head.z, tb.tail.z))
                y_c = (tb.head.y + tb.tail.y) / 2
                for side in ("L", "R"):
                    h = rig.pose.bones[f"Forearm.{side}"].tail
                    if abs(h.x - (tb.head.x)) < half_w and z_lo + 0.1 < h.z < z_hi - 0.1 and abs(h.y - y_c) < half_w * 0.45:
                        errs.append(f"L20 frame {f}: {uid}'s {side} hand is inside the torso")
    # L78 (p2 gate 02): on a locked camera the subject visibly moves: no run of FROZEN_RUN frames where its head and
    # hands all move less than half a pixel on screen (the gate counts those as frozen frames)
    if job.get("camera") == "locked" and job.get("focus") in rigs and "L78" not in (job.get("gate_exempt") or []):
        rig = rigs[job["focus"]]
        bones = [b for b in ("Forearm.L", "Forearm.R", "Body") if rig.pose.bones.get(b) is not None]
        w = job.get("resolution", [540, 960])[0] * 2
        prev, run, worst, still = None, 0, 0, 0
        movers = [r for r in rigs.values() if _in_frame(scene, cam, head_point(r))[0]] or [rig]
        for f in range(1, frames + 1):
            scene.frame_set(f)
            pts = [world_to_camera_view(scene, cam, head_point(rig, top=True))] + \
                  [world_to_camera_view(scene, cam, rig.matrix_world @ rig.pose.bones[b].tail) for b in bones]
            # L84: the share counts a frame as still only when every character in frame (not just the focus) is still
            allp = [world_to_camera_view(scene, cam, head_point(r, top=True)) for r in movers]
            if prev is not None:
                d = max(max(abs(a.x - b.x), abs(a.y - b.y)) for a, b in zip(pts, prev[0])) * w
                da = max([d] + [max(abs(a.x - b.x), abs(a.y - b.y)) * w for a, b in zip(allp, prev[1])])
                run = run + 1 if d < 0.5 else 0
                worst = max(worst, run)
                still += da < 0.5
            prev = (pts, allp)
        if worst >= FROZEN_RUN:
            errs.append(f"L78 {job['focus']} holds still for {worst} frames on a locked camera (reads as a frozen frame)")
        # L84 (p2 Mac batch, shot 35): a share-of-still-frames test here was tried and dropped: head motion did
        # not predict the pixel share (35: 60% here, 63% encoded; 29: 69% here, 38% encoded). The encode's
        # render.frozen_frame_errors() is the share guard; report the estimate only
        if frames > 1:
            report["still_share_est"] = round(still / (frames - 1), 2)
    scene.frame_set(1 + frames // 2)
    for uid, rig in rigs.items():
        vis, p = _in_frame(scene, cam, head_point(rig))
        # L1 frozen bodies: every character in frame has a body action that moves (not just the camera)
        if vis and not _moving(rig) and uid not in job.get("invisible", []):
            fcs = _fcurves(rig)
            errs.append(f"L1 {uid} is in frame with no moving body channel (frozen body)"
                        f" [{len(fcs)} curves: {[fc.data_path for fc in fcs[:3]]}]")
        # L9 close-up framing: the subject's face sits above the frame middle (chin was at 50%)
        tagged = any(m.get("uid") == uid and m.get("tag") is not None for m in job.get("cast", []))
        limit = 0.70 if tagged else 0.58  # a tagged Guest's frame also holds the tag and the hop
        if uid == job.get("focus") and job.get("shot") in ("CLOSE-UP", "REACTION") and vis and 1 - p.y > limit \
                and rig.pose.bones.get("Forearm.R") is not None:  # people; a pet's face sits low in its frame
            errs.append(f"L9 close-up on {uid}: face {1 - p.y:.2f} from the top (must be above {limit})")
        if uid == job.get("focus") and job.get("shot") in ("CLOSE-UP", "REACTION") and vis and not tagged \
                and rig.pose.bones.get("Head") is not None and rig.pose.bones.get("Forearm.R") is not None:
            # L9 (gate A4, revised Dec 6 for L46/M8.13): chin 56-59% from the top, so the face clears the fixed
            # 60-72% caption band and the shoulders fill it; hair top inside the frame
            chin = world_to_camera_view(scene, cam, rig.matrix_world @ rig.pose.bones["Head"].head)
            top = world_to_camera_view(scene, cam, head_point(rig, top=True))
            report["closeup"] = {"chin_from_top": round(1 - chin.y, 3), "hair_top_from_top": round(1 - top.y, 3)}
            if not CHIN_BAND[0] <= 1 - chin.y <= CHIN_BAND[1] or 1 - top.y < 0.02:
                errs.append(f"L9 close-up on {uid}: chin {1 - chin.y:.2f} from the top ({CHIN_BAND}), hair top {1 - top.y:.2f}")
        # L7 stiff A-pose: a humanoid in frame never stands with both arms at the rest pose all shot
        if vis and rig.pose.bones.get("Forearm.R") is not None:
            arm_keys = [fc for fc in _fcurves(rig) if 'Arm.' in fc.data_path or 'Forearm.' in fc.data_path]
            if not arm_keys and not rig.get("idle_style"):
                errs.append(f"L7 {uid} has no arm pose or motion (stiff A-pose)")
    # L29 (gate): face decals are matte (specular reflected the sky and turned black eyes grey); record the
    # focus face box at mid shot so the encode can check its eyes reach black (render.face_black_errors)
    fmid = 1 + frames // 2
    report["face_boxes"] = []
    fo_focus = None
    for uid, rig in rigs.items():
        fo = next((o for o in bpy.data.objects if o.type == "MESH" and re.search(r"_face(\.\d+)?$", o.name)
                   and (o.parent == rig or o.find_armature() == rig)), None)
        if fo is None:
            continue
        for slot in fo.material_slots:
            bs = next((n for n in slot.material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) \
                if slot.material and slot.material.use_nodes else None
            spec = bs.inputs.get("Specular IOR Level") if bs else None
            if spec is not None and spec.default_value > 0.01:
                errs.append(f"L29 {uid}'s face decal has specular {spec.default_value:.2f} (black eyes turn grey)")
        named = uid == job.get("focus") or uid in ("narrator_extra", "dog") or str(uid).startswith("g_")
        if named and fo.data.polygons and not fo.hide_render:  # L54: every named face, for sparkles to keep off
            ub, f_keep = None, scene.frame_current
            for f_ in sorted({1, *range(1, frames + 1, max(1, frames // 8)), frames}):
                scene.frame_set(f_)
                n_ = (fo.matrix_world.to_3x3() @ fo.data.polygons[0].normal).normalized()
                c_ = sum((fo.matrix_world @ v.co for v in fo.data.vertices), Vector()) / len(fo.data.vertices)
                if n_.dot((cam.matrix_world.translation - c_).normalized()) < 0.3:
                    continue
                ps = [world_to_camera_view(scene, cam, fo.matrix_world @ v.co) for v in fo.data.vertices]
                if min(p_.z for p_ in ps) <= 0:
                    continue
                b_ = (min(p_.x for p_ in ps), 1 - max(p_.y for p_ in ps), max(p_.x for p_ in ps), 1 - min(p_.y for p_ in ps))
                if b_[2] < 0 or b_[0] > 1 or b_[3] < 0 or b_[1] > 1:
                    continue
                ub = b_ if ub is None else (min(ub[0], b_[0]), min(ub[1], b_[1]), max(ub[2], b_[2]), max(ub[3], b_[3]))
            if ub is not None:
                report.setdefault("named_face_boxes", []).append({"uid": uid, "box": [round(v, 4) for v in ub]})
            scene.frame_set(f_keep)
        if uid != job.get("focus") or not fo.data.polygons or fo.hide_render:
            continue
        fo_focus = fo
        pts = [world_to_camera_view(scene, cam, fo.matrix_world @ v.co) for v in fo.data.vertices]
        nrm = (fo.matrix_world.to_3x3() @ fo.data.polygons[0].normal).normalized()
        ctr = sum((fo.matrix_world @ v.co for v in fo.data.vertices), Vector()) / len(fo.data.vertices)
        facing = nrm.dot((cam.matrix_world.translation - ctr).normalized())
        # L50 (gate 05): a tagged Guest that is the focus shows its face (4.1 showed backs and undersides)
        tagged_focus = any(m.get("uid") == uid and m.get("tag") is not None for m in job.get("cast", []))
        # L51: only where the focus is featured (a wide's or top-down's focus is one face in the crowd)
        if tagged_focus and facing < 0.3 and uid not in job.get("invisible", []) \
                and job.get("shot") not in ("WIDE", "LOOP", "TOP-DOWN"):
            errs.append(f"L50 focus {uid} faces away from the camera (facing {facing:.2f}, min 0.3)")
        x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
        y0, y1 = 1 - max(p.y for p in pts), 1 - min(p.y for p in pts)
        if facing > 0.6 and y1 - y0 > 0.03 and 0 <= x0 and x1 <= 1 and 0 <= y0 and y1 <= 1 and min(p.z for p in pts) > 0:
            report["face_boxes"].append({"uid": uid, "frame": fmid, "facing": round(facing, 2),
                                         "box": [round(v, 4) for v in (x0, y0, x1, y1)]})
    for act in job.get("actions", []):  # L65: a look-up is pitch and yaw only, then held still
        rig = rigs.get(act["who"])
        hb = rig.pose.bones.get("Head") if rig is not None and act["act"] == "slow_look_up" else None
        if hb is None:
            continue
        f_keep, rots = scene.frame_current, []
        f0 = 1 + int(round((float(act.get("start", 0)) + float(job.get("pad_seconds", 0))) * int(job.get("fps", 30))))
        for f_ in (min(frames, f0 + int(round(0.7 * int(job.get("fps", 30))))), frames):
            scene.frame_set(f_)
            rots.append(tuple(math.degrees(v) for v in hb.rotation_euler))
        scene.frame_set(f_keep)
        if abs(rots[-1][2]) > 0.5 or max(abs(a - b) for a, b in zip(*rots)) > 0.5:
            errs.append(f"L65 {act['who']} look-up head rolls or drifts after its ease ({rots[0]} -> {rots[-1]})")
    report["sparkle_boxes"] = sparkle_boxes(job, scene, cam, rigs, frames)
    # L49 (gate 04): in a close-up or reaction the focus head stays 3%+ inside every edge on every frame, counting
    # the comp's punch crop after the punch (centred on the face box recorded here)
    if fo_focus is not None and job.get("shot") in ("CLOSE-UP", "REACTION") and "L49" not in (job.get("gate_exempt") or []):
        fps_ = int(job.get("fps", 30))
        pf = 1 + int(round((float(job.get("pad_seconds", 0)) + float(job["punch_at"])) * fps_)) \
            if job.get("punch_at") is not None else None
        frig = rigs.get(job.get("focus"))
        bad = []
        for f in range(1, frames + 1):
            scene.frame_set(f)
            pts = [world_to_camera_view(scene, cam, fo_focus.matrix_world @ v.co) for v in fo_focus.data.vertices]
            if frig is not None:
                pts.append(world_to_camera_view(scene, cam, head_point(frig, top=True)))
            if min(p.z for p in pts) <= 0:
                continue
            x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
            y0, y1 = 1 - max(p.y for p in pts), 1 - min(p.y for p in pts)
            if pf is not None and f == pf:
                report["punch_box"] = [round(v, 4) for v in (x0, y0, x1, y1)]
            m = 0.03
            if pf is not None and f >= pf:  # the punch crops (1 - 1/1.27)/2 off each side, around the face
                m += 0.11
            if x0 < m or x1 > 1 - m or y0 < m or y1 > 1 - m:
                edge = min((x0 - m, "left", x0), (1 - m - x1, "right", 1 - x1), (y0 - m, "top", y0),
                           (1 - m - y1, "bottom", 1 - y1))
                bad.append((f, edge[1], round(edge[2], 3)))
        if bad:
            errs.append(f"L49 {job.get('focus')}'s head comes within 3% of the frame edge on {len(bad)} frames "
                        f"(first {bad[0][0]}: {bad[0][1]} edge {bad[0][2]} away)")
    # L46 (gate): the featured face (eyes and mouth decal) never sits on the caption band (60-72% from the top)
    if fo_focus is not None and job.get("shot") not in ("WIDE", "LOOP", "TOP-DOWN"):
        hits, band = [], job.get("caption_band", CAPTION_BAND)
        for f in samples:
            scene.frame_set(f)
            pts = [world_to_camera_view(scene, cam, fo_focus.matrix_world @ v.co) for v in fo_focus.data.vertices]
            if min(p.z for p in pts) <= 0 or not all(0 <= p.x <= 1 for p in pts):
                continue
            y0, y1 = 1 - max(p.y for p in pts), 1 - min(p.y for p in pts)
            if y1 > band[0] and y0 < band[1]:
                hits.append((f, round(y0, 2), round(y1, 2)))
        if hits:
            errs.append(f"L46 {job.get('focus')}'s face is on the caption band in {len(hits)} frames, e.g. "
                        f"frame {hits[0][0]} face {hits[0][1]}-{hits[0][2]} from the top (band {band})")
    # L48 (gate A8): the featured character's own hands never pass over its face (a hop arc swung the forearms
    # across 2035's face on the way up)
    frig = rigs.get(job.get("focus"))
    if fo_focus is not None and frig is not None and frig.pose.bones.get("Forearm.L") is not None:
        cover = []
        for f in range(1, frames + 1):
            scene.frame_set(f)
            pts = [world_to_camera_view(scene, cam, fo_focus.matrix_world @ v.co) for v in fo_focus.data.vertices]
            if min(p.z for p in pts) <= 0:
                continue
            nrm = (fo_focus.matrix_world.to_3x3() @ fo_focus.data.polygons[0].normal).normalized()
            ctr = sum((fo_focus.matrix_world @ v.co for v in fo_focus.data.vertices), Vector()) / len(fo_focus.data.vertices)
            if nrm.dot((cam.matrix_world.translation - ctr).normalized()) < 0.5:  # side-on or turned away: arms
                continue  # legitimately pass in front of the head's outline (crowd circle jumps, 7.2)
            x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
            y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
            d_face = min(p.z for p in pts) + 0.6  # the arm bone runs through the block's centre, behind its front
            for side in ("L", "R"):
                fb = frig.pose.bones[f"Forearm.{side}"]
                for w in (fb.head, (fb.head + fb.tail) / 2, fb.tail):  # elbow, forearm, hand
                    h = world_to_camera_view(scene, cam, frig.matrix_world @ w)
                    if h.z < d_face and x0 + 0.1 * (x1 - x0) < h.x < x1 - 0.1 * (x1 - x0) \
                            and y0 + 0.1 * (y1 - y0) < h.y < y1 - 0.1 * (y1 - y0):
                        cover.append(f)
        if cover:
            errs.append(f"L48 {job.get('focus')}'s hand passes over its face on {len(set(cover))} frames "
                        f"(first frame {min(cover)})")
    # L75 (reviewer, walk kit v2): one character's hand never swings across another character's torso on screen
    if "L75" not in (job.get("gate_exempt") or []):
        errs += limb_over_body(scene, cam, rigs, range(1, frames + 1, 3))
    # L31: a travelling Guest never walks through another character (or a wall, checked in plan_travel)
    movers = {u for u, r in rigs.items() if any(fc.data_path == "location" for fc in _fcurves(r))}
    if movers:
        for f in samples:
            scene.frame_set(f)
            pos = {u: r.matrix_world.translation.copy() for u, r in rigs.items()}
            for u in movers:
                for v, q in pos.items():
                    if v != u and (pos[u].xy - q.xy).length < TRAVEL_GAP - 0.4:
                        errs.append(f"L31 frame {f}: {u} walks into {v} ({(pos[u].xy - q.xy).length:.1f} apart)")
        # L33 (gate a): a planted foot doesn't skate. Checked structurally (L41): a pinned walker (pin_feet) is
        # measured as the lower foot's ground slide per frame; any other mover may only change root xy while
        # both feet are off the ground (mid-hop). Grounded travel frames are counted and fail.
        report["foot_slide"] = {}
        for u in movers:
            rig = rigs[u]
            bones = [rig.pose.bones.get(f"Shin.{k}") or rig.pose.bones.get(f"Leg.{k}") for k in ("L", "R")]
            if None in bones:
                continue
            prev, slides, grounded = None, [], 0
            planted = list(rig.get("walk_planted") or [])  # L69: the walk kit's own contact foot, as pin_feet uses
            w0 = int(rig["pin_walk"][0]) if "pin_walk" in rig else 1
            for f in range(1, frames + 1):
                scene.frame_set(f)
                root = rig.matrix_world.translation.copy()
                ground = root.z
                feet = [rig.matrix_world @ b.tail for b in bones]
                low = min(range(2), key=lambda i: feet[i].z)
                if planted and 0 <= f - w0 < len(planted):
                    low = int(planted[f - w0])
                    if low < 0:  # settling: not a planted step (L70)
                        prev = None
                        continue
                down = feet[low].z < ground + 0.12
                if "pin_walk" in rig:
                    if prev is not None and prev[0] == low and down:
                        slides.append((feet[low].xy - prev[1]).length)
                elif prev is not None and down and (root.xy - prev[2]).length > 0.01:
                    grounded += 1
                prev = (low, feet[low].xy.copy(), root.xy.copy())
            if "pin_walk" in rig and slides:
                mean = sum(slides) / len(slides)
                report["foot_slide"][u] = round(mean, 4)
                if mean > FOOT_SLIDE:
                    errs.append(f"L33 {u}'s planted foot slides {mean:.3f} units a frame (max {FOOT_SLIDE})")
            elif "pin_walk" not in rig:
                report["foot_slide"][u] = f"{grounded} grounded travel frames"
                if grounded > 0:
                    errs.append(f"L33 {u} slides along the ground for {grounded} frames (travel only mid-hop)")
        C.log(f"[cuberton] foot slide shot {job['index']}: {report['foot_slide']}")
        # L32 (gate c): a moving Guest never crosses in front of the featured face for more than 3 frames
        fr = rigs.get(job.get("focus"))
        if fr is not None and job.get("focus") not in movers:
            for u in movers:
                run = worst = 0
                for f in range(1, frames + 1):
                    scene.frame_set(f)
                    ok1, fp = _in_frame(scene, cam, head_point(fr))
                    mp = world_to_camera_view(scene, cam, head_point(rigs[u], top=False) + Vector((0, 0, -0.8)))
                    nearer = (rigs[u].matrix_world.translation - cam.matrix_world.translation).length < \
                        (fr.matrix_world.translation - cam.matrix_world.translation).length
                    run = run + 1 if ok1 and nearer and abs(mp.x - fp.x) < 0.08 and abs(mp.y - fp.y) < 0.15 else 0
                    worst = max(worst, run)
                if worst > 3:
                    errs.append(f"L32 {u} crosses in front of {job['focus']}'s face for {worst} frames")
        scene.frame_set(1 + frames // 2)
    # L35 (Aidan): Joe never jumps with the Guests. His hips stay within JOE_LIFT of where they start, every frame.
    joe = rigs.get("narrator_extra")
    if joe is not None and joe.pose.bones.get("Hips") is not None:
        zs = []
        for f in range(1, frames + 1):
            scene.frame_set(f)
            zs.append((joe.matrix_world @ joe.pose.bones["Hips"].head).z)
        report["joe_lift"] = round(max(zs) - zs[0], 3)
        C.log(f"[cuberton] joe lift shot {job['index']}: {report['joe_lift']}")
        if max(zs) - zs[0] > JOE_LIFT:
            errs.append(f"L35 Joe leaves the ground ({max(zs) - zs[0]:.2f} units up): Joe never jumps with the Guests")
        scene.frame_set(1 + frames // 2)
    # L21 (gate A9): tag glyphs are clean: the black outline hugs the white digits, no stray stroke outside it
    dg = bpy.context.evaluated_depsgraph_get()
    for t in tags:
        kids = {c.name.rsplit("_", 1)[-1]: c for c in t.children}
        if any(getattr(c, "visible_shadow", False) for c in t.children_recursive):  # L24 (G9): no tag shadow
            errs.append(f"L24 tag {t.name[4:]} casts a shadow")
        if "in" not in kids or "out" not in kids or kids["in"].type != "FONT":
            continue
        boxes = []
        for c in (kids["in"], kids["out"]):
            me = c.evaluated_get(dg).to_mesh()
            xs = [v.co.x * c.scale.x for v in me.vertices]
            ys = [v.co.y * c.scale.y for v in me.vertices]
            boxes.append((min(xs, default=0), max(xs, default=0), min(ys, default=0), max(ys, default=0)))
            c.evaluated_get(dg).to_mesh_clear()
        (ix0, ix1, iy0, iy1), (ox0, ox1, oy0, oy1) = boxes
        w = max(0.1, ix1 - ix0)
        if ox0 > ix0 + 0.01 or ox1 < ix1 - 0.01 or ix0 - ox0 > 0.25 * w or ox1 - ix1 > 0.25 * w \
                or iy0 - oy0 > 0.35 or oy1 - iy1 > 0.35:
            errs.append(f"L21 tag {t.name[4:]}: outline does not match the digits (stray stroke or a gap)")
    errs += report.get("set_override_errs") or []  # L55: every episode set-override rule hit something
    # L53 (gate 06): nothing named sweeps across the lens (crowd movers there were removed in clear_lens_cone)
    if report.get("lens_cone_named"):
        errs.append(f"L53 within {LENS_CONE} units of the lens: {', '.join(report['lens_cone_named'])}")
    # L52 (gate 06): with tag cards on, no number tag is 3D text, and every card image loaded
    if job.get("tag_card_dir"):
        for t in tags:
            for c in t.children:
                if c.type == "FONT":
                    errs.append(f"L52 tag {t.name[4:]} is 3D text, not a card (its outline tears 8s and 9s)")
                elif c.name.endswith("_card"):
                    im = c.active_material.node_tree.nodes.get("Image Texture").image if c.active_material else None
                    if im is None or not im.size[0]:
                        errs.append(f"L52 tag {t.name[4:]}: card image missing")
    # L77 (part 2 gate 01): every named cast member reads. Its waist is in frame (shot 14 showed the blank Guest as
    # two legs cut by the top edge) and its head isn't hidden behind another character (shot 2: the Guest stood
    # straight behind Joe, so its empty tag floated by Joe's hair and read as his)
    errs += cast_reads(job, scene, cam, rigs, frames)
    if job.get("joe_tag_flicker") is not None and bpy.data.objects.get("TAG_joe_card") is None:
        errs.append("L83 Joe's flicker tag is not the standard EMPTY card (no tag_card_dir on the job)")
    if job.get("reflection") and bpy.data.objects.get("TAG_joe_reflection_card") is None and \
            job["reflection"].get("tag", True):
        errs.append("L80 the reflection's EMPTY tag is not the standard card (no tag_card_dir on the job)")
    # L80 (p2 gate 03, shot 22): a reflection shot shows the reflection: the lens stays 1.5+ u in front of the glass,
    # the mirrored Joe faces the lens, and the real Joe never stands on the line from the lens to his reflection
    dup = bpy.data.objects.get("RFL_joe")
    if job.get("reflection") and dup is not None:
        wy = float(job["reflection"]["window"][1])
        for f in sorted({1, frames}):
            scene.frame_set(f)
            co = cam.matrix_world.translation
            if wy - co.y < 1.5:
                errs.append(f"L80 frame {f}: the lens is {wy - co.y:.1f} u from the reflection glass (min 1.5)")
            fwd = dup.matrix_world.to_3x3() @ Vector((0, -1, 0))
            to_cam = (co - dup.matrix_world.translation)
            fwd.z = to_cam.z = 0
            if fwd.length and to_cam.length and fwd.normalized().dot(to_cam.normalized()) < 0.5:
                errs.append(f"L80 frame {f}: the reflected Joe faces away from the lens (Joe must face the window)")
            src = rigs.get(job["reflection"].get("who", "narrator_extra"))
            if src is not None:
                dg = bpy.context.evaluated_depsgraph_get()
                h = head_point(dup)
                hit = scene.ray_cast(dg, co, (h - co).normalized(), distance=(h - co).length)
                if hit[0] and _rig_owning(hit[4], {src}) is src:
                    errs.append(f"L80 frame {f}: the real Joe blocks the lens's view of his reflection")
    # L81/L83: where Joe's hoodie and his skin are on screen on a night or dusk frame, for the encode's colour check
    # (render.hoodie_hue_errors). L83: sampled by material, at several points, so a close-up or an arm in front
    # still finds them (shots 19 and 26 recorded nothing and slipped past the check)
    if job.get("sky_preset") in ("night", "dusk") and "narrator_extra" in rigs:
        mid = max(1, (frames + 1) // 2)
        report.update(joe_colour_px(scene, cam, rigs["narrator_extra"], mid))
    # L81: Joe's flicker tag and his hair top stay inside the frame (with the comp's move crop) through the shot
    tj = bpy.data.objects.get("TAG_joe")
    if job.get("joe_tag_flicker") is not None and tj is not None and "narrator_extra" in rigs:
        for f in sorted({1, frames // 2, frames}):
            scene.frame_set(f)
            pts = [world_to_camera_view(scene, cam, o.matrix_world @ Vector(c))
                   for o in [tj, *tj.children_recursive] if o.type in ("MESH", "FONT") for c in o.bound_box]
            pts.append(world_to_camera_view(scene, cam, head_point(rigs["narrator_extra"], top=True)))
            top = max(q.y for q in pts)
            if top > 1 - crop - 0.02:
                errs.append(f"L81 frame {f}: Joe's flicker tag or hair reaches the top edge (y {top:.2f})")
                break
    # L10 the character a beat names is on screen: Joe must be in frame for his tag flicker
    if job.get("joe_tag_flicker") is not None and "narrator_extra" in rigs:
        if not _in_frame(scene, cam, head_point(rigs["narrator_extra"], top=True), 0.03)[0]:
            errs.append("L10 Joe's head is out of frame on the beat whose picture is the tag over his head")
    exempt = set(job.get("gate_exempt") or [])  # director-approved per-shot exemptions, named in the shot plan
    if exempt:
        report["exempted"] = [e for e in errs if e.split()[0] in exempt]
        errs = [e for e in errs if e.split()[0] not in exempt]
    report["preflight"] = errs
    if errs:
        msg = "preflight failed (see app/cuberton/LESSONS.md):\n  " + "\n  ".join(errs[:12])
        if os.environ.get("CUBERTON_GATE", "fail") == "warn":
            C.log("WARNING " + msg)
        else:
            raise RuntimeError(msg)


def move_camera(job, cam_obj, tgt: Vector, frames: int, fps: int, focus_rig):
    """One camera state per shot: locked (dead still), creep (linear push), pull (linear lens widen), track
    (follows the subject's travel), establish (an 8% kick over 9 f, then the creep) or fly (one accelerating
    flight that lands on the framing). A punch zoom (sine bell, then a dead hold to the cut) can sit on a
    locked or creeping shot."""
    mode = job.get("camera") or "creep"
    creep_s = float(job.get("creep_per_s", CREEP_PER_S))  # director: the dread half creeps at 3%/s
    pad = float(job.get("pad_seconds", 0))
    end_f = max(2, frames)
    start, lens0 = cam_obj.location.copy(), cam_obj.data.lens
    off = start - tgt
    punch_f = None
    if job.get("punch_at") is not None and mode in ("locked", "creep"):
        punch_f = 1 + int(round((pad + float(job["punch_at"])) * fps))
        if punch_f >= end_f - 1:
            punch_f = None

    total_s = (end_f - 1) / fps

    def creep_loc(f):  # linear 5%/s push that ENDS on the planned framing (starts a touch wider: heads never crop)
        return tgt + off * (1.0 + creep_s * total_s) / (1.0 + creep_s * (f - 1) / fps)

    if mode == "fly" and job.get("fly"):
        cam_obj.data.dof.use_dof = False  # focus would smear the whole town on the way down
        mult = job["fly"]["mult"]
        d_end = off.length
        v_end = off.normalized()
        v_high = (v_end + Vector((0, 0, 1.6))).normalized()
        m_max = mult[0]
        f0 = 1 + int(round(pad * fps))
        for f in range(1, end_f + 1):
            i30 = max(0.0, (f - f0) * 30.0 / fps)
            k = int(i30)
            m = mult[min(k, len(mult) - 1)]
            if k + 1 < len(mult):
                m = m + (mult[k + 1] - m) * (i30 - k)
            if i30 >= len(mult) - 1:  # landed: the slow creep takes over
                m = 1.0 / (1.0 + creep_s * (i30 - len(mult) + 1) / 30.0)
            u = max(0.0, min(1.0, (m - 1.0) / (m_max - 1.0)))
            d = (v_end * (1 - u) + v_high * u).normalized()
            # Ep 11 check: an uncapped start sat ~200 units out, past the edge of the dressed town (half the frame
            # was empty void); the flight now starts at most 60 units out, same easing
            m_cap = max(1.0, 60.0 / max(d_end, 1e-3))
            if m_max > m_cap and m > 1.0:
                m = 1.0 + (m - 1.0) * (m_cap - 1.0) / (m_max - 1.0)
            cam_obj.location = tgt + d * d_end * m
            C.look_at(cam_obj, tgt)
            dive = job["fly"].get("dive")
            if dive and job["fly"].get("lens_from"):  # 9c: wide 20 mm over the street, 35 mm on landing
                u = min(1.0, max(0.0, (i30 - dive[0]) / max(1, dive[1] - dive[0])))
                cam_obj.data.lens = lens0 * (job["fly"]["lens_from"] + (1 - job["fly"]["lens_from"]) * u)
            _key_cam(cam_obj, f, rot=True)
        _interp(cam_obj)
        return
    if mode == "track" and focus_rig is not None:
        scene = bpy.context.scene
        base = None
        for f in list(range(1, end_f + 1, 2)) + [end_f]:
            scene.frame_set(f)
            p = focus_rig.matrix_world.translation.copy()
            base = base or p
            cam_obj.location = start + (p - base)
            _key_cam(cam_obj, f)
        scene.frame_set(1)
        _interp(cam_obj)
        return
    if job.get("flat_move") and mode in ("creep", "pull"):
        # L27: the comp scales the frame at 30 fps (render.flat_move_vf); Blender holds the move's widest framing
        if mode == "pull":
            cam_obj.data.lens = lens0 / (1.0 + PULL_PER_S * (end_f - 1) / fps)
        else:
            cam_obj.location = creep_loc(1)
        _key_cam(cam_obj, 1)
        job["_punch_frame"] = punch_f
        return
    if mode == "pull":  # opens on the planned framing (no cropped heads) and widens linearly from there
        _key_cam(cam_obj, 1)
        cam_obj.data.lens = lens0 / (1.0 + PULL_PER_S * (end_f - 1) / fps)
        _key_cam(cam_obj, end_f)
        _interp(cam_obj)
        return
    if mode == "establish":
        kick = max(2, int(round(9 * fps / 30)))
        cam_obj.location = tgt + off * 1.08
        _key_cam(cam_obj, 1)
        cam_obj.location = tgt + off
        _key_cam(cam_obj, kick)
        cam_obj.location = tgt + off / (1.0 + creep_s * (end_f - kick) / fps)
        _key_cam(cam_obj, end_f)
        _interp(cam_obj)
        for fc in _fcurves(cam_obj):
            fc.keyframe_points[0].interpolation = "SINE"
            fc.keyframe_points[0].easing = "EASE_OUT"
        return
    # locked / creep, with an optional punch
    stop = punch_f if punch_f else end_f
    cam_obj.location = creep_loc(1) if mode == "creep" else start
    _key_cam(cam_obj, 1)
    if mode == "creep":
        cam_obj.location = creep_loc(stop)
        _key_cam(cam_obj, stop)
    if punch_f:
        held = cam_obj.location.copy()
        if mode != "creep":
            _key_cam(cam_obj, punch_f)
        n = max(2, int(round(PUNCH_F30 * fps / 30)))
        pf1 = min(end_f, punch_f + n)
        cam_obj.location = held
        # the zoom itself is a 2D scale in the 30 fps comp (render.punch_vf); here the camera just stops dead
        cam_obj.data.lens = lens0 * (1.0 + (0.0 if job.get("punch_comp", True) else PUNCH_PCT))
        _key_cam(cam_obj, pf1)
        _key_cam(cam_obj, end_f)  # dead hold to the cut: no drift after a punch
    elif mode == "locked":
        _key_cam(cam_obj, end_f)
    _interp(cam_obj)
    if punch_f:
        for fc in _fcurves(cam_obj.data):
            for kp in fc.keyframe_points:
                if abs(kp.co.x - punch_f) < 0.5:
                    kp.interpolation, kp.easing = "SINE", "EASE_IN_OUT"
                elif kp.co.x > punch_f:
                    kp.interpolation = "CONSTANT"
    job["_punch_frame"] = punch_f


def _fcurves(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves") and act.fcurves is not None:
        try:
            return list(act.fcurves)
        except TypeError:
            pass
    out = []
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out += list(bag.fcurves)
    return out


TRAVEL_SPEED = {"hop_travel": 1.2, "wander": 1.6}  # units per second, as actions.py keys them
JOE_LIFT = 0.25  # L35: a talk bob is ~0.05; any hop rises 1.4
FOOT_SLIDE = 0.02  # units per frame at 30 fps (a 1.6 u/s walk with no foot plant slides ~0.053)
TRAVEL_GAP = 1.8  # L31: two characters' centres never come closer than this while one of them travels


def _path_blocked(a: Vector, b: Vector) -> bool:
    """A wall, fence, house or prop between a and b at waist height (characters and tags don't count)."""
    dg = bpy.context.evaluated_depsgraph_get()
    d = b - a
    dist, o = d.length, a.copy()
    if dist < 1e-3:
        return False
    d.normalize()
    for _ in range(8):
        hit, loc, _n, _i, obj, _m = bpy.context.scene.ray_cast(dg, o, d, distance=dist - (o - a).length + 0.6)
        if not hit:
            return False
        if obj is None or _is_character(obj) or obj.name.startswith(("TAG_", "FX_", "CLOUD", "grass")):
            o = loc + d * 0.05
            continue
        return True
    return False


def travel_speed(rig, act, fps) -> float:
    """L69: a wander is a walk-kit walk now (the root follows the planted foot), so its speed is the kit's stride
    speed for this rig's legs, not the old fixed 1.6 u/s the planner assumed (crowd walkers ran into each other)."""
    if act == "wander":
        import walk_kit

        return walk_kit.stride_speed(rig, "walk", fps)
    return TRAVEL_SPEED[act]


def pin_feet(rig, f0, f1, shot=None):
    """Gate (a): walk the root from the legs. Each frame the lower (planted) foot is pinned where it was, and the
    root takes up the difference, so a walk never skates. The net travel follows the gait."""
    scene = bpy.context.scene
    bones = [rig.pose.bones.get(f"Shin.{k}") or rig.pose.bones.get(f"Leg.{k}") for k in ("L", "R")]
    if None in bones:
        return
    prev = None
    start_loc = rig.location.copy()
    planted = list(rig.get("walk_planted") or [])  # L69: the walk kit says which foot is down (by height it flipped
    w0 = int(rig["pin_walk"][0]) if rig.get("pin_walk") else f0  # on short shots, so the root stepped backwards)
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        feet = [rig.matrix_world @ b.tail for b in bones]
        if planted and 0 <= f - w0 < len(planted):
            low = int(planted[f - w0])
            if low < 0:  # settling after the walk: the root holds (L70)
                rig.keyframe_insert("location", frame=f)
                prev = None
                continue
        else:
            low = min(range(2), key=lambda i: feet[i].z)
        if prev is not None and prev[0] == low:
            d = prev[1] - feet[low].xy
            rig.location.x += d.x
            rig.location.y += d.y
            bpy.context.view_layer.update()
            feet[low] = rig.matrix_world @ bones[low].tail
        rig.keyframe_insert("location", frame=f)
        prev = (low, feet[low].xy.copy())
    moved = rig.location - start_loc
    fwd = rig.matrix_world.to_3x3() @ Vector((0, -1, 0))
    C.log(f"[cuberton] pin_feet shot {shot} {rig.name}: moved {moved.length:.2f} (facing dot {moved.normalized().dot(fwd.normalized()) if moved.length > 1e-3 else 0:.2f})")


def _blocks_view(p: Vector, cam: Vector, focus: Vector, lateral=1.6) -> bool:
    """p stands between the camera and the focus character, within `lateral` units of the line of sight."""
    d = (focus - cam).xy
    if d.length < 1e-3:
        return False
    u = (p - cam).xy.dot(d) / d.length_squared
    if not 0.0 < u < 1.0:
        return False
    return ((p - cam).xy - d * u).length < lateral


def plan_travel(job, rigs, pad, fps):
    """Crowd Guests that move around (hop_travel, wander) get a clear straight path: no wall in the way and no
    other character within TRAVEL_GAP at any moment. A blocked mover turns round; if that is blocked too it
    hops in place. Runs before the actions are keyed, so the keys follow the final facing."""
    tracks = []  # (start xy, end xy, t0, t1) of accepted movers; everyone else stands where placed
    fr = rigs.get(job.get("focus"))
    focus_p = fr.location.copy() if fr is not None else None
    cam_p = Vector(job.get("wide_loc") or job["plate"]["loc"]) if focus_p is not None else None
    movers = [a for a in job.get("actions", []) if a["act"] in TRAVEL_SPEED and a["who"] in rigs]
    still = [r.location.copy() for u, r in rigs.items() if u not in {a["who"] for a in movers}]
    for act in movers:
        rig = rigs[act["who"]]
        t0, t1 = float(act.get("start", 0)) + pad, float(act.get("end", job["content_seconds"])) + pad
        ok = False
        for turn in (0.0, math.pi):
            rig.rotation_euler.z += turn
            bpy.context.view_layer.update()
            fwd = rig.matrix_world.to_3x3() @ Vector((0, -1, 0))
            fwd.z = 0
            if fwd.length < 1e-3:
                continue
            fwd.normalize()
            a = rig.location.copy()
            b = a + fwd * travel_speed(rig, act["act"], fps) * (t1 - t0 + 0.6)  # + one hop: can finish late
            clear = not any(_path_blocked(a + Vector((0, 0, h)), b + Vector((0, 0, h))) for h in (0.35, 1.0))
            for k in range(11):
                if not clear:
                    break
                p = a.lerp(b, k / 10)
                t = t0 + (t1 - t0) * k / 10
                if any((p.xy - q.xy).length < TRAVEL_GAP for q in still):
                    clear = False
                if cam_p is not None and _blocks_view(p, cam_p, focus_p):  # gate (c): never across a featured face
                    clear = False
                for (sa, sb, u0, u1) in tracks:
                    tt = min(1.0, max(0.0, (t - u0) / max(1e-3, u1 - u0)))
                    if (p.xy - sa.lerp(sb, tt).xy).length < TRAVEL_GAP:
                        clear = False
            if clear:
                tracks.append((a, b, t0, t1))
                ok = True
                break
            rig.rotation_euler.z -= turn
        if not ok:
            act["act"] = "idle" if act["who"] == "narrator_extra" else "hop"  # L35: Joe never hops
            still.append(rig.location.copy())
    bpy.context.view_layer.update()


def _is_character(obj) -> bool:
    if obj.parent is not None and obj.parent.type == "ARMATURE":
        return True
    return any(c.name.startswith(("CHAR_", "GEN_", "EXTRA_")) for c in obj.users_collection)


def _owner_rig(obj):
    o = obj
    while o is not None:
        if o.type == "ARMATURE":
            return o
        o = o.parent
    return None


def _bbox_center(obj) -> Vector:
    """World-space centre of an object and its children (a prop's root often sits on the ground)."""
    pts = []
    for o in [obj, *obj.children_recursive]:
        if o.type == "MESH":
            pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
    if not pts:
        return obj.matrix_world.translation.copy()
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (lo + hi) / 2


def _ray_free(dg, scene, loc: Vector, target: Vector, focus_rig, ignore=()) -> bool:
    d = loc - target
    dist = d.length
    if dist < 1e-3:
        return True
    n = d.normalized()
    start, travelled = target + n * 0.3, 0.3
    for _ in range(16):
        hit, pos, _n, _i, obj, _m = scene.ray_cast(dg, start, n, distance=max(0.01, dist - travelled))
        if not hit or obj is None:
            return True
        own = _owner_rig(obj)
        mine = own is not None and (own == focus_rig or own.parent == focus_rig or focus_rig.parent == own)
        if mine or obj.name in ignore or obj.name.startswith("FX_") or "_face" in obj.name:
            step = (pos - start).length + 0.05
            start, travelled = pos + n * 0.05, travelled + step
            continue
        if os.environ.get("CUBERTON_CAM_DEBUG"):
            C.log(f"  blocked by {obj.name}")
        return False
    return True


def rig_paths(frames: int) -> dict:
    """Where every character is at the start, middle and end of the shot (walkers move)."""
    scene = bpy.context.scene
    keep = scene.frame_current
    rigs = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    out = {r.name: [] for r in rigs}
    for f in sorted({1, max(1, frames // 2), max(1, frames)}):
        scene.frame_set(f)
        for r in rigs:
            out[r.name].append(r.matrix_world.translation.copy())
    scene.frame_set(keep)
    return out


def nobody_in_front(loc: Vector, target: Vector, lens: float, focus_rig, paths=None) -> bool:
    """False when another character stands between the camera and the subject inside the frame (they would
    fill a third of the shot as a blurry wall, review 2 shot 20)."""
    look = target - loc
    dist = look.length
    if dist < 1e-3:
        return True
    look.normalize()
    hfov = 2 * math.atan(math.tan(math.atan(18.0 / lens)) * 9 / 16)
    for rig in [o for o in bpy.data.objects if o.type == "ARMATURE" and o is not focus_rig]:
        if rig.parent is focus_rig or focus_rig.parent is rig or rig.hide_render:
            continue
        for p in (paths or {}).get(rig.name) or [rig.matrix_world.translation]:
            v = p + Vector((0, 0, 2.0)) - loc
            depth = v.dot(look)
            if depth <= 0 or depth > dist - 1.5:  # level with the subject reads as a two-shot, not a wall
                continue
            side = (v - look * depth).length - 2.0  # half a body's width with arms and a hoodie, plus margin
            if os.environ.get("CUBERTON_CAM_DEBUG"):
                C.log(f"  front? {rig.name} depth {depth:.1f}/{dist:.1f} side {side:.1f} lim {depth * math.tan(hfov / 2):.1f}")
            if side / depth < math.tan(hfov / 2):
                return False
    return True


def line_is_free(loc: Vector, target: Vector, focus_rig, prop_only=False, ignore=()) -> bool:
    """True when nothing but the subject itself (and effects) sits between the camera and the subject's
    head, face and the aim point. A prop INSERT only needs the prop itself in view."""
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    if prop_only:
        return _ray_free(dg, scene, loc, target, focus_rig, ignore)
    pts = [target, head_point(focus_rig), head_point(focus_rig, top=True) + Vector((0, 0, 0.3))]
    return all(_ray_free(dg, scene, loc, p, focus_rig, ignore) for p in pts)


def clear_camera(loc: Vector, target: Vector) -> Vector:
    """If a wall or prop blocks the camera, step it toward the target until clear.
    Characters never push the camera (the ray starts inside the subject)."""
    scene = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    d = loc - target
    dist = d.length
    if dist < 1e-3:
        return loc
    n = d.normalized()
    start, travelled = target + n * 0.6, 0.6
    for _ in range(12):
        hit, pos, _n, _i, obj, _m = scene.ray_cast(dg, start, n, distance=max(0.01, dist - travelled))
        if not hit or obj is None:
            return loc
        # goopie review: low things (fences, rails, planters, benches) are foreground framing,
        # not walls, so they never push the camera in
        low = (obj.type == "MESH" and obj.dimensions.z < 2.2
                                and max(obj.dimensions.x, obj.dimensions.y) < 12)
        if obj.name.startswith(("FX_", "PRP_")) or "_face" in obj.name or _is_character(obj) or low:
            step = (pos - start).length + 0.05
            start, travelled = pos + n * 0.05, travelled + step
            continue
        new = pos - n * 0.4
        return new if (new - target).length > 1.5 else loc
    return loc


# ---------------------------------------------------------------- props

def build_prop(spec, coll, rigs, frames, fps, pad, job):
    pid = spec["id"]
    on = spec.get("on")
    rig = rigs.get(on)
    loc = Vector(spec.get("loc", (0, 0, 0)))
    kw = {k: spec[k] for k in ("value", "state", "role") if k in spec}
    if pid == "pct_tag" and "value" not in kw:
        kw["value"] = job.get("percentages", {}).get(on, 7)
    if spec.get("blend"):  # an approved kit prop (Town Request build)
        obj = PL.load_kit_prop(spec["blend"], pid, coll)
    else:
        obj = PL.BUILDERS[pid](coll=coll, loc=(0, 0, 0), **kw)
    stack = spec.get("stack", 0)
    if rig is not None and pid in HEAD_SLOT_PROPS:
        top = head_point(rig, top=True)
        offset = {"pct_tag": Vector((0, 0, 1.0 + stack * 1.15)), "chance_button": Vector((2.4, 0, 1.0)),
                  "role_title": Vector((0, 0, 2.4)), "word_bubble": Vector((1.5, -0.2, 0.2)),
                  "empty_bubble": Vector((1.5, -0.2, 0.0)), "sweater": Vector((0, -0.05, 0.95))}[pid]
        obj.location = top + offset
        obj.parent = rig
        obj.matrix_parent_inverse = rig.matrix_world.inverted()
        face = obj.location
        obj.rotation_euler = (0, 0, rig.rotation_euler.z)
        _ = face
    elif rig is not None and (pid in HAND_SLOT_PROPS or (spec.get("blend") and spec.get("hand"))):
        bpy.context.view_layer.update()
        side = spec.get("hand", "R")
        hand = hand_point(rig, side)
        obj.parent = rig
        obj.parent_type = "BONE"
        obj.parent_bone = f"Arm.{side}" if rig.pose.bones.get(f"Arm.{side}") else ""
        world = rig.matrix_world.copy()
        world.translation = hand + Vector((0, -0.45, -0.05))
        obj.matrix_world = world
    else:
        anchor = Vector((0, 0, 0)) if spec.get("abs") else Vector(job.get("_center", (0, 0, 0)))
        obj.location = anchor + loc
        if spec.get("abs"):  # sit on whatever is there (grass, path, porch step), not buried at z 0
            bpy.context.view_layer.update()
            obj.location.z = floor_z(obj.location.x, obj.location.y, 0.0, list(rigs.values()) + [obj, *obj.children_recursive]) + loc.z
    t_off = pad
    if spec.get("pop") is not None:
        PL.pop_in(obj, 1 + int(round((spec["pop"] + t_off) * fps)), fps)
    if spec.get("poof") is not None:
        bpy.context.view_layer.update()
        PL.make_poof(coll, obj.matrix_world.translation, frame_start=1 + int(round((spec["poof"] + t_off) * fps)),
                     fps=fps, scale=spec.get("poof_scale", 0.8))
    if spec.get("rise"):
        z0 = obj.location.z
        obj.keyframe_insert("location", frame=1)
        obj.location.z = z0 + spec["rise"]
        obj.keyframe_insert("location", frame=frames)
    if spec.get("fade") is not None:
        f = 1 + int(round((spec["fade"] + t_off) * fps))
        obj.keyframe_insert("scale", frame=f)
        s = obj.scale.copy()
        obj.scale = (0, 0, 0)
        obj.keyframe_insert("scale", frame=f + int(0.3 * fps))
        obj.scale = s
    if spec.get("gone_at") is not None:  # vanish instantly (used with a poof)
        f = 1 + int(round((spec["gone_at"] + t_off) * fps))
        s = obj.scale.copy()
        obj.keyframe_insert("scale", frame=f - 1)
        obj.scale = (0, 0, 0)
        obj.keyframe_insert("scale", frame=f)
        obj.scale = s
    if pid == "chance_button" and spec.get("state", "SPIN").upper() == "SPIN":
        # Spinning: a fast wobble about the vertical axis.
        for k in range(0, frames + 1, max(1, fps // 10)):
            obj.rotation_euler.z = math.radians(25 * math.sin(k * 1.7))
            obj.keyframe_insert("rotation_euler", frame=1 + k)
    if pid == "knife" and spec.get("bonk") is not None:
        rig_k = next((o for o in obj.children_recursive if o.type == "ARMATURE"), None)
        f0 = 1 + int(round((spec["bonk"] + t_off) * fps))
        if rig_k is not None:
            for df, amt in ((0, 0.0), (2, 1.0), (5, -0.45), (8, 0.2), (11, 0.0)):
                PL.set_knife_bend(rig_k, amt, frame=f0 + df)
    if pid == "knife" and spec.get("droop"):
        rig_k = next((o for o in obj.children_recursive if o.type == "ARMATURE"), None)
        if rig_k is not None:
            f0 = 1 + int(round(((spec.get("pop") or 0) + 0.3 + t_off) * fps))
            for df, amt in ((0, -0.3), (3, 0.6), (6, 0.25), (9, 0.35)):
                PL.set_knife_bend(rig_k, amt, frame=f0 + df)
    bpy.context.view_layer.update()
    return obj


# ---------------------------------------------------------------- main

def apply_set_override(job: dict) -> list:
    """Episode-only set recolour (Aidan, Dec 6: the warm house for the Guest episode only). Each rule is
    [object-name prefix, original colour, new colour]: objects with that prefix get a new material in place of
    the one with the original colour. The set's .blend on disk is never saved, so other episodes keep the kit."""
    errs, made = [], {}
    for prefix, src, dst in job.get("set_override") or []:
        hits = 0
        for o in bpy.data.objects:
            if not o.name.startswith(prefix):
                continue
            for slot in getattr(o, "material_slots", []):
                m = slot.material
                if m is None or not m.name.upper().startswith(src.upper()):
                    continue
                key = (m.name, dst)
                if key not in made:
                    nm = m.copy()
                    nm.name = f"{m.name}_ov_{dst}"
                    col = C.hex_to_linear(dst)
                    b = nm.node_tree.nodes.get("Principled BSDF") if nm.use_nodes and nm.node_tree else None
                    if b is not None:
                        b.inputs["Base Color"].default_value = col
                    nm.diffuse_color = col
                    made[key] = nm
                slot.material = made[key]
                hits += 1
        if not hits:  # L55: a rule that matches nothing is a typo or a renamed kit piece, not a silent no-op
            errs.append(f"L55 set override {prefix} {src}->{dst} matched no object")
    return errs


def render_job(job: dict) -> dict:
    t0 = time.time()
    bpy.ops.wm.open_mainfile(filepath=job["set_blend"])
    override_errs = apply_set_override(job)
    scene = bpy.context.scene
    C.configure(job.get("look", {}))
    fps = job["fps"]
    frames = job["frames"]
    pad = job.get("pad_seconds", 0.0)
    scene.render.fps = fps
    scene.frame_start, scene.frame_end = 1, frames
    if job.get("engine") == "workbench":
        if job.get("sky", True):
            add_sky(scene)
    else:
        import house_kit

        house_kit.build(scene, job)  # Joe's porch and yard (Aidan, Dec 7: every episode), before dressing
        if job.get("dress", True):
            import dressing

            dressing.dress(scene, job)
        sunny_look(scene, job.get("sky_preset", "day"))
        if job.get("set_id") == "narrator_house" and job.get("sky_preset", "day") != "uncanny":
            scene.view_settings.exposure -= HOUSE_EXPOSURE  # L60: the house measured ~15% over goopie's lightness
    if job.get("backdrop"):
        add_backdrop(job)
    coll = bpy.data.collections.new("SHOT")
    scene.collection.children.link(coll)
    K.use_collection(coll)
    marks = sorted([o for o in bpy.data.objects if o.name.startswith("MARK_")], key=lambda o: o.name)
    if not marks:
        marks = []
    cam_hint = Vector(job["plate"]["loc"])
    rigs, colls, report = {}, {}, {"index": job["index"], "heads": {}, "blinks": 0}
    placed = 0
    behind = 0
    for member in job["cast"]:
        if member.get("generated"):
            mcoll, rig = build_generated(member)
        else:
            mcoll, rig = append_character(member)
        uid = member.get("uid", member["id"])
        bones = rig.data.bones
        if bones.get("Arm.R") is not None and bones.get("Forearm.R") is None:
            # goopie review: one body style everywhere. A humanoid without elbows is the old R6 body.
            msg = f"{uid} is on the old R6 body ({member.get('blend', 'generated')}); rebuild it on R15"
            report.setdefault("old_bodies", []).append(uid)
            if os.environ.get("CUBERTON_REQUIRE_R15", "1") != "0":
                raise RuntimeError(msg)
            C.log("WARNING " + msg)
        rigs[uid] = rig
        colls[uid] = mcoll
        if "dog" not in rigs:  # Willa's master walks Dice: his rig answers to "dog" too
            pup = next((o for o in mcoll.all_objects if o.type == "ARMATURE" and o.name.startswith(f"{member['rig']}_dog")), None) \
                if member.get("rig") else None
            if pup is not None:
                rigs["dog"] = pup
        if member.get("background"):
            rig.location = background_spot(job, len([u for u in rigs if u.startswith("bg")]) - 1)
        elif member.get("pos"):
            rig.location = Vector(member["pos"])
        elif placed < len(marks):
            rig.location = marks[placed].location.copy()
            placed += 1
        else:
            base = marks[0].location if marks else Vector((0, 0, 0))
            rig.location = base + Vector((-3.0 + (behind % 4) * 2.0, 2.0 + 2.0 * (behind // 4), 0))
            behind += 1
        hint = marks[0].location.z if marks else 0.0
        rig.location.z = floor_z(rig.location.x, rig.location.y, hint, list(rigs.values())) + member.get("z", 0.0)
        if member.get("scale"):
            rig.scale = (member["scale"],) * 3
        face_camera(rig, member.get("face_toward") or cam_hint)
        if member.get("yaw") is not None:
            rig.rotation_euler.z += math.radians(member["yaw"])
    bpy.context.view_layer.update()
    # L69: an empty shot with its own camera is centred on that camera's target, not the plate's far-off one
    empty_tgt = (job.get("cam") or {}).get("target") or job["plate"]["target"]
    center = sum((r.location for r in rigs.values()), Vector()) / max(1, len(rigs)) if rigs else Vector(empty_tgt)
    job["_center"] = tuple(center)

    plan_travel(job, rigs, pad, fps)
    # Actions (toy-like keys) and faces. A sitter goes to the nearest seat; with no seat nearby she stands
    # (idle) instead of sitting on air.
    for act in job.get("actions", []):
        rig = rigs.get(act["who"])
        if rig is None:
            continue
        if act["act"] == "sit" and rig.pose.bones.get("Body") is None:
            if not seat_down(rig):
                act = dict(act, act="idle")
        f_start = 1 + int(round((act.get("start", 0) + pad) * fps))
        if act.get("yaw") is not None:  # L65: head yaw for look acts (toward a named point, director 20.1)
            rig["look_yaw"] = float(act["yaw"])
        A.apply(rig, act["act"], start=f_start,
                end=1 + int(round((act.get("end", job["content_seconds"]) + pad) * fps)), fps=fps,
                seed=job["index"] * 31 + len(act["who"]))
        if act["act"] == "sit" and "_seat_top" in rig:
            fit_on_seat(rig, rig["_seat_top"], f_start + 1)
    for u, rig in rigs.items():
        if "pin_walk" in rig:
            pin_feet(rig, *rig["pin_walk"], job.get("index"))
            # L72 (reviewer, walk kit v1): a hand prop swinging with the walk read as a stray disc on the next
            # character's chest; walkers put their hand props away
            for c in rig.children_recursive:
                if "_prop_" in c.name:
                    c.hide_render = True
                    c.hide_viewport = True
    for member in job["cast"]:
        uid = member.get("uid", member["id"])
        expr = job.get("expressions", {}).get(uid, member.get("expression", "neutral"))
        faces_dir = member.get("faces_dir")
        for fo in face_objects(colls[uid]):
            if faces_dir:
                set_face(fo, os.path.join(faces_dir, f"swap_{expr}.png"))
                tracks, blink_until = [], frames
                talk = job.get("talk_faces", {}).get(uid) or []
                if uid in job.get("talkers", []) and len(talk) >= 2:
                    # v2 3c lip flap: open, mid, closed (own face), mid ... a swap every ~3 f at 30 fps; eyes stay
                    step = max(1, int(round(3 * fps / 30)))
                    cyc = [0, 1, None, 1]
                    spans = {0: [], 1: []}
                    for k, f in enumerate(range(1, frames + 1, step)):
                        if cyc[k % 4] is not None:
                            spans[cyc[k % 4]].append((f, f + step))
                    tracks += [(talk[0], spans[0]), (talk[1], spans[1])]
                    blink_until = 0  # the mouth is swapping already; a blink here would flash the other mouth
                if uid == job.get("focus") and job.get("punch_at") is not None \
                        and member.get("id") not in ("guest", "narrator_extra"):  # v2 3d: shocked on the punch
                    # (Guests keep their plain face; Joe stays deadpan: FIX #2, gate G5)
                    pf = 1 + int(round((pad + float(job["punch_at"])) * fps))
                    if pf < frames:
                        tracks = [(n, [(a, min(b, pf)) for a, b in r if a < pf]) for n, r in tracks]
                        tracks.append((os.path.join(faces_dir, "swap_surprised.png"), [(pf, frames + 1)]))
                        blink_until = min(blink_until, pf - 3)
                if blink_until > 3:
                    report["blinks"] += add_blinks(fo, os.path.join(faces_dir, "swap_blink.png"), blink_until, fps,
                                                   seed=job["index"] * 7 + len(uid), sleeping=expr == "sleeping")
                spans_all = []
                for n, (name, spans) in enumerate(tracks):
                    if face_track(fo, name, spans, proud=0.003 * (n + 1)):
                        spans_all += spans
                if spans_all:  # hard swap: the base face is off while another face is on (no double mouths)
                    fo.hide_render = False
                    fo.keyframe_insert("hide_render", frame=1)
                    for f0, f1 in sorted(spans_all):
                        fo.hide_render = True
                        fo.keyframe_insert("hide_render", frame=max(1, f0))
                        fo.hide_render = False
                        fo.keyframe_insert("hide_render", frame=max(f0 + 1, f1))

    flat_face_decals(colls)
    gaps = face_gaps(colls, frames)
    if gaps:  # Aidan: "the faces are cutting in and out" - never render a frame where a face has no layer on
        raise RuntimeError(f"faces with no visible layer: {gaps[:6]}")

    # Props.
    insert_point, built = None, []
    for spec in job.get("props", []):
        obj = build_prop(spec, coll, rigs, frames, fps, pad, job)
        built.append(obj)
        r = rigs.get(spec.get("on"))
        if insert_point is None and r is not None:
            bpy.context.view_layer.update()
            if spec["id"] in HEAD_SLOT_PROPS:  # aim at the prop itself (plus half of any rise)
                insert_point = tuple(obj.matrix_world.translation + Vector((0, 0, spec.get("rise", 0) / 2)))
            elif spec["id"] in HAND_SLOT_PROPS:
                insert_point = tuple(hand_point(r, spec.get("hand", "R")))
        if spec.get("insert"):
            bpy.context.view_layer.update()
            insert_point = tuple(_bbox_center(obj))
    if insert_point is None and built:
        bpy.context.view_layer.update()
        insert_point = tuple(_bbox_center(built[0]))  # INSERT frames the shot's first prop
    job["_insert_point"] = insert_point
    job["_prop_names"] = {o.name for b in built for o in [b, *b.children_recursive]}

    # Clock: the minute hand clicks to 12.
    if job.get("clock_click") is not None:
        hand = bpy.data.objects.get("CLOCK_minute")
        if hand is not None:
            f = 1 + int(round((job["clock_click"] + pad) * fps))
            hand.rotation_euler.y = math.radians(-6)
            hand.keyframe_insert("rotation_euler", frame=max(1, f - 1))
            hand.rotation_euler.y = 0.0
            hand.keyframe_insert("rotation_euler", frame=f)
            for fc in _fcurves(hand):
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"

    # Camera.
    cam_data = bpy.data.cameras.new("SHOTCAM")
    cam_data.clip_end = 800
    cam = bpy.data.objects.new("SHOTCAM", cam_data)
    scene.collection.objects.link(cam)
    focus = rigs.get(job.get("focus")) if job.get("focus") else None
    other = rigs.get(job.get("other")) if job.get("other") else None
    if focus is None and job["shot"] not in ("WIDE", "LOOP", "TOP-DOWN") and rigs:
        focus = next(iter(rigs.values()))
    report["camera"] = place_camera(job, rigs, cam, job["shot"], frames, fps, focus, other)
    if job.get("shake_at") is not None:
        f = 1 + int(round((job["shake_at"] + pad) * fps))
        base = cam.location.copy()
        cam.keyframe_insert("location", frame=f - 1)
        cam.location = base + Vector((0.12, 0, -0.08))
        cam.keyframe_insert("location", frame=f)
        cam.location = base
        cam.keyframe_insert("location", frame=f + 1)
    scene.camera = cam
    clouds = bpy.data.collections.get("CLOUDS")
    if clouds is not None and job.get("sky_preset", "day") != "night":
        scene.frame_set(1)
        add_sun_disk(scene, clouds)
        report["view_puffs"] = add_view_puffs(scene, clouds, job.get("sky_preset", "day"), frames)
    add_face_fill(scene, cam, job.get("sky_preset", "day"))
    mood_dressing(scene, job.get("sky_preset", "day"))
    joe = rigs.get("narrator_extra")
    report["night_lights"] = night_lights(scene, cam, job.get("sky_preset", "day"),
                                          subject=head_point(joe) + Vector((0, 0, -0.8)) if joe is not None else None,
                                          close=job.get("shot") in NIGHT_CLOSE_SHOTS,
                                          receivers=colls.get("narrator_extra"))
    guest_extras(job, rigs, colls, cam, frames, fps, pad)
    for rig in rigs.values():
        if rig.get("mug"):
            add_mug(rig, next(iter(rig.users_collection)))
    if job.get("reflection"):
        rcoll = bpy.data.collections.new("REFLECTION")
        scene.collection.children.link(rcoll)
        dup = add_reflection(job, rigs, colls, cam, rcoll)
        if dup is not None and job["reflection"].get("tag", True):
            root, parts = make_tag("joe_reflection", dup, "", cam, rcoll, job.get("tag_card_dir"))
            # L80 (p2 gate 03): behind the blended glass the card's clear area sorted wrong and the pill read as a
            # thin dark rectangle. The reflection's tag sits ON the glass, where the lens sees the reflected head's
            # tag, unmirrored and in front of the glass
            scene.frame_set(1)
            bpy.context.view_layer.update()
            wpos = root.matrix_world.translation.copy()
            co = cam.matrix_world.translation
            gy = float(job["reflection"]["window"][1]) - 0.06
            k = 1.0
            if abs(wpos.y - co.y) > 1e-3:
                k = (gy - co.y) / (wpos.y - co.y)
                wpos = co + (wpos - co) * k
            for c in [c for c in root.constraints if c.type == "COPY_LOCATION"]:
                root.constraints.remove(c)
            root.location = wpos
            root.scale = (abs(k),) * 3  # same size on screen, nearer the lens
            for o in parts:
                for slot in o.material_slots:
                    m = slot.material.copy() if slot.material else None
                    if m is not None and m.use_nodes:
                        b = m.node_tree.nodes.get("Principled BSDF")
                        if b is not None:  # 60% opacity (reviewer audit 3)
                            for lk in list(m.node_tree.links):
                                if lk.to_socket == b.inputs["Alpha"]:
                                    mul = m.node_tree.nodes.new("ShaderNodeMath")
                                    mul.operation = "MULTIPLY"
                                    mul.inputs[1].default_value = 0.6
                                    m.node_tree.links.new(lk.from_socket, mul.inputs[0])
                                    m.node_tree.links.new(mul.outputs[0], b.inputs["Alpha"])
                        slot.material = m
        report["reflection"] = dup.name if dup is not None else None
    clear_lens_cone(job, scene, cam, rigs, colls, frames, report)
    clear_fill_blockers(job, scene, cam, rigs, frames, report)
    import house_kit

    report["fence_hidden"] = house_kit.clear_near_lens(scene, cam, frames)

    # Projected heads: faces 20-60% from the top, hidden heads outside the frame.
    scene.frame_set(1 + int(frames / 2))
    for uid, rig in rigs.items():
        p = world_to_camera_view(scene, cam, head_point(rig))
        report["heads"][uid] = {"x": round(p.x, 3), "y_from_top": round(1 - p.y, 3), "in_front": p.z > 0}
    for hid in job.get("hidden", []):
        rig = rigs.get(hid)
        if rig is None:
            continue
        for attempt in range(8):
            ok = True
            for f in range(1, frames + 1, max(1, frames // 6)):
                scene.frame_set(f)
                p = world_to_camera_view(scene, cam, head_point(rig, top=False))
                if p.z > 0 and -0.05 <= p.x <= 1.05 and -0.05 <= p.y <= 1.05:
                    ok = False
                    break
            if ok:
                break
            for fc in _fcurves(cam):
                cam.animation_data.action = None
                break
            cam.location.z -= 0.6
            C.look_at(cam, hand_point(rig) + Vector((0, 0, -0.6)))
        report["hidden_head_outside"] = ok
        report["heads"][hid]["hidden"] = True

    report["set_override_errs"] = override_errs
    preflight(job, scene, cam, rigs, frames, report)
    if os.environ.get("CUBERTON_PREFLIGHT_ONLY"):  # dry run: every guard on every shot, no frames
        C.log(f"[cuberton] preflight PASS shot {job['index']}")
        with open(os.path.join(job["out_dir"], "report.json"), "w") as fh:
            json.dump(report, fh, default=str)
        return report

    # Render.
    w, h = job["resolution"]
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    if job.get("engine") == "workbench":
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "TEXTURE"  # face decals show; plain materials keep their color
        scene.display.shading.show_shadows = True
        scene.display.shading.shadow_intensity = 0.35
        scene.display.shading.show_cavity = False
        try:
            scene.display.shading.background_type = "VIEWPORT"
            scene.display.shading.background_color = tuple(C.hex_to_linear(SKY)[:3])
        except (AttributeError, TypeError):
            pass
        scene.world.color = tuple(C.hex_to_linear(SKY)[:3])
    else:
        try:
            scene.eevee.taa_render_samples = job.get("samples", 16)
        except AttributeError:
            pass
    if job.get("engine") != "workbench":
        style_characters(scene)
        add_shadow_pools(scene, rigs)
    os.makedirs(job["out_dir"], exist_ok=True)
    step = job.get("frame_step", 1)
    for f in range(1, frames + 1, step):
        path = os.path.join(job["out_dir"], f"f{f:04d}.png")
        if os.path.exists(path):
            continue
        scene.frame_set(f)
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
    report["render_seconds"] = round(time.time() - t0, 1)
    report["frames"] = frames
    with open(os.path.join(job["out_dir"], "report.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    C.log(f"shot {job['index']}: {job['shot']} in {job['set_id']}, {frames} frames, {report['render_seconds']}s")
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--jobs", required=True)
    args = p.parse_args(C.script_args())
    with open(args.jobs, encoding="utf-8") as f:
        jobs = json.load(f)
    for job in jobs:
        render_job(job)


if __name__ == "__main__":
    main()
