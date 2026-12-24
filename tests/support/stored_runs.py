"""Build run directories whose stored scenario today's validation may refuse."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from chaos_librarian.contract.replay_bundle import compute_plan_only_run_id


def replace_stored_scenario(run_dir: Path, old: str, new: str) -> None:
    """Edit the stored scenario and record a matching run id.

    The result is what an older version, whose validation accepted the edited
    scenario, would have written. It passes the tamper check.
    """
    bundle_path = run_dir / "replay.json"
    bundle = json.loads(bundle_path.read_text())
    assert bundle["scenario"].count(old) == 1
    text = bundle["scenario"].replace(old, new)
    (run_dir / "scenario.yaml").write_text(text)

    digest = hashlib.sha256(text.encode()).hexdigest()
    bundle["scenario"] = text
    bundle["run_id"] = str(compute_plan_only_run_id(digest, bundle["resolved_seed"]))
    bundle_path.write_text(json.dumps(bundle))
