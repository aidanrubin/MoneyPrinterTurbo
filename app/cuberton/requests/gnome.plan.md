# Plan: Gnome (gnome v1)

Looks: knee-high blocky gnome, pointy blue hat, white beard
Personality (for writing only, never on screen): stubborn, polite, always marching
Lives or works: past the town edge, every Friday
Recurring: one-off
First episode: C (Gnome Friday)

## Parts

- Hat: pointy_hat; hair: bald; face extras: long_beard
- Torso: tshirt (#3FA34D); shirt #3FA34D; legs: pants (#8B5A3C)
- Accessories: none
- Held: none; mouth: flat

## Why it reads apart from the cast

- Signature color #3B5B8C: ΔE 33.2 from the closest cast member (wren); needs 20.0+ -> OK
- Signature item: pointy_hat; silhouette parts beard, hat_brim, hat_cone, hat_tip -> unique

## Notes

- spec given directly

## Spec

```json
{
  "skin": "#F6C9A0",
  "shirt": "#3FA34D",
  "pants": "#8B5A3C",
  "hat": "pointy_hat",
  "hat_color": "#3B5B8C",
  "hair": "bald",
  "face_extras": [
    "long_beard"
  ],
  "face_color": "#FFFFFF",
  "face": "flat",
  "height": 0.4,
  "signature_color": "#3B5B8C",
  "signature_item": "pointy_hat",
  "id": "gnome",
  "name": "Gnome",
  "torso": "tshirt",
  "legs": "pants",
  "accessories": [],
  "big": 1.0
}
```

Approve with: python -m app.cuberton --approve gnome 1
