# Plan: Old Shelly (old_shelly v1)

Looks: a huge mossy blocky turtle, 300 years old
Personality (for writing only, never on screen): slow, ancient, stubborn
Lives or works: the pond on the green
Recurring: one-off
First episode: C (Oldest Picks the Weather)

## Parts

- Creature mold (Dice's dog rig): scale 1.5, body #8B5A3C, ears none, tail block, paws body color
- Extras: shell1, shell2, shell3, moss1, moss2, moss3, ring, scarf, scarf_tail; mouth: flat

## Why it reads apart from the cast

- Signature color #3FA34D: ΔE 10.0 from the closest cast member (fern); needs 20.0+ -> TOO CLOSE
- Signature item: None; silhouette parts creature, moss1, moss2, moss3, ring, scarf, scarf_tail, shell1, shell2, shell3 -> unique

## Notes

- spec given directly

## Spec

```json
{
  "kind": "creature",
  "body_color": "#8B5A3C",
  "face": "flat",
  "signature_color": "#3FA34D",
  "body": {
    "scale": 1.5,
    "body": [
      1.3,
      1.7,
      0.45
    ],
    "leg": [
      0.35,
      0.35,
      0.3
    ],
    "head": [
      0.5,
      0.6,
      0.45
    ],
    "head_z": 0.65,
    "ears": "none",
    "tail": "block"
  },
  "extras": [
    {
      "name": "shell1",
      "size": [
        1.7,
        2.1,
        0.4
      ],
      "color": "#3FA34D",
      "offset": [
        0,
        0,
        0.72
      ]
    },
    {
      "name": "shell2",
      "size": [
        1.3,
        1.6,
        0.35
      ],
      "color": "#3FA34D",
      "offset": [
        0,
        0,
        1.08
      ]
    },
    {
      "name": "shell3",
      "size": [
        0.8,
        1.0,
        0.3
      ],
      "color": "#3FA34D",
      "offset": [
        0,
        0,
        1.38
      ]
    },
    {
      "name": "moss1",
      "size": [
        0.25,
        0.25,
        0.15
      ],
      "color": "#48C45C",
      "offset": [
        0.4,
        0.3,
        1.3
      ]
    },
    {
      "name": "moss2",
      "size": [
        0.3,
        0.2,
        0.15
      ],
      "color": "#48C45C",
      "offset": [
        -0.35,
        -0.4,
        1.3
      ]
    },
    {
      "name": "moss3",
      "size": [
        0.2,
        0.3,
        0.12
      ],
      "color": "#48C45C",
      "offset": [
        0.1,
        -0.1,
        1.58
      ]
    },
    {
      "name": "ring",
      "size": [
        1.72,
        2.12,
        0.06
      ],
      "color": "#8B5A3C",
      "offset": [
        0,
        0,
        0.92
      ]
    },
    {
      "name": "scarf",
      "size": [
        0.62,
        0.3,
        0.2
      ],
      "color": "#C9B6F2",
      "offset": [
        0,
        -0.95,
        0.55
      ]
    },
    {
      "name": "scarf_tail",
      "size": [
        0.15,
        0.06,
        0.4
      ],
      "color": "#C9B6F2",
      "offset": [
        0.2,
        -1.1,
        0.4
      ]
    }
  ],
  "id": "old_shelly",
  "name": "Old Shelly",
  "signature_item": null
}
```

Approve with: python -m app.cuberton --approve old_shelly 1
