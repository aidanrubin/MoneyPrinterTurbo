# Cuberton style rules (read before every build)

The one rulebook for every building, prop, set and townsperson. `style_rules.py`
checks a .blend against it: `python -m app.cuberton.style_rules path/to/file.blend`.

## Look
- A chunky toy-block town. Boxes, cylinders and wedges only. Bevels 0.02-0.05.
- Textures per Goopie-Style-Rulebook.md (cuberton-visual-research); face decals stay flat (no specular, L29).
- No realistic detail, dirt, noise or sharp edges.

## Scale (measured from the Paste 4 / Paste 8 builds, 1 Blender unit = 1 stud)
- Townsperson: the R15 kit body (blender/r15.py), heights varied per character; a Guest stands about 4.3 units.
  (Historical R6 base: legs 2, torso 2, head 1.2; about 5.2 studs to the top of the head.)
- Doors: 6.5 tall, 3.0 wide (`kit.DOOR_H`, `kit.DOOR_W`).
- One storey: 9.0 studs (`kit.STOREY`).
- Roads: 10 wide with a road_line center dash; sidewalks 3 wide, 0.25 high.
- Lots sit on the Paste 8 layout grid in 2-stud steps; buildings face the street.

## Palette
`app/cuberton/palette.json` is the whole palette. Episode prompts use its names
(grass, road, bakery_wall, house_sky, ...). Add a color only when a request asks
for one, and give it a name in the file.

## Text
None in any model. Exceptions: the role-system props (pct_tag, chance_button,
role_title, word_bubble, word_cards, thesaurus) and the cover/captions added in
compose. Sign boards are BLANK.

## Light
The Paste 4 lighting rig (`LOOK` in blender_build.py) and the Standard view
transform. No per-model lights; lamp bulbs use emission only.

## Silhouette
Every building needs one bold idea that reads from the town_wide shot in under
a second: a tower, a giant awning, a giant object on the roof.

## Naming
`<TYPE>_<id>_<part>[_vN]` with TYPE one of BLD, STR, INT, CHR, PRP, SET, CAM, MARK.
Example: `BLD_diner_wall_front`, `PRP_trophy_v2`. Registry: `assets/cuberton/kit_registry.json`.

## Versions
Every new or changed model is a new versioned file; never overwrite. Nothing is
used in an episode until `python -m app.cuberton --approve <id> <version>`.

## Originality
Never copy another game's or creator's map, building, character or logo.
Borrow mechanics only.

## Characters (Paste 15)
- Body: always the R15 kit rig (blender/r15.py, same bone names as the cast). No new body shapes, no extra limbs.
- Readability: told apart from every cast member at phone size in under a second. ONE signature color (the shirt
  or whole outfit) and ONE signature item (a hat, a held prop or a big accessory). The signature color must be at
  least ΔE 20 (CIE76) from every cast member's main color; the silhouette with the item must differ from the cast's.
- Face: the existing decal parts only (dot eyes, simple line mouth, optional brows, cheeks, glasses). Expressions use
  the Paste 11 swap set.
- Colors: palette first. A new color goes into palette.json with a name.
- Clothes and parts: only the parts kit in kit_specs.py (hats, hair blocks, face extras, torso, legs, accessories,
  held items), each with its slot: head, face, torso, legs, back, hand.
- Text: no lettering on clothes or items (no name tags, no logos).
- Voice: new characters never speak. The narrator is the only voice.
- Originality: never copy another game's, show's or creator's character, costume or logo; build a generic version.
- The narrator stays unique: no other character may wear a plain tan hoodie with brown messy hair.
