import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from toolkit import ontology, repo  # noqa: E402

CUSTOMER = ontology.load(Path(__file__).parent.parent / "ontology" / "customer-x.yaml")
PIPELINE = "extraction_pipelines/{}.ExtractionPipeline.yaml"


def git(path, *args):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)


@pytest.fixture
def repo_dir(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "remote", "add", "origin", "git@example.com:customer-x/cdf-toolkit.git")
    (tmp_path / "README.md").write_text("x")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "init")
    git(tmp_path, "checkout", "-q", "-b", "feature/x")
    return tmp_path


def test_check_repo_accepts_clean_working_branch(repo_dir):
    assert repo.check_repo(repo_dir, CUSTOMER)["branch"] == "feature/x"


def test_check_repo_rejects_wrong_remote(repo_dir):
    git(repo_dir, "remote", "set-url", "origin", "git@example.com:other/repo.git")
    with pytest.raises(ValueError, match="does not match"):
        repo.check_repo(repo_dir, CUSTOMER)


def test_check_repo_rejects_protected_branch(repo_dir):
    git(repo_dir, "checkout", "-q", "main")
    with pytest.raises(ValueError, match="protected"):
        repo.check_repo(repo_dir, CUSTOMER)


def test_check_repo_rejects_dirty_tree(repo_dir):
    (repo_dir / "new.txt").write_text("x")
    with pytest.raises(ValueError, match="uncommitted"):
        repo.check_repo(repo_dir, CUSTOMER)


def test_check_repo_rejects_missing_dir(tmp_path):
    with pytest.raises(ValueError, match="not a directory"):
        repo.check_repo(tmp_path / "nope", CUSTOMER)


def test_find_existing_none(repo_dir):
    assert repo.find_existing(repo_dir, "sap_plant1", CUSTOMER)["status"] == "none"


def test_find_existing_exact(repo_dir):
    module = repo_dir / "modules/sourcesystem/sap_plant1"
    (module / "extraction_pipelines").mkdir(parents=True)
    (module / "module.toml").write_text("[module]\n")
    found = repo.find_existing(repo_dir, "sap_plant1", CUSTOMER)
    assert found["status"] == "exact"
    assert found["module"] == "modules/sourcesystem/sap_plant1"


def test_find_existing_partial_from_code_only(repo_dir):
    (repo_dir / "extractors/sap_plant1").mkdir(parents=True)
    found = repo.find_existing(repo_dir, "sap_plant1", CUSTOMER)
    assert found["status"] == "partial"
    assert found["extractor_code"] == "extractors/sap_plant1"


def test_ignore_untracked_files_when_customer_allows_it(repo_dir):
    customer = {**CUSTOMER, "toolkit": {**CUSTOMER["toolkit"], "ignore_untracked": True}}
    (repo_dir / "scratch.txt").write_text("x")
    assert repo.check_repo(repo_dir, customer)["branch"] == "feature/x"


def test_allow_dirty_accepts_tracked_edits(repo_dir):
    customer = {**CUSTOMER, "toolkit": {**CUSTOMER["toolkit"], "allow_dirty": True}}
    (repo_dir / "README.md").write_text("changed")
    assert repo.check_repo(repo_dir, customer)["branch"] == "feature/x"


def test_tracked_edits_still_fail_when_untracked_are_ignored(repo_dir):
    customer = {**CUSTOMER, "toolkit": {**CUSTOMER["toolkit"], "ignore_untracked": True}}
    readme = repo_dir / "README.md"
    readme.write_text("changed")
    with pytest.raises(ValueError, match="uncommitted"):
        repo.check_repo(repo_dir, customer)


def test_find_existing_datapoints_function_in_this_repo():
    workspace = Path(__file__).resolve().parents[3]
    customer = ontology.load(Path(__file__).resolve().parents[1] / "ontology" / "ice-cream.yaml")
    found = repo.find_existing(
        workspace,
        "ice_cream_factory_api",
        customer,
        external_id="icapi_datapoints_extractor",
    )
    assert found["status"] == "exact"
    assert found["module_exists"] is True
    assert found["function_dir"].endswith("functions/icapi_datapoints_extractor")
    assert found["function_yaml"].endswith("functions/functions.Function.yaml")


def test_find_existing_new_function_extends_ice_cream_module():
    workspace = Path(__file__).resolve().parents[3]
    customer = ontology.load(Path(__file__).resolve().parents[1] / "ontology" / "ice-cream.yaml")
    found = repo.find_existing(
        workspace,
        "weather_api",
        customer,
        external_id="weather_readings",
        module="ice_cream_api",
    )
    assert found["status"] == "none"
    assert found["module_exists"] is True
    assert found["function_dir"] is None


def test_find_existing_custom_extractor_package(tmp_path):
    customer = ontology.load(Path(__file__).resolve().parents[1] / "ontology" / "ice-cream.yaml")
    (tmp_path / "extractors" / "mysql_plant").mkdir(parents=True)
    found = repo.find_existing(tmp_path, "mysql_plant", customer, external_id="mysql_orders")
    assert found["status"] == "exact"
    assert found["extractor_code"] == "extractors/mysql_plant"


def test_find_existing_partial_from_other_module_reading_source(repo_dir):
    other = repo_dir / "modules/legacy/sap_old"
    (other / "extraction_pipelines").mkdir(parents=True)
    (other / PIPELINE.format("ep_sap")).write_text("externalId: ep\nsource: sap_plant1\n")
    found = repo.find_existing(repo_dir, "sap_plant1", CUSTOMER)
    assert found["status"] == "partial"
    assert found["other_modules_for_source"] == ["modules/legacy/sap_old"]
