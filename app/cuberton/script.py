"""Script engine: turns one episode hook into a finished, validated narration script.

The script is written one narration beat per line. The first and last lines
are the premise line (the loop). Generation paths, in order:

1. ``script_override`` on the episode, used verbatim.
2. Rendered from the beats, when every beat carries a ``narration`` line and a
   ``section`` tag that follows the episode shape's skeleton.
3. LLM fallback through ``app.services.llm.generate_script``, with the shape
   skeleton and the one-hook rule in the system prompt. At most 2
   regenerations; after that it fails with the last validation report.

Every path ends in :func:`validate_script`; an unvalidated script is never
returned.
"""

import re

from loguru import logger

from app.cuberton.bible import Bible

MIN_WORDS = 230
MAX_WORDS = 330
MAX_REGENERATIONS = 2

# Skeleton sections between the opening premise line and the closing loop line.
# Each entry: (section id, exact beat count, or None for "one or more").
# Only the counts the skeleton fixes (3 training beats, 3 group attempts) are exact.
SKELETON_SECTIONS = {
    "solo-skill": [
        ("cameos", None),
        ("training", 3),
        ("test", None),
        ("payoff", None),
        ("twist", None),
    ],
    "social": [
        ("cameos", None),
        ("attempts", 3),
        ("twist", None),
        ("payoff", None),
    ],
    "two-faction": [
        ("divider", None),
        ("escalation", None),
        ("conflict", None),
        ("unite", None),
        ("divider_down", None),
    ],
}

SKELETON_INSTRUCTIONS = {
    "solo-skill": (
        "Structure (solo-skill), in this exact order:\n"
        "1. Premise line.\n"
        "2. Cameo escalation list: each cameo proves the rule, in the given cameo order, one line each.\n"
        "3. The exception trains the hook skill in 3 escalating beats.\n"
        "4. The test: an official town test of the skill.\n"
        "5. Ironic payoff: the skill works perfectly and the test needed the opposite "
        "(or the skill cannot be switched off).\n"
        "6. Twist that preserves the premise.\n"
        "7. Premise line again (loop)."
    ),
    "social": (
        "Structure (social), in this exact order:\n"
        "1. Premise line.\n"
        "2. Cameo escalation list: each cameo proves the rule, in the given cameo order, one line each.\n"
        "3. The whole town mobilizes to fix the exception: 3 escalating group attempts, "
        "each using different cast members.\n"
        "4. A twist preserves the exception.\n"
        "5. Warm group payoff that accepts the exception as-is.\n"
        "6. Premise line again (loop)."
    ),
    "two-faction": (
        "Structure (two-faction), in this exact order:\n"
        "1. Premise line.\n"
        "2. The literal divider appears.\n"
        "3. Alternating escalation beats, faction A then faction B, each proving loyalty harder.\n"
        "4. Open conflict peak.\n"
        "5. Both factions unite against the third target.\n"
        "6. The divider comes down.\n"
        "7. Premise line again (loop)."
    ),
}

ONE_HOOK_RULE = (
    "ONE-HOOK RULE: the episode has exactly one idea, the hook. Write one narration beat per line. "
    "The first line and the last line are the premise line, word for word. Every other line must "
    "contain at least one of these hook keywords: {keywords}. A line without a hook keyword is a "
    "second idea trying to enter and is not allowed. Total length {min_words}-{max_words} words. "
    "Plain narration text only: no titles, no headings, no numbering, no stage directions, "
    "no brackets or parentheses, no blank lines."
)


class ScriptError(RuntimeError):
    """The script could not be produced or failed validation."""


def premise_line(episode: dict) -> str:
    if episode["variant"] == "exception":
        line = "In this town, " + episode["hook"] + ". Except me."
    elif episode["variant"] == "refuse":
        line = "In this town, you have to pick " + episode["pick_a"] + " or " + episode["pick_b"] + "."
    else:
        raise ScriptError(f"episode {episode['episode_no']}: unknown variant {episode['variant']!r}")
    return line[0].upper() + line[1:]


def _script_lines(script: str) -> list[str]:
    return [line.strip() for line in script.splitlines() if line.strip()]


def word_count(script: str) -> int:
    return len(script.split())


def validate_script(script: str, episode: dict) -> list[str]:
    """Return the list of one-hook violations; empty means the script is valid."""
    violations = []
    lines = _script_lines(script)
    premise = premise_line(episode)

    if not lines:
        return ["script is empty"]
    if lines[0] != premise:
        violations.append(f"first line must equal the premise line {premise!r}, got {lines[0]!r}")
    if lines[-1] != premise:
        violations.append(f"last line must equal the premise line {premise!r} (loop), got {lines[-1]!r}")
    if len(lines) < 3:
        violations.append(f"script needs a body between the premise lines, got {len(lines)} line(s)")

    keywords = [k.lower() for k in episode["hook_keywords"]]
    for number, line in enumerate(lines[1:-1], start=2):
        lowered = line.lower()
        if not any(k in lowered for k in keywords):
            violations.append(f"line {number} has no hook keyword {episode['hook_keywords']}: {line!r}")

    words = word_count(script)
    if not MIN_WORDS <= words <= MAX_WORDS:
        violations.append(f"word count {words} is outside {MIN_WORDS}-{MAX_WORDS}")
    return violations


