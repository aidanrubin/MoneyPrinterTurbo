## Cuberton mode
This fork makes Cuberton, an original "In This Town" style vertical short series. Before any Cuberton task, read app/cuberton/KNOWLEDGE.md, and app/cuberton/STYLE.md once it exists. Check every episode, prompt, asset or change against those rules. When something breaks a rule, say which rule and give the smallest fix before building. Mark untested code and guesses as such. Never copy another creator's characters, scripts, jokes, sounds or maps.

Quick commands (see app/cuberton/BUILDER_GUIDE.md):
- python -m app.cuberton --check-setup / --build-pack
- python -m app.cuberton --make app/cuberton/prompts/epNNN.md [--preview]
- python -m app.cuberton --town-request app/cuberton/requests/<name>.md
- python -m app.cuberton --new-character app/cuberton/requests/<id>.md
- python -m app.cuberton --approve <id> <version>
