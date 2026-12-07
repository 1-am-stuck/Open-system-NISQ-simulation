"""Registry of available dilation strategies (add yours to STRATEGIES)."""
from .base import DilationStrategy, StrategyCircuit
from .my_strategy import MyStrategy
from .naive import NaiveFreshAncilla
from .reset_reuse import ResetReuse

STRATEGIES: dict[str, DilationStrategy] = {
    s.key: s for s in (ResetReuse(), NaiveFreshAncilla(), MyStrategy())
}


def get_strategy(key: str) -> DilationStrategy:
    if key not in STRATEGIES:
        raise ValueError(f"unknown strategy {key!r}; choose from {list(STRATEGIES)}")
    s = STRATEGIES[key]
    if not s.implemented:
        raise NotImplementedError(
            f"'{s.name}' is not implemented yet. Edit {type(s).__module__.replace('.', '/')}.py "
            "and set implemented = True."
        )
    return s


__all__ = ["DilationStrategy", "StrategyCircuit", "STRATEGIES", "get_strategy"]
