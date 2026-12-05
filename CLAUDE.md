## Cuberton mode
This fork makes Cuberton, an original "In This Town" style vertical short series. Before any Cuberton task, read app/cuberton/KNOWLEDGE.md, and app/cuberton/STYLE.md once it exists. Check every episode, prompt, asset or change against those rules. When something breaks a rule, say which rule and give the smallest fix before building. Mark untested code and guesses as such. Never copy another creator's characters, scripts, jokes, sounds or maps.

Lessons (Aidan, Dec 5: "we don't want the same problems twice"): read app/cuberton/LESSONS.md before every episode build. Every error that reaches review gets a root cause, a code fix, an automatic guard (app/cuberton/guards.py pre-render, or preflight() in app/cuberton/blender/stage_shot.py) and a LESSONS.md row, in the same commit. Dry-run all guards with CUBERTON_PREFLIGHT_ONLY=1 before a full render.

Quick commands (see app/cuberton/BUILDER_GUIDE.md):
- python -m app.cuberton --check-setup / --build-pack
- python -m app.cuberton --make app/cuberton/prompts/epNNN.md [--preview]
- python -m app.cuberton --town-request app/cuberton/requests/<name>.md
- python -m app.cuberton --new-character app/cuberton/requests/<id>.md
- python -m app.cuberton --approve <id> <version>
