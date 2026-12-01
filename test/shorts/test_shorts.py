from pathlib import Path

import pytest

from app.shorts.cli import main
from app.shorts.script_view import render_script
from app.shorts.spec import SpecError, load_spec

STORY = Path(__file__).resolve().parents[2] / "shorts" / "stories" / "001-yart.yaml"


def test_story_loads_and_doubles():
    spec = load_spec(STORY)
    levels = [h.level for h in spec.hits]
    assert 8 <= len(levels) <= 10
    assert all(b == 2 * a for a, b in zip(levels, levels[1:]))
    assert spec.escalation["mode"] == "effect"
    assert spec.format_level(1) == "1 Yarton"
    assert spec.format_level(512) == "512 Yartons"


def test_script_mentions_loop_and_rule():
    text = render_script(load_spec(STORY))
    assert "SAME volume" in text
    assert "loops into" in text


def test_render_refuses_unapproved(tmp_path, capsys):
    spec_text = STORY.read_text().replace("approved: true", "approved: false")
    p = tmp_path / "s.yaml"
    p.write_text(spec_text)
    assert main(["render", str(p)]) == 2
    assert "not been approved" in capsys.readouterr().out


def test_opening_must_be_in_this_town(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text(STORY.read_text().replace('say: "In this town, everyone hits their yart."', 'say: "Hello."'))
    with pytest.raises(SpecError):
        load_spec(p)
