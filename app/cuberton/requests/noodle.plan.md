# Plan: Noodle (noodle v1)

Looks: tiny blocky green dragon, palm-sized, little wedge wings
Personality (for writing only, never on screen): curious, sleepy
Lives or works: Jett's pet, rides on his shoulder
Recurring: yes
First episode: C (Pets Hatch From Eggs)

## Parts

- Creature mold (Dice's dog rig): scale 0.35, body #48C45C, ears none, tail thin, paws body color
- Extras: wing_l, wing_r, horn_l, horn_r; mouth: o

## Why it reads apart from the cast

- Signature color #48C45C: ΔE 22.2 from the closest cast member (fern); needs 20.0+ -> OK
- Signature item: None; silhouette parts creature, horn_l, horn_r, wing_l, wing_r -> unique

## Notes

- spec given directly

## Spec

```json
{
  "kind": "creature",
  "body_color": "#48C45C",
  "face": "o",
  "signature_color": "#48C45C",
  "body": {
    "scale": 0.35,
    "ears": "none",
    "tail": "thin"
  },
  "extras": [
    {
      "name": "wing_l",
      "size": [
        0.08,
        0.5,
        0.45
      ],
      "color": "#3FA34D",
      "offset": [
        -0.5,
        0.05,
        0.95
      ],
      "rotation": [
        0,
        -30,
        0
      ]
    },
    {
      "name": "wing_r",
      "size": [
        0.08,
        0.5,
        0.45
      ],
      "color": "#3FA34D",
      "offset": [
        0.5,
        0.05,
        0.95
      ],
      "rotation": [
        0,
        30,
        0
      ]
    },
    {
      "name": "horn_l",
      "size": [
        0.12,
        0.12,
        0.16
      ],
      "color": "#FFFFFF",
      "bone": "Head",
      "offset": [
        -0.16,
        0.05,
        0.36
      ]
    },
    {
      "name": "horn_r",
      "size": [
        0.12,
        0.12,
        0.16
      ],
      "color": "#FFFFFF",
      "bone": "Head",
      "offset": [
        0.16,
        0.05,
        0.36
      ]
    }
  ],
  "id": "noodle",
  "name": "Noodle",
  "signature_item": null
}
```

Approve with: python -m app.cuberton --approve noodle 1
