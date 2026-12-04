"""Named camera plates (Paste 9): where CAM_<plate_id> stands in its set.

Plain data (no bpy), shared by the set builders and the shot stager. The four
Paste 4 sets are write-once, so their plate cameras are not saved into their
.blend files; the stager adds CAM_<plate_id> from this table when a set has
no such camera. The Paste 8 town sets carry them inside their .blend.

loc / target in studs (Blender units); the subject stands around the set's
MARK_1..3 near the origin.
"""

PLATE_CAMERAS = {
    "overhead": {"set": "town_wide", "loc": (0.0, -150.0, 118.0), "target": (0.0, 25.0, 0.0), "lens": 28},  # ~34 deg, horizon in view
    "corner_wide": {"set": "corner", "loc": (-11.0, -14.0, 7.5), "target": (0.0, 3.0, 2.2), "lens": 24},
    "narrator_house": {"set": "narrator_house", "loc": (2.0, -16.0, 4.5), "target": (0.0, 4.0, 2.6), "lens": 24},
    "bakery_counter": {"set": "bakery", "loc": (-1.0, -9.0, 3.2), "target": (-0.5, 3.0, 2.6), "lens": 28},
    "barber_chair": {"set": "barbershop", "loc": (0.0, -11.0, 3.2), "target": (0.0, 6.0, 2.8), "lens": 28},
    "opal_porch": {"set": "opal_porch", "loc": (0.2, -8.2, 3.4), "target": (2.3, 0.9, 2.1), "lens": 32},  # Opal in her rocker, 35-45% of frame
    "steps_lineup": {"set": "townhall", "loc": (-2.5, -9.0, 1.4), "target": (-2.5, 8.0, 3.6), "lens": 24},
    "clock_nine": {"set": "townhall_clock", "loc": (0.0, -9.0, 14.0), "target": (0.0, 0.0, 14.0), "lens": 35},
    "townhall_long": {"set": "main_street", "loc": (0.0, -12.0, 2.2), "target": (0.0, 140.0, 8.0), "lens": 35},
    "green_pond": {"set": "green", "loc": (8.0, -4.0, 1.2), "target": (-3.5, 3.6, 1.8), "lens": 24},
    "gym_bench": {"set": "gym", "loc": (-5.0, -14.0, 5.0), "target": (1.0, 6.0, 2.8), "lens": 24},
    "playground_slide": {"set": "playground", "loc": (6.0, -15.0, 4.5), "target": (-1.0, 10.0, 3.0), "lens": 24},
}

# Floor markers per set (x, y); the Paste 4 sets saved theirs in the .blend.
SET_MARKS = {
    "main_street": [(-1.7, 0.0), (1.7, 0.0), (0.0, 2.2)],
    "town_wide": [(-1.7, 0.0), (1.7, 0.0), (0.0, 2.2)],
    "barbershop": [(-1.7, -1.0), (1.7, -1.0), (0.0, 1.2)],
    "opal_porch": [(-1.7, -1.2), (1.7, -1.2), (0.0, 1.6)],
    "narrator_house": [(-1.7, 0.0), (1.7, 0.0), (0.0, 2.2)],
    "townhall_clock": [(-1.7, -3.0), (1.7, -3.0), (0.0, -1.0)],
}


def plate_for(set_id: str) -> str | None:
    for pid, cam in PLATE_CAMERAS.items():
        if cam["set"] == set_id:
            return pid
    return None
