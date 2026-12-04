"""Cuberton: a self-contained content mode for a serialized short-form series
set in an original blocky town.

This package is a sibling of the main ``app.services.task`` pipeline. It
reuses leaf services (voice, subtitle, llm, config) by importing them and
never modifies them. Run it with ``python -m app.cuberton --episode N``.
"""
