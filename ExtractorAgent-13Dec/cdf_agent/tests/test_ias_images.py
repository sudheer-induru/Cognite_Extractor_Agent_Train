import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from ias import images as ias_images  # noqa: E402

IMAGES = Path(__file__).resolve().parents[3] / "ep-sdp-cdf-ias-images-main"
ORIGIN = "git@github.com:cognitedata/ep-sdp-cdf-ias-images-main.git"


def git(path, *args):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)


@pytest.fixture
def images_repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "remote", "add", "origin", ORIGIN)
    (tmp_path / "README.md").write_text("x\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def test_settings_read_the_images_repo_name():
    settings = ias_images.load_settings()
    assert settings["images_repo"] == "cognitedata/ep-sdp-cdf-ias-images-main"
    assert settings["config_repo"] == "cognitedata/ep-sdp-cdf-ias-extractors-main"


def test_settings_reject_a_repo_without_an_owner(tmp_path):
    path = tmp_path / "ias.yaml"
    path.write_text("images:\n  repo: just-a-name\n")
    with pytest.raises(ValueError, match="owner/name"):
        ias_images.load_settings(path)


def test_component_name_normalises_words():
    assert ias_images.component_name("MySQL Orders") == "mysql-orders-extractor"
    assert ias_images.component_name("mysql-orders-extractor") == "mysql-orders-extractor"
    assert ias_images.package_name("mysql-orders-extractor") == "mysql_orders_extractor"


def test_plan_defers_config_and_branches_from_main(images_repo):
    planned = ias_images.plan_component(images_repo, "mysql orders", "Read orders into RAW")
    assert planned["status"] == "new"
    assert planned["action"] == "write"
    assert planned["config_pr"]["status"] == "deferred"
    assert planned["config_pr"]["repository"] == "cognitedata/ep-sdp-cdf-ias-extractors-main"
    assert planned["repository"] == ias_images.load_settings()["images_repo"]
    assert ias_images._branch(images_repo) == "feat/mysql-orders-extractor"


def test_scaffold_writes_the_image_and_stops_on_a_second_copy(images_repo):
    ias_images.plan_component(images_repo, "mysql-orders", "Read orders into RAW")
    wrote = ias_images.scaffold_component(images_repo, "mysql-orders", "Read orders into RAW")
    package = images_repo / "mysql-orders-extractor" / "mysql_orders_extractor" / "extractor.py"
    assert package.is_file()
    assert "raise NotImplementedError" in package.read_text()
    assert (images_repo / ".github/workflows/mysql-orders-extractor-image-build.yml").is_file()
    assert any(path.endswith("run_wrapper.py") for path in wrote["wrote"])
    again = ias_images.scaffold_component(images_repo, "mysql-orders", "Read orders into RAW")
    assert again["wrote"] == []


def test_pull_request_refuses_an_unimplemented_source_read(images_repo):
    ias_images.plan_component(images_repo, "mysql-orders", "Read orders into RAW")
    ias_images.scaffold_component(images_repo, "mysql-orders", "Read orders into RAW")
    with pytest.raises(ValueError, match="NotImplementedError"):
        ias_images.commit_and_pull_request(images_repo, "mysql-orders", "Read orders into RAW", dry_run=True)


def test_dry_run_commits_on_the_feature_branch_without_pushing(images_repo):
    ias_images.plan_component(images_repo, "mysql-orders", "Read orders into RAW")
    ias_images.scaffold_component(images_repo, "mysql-orders", "Read orders into RAW")
    source = images_repo / "mysql-orders-extractor" / "mysql_orders_extractor" / "extractor.py"
    source.write_text(source.read_text().replace("raise NotImplementedError", "return []  # implemented"))
    result = ias_images.commit_and_pull_request(
        images_repo, "mysql-orders", "Read orders into RAW", dry_run=True
    )
    assert result["pushed"] is False
    assert result["config_pr"] == "deferred"
    assert ias_images._git(images_repo, "status", "--porcelain").stdout.strip() == ""
    subject = ias_images._git(images_repo, "log", "-1", "--format=%s").stdout.strip()
    assert subject == "Add mysql-orders-extractor."


def test_register_is_idempotent_against_the_images_repo(tmp_path):
    if not (IMAGES / ".github/workflows/release.yml").is_file():
        pytest.skip("ep-sdp-cdf-ias-images-main is not next to this project")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "remote", "add", "origin", ORIGIN)
    for relative in (
        "README.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/workflows/release.yml",
        ".github/workflows/python-tests.yml",
        "docs/branching-and-release.md",
    ):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(IMAGES / relative, target)
    ias_images.register_component(tmp_path, "sample", "Sample source into RAW")
    ias_images.register_component(tmp_path, "sample", "Sample source into RAW")
    ias_images.register_component(tmp_path, "other", "Other source into RAW")

    release = (tmp_path / ".github/workflows/release.yml").read_text()
    tests = (tmp_path / ".github/workflows/python-tests.yml").read_text()
    readme = (tmp_path / "README.md").read_text()
    assert release.count("\n            sample-extractor\n") == 1
    assert release.count("\n            other-extractor\n") == 1
    assert release.count('"$SAMPLE_EXTRACTOR"') == 1
    assert release.count('"$OTHER_EXTRACTOR"') == 1
    assert 'needs[\'sample-extractor\'].result' in release
    assert tests.count('"sample-extractor/**"') == 2
    assert "\n  sample-extractor:\n" in tests
    assert "\n  other-extractor:\n" in tests
    assert readme.count("[`sample-extractor`](sample-extractor/)") == 1
    assert "<!-- BEGIN COMPONENT VERSIONS -->" in readme
    versions = readme.split("<!-- BEGIN COMPONENT VERSIONS -->")[1].split("<!-- END COMPONENT VERSIONS -->")[0]
    assert "sample-extractor" not in versions



def test_compare_link_opens_the_pull_request_prefilled():
    link = ias_images.compare_url(
        "cognitedata/ep-sdp-cdf-ias-images-main", "feat/mysql-orders-extractor",
        "Add mysql-orders-extractor", "## What this changes\n\nAdds it.",
    )
    assert link.startswith(
        "https://github.com/cognitedata/ep-sdp-cdf-ias-images-main/compare/main...feat/mysql-orders-extractor?"
    )
    assert "expand=1" in link
    assert "title=Add+mysql-orders-extractor" in link
    assert "body=%23%23+What+this+changes" in link
    assert "body=" not in ias_images.compare_url("o/r", "feat/x", "t")
