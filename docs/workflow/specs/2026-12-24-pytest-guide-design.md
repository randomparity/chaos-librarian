# Pytest plugin guide (issue #283)

## Problem

The `chaos_librarian.testing` plugin ([ADR 0020](../../adr/0020-opt-in-pytest-plugin.md))
has no user guide, and nothing shows how to test a scanner that ships as a container
image. The scope is frozen in the
[WORK:SCOPE comment](https://github.com/randomparity/chaos-librarian/issues/283#issuecomment-8038011347).

## Scope

Add `docs/user/pytest.md` and link it from `docs/README.md`, `README.md` and
`docs/user/python-api.md`. The guide links to the Python API page instead of repeating
its scanner example, error table or trusted-input rule. The container recipe uses
Testcontainers, which the reader installs; this project gains no dependency. No plugin,
schema or CLI change. This is a clean extension: no ownership transition.

### Failure model

- **Actors and deployments:** developers and CI jobs that test their own scanner with
  pytest 8 or 9, and a container engine on the same machine.
- **Invariants and assets:** each example works as printed; the scanner container cannot
  write to the library.
- **Accepted failure classes:** a remote container host does not work, because the mount
  needs a shared filesystem, and the guide says so. An engine that enforces SELinux
  denies the plain `ro` mount; the guide names the `ro,z` mode for that. The recipe can
  break with a later Testcontainers release: CI does not run it, because that would add a
  dependency.
- **Covered elsewhere:** plugin behavior (`tests/testing/`); trusted input (Python API
  guide).

## Success

1. The guide covers installing the `testing` extra, enabling the plugin, the marker and
   fixture, sharing a library, cleanup and errors.
2. It tells users to keep a pytest ini file beside the top-level `conftest.py`, and what
   fails without one.
3. The recipe mounts a materialized library read-only and compares what the container saw.
4. The three pages in Scope link to the guide.
5. The guide's code and commands have been run as printed in a separate consumer project.

## Validation

- **Guide exists and is in the index.** Mode: focused-test.
  `test_docs_index_links_to_user_developer_and_contract_guides`; red: the file is missing.
- **README and Python API page link to the guide.** Mode: focused-test.
  `test_pytest_guide_is_linked_and_current`; red: the link is missing.
- **The recipe uses the current observed-state version.** Mode: focused-test. Same test;
  red: the guide is missing.
- Green command for all three: `uv run pytest tests/docs --no-cov`.
- **Guide text and examples.** Mode: task-test-not-applicable. The text has no executable
  reader in this repository, and running the recipe needs Docker and a new dependency.
  The examples are run by hand in a consumer project, and the PR says what ran.
