"""Shared helpers for the cuberton Blender build scripts (runs inside Blender; stdlib + bpy only).

SmoothPlastic look: one flat Principled material per hex (roughness from the
spec, no texture), a small bevel on every block, EEVEE, view transform
"Standard", light-grey world, one front-top sun plus an even fill.
"""

import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

_MATERIALS = {}

# Render look, set once from build_spec.json's "look" block by configure().
LOOK = {"exposure": 0.0, "specular": 0.5, "sun_energy": 2.5, "fill_energy": 0.6, "world": 0.82}


def configure(look: dict):
    LOOK.update(look)


def log(msg: str):
    print(f"[cuberton] {msg}", flush=True)


def script_args() -> list[str]:
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def load_spec(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- scene / look

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _MATERIALS.clear()


def setup_look(scene=None):
    scene = scene or bpy.context.scene
    sun_energy, fill_energy = LOOK["sun_energy"], LOOK["fill_energy"]
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = LOOK["exposure"]
    scene.view_settings.gamma = 1.0
    try:
        scene.eevee.taa_render_samples = 16
    except AttributeError:
        pass
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.resolution_percentage = 100

    world = bpy.data.worlds.new("CubertonWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (LOOK["world"], LOOK["world"], LOOK["world"], 1.0)
    bg.inputs["Strength"].default_value = 1.0
    scene.world = world

    sun = bpy.data.lights.new("Sun", type="SUN")
    sun.energy = sun_energy
    sun_obj = bpy.data.objects.new("Sun", sun)
    # Light travels toward +Y and down: it comes from the front (-Y), top.
    sun_obj.rotation_euler = (math.radians(50), 0.0, math.radians(-25))
    scene.collection.objects.link(sun_obj)

    fill = bpy.data.lights.new("Fill", type="SUN")
    fill.energy = fill_energy
    try:
        fill.use_shadow = False
    except AttributeError:
        pass
    fill_obj = bpy.data.objects.new("Fill", fill)
    fill_obj.rotation_euler = (math.radians(75), 0.0, math.radians(40))
    scene.collection.objects.link(fill_obj)


def render_still(scene, camera_obj, path: str, width: int, height: int) -> bool:
    """Render one still; returns False (and renders nothing) if the file already exists."""
    if os.path.exists(path):
        log(f"keep existing {path}")
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    scene.camera = camera_obj
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    log(f"rendered {path}")
    return True


def save_blend(path: str) -> bool:
    if os.path.exists(path):
        log(f"keep existing {path}")
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False, compress=True)
    log(f"saved {path}")
    return True


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def make_camera(name: str, location, target, lens: float = 50.0, collection=None):
    cam = bpy.data.cameras.new(name)
    cam.lens = lens
    cam.sensor_fit = "AUTO"
    cam.clip_end = 500
    obj = bpy.data.objects.new(name, cam)
    obj.location = Vector(location)
    look_at(obj, target)
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


# ---------------------------------------------------------------- materials

def hex_to_linear(hex_color: str):
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (lin(rgb[0]), lin(rgb[1]), lin(rgb[2]), 1.0)


def material(hex_color: str, roughness: float = 0.4, emissive: float = 0.0):
    key = (hex_color.upper(), emissive)
    if key in _MATERIALS:
        try:
            _MATERIALS[key].name  # a new .blend was opened since: the cached datablock is gone
            return _MATERIALS[key]
        except ReferenceError:
            _MATERIALS.clear()
    name = hex_color.upper() + (f"_emit{emissive:g}" if emissive else "")
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    color = hex_to_linear(hex_color)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    for spec_in in ("Specular IOR Level", "Specular"):
        if spec_in in bsdf.inputs:
            bsdf.inputs[spec_in].default_value = LOOK["specular"]  # slight satin sheen
            break
    if emissive:
        for name_in in ("Emission Color", "Emission"):
            if name_in in bsdf.inputs:
                bsdf.inputs[name_in].default_value = color
                break
        bsdf.inputs["Emission Strength"].default_value = emissive
    mat.diffuse_color = color
    _MATERIALS[key] = mat
    return mat


def decal_material(name: str, image_path: str):
    img = bpy.data.images.load(image_path, check_existing=False)
    img.pack()
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Linear"
    links = mat.node_tree.links
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.6
    for attr, value in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try:
            setattr(mat, attr, value)
            break
        except (AttributeError, TypeError):
            continue
    return mat


# ---------------------------------------------------------------- geometry

def _new_object(name: str, bm, collection, mat, location=(0, 0, 0), smooth=False):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    if mat is not None:
        obj.data.materials.append(mat)
    collection.objects.link(obj)
    return obj


def _bevel(obj, width: float, segments: int = 3, angle_deg: float = 30.0):
    if width <= 0:
        return
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angle_deg)


