# Plan: add prop shaker (v4)

Idea: Dozer's shaker bottle

## Spec

```json
{
  "id": "shaker",
  "parts": [
    {
      "name": "bottle",
      "shape": "cylinder",
      "size": [
        0.62,
        0.62,
        1.2
      ],
      "color": "#FFFFFF",
      "offset": [
        0.0,
        0.0,
        0.6
      ]
    },
    {
      "name": "band",
      "shape": "cylinder",
      "size": [
        0.66,
        0.66,
        0.38
      ],
      "color": "#FF8C1A",
      "offset": [
        0.0,
        0.0,
        0.62
      ]
    },
    {
      "name": "band_stripe",
      "shape": "cylinder",
      "size": [
        0.67,
        0.67,
        0.08
      ],
      "color": "#FFFFFF",
      "offset": [
        0.0,
        0.0,
        0.62
      ]
    },
    {
      "name": "lid",
      "shape": "cylinder",
      "size": [
        0.68,
        0.68,
        0.24
      ],
      "color": "#111111",
      "offset": [
        0.0,
        0.0,
        1.32
      ]
    },
    {
      "name": "spout",
      "shape": "cylinder",
      "size": [
        0.24,
        0.24,
        0.16
      ],
      "color": "#111111",
      "offset": [
        0.12,
        0.0,
        1.52
      ]
    },
    {
      "name": "loop",
      "shape": "box",
      "size": [
        0.16,
        0.5,
        0.34
      ],
      "color": "#111111",
      "offset": [
        -0.38,
        0.0,
        1.38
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


Must have: white cylinder with a black lid
Must not: logos
Used in episode: 10

Approve with: python -m app.cuberton --approve shaker 4
