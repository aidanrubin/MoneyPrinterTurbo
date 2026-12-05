"""The Cuberton shot guide v2 (Paste 9): named camera plates and shot types.

A PLATE is WHERE the camera stands (a CAM_<plate_id> camera inside a set's
.blend). A SHOT TYPE is HOW tight and from what height it frames, starting
from the plate's position and look-at point. Every beat is tagged
PLATE + SHOT, e.g. "bakery_counter + CLOSE-UP".
"""

# plate_id -> (set / location id, where the camera stands)
PLATES = {
    "overhead": ("town_wide", "its CAM_wide (high aerial of the whole town)"),
    "corner_wide": ("corner", "diagonal, about 1.5x head height, looking at the middle of the crossing"),
    "narrator_house": ("narrator_house", "on the street looking at the front yard, Dice's doghouse in frame"),
    "bakery_counter": ("bakery", "sidewalk, looking through the storefront at the counter"),
    "barber_chair": ("barbershop", "sidewalk, looking through the door at the chair"),
    "opal_porch": ("opal_porch", "front yard, slightly off-center, porch and rocking chair in frame"),
    "steps_lineup": ("townhall", "at the bottom of the steps looking up, whole cast fits on the steps"),
    "clock_nine": ("townhall_clock", "straight on to the clock face"),
    "townhall_long": ("main_street", "at street level looking down the street, Town Hall at the far end"),
    "green_pond": ("green", "low angle across the pond to the bench"),
    "gym_bench": ("gym", "at the open front of the gym, looking at the bench press and the mirror wall"),
    "playground_slide": ("playground", "on the park path looking at the slide tower and the swings"),
}

# Plates with no set yet: a brief that needs one asks for it as a NEW PLATE.
NOT_BUILT_YET = ("diner", "water_tower_skyline", "lake_pier")

# Default plate for each location (the importer uses this when a beat names a place).
LOCATION_PLATE = {loc: plate for plate, (loc, _where) in PLATES.items()}

# shot -> (framing from the plate, length range in seconds, use)
SHOT_TYPES = {
    "WIDE": ("The plate exactly as saved. Lens about 24 mm.", (1, 2), "Sets where we are."),
    "MEDIUM": ("Move about 40% of the way toward the look-at point, same angle. Subject waist-up, facing the "
               "camera. Lens about 35 mm.", (1, 2), "One or two characters."),
    "CLOSE-UP": ("Move about 75% of the way in, at the subject's eye height. Face fills the middle of the frame. "
                 "Lens about 50 mm.", (1, 2), "Reactions, the narrator's deadpan stare."),
    "REACTION": ("CLOSE-UP on a cameo character at the edge of the plate's view.", (0.5, 1), "Bystander cameos. Quick."),
    "INSERT": ("Camera about 3 studs from a prop, pointing straight at it.", (0.5, 1),
               "Show exactly what the line just said."),
    "HIGH ANGLE": ("Camera well above the subject, looking down at about 45 degrees.", (1, 2),
                   "A character losing, stuck, outnumbered."),
    "LOW ANGLE": ("Camera at knee height, looking up.", (1, 2),
                  "Someone in charge (Mayor Petra, Officer Rue), or a threat."),
    "DICE LOW": ("Camera at Dice's height (about 2 studs up), looking slightly up.", (1, 1),
                 "At least once per episode."),
    "TOP-DOWN": ("Straight above the plate's look-at point, about 40 studs up.", (1, 2), "Crowd and chaos gags."),
    "OVER-SHOULDER": ("Behind one character's shoulder, looking at the other.", (1, 2),
                      "Two-person moments. Alternate sides."),
    "PULL-BACK REVEAL": ("Start CLOSE-UP, pull back to WIDE over 2-3 s.", (2, 3), "Gag reveals."),
    "REVEAL HOLD": ("Start WIDE, slow push-in to MEDIUM over 3-4 s.", (3, 4), "Once per episode, only at the twist."),
    "LOOP": ("Same plate and shot as the episode's first shot.", (1, 2), "Last shot of a loop episode."),
}

LENSES = {"WIDE": 24, "MEDIUM": 35, "CLOSE-UP": 50, "REACTION": 50, "INSERT": 40, "HIGH ANGLE": 30,
          "LOW ANGLE": 28, "DICE LOW": 28, "TOP-DOWN": 30, "OVER-SHOULDER": 40, "PULL-BACK REVEAL": 50,
          "REVEAL HOLD": 24, "LOOP": 24}

