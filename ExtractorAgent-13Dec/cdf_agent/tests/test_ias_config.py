import subprocess
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))
from ias import config as ias_config  # noqa: E402
from ias.master import plan as master_plan  # noqa: E402

ORIGIN = "git@github.com:cognitedata/ep-sdp-cdf-ias-extractors-main.git"
CUSTOMER = Path(__file__).resolve().parent / "fixtures" / "ias-customer.yaml"


def git(path, *args):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)


def files(root):
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and ".git" not in path.parts
    )


@pytest.fixture
def config_repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "remote", "add", "origin", ORIGIN)
    (tmp_path / "DEV").mkdir()
    (tmp_path / "DEV" / "extractors.csv").write_text(
        ias_config.CSV_HEADER + "\nonepulse-extractor;d;MDM;main;onepulse denmark dev;0 */2 * * *;DENMARK;HQ;data-platform-europe-dev;active\n"
    )
    (tmp_path / "PROD").mkdir()
    (tmp_path / "PROD" / "keep.txt").write_text("production stays\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def customer_without(tmp_path, field):
    data = yaml.safe_load(CUSTOMER.read_text())
    del data["config"]["deployment"][field]
    path = tmp_path / "customer.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


def test_customer_file_loads_the_dev_deployment():
    settings = ias_config.load_config_settings(CUSTOMER)
    assert settings["config_repo"] == "cognitedata/ep-sdp-cdf-ias-extractors-main"
    assert settings["environment"] == "DEV"
    assert settings["component"] == "mysql-orders-extractor"
    assert settings["deployment"]["cognite_project"] == "data-platform-europe-dev"
    assert settings["deployment"]["tables"] == ["orders"]


def test_missing_deployment_field_fails_before_any_write(config_repo, tmp_path_factory):
    before = files(config_repo)
    path = customer_without(tmp_path_factory.mktemp("customer"), "frequency")
    with pytest.raises(ValueError, match="frequency"):
        ias_config.scaffold_config(config_repo, ias_config.load_config_settings(path))
    assert files(config_repo) == before
    assert (config_repo / "PROD" / "keep.txt").read_text() == "production stays\n"


def test_environment_other_than_dev_is_rejected(tmp_path):
    data = yaml.safe_load(CUSTOMER.read_text())
    data["config"]["environment"] = "PROD"
    path = tmp_path / "customer.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="DEV"):
        ias_config.load_config_settings(path)


def test_scaffold_writes_dev_files_once_and_leaves_prod(config_repo):
    settings = ias_config.load_config_settings(CUSTOMER)
    first = ias_config.scaffold_config(config_repo, settings)
    component = settings["component"]
    template = config_repo / "DEV" / "templates" / component / "generic.j2"
    env = config_repo / "DEV" / "env" / component / "HQ_DENMARK_ORDERS_main_d.env"
    csv = (config_repo / "DEV" / "extractors.csv").read_text()
    assert template.is_file()
    assert "base-url" in template.read_text()
    assert "!keyvault" in template.read_text()
    assert "extraction-pipeline" in template.read_text()
    assert env.is_file()
    assert "mysql-orders-password" in env.read_text()
    assert csv.count(f"{component};") == 1
    assert "DEV/extractors.csv" in first["wrote"]
    second = ias_config.scaffold_config(config_repo, settings)
    assert second["wrote"] == []
    assert (config_repo / "DEV" / "extractors.csv").read_text().count(f"{component};") == 1
    assert (config_repo / "PROD" / "keep.txt").read_text() == "production stays\n"
    assert files(config_repo / "PROD") == ["keep.txt"]


def test_origin_must_match_config_repo(config_repo):
    git(config_repo, "remote", "set-url", "origin", "git@github.com:cognitedata/ep-sdp-cdf-ias-images-main.git")
    with pytest.raises(ValueError, match="origin"):
        ias_config.scaffold_config(config_repo, ias_config.load_config_settings(CUSTOMER))
    assert not (config_repo / "DEV" / "templates").exists()


def test_dry_run_commits_on_the_config_branch_without_pushing(config_repo):
    settings = ias_config.load_config_settings(CUSTOMER)
    ias_config.scaffold_config(config_repo, settings)
    result = ias_config.commit_and_pull_request(config_repo, dry_run=True, settings=settings)
    assert result["pushed"] is False
    assert result["branch"] == "feat/mysql-orders-extractor-config"
    assert result["environment"] == "DEV"
    branch = subprocess.run(
        ["git", "-C", str(config_repo), "rev-parse", "--abbrev-ref", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    assert branch == "feat/mysql-orders-extractor-config"
    status = subprocess.run(
        ["git", "-C", str(config_repo), "status", "--porcelain"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    assert status == ""
    names = subprocess.run(
        ["git", "-C", str(config_repo), "diff", "--name-only", "main...HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout
    assert "PROD/" not in names
    assert "DEV/extractors.csv" in names
    upstream = subprocess.run(
        ["git", "-C", str(config_repo), "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
        capture_output=True, text=True,
    )
    assert upstream.returncode != 0


def test_open_refuses_a_dirty_prod_tree(config_repo):
    settings = ias_config.load_config_settings(CUSTOMER)
    ias_config.scaffold_config(config_repo, settings)
    (config_repo / "PROD" / "keep.txt").write_text("changed\n")
    with pytest.raises(ValueError, match="PROD"):
        ias_config.commit_and_pull_request(config_repo, dry_run=True, settings=settings)


def test_master_plan_runs_images_before_config(tmp_path):
    data = yaml.safe_load(CUSTOMER.read_text())
    data["images"]["checkout"] = "/tmp/images-clone"
    data["config"]["checkout"] = "/tmp/config-clone"
    path = tmp_path / "customer.yaml"
    path.write_text(yaml.safe_dump(data))
    plan = master_plan(path)
    assert plan["component"] == "mysql-orders-extractor"
    assert [step["agent"] for step in plan["steps"]] == ["images", "config"]
    assert plan["steps"][0]["remote"] == "cognitedata/ep-sdp-cdf-ias-images-main"
    assert plan["steps"][1]["remote"] == "cognitedata/ep-sdp-cdf-ias-extractors-main"


def test_master_plan_requires_both_checkouts(tmp_path):
    data = yaml.safe_load(CUSTOMER.read_text())
    data["images"]["checkout"] = None
    path = tmp_path / "customer.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="images.checkout"):
        master_plan(path)
