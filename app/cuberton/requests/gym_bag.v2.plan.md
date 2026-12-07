# Plan: add prop gym_bag (v2)

Idea: Dozer's duffel gym bag

## Spec

```json
{
  "id": "gym_bag",
  "parts": [
    {
      "name": "duffel",
      "shape": "box",
      "size": [
        1.6,
        0.7,
        0.7
      ],
      "color": "#3B6FD8",
      "offset": [
        0.0,
        0.0,
        0.35
      ]
    },
    {
      "name": "zip",
      "shape": "box",
      "size": [
        1.5,
        0.06,
        0.05
      ],
      "color": "#111111",
      "offset": [
        0.0,
        0.0,
        0.72
      ]
    },
    {
      "name": "strap_l",
      "shape": "box",
      "size": [
        0.08,
        0.06,
        0.35
      ],
      "color": "#111111",
      "offset": [
        -0.4,
        0.0,
        0.85
      ]
    },
    {
      "name": "strap_r",
      "shape": "box",
      "size": [
        0.08,
        0.06,
        0.35
      ],
      "color": "#111111",
      "offset": [
        0.4,
        0.0,
        0.85
      ]
    },
    {
      "name": "strap_top",
      "shape": "box",
      "size": [
        0.88,
        0.06,
        0.08
      ],
      "color": "#111111",
      "offset": [
        0.0,
        0.0,
        1.02
      ]
    }
  ],
  "held": true,
  "grip_offset": [
    0,
    0,
    0
  ]
}
```


Must have: duffel in police_blue with a zipper strip
Must not: logos
Used in episode: 10

Approve with: python -m app.cuberton --approve gym_bag 2
