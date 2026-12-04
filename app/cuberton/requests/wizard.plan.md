# Plan: The Wizard (wizard v1)

Looks: purple wizard hat, long beard, robe
Personality (for writing only, never on screen): does small magic nobody asked for
Lives or works: the green
Recurring: one-off
First episode: test

## Parts

- Hat: pointy_hat; hair: auto; face extras: long_beard
- Torso: robe (#7C3AED); shirt #7C3AED; legs: pants (#33333A)
- Accessories: none
- Held: wand; mouth: smile

## Why it reads apart from the cast

- Signature color #7C3AED: ΔE 0.0 from the closest cast member (marla); needs 20.0+ -> TOO CLOSE
- Signature item: wand; silhouette parts beard, hat_brim, hat_cone, hat_tip, robe, wand -> unique

## Notes

- none

## Spec

```json
{
  "id": "wizard",
  "name": "The Wizard",
  "shirt": "#7C3AED",
  "skin": "#E8B08A",
  "pants": "#33333A",
  "hat": "pointy_hat",
  "hat_color": "#7C3AED",
  "hair": null,
  "hair_color": "#5C3A21",
  "face_extras": [
    "long_beard"
  ],
  "face_color": "#5C3A21",
  "torso": "robe",
  "torso_color": "#7C3AED",
  "legs": "pants",
  "accessories": [],
  "accessory_color": "#8B5A3C",
  "held": "wand",
  "big": 1.0,
  "trim": null,
  "height": 1.0,
  "face": "smile",
  "signature_color": "#7C3AED",
  "signature_item": "wand"
}
```

Approve with: python -m app.cuberton --approve wizard 1
