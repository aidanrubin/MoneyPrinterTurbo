# Plan: add prop petra_poster (v3)

Idea: a poster of Petra's smiling face

## Spec

```json
{
  "id": "petra_poster",
  "parts": [
    {
      "name": "p0",
      "shape": "box",
      "size": [
        1.5,
        0.05,
        2.0
      ],
      "color": "#FFFFFF",
      "offset": [
        0.0,
        0.0,
        0.0
      ]
    },
    {
      "name": "face",
      "shape": "box",
      "size": [
        0.84,
        0.04,
        0.84
      ],
      "color": "#F2C9A0",
      "offset": [
        0,
        -0.05,
        0
      ]
    },
    {
      "name": "hair",
      "shape": "box",
      "size": [
        0.8999999999999999,
        0.05,
        0.24
      ],
      "color": "#5C3A21",
      "offset": [
        0,
        -0.06,
        0.396
      ]
    },
    {
      "name": "eye_l",
      "shape": "box",
      "size": [
        0.1,
        0.05,
        0.16
      ],
      "color": "#26282E",
      "offset": [
        -0.18,
        -0.08,
        0.084
      ]
    },
    {
      "name": "eye_r",
      "shape": "box",
      "size": [
        0.1,
        0.05,
        0.16
      ],
      "color": "#26282E",
      "offset": [
        0.18,
        -0.08,
        0.084
      ]
    },
    {
      "name": "smile",
      "shape": "box",
      "size": [
        0.36,
        0.05,
        0.06
      ],
      "color": "#26282E",
      "offset": [
        0,
        -0.08,
        -0.18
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


Must have: white board 1.5 x 2 x 0.05 with a simple blocky Petra face picture
Must not: any text
Used in episode: 9

Approve with: python -m app.cuberton --approve petra_poster 3
