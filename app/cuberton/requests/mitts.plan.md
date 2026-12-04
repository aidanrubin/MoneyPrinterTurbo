# Plan: Mitts (mitts v1)

Looks: blocky grey cat with white paws and a tiny green visor
Personality (for writing only, never on screen): strict, unimpressed
Lives or works: runs the register at Crumb & Sons
Recurring: yes
First episode: C (Every Pet Has a Job)

## Parts

- Creature mold (Dice's dog rig): scale 0.9, body #9AA0A6, ears wedge, tail thin, paws #FFFFFF
- Extras: visor_band, visor_brim; mouth: flat

## Why it reads apart from the cast

- Signature color #48C45C: ΔE 22.2 from the closest cast member (fern); needs 20.0+ -> OK
- Signature item: None; silhouette parts creature, visor_band, visor_brim -> unique

## Notes

- spec given directly

## Spec

```json
{
  "kind": "creature",
  "body_color": "#9AA0A6",
  "face": "flat",
  "signature_color": "#48C45C",
  "body": {
    "scale": 0.9,
    "body": [
      0.8,
      1.0,
      0.7
    ],
    "ears": "wedge",
    "tail": "thin",
    "paws": "#FFFFFF"
  },
  "extras": [
    {
      "name": "visor_band",
      "size": [
        0.64,
        0.64,
        0.1
      ],
      "color": "#48C45C",
      "bone": "Head",
      "offset": [
        0,
        0,
        0.22
      ]
    },
    {
      "name": "visor_brim",
      "size": [
        0.5,
        0.3,
        0.05
      ],
      "color": "#48C45C",
      "bone": "Head",
      "offset": [
        0,
        -0.42,
        0.2
      ]
    }
  ],
  "id": "mitts",
  "name": "Mitts",
  "signature_item": null
}
```

Approve with: python -m app.cuberton --approve mitts 1