def make_block(name, size, location, mat, collection, bevel=0.04):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    obj = _new_object(name, bm, collection, mat, location)
    _bevel(obj, min(bevel, min(size) * 0.3))
    return obj


def make_tapered_block(name, top_width, bottom_width, depth, height, location, mat, collection, bevel=0.04):
    """A box whose top-face vertices are scaled out (or in) along X."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        w = top_width if v.co.z > 0 else bottom_width
        v.co = Vector((v.co.x * w, v.co.y * depth, v.co.z * height))
    obj = _new_object(name, bm, collection, mat, location)
    _bevel(obj, bevel)
    return obj


def make_cylinder(name, radius, depth, location, mat, collection, segments=32, bevel=0.04, rotation=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments,
                          radius1=radius, radius2=radius, depth=depth)
    obj = _new_object(name, bm, collection, mat, location, smooth=segments > 8)
    obj.rotation_euler = rotation
    _bevel(obj, min(bevel, depth * 0.3, radius * 0.3))
    return obj


def make_barrel_head(name, radius, height, location, mat, collection):
    """The R6 head: a short barrel, i.e. a cylinder with generously rounded rims."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48,
                          radius1=radius, radius2=radius, depth=height)
    obj = _new_object(name, bm, collection, mat, location, smooth=True)
    _bevel(obj, radius * 0.3, segments=6, angle_deg=40)
    return obj


def make_sphere(name, size, location, mat, collection):
    """A sphere with diameters size=(x, y, z)."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=0.5)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    return _new_object(name, bm, collection, mat, location, smooth=True)


def make_torus(name, major, minor, location, mat, collection, rotation=(0, 0, 0), major_seg=32, minor_seg=12):
    bm = bmesh.new()
    rings = []
    for i in range(major_seg):
        a = 2 * math.pi * i / major_seg
        ring = []
        for j in range(minor_seg):
            b = 2 * math.pi * j / minor_seg
            r = major + minor * math.cos(b)
            ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), minor * math.sin(b))))
        rings.append(ring)
    for i in range(major_seg):
        for j in range(minor_seg):
            a, b = rings[i], rings[(i + 1) % major_seg]
            bm.faces.new((a[j], b[j], b[(j + 1) % minor_seg], a[(j + 1) % minor_seg]))
    obj = _new_object(name, bm, collection, mat, location, smooth=True)
    obj.rotation_euler = rotation
    return obj


def make_plane(name, width, height, location, mat, collection, rotation=(0, 0, 0)):
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    corners = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
    verts = [bm.verts.new((x * width, y * height, 0)) for x, y in corners]
    face = bm.faces.new(verts)
    for loop, (x, y) in zip(face.loops, corners):
        loop[uv].uv = (x + 0.5, y + 0.5)
    obj = _new_object(name, bm, collection, mat, location)
    obj.rotation_euler = rotation
    return obj


def transform_object(obj, matrix: Matrix):
    obj.matrix_world = matrix @ obj.matrix_world


def rotation_about(pivot, axis: str, degrees: float) -> Matrix:
    p = Vector(pivot)
    return Matrix.Translation(p) @ Matrix.Rotation(math.radians(degrees), 4, axis) @ Matrix.Translation(-p)


def write_fragment(fragments_dir: str, kind: str, item_id: str, entry: dict):
    """One manifest fragment per built item; the project-side caller merges them."""
    os.makedirs(fragments_dir, exist_ok=True)
    path = os.path.join(fragments_dir, f"{kind}_{item_id}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"kind": kind, "id": item_id, "entry": entry}, f, ensure_ascii=False, indent=2)
