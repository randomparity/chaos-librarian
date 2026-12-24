"""Chaos Librarian: scenario-driven synthetic media library simulator.

``__all__`` is the supported Python API (ADR 0018). Submodules are internal, except
the opt-in pytest plugin ``chaos_librarian.testing`` (ADR 0020).
"""

# The engine and materializer import this while the imports below run.
__version__ = "0.0.0"

from chaos_librarian.adapter import AdapterInputError, CompareMode
from chaos_librarian.api import (
    LibraryRun,
    ReplayBundleInvalidError,
    SentinelInProgressError,
    StepUnsupportedModeError,
    compare,
    materialize,
    plan,
    run,
    step,
)
from chaos_librarian.contract.divergence import DivergenceReport
from chaos_librarian.contract.manifest import Manifest
from chaos_librarian.contract.observed_state import ObservedState
from chaos_librarian.engine import (
    JournalCorruptError,
    ScenarioTamperedError,
    SentinelInvalidError,
    StepResult,
)
from chaos_librarian.errors import ChaosLibrarianError
from chaos_librarian.materializer import (
    CapabilityGateError,
    MaterializationError,
    MaterializationWriteError,
    ScenarioValidationError,
)
from chaos_librarian.validation.scenario_io import ScenarioLoadError

__all__ = [
    "AdapterInputError",
    "CapabilityGateError",
    "ChaosLibrarianError",
    "CompareMode",
    "DivergenceReport",
    "JournalCorruptError",
    "LibraryRun",
    "Manifest",
    "MaterializationError",
    "MaterializationWriteError",
    "ObservedState",
    "ReplayBundleInvalidError",
    "ScenarioLoadError",
    "ScenarioTamperedError",
    "ScenarioValidationError",
    "SentinelInProgressError",
    "SentinelInvalidError",
    "StepResult",
    "StepUnsupportedModeError",
    "__version__",
    "compare",
    "materialize",
    "plan",
    "run",
    "step",
]