# Camera height class per shot type, for the variety lint ("same height three in a row").
HEIGHT_CLASS = {"WIDE": "plate", "MEDIUM": "eye", "CLOSE-UP": "eye", "REACTION": "eye", "INSERT": "prop",
                "HIGH ANGLE": "high", "LOW ANGLE": "low", "DICE LOW": "low", "TOP-DOWN": "top",
                "OVER-SHOULDER": "eye", "PULL-BACK REVEAL": "eye", "REVEAL HOLD": "plate", "LOOP": "plate"}

LONG_SHOTS = ("PULL-BACK REVEAL", "REVEAL HOLD")

SHOT_RULES = """\
## Rules

Angle variety:
1. Never the same plate + shot twice in a row. Every cut changes the plate, the shot size or the camera height.
2. Never the same camera height three shots in a row.
3. Each episode uses at least 4 plates and at least 6 shot types.
4. Each gag gets at least two shots: one to set it up, one to land it (usually CLOSE-UP or REACTION).
5. Two-person moments cut between OVER-SHOULDER and CLOSE-UP; never hold one two-shot for a whole exchange.
6. Rotate the hook plate across episodes.

Frame and safe zones (1080x1920): Instagram Reels covers about the top 14%, bottom 35% and 6% of each side
with its buttons and text. Faces and key action sit between about 20% and 60% from the top, centered; eyes
near one third down in close-ups. Captions sit about 55-65% from the top, never in the bottom 35% or against
the right edge. Nothing important within about 200 px of the right edge.

Movement and cutting:
1. A new shot every 0.5 to 2 seconds, each showing literally what the line just said.
2. Only PULL-BACK REVEAL, REVEAL HOLD and a brief's marked HELD shots last longer than 2 seconds.
3. Moves are slow and simple: push-in, pull-back, gentle pan. Shake only on a single impact frame. No spins.
4. Render each shot with about 1 second of padding at both ends so the editor can trim cleanly.
5. Faces always toward the camera. The camera is never inside a wall, tree, sign or character.
6. Same light in every shot, so shots made on different days cut together.
"""


def check_plate_and_shot(plate, shot) -> str | None:
    """None when valid (both optional); else a message naming the bad id."""
    if plate is not None and plate not in PLATES:
        if plate in NOT_BUILT_YET:
            return f"plate {plate!r} is not built yet (ask for it as a NEW PLATE)"
        return f"unknown plate {plate!r} (known plates: {', '.join(PLATES)})"
    if shot is not None and shot not in SHOT_TYPES:
        return f"unknown shot type {shot!r} (known shot types: {', '.join(SHOT_TYPES)})"
    return None


def plate_location(plate: str) -> str:
    return PLATES[plate][0]


def table_markdown() -> str:
    lines = ["## Plates", "", "| Plate | plate_id | Set | Where the camera stands |", "|---|---|---|---|"]
    for pid, (loc, where) in PLATES.items():
        lines.append(f"| {pid.replace('_', ' ').title()} | {pid} | {loc} | {where} |")
    lines += ["", "Not built yet: " + ", ".join(NOT_BUILT_YET) + " (a brief that needs one asks for a NEW PLATE).", "",
              "## Shot types", "", "| Shot | How to frame it from the plate | Length | Use |", "|---|---|---|---|"]
    for name, (how, (lo, hi), use) in SHOT_TYPES.items():
        length = f"{lo}-{hi} s" if lo != hi else f"{lo} s"
        lines.append(f"| {name} | {how} | {length} | {use} |")
    lines += ["", "The lens values are starting points, not a researched spec.", "", SHOT_RULES]
    return "\n".join(lines)


def variety_lint(shots: list[dict]) -> list[str]:
    """Warnings (never failures) over shots in order: each {plate, shot}."""
    warnings = []
    for i in range(1, len(shots)):
        a, b = shots[i - 1], shots[i]
        if a.get("plate") and (a.get("plate"), a.get("shot")) == (b.get("plate"), b.get("shot")):
            warnings.append(f"shots {i} and {i + 1}: same plate + shot twice in a row ({b.get('plate')} + {b.get('shot')})")
    heights = [HEIGHT_CLASS.get(s.get("shot"), "eye") for s in shots]
    for i in range(2, len(heights)):
        if heights[i] == heights[i - 1] == heights[i - 2]:
            warnings.append(f"shots {i - 1}-{i + 1}: same camera height ({heights[i]}) three shots in a row")
    plates = {s.get("plate") for s in shots if s.get("plate")}
    types = {s.get("shot") for s in shots if s.get("shot")}
    if len(plates) < 4:
        warnings.append(f"only {len(plates)} plates used (needs at least 4)")
    if len(types) < 6:
        warnings.append(f"only {len(types)} shot types used (needs at least 6)")
    return warnings
