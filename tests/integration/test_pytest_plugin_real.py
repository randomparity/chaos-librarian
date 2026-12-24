"""Run the pytest plugin against real media, as a consumer project would.

WHY: the unit tests replace ``materialize``, so only this test shows that the enabled
plugin hands over a library with files in it (ADR 0020).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from chaos_librarian.materializer.tooling.capabilities import detect_capabilities

pytest_plugins = ["pytester"]

SCENARIO = Path(__file__).parents[1] / "fixtures" / "scenarios" / "identity-move-rename.yaml"


def test_marked_test_gets_real_files(pytester: pytest.Pytester) -> None:
    if not detect_capabilities().ready_for.materialize_static:
        pytest.skip("media tools are not available")
    pytester.makeconftest('pytest_plugins = ["chaos_librarian.testing"]')
    pytester.makepyfile(
        f"""
        import pytest

        @pytest.mark.chaos_library({str(SCENARIO)!r})
        def test_library(chaos_run):
            files = [path for path in chaos_run.path.rglob("*") if path.is_file()]
            assert len(files) == len(chaos_run.manifest.locations) > 0
            assert all(path.stat().st_size for path in files)
        """
    )
    result = pytester.runpytest_subprocess("--strict-markers", "-W", "error")
    result.assert_outcomes(passed=1)
