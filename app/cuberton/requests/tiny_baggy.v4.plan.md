# Plan: add prop tiny_baggy (v4)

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
        0.3,
        0.03,
        0.4
      ],
      "color": "#C9CDD2",
      "offset": [
        0.0,
        0.0,
        0.2
      ]
    },
    {
      "name": "zip",
      "shape": "box",
      "size": [
        0.32,
        0.045,
        0.04
      ],
      "color": "#C4473A",
      "offset": [
        0.0,
        0.0,
        0.41
      ]
    },
    {
      "name": "speck0",
      "shape": "box",
      "size": [
        0.035,
        0.02,
        0.035
      ],
      "color": "#FFFFFF",
      "offset": [
        -0.052,
        -0.022,
        0.186
      ]
    },
    {
      "name": "speck1",
      "shape": "box",
      "size": [
        0.035,
        0.02,
        0.035
      ],
      "color": "#FFFFFF",
      "offset": [
        -0.026,
        -0.022,
        0.201
      ]
    },
    {
      "name": "speck2",
      "shape": "box",
      "size": [
        0.035,
        0.02,
        0.035
      ],
      "color": "#FFFFFF",
      "offset": [
        0.025,
        -0.022,
        0.066
      ]
    },
    {
      "name": "speck3",
      "shape": "box",
      "size": [
        0.035,
        0.02,
        0.035
      ],
      "color": "#FFFFFF",
      "offset": [
        -0.097,
        -0.022,
        0.259
      ]
    },
    {
      "name": "speck4",
      "shape": "box",
      "size": [
        0.035,
        0.02,
        0.035
      ],
      "color": "#FFFFFF",
      "offset": [
        -0.048,
        -0.022,
        0.109
      ]
    },
    {
      "name": "speck5",
      "shape": "box",
      "size": [
        0.035,
        0.02,
        0.035
      ],
      "color": "#FFFFFF",
      "offset": [
        0.099,
        -0.022,
        0.168
      ]
    },
    {
      "name": "speck6",
      "shape": "box",
      "size": [
        0.035,
        0.02,
        0.035
      ],
      "color": "#FFFFFF",
      "offset": [
        0.067,
        -0.022,
        0.169
      ]
    },
    {
      "name": "speck7",
      "shape": "box",
      "size": [
        0.035,
        0.02,
        0.035
      ],
      "color": "#FFFFFF",
      "offset": [
        0.028,
        -0.022,
        0.088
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

Approve with: python -m app.cuberton --approve tiny_baggy 4
