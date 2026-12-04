# Plan: Biscuit (biscuit v1)

Looks: blocky tan dog in a tiny police hat
Personality (for writing only, never on screen): serious, loyal
Lives or works: Officer Rue's partner
Recurring: yes
First episode: C (Every Pet Has a Job)

## Parts

- Creature mold (Dice's dog rig): scale 1.0, body #D9A066, ears block, tail block, paws body color
- Extras: police_cap, police_brim, police_badge; mouth: flat

## Why it reads apart from the cast

- Signature color #3B6FD8: ΔE 26.0 from the closest cast member (pearl); needs 20.0+ -> OK
- Signature item: None; silhouette parts creature, police_badge, police_brim, police_cap -> unique

## Notes

- spec given directly

## Spec

```json
{
  "kind": "creature",
  "body_color": "#D9A066",
  "face": "flat",
  "signature_color": "#3B6FD8",
  "body": {
    "scale": 1.0,
    "ears": "block",
    "tail": "block"
  },
  "extras": [
    {
      "name": "police_cap",
      "size": [
        0.62,
        0.62,
        0.2
      ],
      "color": "#3B6FD8",
      "bone": "Head",
      "offset": [
        0,
        0,
        0.4
      ]
    },
    {
      "name": "police_brim",
      "size": [
        0.55,
        0.3,
        0.05
      ],
      "color": "#26282E",
      "bone": "Head",
      "offset": [
        0,
        -0.42,
        0.32
      ]
    },
    {
      "name": "police_badge",
      "size": [
        0.14,
        0.04,
        0.14
      ],
      "color": "#F5C542",
      "bone": "Head",
      "offset": [
        0,
        -0.32,
        0.42
      ]
    }
  ],
  "id": "biscuit",
  "name": "Biscuit",
  "signature_item": null
}
```

Approve with: python -m app.cuberton --approve biscuit 1