def _render_from_beats(episode: dict) -> str:
    """Path 2: premise + each beat's narration in skeleton order + premise."""
    shape = episode["shape"]
    skeleton = SKELETON_SECTIONS[shape]
    order = [name for name, _ in skeleton]
    label = f"episode {episode['episode_no']}"

    counts = {}
    last_index = -1
    for beat in episode["beats"]:
        section = beat.get("section")
        if section not in order:
            raise ScriptError(
                f"{label}: beat {beat.get('beat', '?')} has section {section!r}; "
                f"{shape} beats must use one of {order}"
            )
        index = order.index(section)
        if index < last_index:
            raise ScriptError(
                f"{label}: beat {beat.get('beat', '?')} section {section!r} is out of skeleton order {order}"
            )
        last_index = index
        counts[section] = counts.get(section, 0) + 1

    for name, exact in skeleton:
        got = counts.get(name, 0)
        if exact is None and got < 1:
            raise ScriptError(f"{label}: {shape} skeleton needs at least one '{name}' beat, got none")
        if exact is not None and got != exact:
            raise ScriptError(f"{label}: {shape} skeleton needs exactly {exact} '{name}' beat(s), got {got}")

    if shape == "two-faction":
        sides = [b.get("faction") for b in episode["beats"] if b.get("section") == "escalation"]
        expected = ["a" if i % 2 == 0 else "b" for i in range(len(sides))]
        if sides != expected:
            raise ScriptError(f"{label}: escalation beats must alternate faction a then b, got {sides}")

    premise = premise_line(episode)
    body = [beat["narration"].strip() for beat in episode["beats"]]
    return "\n".join([premise, *body, premise])


def _llm_prompts(episode: dict, bible: Bible) -> tuple[str, str]:
    keywords = ", ".join(episode["hook_keywords"])
    system = "\n\n".join(
        [
            "You write narration for a serialized short-form video series set in "
            f"{bible.town['name']}, a blocky town. {bible.town.get('principle', '')}".strip(),
            "The narrator speaks in first person, deadpan, short concrete sentences.",
            SKELETON_INSTRUCTIONS[episode["shape"]],
            ONE_HOOK_RULE.format(keywords=keywords, min_words=MIN_WORDS, max_words=MAX_WORDS),
        ]
    )

    cast = [f"- {bible.character(c)['name']}: {bible.character(c)['role']}" for c in episode["cameos"]]
    details = [
        f"Premise line (first and last line, word for word): {premise_line(episode)}",
        f"Hook: {episode['hook']}",
        f"Cameos, in order:\n" + "\n".join(cast),
    ]
    if episode["shape"] == "two-faction":
        details.append(
            f"Faction A: {episode['faction_a']}. Faction B: {episode['faction_b']}. "
            f"Divider: {episode['divider']}. Third target: {episode['third_target']}."
        )
    details.append("Beats:\n" + "\n".join(f"- {b['action']}" for b in episode["beats"]))
    # The episode details ride in the system prompt (8000-char cap); the user
    # prompt (2000-char cap) only restates the hard constraints.
    system = system + "\n\n# Episode\n" + "\n\n".join(details)
    user = (
        f"First and last line, word for word: {premise_line(episode)}\n"
        f"Every other line contains one of: {keywords}.\n"
        f"{MIN_WORDS}-{MAX_WORDS} words, one narration beat per line."
    )
    return system, user


def _normalize_llm_script(text: str) -> str:
    lines = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:\d+[.)]|[-•])\s+", "", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def _generate_with_llm(episode: dict, bible: Bible) -> str:
    from app.services import llm

    system, user = _llm_prompts(episode, bible)
    if len(system) > llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH:
        raise ScriptError(
            f"episode {episode['episode_no']}: skeleton system prompt is {len(system)} chars, "
            f"over the llm limit of {llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH}"
        )
    if len(user) > llm.MAX_SCRIPT_PROMPT_LENGTH:
        raise ScriptError(
            f"episode {episode['episode_no']}: episode prompt is {len(user)} chars, "
            f"over the llm limit of {llm.MAX_SCRIPT_PROMPT_LENGTH}; shorten the beats"
        )

    report = []
    for attempt in range(1 + MAX_REGENERATIONS):
        logger.info(f"generating script with llm, attempt {attempt + 1}/{1 + MAX_REGENERATIONS}")
        raw = llm.generate_script(
            video_subject=episode["hook"],
            language="en",
            paragraph_number=1,
            video_script_prompt=user,
            custom_system_prompt=system,
        )
        if not raw:
            report = ["llm returned an empty script"]
            continue
        script = _normalize_llm_script(raw)
        report = validate_script(script, episode)
        if not report:
            return script
        logger.warning(f"llm script failed validation: {report}")
    raise ScriptError(
        f"episode {episode['episode_no']}: llm script failed validation after "
        f"{MAX_REGENERATIONS} regenerations: " + "; ".join(report)
    )


def build_script(episode: dict, bible: Bible) -> tuple[str, str]:
    """Return (script, source) where source is 'override', 'beats', or 'llm'."""
    if episode.get("script_override"):
        script, source = episode["script_override"].strip(), "override"
    elif all(b.get("narration") for b in episode["beats"]):
        script, source = _render_from_beats(episode), "beats"
    else:
        script, source = _generate_with_llm(episode, bible), "llm"

    violations = validate_script(script, episode)
    if violations:
        raise ScriptError(
            f"episode {episode['episode_no']}: {source} script failed one-hook validation: "
            + "; ".join(violations)
        )
    return script, source
