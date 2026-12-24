# Pytest Plugin

The plugin creates a media library for a test and deletes it afterwards. It builds on
the [Python API](python-api.md) and needs the media tools listed in
[Installation](installation.md). Use only scenarios that you or your team created; see
[Trusted Input](python-api.md#trusted-input).

## Set Up

Install the `testing` extra. It supports pytest 8 and 9.

```bash
uv add --dev "chaos-librarian[testing] @ git+https://github.com/randomparity/chaos-librarian"
```

Then enable the plugin in your top-level `conftest.py`. It does not load on its own.

```python
pytest_plugins = ["chaos_librarian.testing"]
```

Keep a pytest ini file beside that `conftest.py`: a `pytest.ini`, or a `pyproject.toml`
with a `[tool.pytest.ini_options]` table. This `pytest.ini` is enough:

```ini
[pytest]
addopts = --strict-markers
```

Without an ini file, running pytest from a test subdirectory may not load the parent
`conftest.py`, which leaves the plugin off. pytest then does not find the `chaos_run`
fixture, and `--strict-markers` rejects the `chaos_library` marker.

## Use a Library in One Test

Name the scenario with the `chaos_library` marker and request the `chaos_run` fixture:

```python
import pytest

from chaos_librarian import LibraryRun


@pytest.mark.chaos_library("scenario.yaml")
def test_scanner(chaos_run: LibraryRun) -> None:
    report = chaos_run.compare(scan(chaos_run))
    assert report.ok, report.findings
```

`scan` stands for your scanner; copy the one in the
[Python API example](python-api.md#example) to try this. `chaos_run` is the `LibraryRun`
that `materialize` returns, with the whole timeline applied. A relative path in the
marker starts at the directory of the test file. The marker has no effect on a test that
does not request `chaos_run`.

## Share a Library Between Tests

Creating media takes time, so tests that only read a library can share one. Write your
own fixture with the `chaos_library` context manager:

```python
from collections.abc import Iterator
from pathlib import Path

import pytest

from chaos_librarian import LibraryRun
from chaos_librarian.testing import chaos_library


@pytest.fixture(scope="module")
def shared_run() -> Iterator[LibraryRun]:
    with chaos_library(Path(__file__).parent / "scenario.yaml") as run:
        yield run
```

Here a relative path would start at the current directory, so the example builds the
path from `__file__`.

## Cleanup and Errors

The library is in a temporary directory, which is deleted when the test or the `with`
block ends, even after a failure. To keep the files for inspection, use the Python API
instead: `materialize(Path(__file__).parent / "scenario.yaml", tmp_path / "run")`.

If the library cannot be created, pytest reports a test error with one of the
[Python API exceptions](python-api.md#errors). The most common are:

- `ScenarioValidationError`: the scenario is invalid. The output lists each problem.
- `CapabilityGateError`: a media tool is missing. The test is not skipped, so a CI job
  without the tools cannot pass by accident.

The plugin does not cover `run`, which applies the timeline in real time. Call it
[directly](python-api.md#functions).

## Scan From a Container

To test a scanner that ships as a container image, mount the library read-only. This
example uses [Testcontainers](https://testcontainers-python.readthedocs.io/), which you
install yourself:

```bash
uv add --dev testcontainers
```

`sha256sum` stands in for the scanner:

```python
from datetime import UTC, datetime

import pytest
from testcontainers.core.container import DockerContainer

from chaos_librarian import LibraryRun, ObservedState


@pytest.mark.chaos_library("scenario.yaml")
def test_scanner_container(chaos_run: LibraryRun) -> None:
    container = (
        DockerContainer("alpine:3.22")
        .with_command("sleep 300")
        .with_volume_mapping(chaos_run.path, "/library", "ro")
    )
    with container:
        scan = "cd /library && find -L . -type f -exec sha256sum {} +"
        exit_code, output = container.exec(["sh", "-c", scan])
    assert exit_code == 0, output.decode()

    files = [line.split("  ./", 1) for line in output.decode().splitlines()]
    observed = ObservedState.model_validate(
        {
            "schema_version": 6,
            "consumer": {"name": "my-scanner"},
            "run_id": str(chaos_run.run_id),
            "observed_at": datetime.now(UTC),
            "assets": [
                {"observed_ref": path, "current_path": path, "content_hash": f"sha256:{digest}"}
                for digest, path in files
            ],
        }
    )
    report = chaos_run.compare(observed)
    assert report.ok, report.findings
```

Like the Python API example, this reports every file as an asset. It suits scenarios
without sidecars, deleted files or line breaks in file names. Report paths relative to the
mount point, as here, because the expected state uses library-relative paths.

The container engine must share the filesystem with the test, so a remote Docker host
does not work. If SELinux denies the container access to the files, use `"ro,z"` as the
mode.
