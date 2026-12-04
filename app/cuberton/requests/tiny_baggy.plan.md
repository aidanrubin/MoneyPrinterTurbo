# Plan: add prop tiny_baggy (v1)

Idea: a tiny clear plastic zip baggy with white specks inside

## Spec

```json
{
  "id": "tiny_baggy",
  "parts": [
    {
      "name": "p0",
      "shape": "box",
      "size": [
        0.3,
        0.03,
        0.4
      ],
      "color": "#FFFFFF",
      "offset": [
        0.0,
        0.0,
        0.0
      ]
    },
    {
      "name": "p1",
      "shape": "box",
      "size": [
        0.3,
        0.03,
        0.04
      ],
      "color": "#C4473A",
      "offset": [
        0.0,
        0.2,
        0.0
      ]
    },
    {
      "name": "p2",
      "shape": "box",
      "size": [
        0.03,
        0.03,
        0.03
      ],
      "color": "#FFFFFF",
      "offset": [
        0.0,
        0.0,
        0.0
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

Approve with: python -m app.cuberton --approve tiny_baggy 1
