# Plan: building diner (v3)

Idea: a small chrome diner with a giant pie on the roof

## Changes from the previous version

- pie scale 9.9 -> 13.86
- blank sign board added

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
  "sign": true,
  "sign_color": "#FFFFFF",
  "interior": [],
  "rooftop_object": "pie",
  "rooftop_scale": 13.86
}
```

## Plain English

- 1 storey(s), 18 x 12 studs, 9 studs tall plus the roof.
- Walls #FFF1C1, trim/roof #C4473A; roof flat; door shop.
- Windows square ; awning #C4473A; sign board yes (blank).
- Rooftop: pie at 13.86 studs across.
- Inside: nothing.
- Where: east of the bakery -> town_wide block (2, 0).

Must have: a door, a pie on the roof
Must not: real brand names
Used in episode: test

Approve with: python -m app.cuberton --approve diner 3
