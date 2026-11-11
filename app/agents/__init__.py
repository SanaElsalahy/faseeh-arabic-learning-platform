"""Skill agents and the Supervisor.

Exports are resolved lazily so ``python -m app.agents.reading_agent`` does not import the module
twice (once via the package, once as ``__main__``).
"""

from importlib import import_module

_EXPORTS = {
    "Supervisor": "app.agents.supervisor",
    "ReadingAgent": "app.agents.reading_agent",
    "ListeningAgent": "app.agents.listening_agent",
    "SpeakingAgent": "app.agents.speaking_agent",
    "WritingAgent": "app.agents.writing_agent",
}

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    if name in _EXPORTS:
        return getattr(import_module(_EXPORTS[name]), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
