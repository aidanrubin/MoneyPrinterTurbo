# Plan: add prop tiny_baggy (v5)

Idea: a tiny clear plastic zip baggy with white specks inside

## Spec

```json
{
  "id": "tiny_baggy",
  "parts": [
    {
      "name": "bag",
      "shape": "box",
      "size": [
        0.5,
        0.06,
        0.65
      ],
      "color": "#C9CDD2",
      "offset": [
        0.0,
        0.0,
        0.33
      ]
    },
    {
      "name": "zip",
      "shape": "box",
      "size": [
        0.54,
        0.1,
        0.1
      ],
      "color": "#C4473A",
      "offset": [
        0.0,
        0.0,
        0.68
      ]
    },
    {
      "name": "speck0",
      "shape": "box",
      "size": [
        0.12,
        0.04,
        0.12
      ],
      "color": "#FFFFFF",
      "offset": [
        -0.12,
        -0.04,
        0.2
      ]
    },
    {
      "name": "speck1",
      "shape": "box",
      "size": [
        0.12,
        0.04,
        0.12
      ],
      "color": "#FFFFFF",
      "offset": [
        0.1,
        -0.04,
        0.32
      ]
    },
    {
      "name": "speck2",
      "shape": "box",
      "size": [
        0.12,
        0.04,
        0.12
      ],
      "color": "#FFFFFF",
      "offset": [
        -0.05,
        -0.04,
        0.45
      ]
    },
    {
      "name": "speck3",
      "shape": "box",
      "size": [
        0.12,
        0.04,
        0.12
      ],
      "color": "#FFFFFF",
      "offset": [
        0.13,
        -0.04,
        0.13
      ]
    },
    {
      "name": "speck4",
      "shape": "box",
      "size": [
        0.12,
        0.04,
        0.12
      ],
      "color": "#FFFFFF",
      "offset": [
        -0.14,
        -0.04,
        0.5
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


Must have: clear (light, 50% see-through) flat box, a thin red zip strip on top, 6-10 tiny white box specks inside
Must not: any text or label, never shown at a nose or being used
Used in episode: 10

Approve with: python -m app.cuberton --approve tiny_baggy 5
