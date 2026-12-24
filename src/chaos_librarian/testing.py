"""Pytest plugin that creates a media library for a test (ADR 0020).

Enable it in the top-level ``conftest.py``::

    pytest_plugins = ["chaos_librarian.testing"]

This is the one supported submodule. It needs the ``testing`` extra.

PYTEST_DONT_REWRITE: without this word, a ``conftest.py`` that also imports
``chaos_library`` from here gets a ``PytestAssertRewriteWarning``.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pytest

from chaos_librarian import LibraryRun, ScenarioValidationError, materialize

__all__ = ["chaos_library"]


@contextmanager
def chaos_library(scenario: str | os.PathLike[str]) -> Generator[LibraryRun]:
    """Create a scenario's media in a temporary directory and delete it on exit.

    Args:
        scenario: Scenario YAML file. A relative path starts at the current directory.

    Raises:
        ScenarioValidationError: The scenario is invalid. Notes list each problem.
        CapabilityGateError: A media tool is missing.
        Exception: Any other failure that ``materialize`` documents.
    """
    with tempfile.TemporaryDirectory(prefix="chaos-library-") as directory:
        try:
            run = materialize(scenario, Path(directory) / "run")
        except ScenarioValidationError as exc:
            for issue in exc.validation_report.issues:
                exc.add_note(f"{issue.code}: {issue.message}")
            raise
        yield run


@pytest.fixture
def chaos_run(request: pytest.FixtureRequest) -> Generator[LibraryRun]:
    """Provide the library that the test's ``chaos_library`` marker names."""
    marker = request.node.get_closest_marker("chaos_library")
    if marker is None or len(marker.args) != 1 or marker.kwargs:
        pytest.fail(
            'chaos_run needs one scenario path: @pytest.mark.chaos_library("scenario.yaml")',
            pytrace=False,
        )
    with chaos_library(request.path.parent / marker.args[0]) as run:
        yield run


def pytest_configure(config: pytest.Config) -> None:
    """Register the marker so that it works with ``--strict-markers``."""
    config.addinivalue_line(
        "markers",
        "chaos_library(scenario): scenario file for the chaos_run fixture. "
        "A relative path starts at the directory of the test file.",
    )
