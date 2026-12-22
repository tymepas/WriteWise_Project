"""The Stage 0 regression cases are frozen by their digest, and the frozen sets they read in place are the registered ones.

stage0_regression_cases.json is development data: written by the development agent with the current behaviour in
view. It is never independent or held-out evidence. To change a case, raise the version in the file and pin the
new digest here, so that a change of the cases is never mistaken for a change of the application.
"""
import hashlib
import json
from pathlib import Path

import stage0_support as s0

# Named evidence files copied from the Companion repository; see evidence/README.md. Registered paths that start with
# docs/ or evaluation/ are read from that folder, the others from this repository.
REPO = Path(__file__).resolve().parents[2]
EVIDENCE = Path(__file__).resolve().parent / "evidence"


def registered(file: str) -> Path:
    return (EVIDENCE if file.startswith(("docs/", "evaluation/")) else REPO) / file


VERSION = "1.0.0"
DIGEST = "a42c4f793ae95a605063f0feff88b915fa952fea4f5cb72081b529fae6c1664d"


def test_stage0_cases_are_the_pinned_version():
    cases = s0.load_cases()
    assert (cases["dataset"], cases["version"], cases["split"], cases["synthetic"]) == ("stage0-regression", VERSION, "development-regression", True)
    assert s0.cases_digest() == DIGEST


POLICY_VERSION = "1.0.0"
POLICY_DIGEST = "11a7582b2724ad29aa1503659e10717473f54ee44354023af2dd5efd1fe3d94c"


def test_stage0_policy_cases_are_the_pinned_version():
    """The owner's decisions of 20 Dec 2026 are kept in a file of their own, so that the first file keeps its digest."""
    cases = s0.load_cases(s0.POLICY_FILE)
    assert (cases["dataset"], cases["version"], cases["split"], cases["synthetic"]) == ("stage0-policy-decisions", POLICY_VERSION, "development-regression", True)
    assert s0.cases_digest(s0.POLICY_FILE) == POLICY_DIGEST
    ids = [case["id"] for section in cases["sections"].values() for case in section["cases"]]
    first = {case["id"] for section in s0.load_cases()["sections"].values() for case in section["cases"]}
    assert len(ids) == len(set(ids)) == 27 and not set(ids) & first


def test_stage0_cases_have_unique_ids_and_say_what_is_known_about_each():
    sections = s0.load_cases()["sections"]
    ids = [case["id"] for section in sections.values() for case in section["cases"]]
    assert len(ids) == len(set(ids)) == 317
    assert {name: len(section["cases"]) for name, section in sections.items()} == {
        "p5_20": 48, "p5_02": 38, "p5_18": 15, "p5_07_p5_04": 73, "hard_misses": 16, "hard_miss_coverage": 20, "p5_21": 24,
        "name_policy": 5, "p5_22": 28, "historical_cleanup_offers": 50}
    for name, section in sections.items():
        for case in section["cases"]:
            assert name == "historical_cleanup_offers" or "known_failure" in case or "checks" in case, case["id"]


def test_stage0_cases_are_not_a_registered_evaluation_dataset():
    """Kept out of the registry on purpose: the registered sets, their versions and their digests stay as they were."""
    index = json.loads((EVIDENCE / "evaluation" / "datasets" / "index.json").read_text(encoding="utf-8"))
    assert [entry["name"] for entry in index["datasets"]] == [
        "conversation-dev", "writing-dev", "cleanup-dev", "conversation-live-candidates", "phase4-heldout", "phase4-review", "phase4c-cleanup"]


def test_the_frozen_sets_read_in_place_have_their_registered_digests():
    """The hard misses and the 50 offers are read from frozen files. The registry records the SHA-256 of their content in
    a canonical form (evaluation/common.py, digest), the same form as the digest of the Stage 0 cases."""
    index = {entry["name"]: entry for entry in json.loads((EVIDENCE / "evaluation" / "datasets" / "index.json").read_text(encoding="utf-8"))["datasets"]}
    for name in ("phase4-review", "phase4c-cleanup", "cleanup-dev"):
        content = json.loads(registered(index[name]["file"]).read_text(encoding="utf-8"))
        canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() == index[name]["sha256"], name
