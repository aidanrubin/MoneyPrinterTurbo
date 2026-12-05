# Plan: add prop friendship_bracelet (v3)

Idea: a chunky bracelet that clicks onto two wrists at once; Dice wears his on a front paw

## Spec

```json
{
  "id": "friendship_bracelet",
  "parts": [
    {
      "name": "p0",
      "shape": "cylinder",
      "size": [
        0.6,
        0.6,
        0.2
      ],
      "color": "#FFE29A",
      "offset": [
        0.0,
        0.0,
        0.0
      ]
    },
    {
      "name": "p1_0",
      "shape": "box",
      "size": [
        0.12,
        0.12,
        0.12
      ],
      "color": "#FFD3E0",
      "offset": [
        0.3,
        0.0,
        0
      ]
    },
    {
      "name": "p1_1",
      "shape": "box",
      "size": [
        0.12,
        0.12,
        0.12
      ],
      "color": "#FFD3E0",
      "offset": [
        -0.14999999999999994,
        0.2598076211353316,
        0
      ]
    },
    {
      "name": "p1_2",
      "shape": "box",
      "size": [
        0.12,
        0.12,
        0.12
      ],
      "color": "#FFD3E0",
      "offset": [
        -0.15000000000000013,
        -0.2598076211353315,
        0
      ]
    }
  ],
  "held": false,
  "grip_offset": [
    0,
    0,
    0
  ]
}
```


Must have: willa_yellow ring 0.6 wide x 0.2 tall with three house_pink bead cubes, click-on animation
Must not: any letters on the beads
Used in episode: 9

Approve with: python -m app.cuberton --approve friendship_bracelet 3
