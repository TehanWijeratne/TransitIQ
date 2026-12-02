"""Shared pieces for all scenarios: evidence labels, the result container and input checks."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

SEED = 42   # every random step in Phase 8 defaults to this seed

# The three kinds of number a scenario can show (Phase 8).
OBSERVED = "Observed"                       # what actually happened in 2025-26
MODEL = "Model estimate"                    # output of a fitted model, with its uncertainty
HYPOTHETICAL = "Hypothetical arithmetic"    # a calculation on an assumption the dashboard user chooses; not a prediction
LABELS = (OBSERVED, MODEL, HYPOTHETICAL)

# Evidence grades, taken from the Phase 4 / 6 / 7 findings.
STRONG, MODERATE, ROUGH, DESCRIPTIVE = ("Strong", "Moderate", "Rough size only", "Descriptive only")


class OutOfRangeError(ValueError):
    """Raised when a scenario input lies outside the range the data can support."""


def check_range(name: str, value: float, low: float, high: float) -> None:
    """Refuse to extrapolate: inputs must lie inside the observed range."""
    if not (low <= value <= high):
        raise OutOfRangeError(f"{name}={value} is outside the observed range [{low}, {high}]; "
                              "the scenario doesn't extrapolate beyond the data.")


@dataclass
class ScenarioResult:
    """A scenario's output. Every table has an 'evidence_type' column with one of LABELS."""
    scenario: str
    evidence_grade: str
    tables: dict[str, pd.DataFrame]
    assumptions: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    seed: int | None = None

    def __post_init__(self):
        for name, t in self.tables.items():
            if "evidence_type" not in t.columns:
                raise ValueError(f"table '{name}' has no evidence_type column")
            bad = set(t["evidence_type"]) - set(LABELS)
            if bad:
                raise ValueError(f"table '{name}' has unknown evidence labels {bad}")

    def describe(self) -> str:
        lines = [f"Scenario: {self.scenario}  |  evidence grade: {self.evidence_grade}"
                 + (f"  |  seed: {self.seed}" if self.seed is not None else "")]
        lines += ["Assumptions:"] + [f"  - {a}" for a in self.assumptions]
        lines += ["Limitations:"] + [f"  - {x}" for x in self.limitations]
        return "\n".join(lines)
