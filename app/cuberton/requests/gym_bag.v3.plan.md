# Plan: add prop gym_bag (v3)

Idea: Dozer's duffel gym bag

## Spec

```json
{
  "id": "gym_bag",
  "parts": [
    {
      "name": "duffel",
      "shape": "cylinder",
      "size": [
        1.0,
        1.0,
        2.0
      ],
      "color": "#3B6FD8",
      "offset": [
        0.0,
        0.0,
        0.5
      ]
    },
    {
      "name": "end_l",
      "shape": "cylinder",
      "size": [
        1.04,
        1.04,
        0.18
      ],
      "color": "#111111",
      "offset": [
        -0.95,
        0.0,
        0.5
      ]
    },
    {
      "name": "end_r",
      "shape": "cylinder",
      "size": [
        1.04,
        1.04,
        0.18
      ],
      "color": "#111111",
      "offset": [
        0.95,
        0.0,
        0.5
      ]
    },
    {
      "name": "stripe",
      "shape": "box",
      "size": [
        1.7,
        1.02,
        0.2
      ],
      "color": "#F5C542",
      "offset": [
        0.0,
        0.0,
        0.62
      ]
    },
    {
      "name": "pocket",
      "shape": "box",
      "size": [
        0.9,
        0.16,
        0.45
      ],
      "color": "#3B5B8C",
      "offset": [
        0.0,
        -0.5,
        0.4
      ]
    },
    {
      "name": "zip",
      "shape": "box",
      "size": [
        1.6,
        0.16,
        0.16
      ],
      "color": "#111111",
      "offset": [
        0.0,
        0.0,
        1.0
      ]
    },
    {
      "name": "pull",
      "shape": "box",
      "size": [
        0.16,
        0.16,
        0.26
      ],
      "color": "#F5C542",
      "offset": [
        0.55,
        -0.1,
        0.95
      ]
    },
    {
      "name": "handle_l",
      "shape": "box",
      "size": [
        0.16,
        0.16,
        0.5
      ],
      "color": "#111111",
      "offset": [
        -0.4,
        0.0,
        1.2
      ]
    },
    {
      "name": "handle_r",
      "shape": "box",
      "size": [
        0.16,
        0.16,
        0.5
      ],
      "color": "#111111",
      "offset": [
        0.4,
        0.0,
        1.2
      ]
    },
    {
      "name": "handle_top",
      "shape": "box",
      "size": [
        0.96,
        0.16,
        0.16
      ],
      "color": "#111111",
      "offset": [
        0.0,
        0.0,
        1.45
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

Approve with: python -m app.cuberton --approve gym_bag 3
