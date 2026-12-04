"""TEST tool: render one still per job from a set with cast rigs on the floor markers.

blender --background --python sample_shot.py -- --jobs jobs.json
Each job: {"set": <set .blend>, "camera": "CAM_wide"|"CAM_medium",
           "cast": [{"id": ..., "blend": <master .blend>, "marker": "MARK_n"}], "out": <png>}
Rigs are appended from the masters and stood on MARK_1..3 in cast order.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import common as C  # noqa: E402


def render_job(job: dict):
    bpy.ops.wm.open_mainfile(filepath=job["set"])
    scene = bpy.context.scene
    if len(job["cast"]) > 3:
        raise ValueError(f"{job['out']}: {len(job['cast'])} cast members but the set has 3 markers")
    for member in job["cast"]:
        coll_name, rig_name = f"CHAR_{member['id']}", f"RIG_{member['id']}"
        with bpy.data.libraries.load(member["blend"], link=False) as (src, dst):
            if coll_name not in src.collections:
                raise KeyError(f"{member['blend']} has no collection {coll_name}")
            dst.collections = [coll_name]
        scene.collection.children.link(dst.collections[0])
        rig = bpy.data.objects[rig_name]
        rig.location = bpy.data.objects[member["marker"]].location.copy()
    scene.camera = bpy.data.objects[job["camera"]]
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = job["out"]
    bpy.ops.render.render(write_still=True)
    C.log(f"sample still {job['out']}")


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
