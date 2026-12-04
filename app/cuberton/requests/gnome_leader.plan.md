# Plan: Gnome leader (gnome_leader v1)

Looks: the gnome leader: same as the gnomes with a red hat
Personality (for writing only, never on screen): stubborn, polite, bows to Opal
Lives or works: past the town edge, every Friday
Recurring: one-off
First episode: C (Gnome Friday)

## Parts

- Hat: pointy_hat; hair: bald; face extras: long_beard
- Torso: tshirt (#3FA34D); shirt #3FA34D; legs: pants (#8B5A3C)
- Accessories: none
- Held: none; mouth: flat

## Why it reads apart from the cast

- Signature color #C4473A: ΔE 17.1 from the closest cast member (bruno); needs 20.0+ -> TOO CLOSE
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
  "hat_color": "#C4473A",
  "hair": "bald",
  "face_extras": [
    "long_beard"
  ],
  "face_color": "#FFFFFF",
  "face": "flat",
  "height": 0.46,
  "signature_color": "#C4473A",
  "signature_item": "pointy_hat",
  "id": "gnome_leader",
  "name": "Gnome leader",
  "torso": "tshirt",
  "legs": "pants",
  "accessories": [],
  "big": 1.0
}
```

Approve with: python -m app.cuberton --approve gnome_leader 1
