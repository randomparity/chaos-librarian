"""Tests for the opt-in pytest plugin, ``chaos_librarian.testing`` (ADR 0020).

WHY: consumers enable the plugin in their own projects, so these tests run a small
consumer project in a separate pytest process with strict markers and with warnings
as errors. ``plan`` replaces ``materialize`` where media does not matter, because the
unit-test job has no media tools.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from chaos_librarian import CapabilityGateError, LibraryRun, plan, testing

pytest_plugins = ["pytester"]

SCENARIO = Path(__file__).parents[1] / "fixtures" / "scenarios" / "identity-move-rename.yaml"
ENABLE = 'pytest_plugins = ["chaos_librarian.testing"]\n'
WITHOUT_MEDIA = """
import chaos_librarian.testing
chaos_librarian.testing.materialize = chaos_librarian.plan
"""


@pytest.fixture
def temp_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Send temporary directories to a place that a test can check for leftovers."""
    directory = tmp_path / "temp"
    directory.mkdir()
    monkeypatch.setenv("TMPDIR", str(directory))
    monkeypatch.setattr("tempfile.tempdir", None)
    return directory


@pytest.fixture
def consumer(pytester: pytest.Pytester, temp_dir: Path) -> pytest.Pytester:
    """Create a consumer project whose tests are not in the directory pytest starts in."""
    pytester.makeconftest(ENABLE + WITHOUT_MEDIA)
    pytester.mkdir("checks")
    shutil.copy(SCENARIO, pytester.path / "checks" / "scenario.yaml")
    (pytester.path / "checks" / "bad.yaml").write_text("42\n")
    return pytester


def _run(consumer: pytest.Pytester, body: str) -> pytest.RunResult:
    test_file = consumer.path / "checks" / "test_consumer.py"
    test_file.write_text(f"import pytest\n\n{body}")
    return consumer.runpytest_subprocess("--strict-markers", "-W", "error")


class TestChaosLibrary:
    def test_yields_a_run_and_removes_it(
        self, temp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(testing, "materialize", plan)
        with testing.chaos_library(SCENARIO) as run:
            assert isinstance(run, LibraryRun)
            assert run.manifest.locations
            assert run.run_dir.is_relative_to(temp_dir)
        assert not list(temp_dir.iterdir())

    def test_missing_media_tools_are_reported(
        self, temp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PATH", "")
        with pytest.raises(CapabilityGateError), testing.chaos_library(SCENARIO):
            pytest.fail("the library must not be created")
        assert not list(temp_dir.iterdir())


class TestChaosRun:
    def test_provides_the_marked_library_and_removes_it(
        self, consumer: pytest.Pytester, temp_dir: Path
    ) -> None:
        result = _run(
            consumer,
            '@pytest.mark.chaos_library("scenario.yaml")\n'
            "@pytest.mark.parametrize('ok', [True, False])\n"
            "def test_library(chaos_run, ok):\n"
            "    assert chaos_run.manifest.locations\n"
            "    assert ok, 'scanner missed a file'\n",
        )
        result.assert_outcomes(passed=1, failed=1)
        result.stdout.fnmatch_lines(["E * scanner missed a file*"])
        assert not list(temp_dir.iterdir())

    def test_invalid_scenario_shows_what_is_wrong(
        self, consumer: pytest.Pytester, temp_dir: Path
    ) -> None:
        result = _run(
            consumer,
            '@pytest.mark.chaos_library("bad.yaml")\ndef test_library(chaos_run): ...\n',
        )
        result.assert_outcomes(errors=1)
        result.stdout.fnmatch_lines(["*ScenarioValidationError*", "E * E_*: *"])
        assert not list(temp_dir.iterdir())

    def test_missing_media_tools_are_an_error_not_a_skip(
        self, consumer: pytest.Pytester, temp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PATH", "")
        consumer.makeconftest(ENABLE)
        result = _run(
            consumer,
            '@pytest.mark.chaos_library("scenario.yaml")\ndef test_library(chaos_run): ...\n',
        )
        result.assert_outcomes(errors=1)
        result.stdout.fnmatch_lines(["*CapabilityGateError*"])
        assert not list(temp_dir.iterdir())

    @pytest.mark.parametrize(
        "decorator",
        [
            "",
            "@pytest.mark.chaos_library\n",
            '@pytest.mark.chaos_library("a.yaml", "b.yaml")\n',
            '@pytest.mark.chaos_library(scenario="scenario.yaml")\n',
        ],
    )
    def test_unusable_marker_shows_the_correct_form(
        self, consumer: pytest.Pytester, decorator: str
    ) -> None:
        result = _run(consumer, f"{decorator}def test_library(chaos_run): ...\n")
        result.assert_outcomes(errors=1)
        result.stdout.fnmatch_lines(['*@pytest.mark.chaos_library("scenario.yaml")*'])


def test_shared_fixture_can_use_the_context_manager(consumer: pytest.Pytester) -> None:
    """Importing the plugin in the conftest that enables it must not cause a warning."""
    consumer.makeconftest(
        ENABLE
        + WITHOUT_MEDIA
        + """
from pathlib import Path
import pytest
from chaos_librarian.testing import chaos_library

@pytest.fixture(scope="session")
def shared_run():
    with chaos_library(Path(__file__).parent / "checks" / "scenario.yaml") as run:
        yield run
"""
    )
    result = _run(consumer, "def test_library(shared_run):\n    assert shared_run.manifest\n")
    result.assert_outcomes(passed=1)
