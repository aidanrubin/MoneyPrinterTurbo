"""Style check for any Cuberton .blend (Paste 13 Step A). Rules: app/cuberton/STYLE.md.

python -m app.cuberton.style_rules path/to/file.blend [more.blend ...]

Checks: faces per object (warn over 2,000), every material color within ΔE 6
of a palette color (palette.json; characters only warn), no text objects
outside the role-system props, <TYPE>_<id>_<part> names, 0.5-stud grid.
"""

import json
import os
import sys
import tempfile

from app.cuberton import kit_specs
from app.cuberton.blender_build import LOOK, _run_blender

EXEMPT_TEXT = ("pct_tag", "chance_button", "role_title", "word_bubble", "word_cards", "thesaurus", "ticket")
DELTA_E = 6.0


def check(blend: str, character: bool = False) -> dict:
    with tempfile.TemporaryDirectory(prefix="cuberton_style_") as d:
        out = os.path.join(d, "style.json")
        job = {"mode": "check", "blend": os.path.abspath(blend), "palette": kit_specs.palette(),
               "exempt_text": list(EXEMPT_TEXT), "delta_e": DELTA_E, "out_json": out, "look": LOOK,
               "allow_character_colors": character}
        jf = os.path.join(d, "job.json")
        with open(jf, "w", encoding="utf-8") as f:
            json.dump(job, f)
        _run_blender("kit_build.py", ["--job", jf], f"style check {os.path.basename(blend)}")
        with open(out, encoding="utf-8") as f:
            return json.load(f)


def summary(rep: dict) -> str:
    head = f"{'PASS' if rep['passed'] else 'FAIL'} {rep['blend']} ({rep['objects']} objects, " \
           f"{len(rep['errors'])} errors, {len(rep['warnings'])} warnings)"
    return "\n".join([head] + [f"  ERROR {e}" for e in rep["errors"]] + [f"  warn  {w}" for w in rep["warnings"][:20]])


def main(argv=None):
    paths = (argv or sys.argv[1:])
    ok = True
    for p in paths:
        rep = check(p, character="/characters/" in p or "/masters/" in p)
        print(summary(rep))
        ok &= rep["passed"]
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
