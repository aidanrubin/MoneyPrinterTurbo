# Plan: building diner (v2)

Idea: a small chrome diner with a giant pie on the roof

## Spec

```json
{
  "id": "diner",
  "footprint": [
    18,
    12
  ],
  "storeys": 1,
  "wall": "#FFF1C1",
  "trim": "#C4473A",
  "roof": "flat",
  "roof_color": "#C4473A",
  "door": "shop",
  "windows": "square",
  "awning": "#C4473A",
  "stripes": true,
  "sign": false,
  "sign_color": "#FFFFFF",
  "interior": [],
  "rooftop_object": "pie",
  "rooftop_scale": 9.9
}
```

## Plain English

- 1 storey(s), 18 x 12 studs, 9 studs tall plus the roof.
- Walls #FFF1C1, trim/roof #C4473A; roof flat; door shop.
- Windows square ; awning #C4473A; sign board no.
- Rooftop: pie at 9.9 studs across.
- Inside: nothing.
- Where: east of the bakery -> town_wide block (2, 0).

Must have: a door, a pie on the roof
Must not: real brand names
Used in episode: test

Approve with: python -m app.cuberton --approve diner 2
