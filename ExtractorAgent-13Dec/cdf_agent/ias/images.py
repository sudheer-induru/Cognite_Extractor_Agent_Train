"""File layout, image workflow, and release wiring for one extractor image.

ias/image_agent.py calls these functions. They do not open the configuration pull request.
"""
import logging
import re
import subprocess
from pathlib import Path
from urllib.parse import urlencode

import yaml

CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1"
SETUP_PYTHON = "actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0"

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "ontology" / "ice-cream.yaml"
TEMPLATES = ROOT / "skills" / "add-ias-image-extractor" / "templates"
COMPONENT_NAME = re.compile(r"^[a-z][a-z0-9-]*-extractor$")
log = logging.getLogger("cdf_agent")


def load_settings(path=None):
    """Read images.repo, images.checkout, and config.repo from the customer file."""
    path = Path(path or DEFAULT_CONFIG)
    if not path.is_file():
        raise ValueError(f"repository config {path} does not exist")
    data = yaml.safe_load(path.read_text()) or {}
    images = data.get("images") or {}
    config = data.get("config") or {}
    repo = str(images.get("repo") or "").strip()
    if repo.count("/") != 1 or not all(repo.split("/")):
        raise ValueError(f"{path} images.repo must be owner/name, not {repo!r}")
    checkout = images.get("checkout") or None
    config_repo = str(config.get("repo") or "").strip() or None
    if config_repo and (config_repo.count("/") != 1 or not all(config_repo.split("/"))):
        raise ValueError(f"{path} config.repo must be owner/name, not {config_repo!r}")
    return {
        "images_repo": repo,
        "images_name": repo.split("/", 1)[1],
        "checkout": str(checkout) if checkout else None,
        "config_repo": config_repo,
        "path": str(path),
    }


def _remote_slug(remote):
    text = remote.strip()
    if text.endswith(".git"):
        text = text[:-4]
    if "://" in text:
        text = text.split("://", 1)[1]
        text = text.split("/", 1)[1] if "/" in text else text
    elif ":" in text:
        text = text.split(":", 1)[1]
    return text.strip("/")


def component_name(name):
    """Directory name: lowercase words, always ending in -extractor."""
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if slug.endswith("-extractor"):
        slug = slug[: -len("-extractor")].strip("-")
    if not slug or not slug[0].isalpha():
        raise ValueError(f"component name {name!r} must start with a letter")
    full = f"{slug}-extractor"
    if not COMPONENT_NAME.fullmatch(full):
        raise ValueError(f"component name {full!r} is not a valid image directory")
    return full


def package_name(component):
    return component.replace("-", "_")


def _summary(summary):
    text = " ".join((summary or "Custom extractor into CDF RAW").split())
    text = text.replace("|", "/")
    return text[:180]


def _git(repo, *args, check=True):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and out.returncode != 0:
        raise ValueError(f"git {' '.join(args)} failed in {repo}: {out.stderr.strip()}")
    return out


def assert_images_repo(repo, repos=None):
    """Refuse a checkout whose origin is not images.repo from the config file."""
    repos = repos or load_settings()
    repo = Path(repo)
    if not repo.is_dir():
        raise ValueError(f"images repo {repo} is not a directory")
    _git(repo, "rev-parse", "--is-inside-work-tree")
    remote = _git(repo, "remote", "get-url", "origin").stdout.strip()
    if _remote_slug(remote).lower() != repos["images_repo"].lower():
        raise ValueError(
            f"origin {remote!r} is not {repos['images_repo']}. "
            "Set images.repo in the customer file to the repository that should receive the pull request."
        )
    return repo


def _clean(repo):
    if _git(repo, "status", "--porcelain").stdout.strip():
        raise ValueError("images repo has uncommitted changes; commit or stash them before starting")


def _branch(repo):
    return _git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()


def component_status(repo, component):
    exists = (Path(repo) / component).is_dir()
    branch = _branch(repo)
    if exists and branch == f"feat/{component}":
        return "in_progress"
    if exists:
        return "exact"
    return "new"


def ensure_feature_branch(repo, component, repos=None):
    """Branch feat/<component> from a clean main. Stay on it when the work is already started."""
    repo = assert_images_repo(repo, repos)
    _clean(repo)
    branch = f"feat/{component}"
    current = _branch(repo)
    if current == branch:
        return branch
    if current != "main":
        raise ValueError(
            f"images repo is on {current!r}; check out main with a clean tree before adding {component}"
        )
    if _git(repo, "rev-parse", "--verify", "--quiet", branch, check=False).returncode == 0:
        log.info("  git   checking out existing branch %s", branch)
        _git(repo, "checkout", branch)
    else:
        log.info("  git   creating branch %s from main", branch)
        _git(repo, "checkout", "-b", branch)
    return branch


def plan_component(repo, name, summary, repos=None):
    """Where the new image goes, and that configuration is not part of this pull request."""
    repos = repos or load_settings()
    repo = assert_images_repo(repo, repos)
    component = component_name(name)
    status = component_status(repo, component)
    package = package_name(component)
    config_repo = repos["config_repo"]
    planned = {
        "repository": repos["images_repo"],
        "component": component,
        "package": package,
        "branch": f"feat/{component}",
        "status": status,
        "summary": _summary(summary),
        "image": component,
        "directory": component,
        "workflow": f".github/workflows/{component}-image-build.yml",
        "source_read": f"{component}/{package}/extractor.py",
        "pattern_skill": "add-ias-image-extractor",
        "config_pr": {
            "status": "deferred",
            "repository": config_repo,
            "note": (
                f"Configuration repository is {config_repo}. This run does not open that pull request."
                if config_repo
                else "No config.repo is set in the customer file. "
                "This run opens one pull request, for the image."
            ),
        },
    }
    if status == "exact":
        planned["action"] = "stop"
        return planned
    if status == "new":
        ensure_feature_branch(repo, component, repos)
    planned["action"] = "write"
    return planned


def _runtime(component):
    wrapper = (TEMPLATES / "run_wrapper.py").read_text()
    return wrapper.replace("__COMPONENT__", component), (TEMPLATES / "app_metrics.py").read_text()


def _dockerfile(component, package):
    return f"""FROM python:3.13-slim-trixie

RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

WORKDIR /home/app

RUN groupadd -g 1234 app && \\
    useradd -m -u 1234 -g app app

RUN pip install --no-cache-dir uv==0.13.12

COPY --chown=app --chmod=0444 pyproject.toml pyproject.toml
COPY --chown=app --chmod=0444 README.md README.md
COPY --chown=app --chmod=0444 {package}/_version.py {package}/_version.py
RUN uv sync
RUN chown -R app:app /home/app/.venv
COPY --chown=app --chmod=0444 app_metrics.py app_metrics.py
COPY --chown=app --chmod=0444 run_wrapper.py run_wrapper.py
COPY --chown=app --chmod=0555 {package} {package}
RUN chmod 0555 /home/app/{package}
COPY --chown=app --chmod=0555 {component}.sh {component}.sh
ENV EXTRACTOR_PROGRAM=/home/app/{component}.sh

RUN mkdir -p -m 0700 /home/app/configs && chown app:app /home/app/configs && \\
    mkdir -p -m 0700 /home/app/states && chown app:app /home/app/states && \\
    mkdir -p -m 0755 /home/app/.cache && chown app:app /home/app/.cache

USER app

CMD [ "uv", "run", "python", "/home/app/run_wrapper.py" ]
"""


def _pyproject(component, package, summary):
    return f"""[project]
name = "{package}"
dynamic = ["version"]
description = "{summary}"
authors = [{{ name = "Surface Data Platform" }}]
requires-python = ">=3.13"
readme = "README.md"

dependencies = [
    "cognite-extractor-utils>=7.11.4,<8.0",
    "cognite-sdk>=7.91.1,<8.0",
    "azure-identity>=1.15.0",
    "azure-keyvault-secrets>=4.7.0",
    "azure-monitor-opentelemetry>=1.8.5",
    "azure-storage-file>=2.1.0",
    "pyyaml>=6.0",
    "requests>=2.32.0",
]

[dependency-groups]
dev = [
    "pytest>=8.0",
    "mypy>=1.19.1",
    "ruff>=0.15.2",
    "pre-commit>=4.5.1",
]

[project.scripts]
{package} = "{package}.__main__:main"

[tool.ruff]
target-version = "py313"
line-length = 120

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "W", "B"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101"]

[tool.mypy]
check_untyped_defs = true
disallow_untyped_defs = true
ignore_missing_imports = true
exclude = ["tests/*"]

[tool.hatch.version]
path = "{package}/_version.py"

[tool.hatch.build.targets.wheel]
packages = ["{package}"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
"""


def _readme(component, summary):
    title = component.removesuffix("-extractor").replace("-", " ").title()
    return f"""# {title} extractor

{summary}

Built on `cognite-extractor-utils`, packaged as the `{component}` image. The process
runs outside CDF, downloads the remote config the extraction pipeline stores, and
upserts rows into RAW.

This README describes how a run behaves for any deployment. Schedules, CDF projects,
sites, and secret values are not in this repository. They are a separate change in the
configuration repository.

## How a run works

1. The wrapper loads YAML and resolves `!keyvault` secrets, or `${{ENV}}` when those are set locally.
2. For each enabled table, `read_rows` reads the source from the last watermark in the state store.
3. Rows are upserted into the RAW database and table on that table's destination. The RAW key is the source primary key.
4. The run reports one terminal extraction-pipeline status.

## Config keys

| Key | Role |
|---|---|
| `extractor.source.base-url` | Source base URL. No secret belongs in this field. |
| `extractor.source.username` | Source user. The secret is a `!keyvault` reference in the deployed config. |
| `extractor.tables[].id` | Logical table name. |
| `extractor.tables[].destination` | RAW database and table for that source table. |
| `cognite.extraction-pipeline.external-id` | Pipeline that receives the run status and holds the remote config. |

## Tests

From this directory:

```bash
uv sync && uv run pytest
```

The suite fakes the source and the upload queue. It does not call CDF.
"""


def _package_sources(component, package, summary):
    title = summary.replace('"', "'")
    init = 'from ._version import __version__\n\n__all__ = ["__version__"]\n'
    version = '# Overwritten at build time from the release tag by .github/actions/stamp-version.\n__version__ = "0.0.0-dev"\n'
    config = f'''"""Configuration for the {component} image."""

from __future__ import annotations

from dataclasses import dataclass, field

from cognite.extractorutils.configtools import BaseConfig, RawDestinationConfig, StateStoreConfig
from cognite.extractorutils.exceptions import InvalidConfigError


@dataclass
class SourceConfig:
    """Source connection. Secret values arrive as !keyvault in the deployed YAML."""

    base_url: str
    username: str = ""
    password: str = ""

    def __post_init__(self) -> None:
        self.base_url = (self.base_url or "").strip().rstrip("/")
        if not self.base_url:
            raise InvalidConfigError("extractor.source.base-url is empty")


@dataclass
class TableConfig:
    """One RAW destination this run writes."""

    id: str
    destination: RawDestinationConfig
    enabled: bool = True

    def __post_init__(self) -> None:
        self.id = (self.id or "").strip()
        if not self.id:
            raise InvalidConfigError("extractor.tables[].id is empty")


@dataclass
class ExtractorConfig:
    """Tables and state for one run."""

    source: SourceConfig
    tables: list[TableConfig] = field(default_factory=list)
    state_store: StateStoreConfig = field(default_factory=StateStoreConfig)

    def __post_init__(self) -> None:
        enabled = [table for table in self.tables if table.enabled]
        if not enabled:
            raise InvalidConfigError("extractor.tables has no enabled table")


@dataclass
class Config(BaseConfig):
    """Root config. Cognite project and pipeline id come from the base config."""

    extractor: ExtractorConfig

    def __post_init__(self) -> None:
        pipeline = getattr(self.cognite, "extraction_pipeline", None)
        if pipeline is None or not getattr(pipeline, "external_id", None):
            raise InvalidConfigError("cognite.extraction-pipeline.external-id is required")
'''
    extractor = f'''"""{title}"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from cognite.client import CogniteClient
from cognite.client.data_classes import Row
from cognite.extractorutils.statestore import AbstractStateStore
from cognite.extractorutils.threading import CancellationToken
from cognite.extractorutils.uploader import RawUploadQueue

from {package}.config import Config, TableConfig

logger = logging.getLogger(__name__)
BATCH_SIZE = 1000


def row_key(row: dict[str, Any]) -> str:
    """RAW key from the source primary key. `id` wins, then `ID`."""
    key = row.get("id", row.get("ID"))
    if key is None or str(key).strip() == "":
        raise ValueError("row has no source primary key")
    return str(key)


def read_rows(
    config: Config,
    table: TableConfig,
    states: AbstractStateStore,
) -> Iterable[dict[str, Any]]:
    """Read one source table.

    Replace this with the source call. Keep the watermark in `states` and yield plain
    dicts. Do not open a CDF client here.
    """
    raise NotImplementedError(f"read {{table.id}} from the source")


def run_extractor(
    cognite: CogniteClient,
    states: AbstractStateStore,
    config: Config,
    stop_event: CancellationToken,
) -> None:
    """Upsert every enabled table. A rerun of the same keys leaves the same RAW rows."""
    counts = {{"read": 0, "written": 0, "rejected": 0}}
    with RawUploadQueue(cognite, max_queue_size=BATCH_SIZE) as queue:
        for table in config.extractor.tables:
            if not table.enabled:
                continue
            if stop_event.is_set():
                break
            for row in read_rows(config, table, states):
                counts["read"] += 1
                try:
                    key = row_key(row)
                except ValueError:
                    counts["rejected"] += 1
                    logger.warning("rejected row in %s with no primary key", table.id)
                    continue
                queue.add_to_upload_queue(
                    table.destination.database,
                    table.destination.table,
                    Row(key, row),
                )
                counts["written"] += 1
        queue.upload()
    logger.info("run complete: %s", counts)
'''
    main = f'''"""Entry point for the {component} image."""

from __future__ import annotations

from cognite.extractorutils import Extractor

from {package} import __version__
from {package}.config import Config
from {package}.extractor import run_extractor


def main() -> None:
    """Run one extraction from the remote config."""
    with Extractor(
        name="{package}",
        description="{title}",
        config_class=Config,
        run_handle=run_extractor,
        version=__version__,
    ) as extractor:
        extractor.run()


if __name__ == "__main__":
    main()
'''
    test = f'''"""Unit tests. They do not call CDF or the source."""

import pytest

from {package}.extractor import row_key


def test_row_key_uses_the_source_id():
    assert row_key({{"id": "10"}}) == "10"
    assert row_key({{"ID": "10"}}) == "10"


def test_row_key_rejects_a_missing_id():
    with pytest.raises(ValueError):
        row_key({{"name": "pump"}})
'''
    pre_commit = f"""repos:
  - repo: local
    hooks:
      - id: ruff
        name: ruff
        entry: uv run --directory {component} ruff check {package} tests
        language: system
        types: [python]
        pass_filenames: false
      - id: mypy
        name: mypy
        entry: uv run --directory {component} mypy {package}
        language: system
        types: [python]
        pass_filenames: false
"""
    return {
        f"{package}/__init__.py": init,
        f"{package}/_version.py": version,
        f"{package}/py.typed": "",
        f"{package}/config.py": config,
        f"{package}/extractor.py": extractor,
        f"{package}/__main__.py": main,
        "tests/test_extractor.py": test,
        ".pre-commit-config.yaml": pre_commit,
        ".python-version": "3.13\n",
        f"{component}.sh": f"#!/bin/bash\nexec uv run python -m {package} \"$@\"\n",
    }


def _workflow(component, package):
    return f"""name: "Build and push {component} Docker image"
run-name: "Build and push {component} Docker image. [${{{{ github.ref_name }}}}]"
description: "Builds the {component} Docker image and pushes it to ACR. A push to main deploys development; a vX.Y.Z tag deploys production through release.yml."

on:
  push:
    branches:
      - main
    paths:
      - "{component}/**"
  workflow_call:
    inputs:
      environment:
        description: "Target environment, set by the release orchestrator"
        type: string
        required: true
      release_version:
        description: "Release tag (vX.Y.Z) stamped on the pushed image"
        type: string
        required: false
  workflow_dispatch:

permissions:
  contents: read
  id-token: write

concurrency:
  group: {component}-image-${{{{ github.ref }}}}
  cancel-in-progress: false

jobs:
  setup:
    runs-on: ubuntu-latest
    outputs:
      registry_name: ${{{{ steps.set-registry.outputs.registry_name }}}}
      deployment_environment: ${{{{ steps.set-registry.outputs.deployment_environment }}}}
      release_version: ${{{{ steps.set-registry.outputs.release_version }}}}
    steps:
      - name: Determine target ACR registry and deployment environment
        id: set-registry
        env:
          GIT_REF: ${{{{ github.ref }}}}
          GIT_REF_NAME: ${{{{ github.ref_name }}}}
          INPUT_ENVIRONMENT: ${{{{ inputs.environment }}}}
          INPUT_RELEASE_VERSION: ${{{{ inputs.release_version }}}}
        run: |
          set -euo pipefail
          if [[ "$GIT_REF" == refs/tags/*-v* ]]; then
            registry_name=azrpcrsdpl01
            deployment_environment="${{INPUT_ENVIRONMENT:-production}}"
            release_version="${{INPUT_RELEASE_VERSION:-v${{GIT_REF_NAME##*-v}}}}"
          else
            registry_name=azrdcrsdpl01
            deployment_environment=development
            release_version=""
          fi
          {{
            echo "registry_name=$registry_name"
            echo "deployment_environment=$deployment_environment"
            echo "release_version=$release_version"
          }} >> "$GITHUB_OUTPUT"

  build:
    needs: setup
    runs-on: ubuntu-latest
    environment: ${{{{ needs.setup.outputs.deployment_environment }}}}
    steps:
      - name: Checkout repository
        uses: {CHECKOUT}
      - name: Stamp the deployed version
        uses: ./.github/actions/stamp-version
        with:
          release_version: ${{{{ needs.setup.outputs.release_version }}}}
          packages: "{component}/{package}"
      - name: Build {component} Docker image
        uses: ./.github/actions/build-docker-image
        with:
          image_name: {component}
          release_version: ${{{{ needs.setup.outputs.release_version }}}}
          azure_tenant_id: ${{{{ vars.AZURE_TENANT_ID }}}}
          azure_subscription_id: ${{{{ vars.AZURE_SUBSCRIPTION_ID }}}}
          azure_client_id: ${{{{ vars.SPN_APP_ID }}}}

  push:
    needs: [setup, build]
    runs-on:
      group: SurfaceDataPlatform-vnet
    environment: ${{{{ needs.setup.outputs.deployment_environment }}}}
    steps:
      - name: Checkout repository
        uses: {CHECKOUT}
      - name: Push {component} Docker image
        uses: ./.github/actions/push-docker-image
        with:
          registry_name: ${{{{ needs.setup.outputs.registry_name }}}}
          image_name: {component}
          release_version: ${{{{ needs.setup.outputs.release_version }}}}
          azure_tenant_id: ${{{{ vars.AZURE_TENANT_ID }}}}
          azure_subscription_id: ${{{{ vars.AZURE_SUBSCRIPTION_ID }}}}
          azure_client_id: ${{{{ vars.SPN_APP_ID }}}}
"""


def scaffold_component(repo, name, summary, repos=None):
    """Write the component files. Leave an existing extractor.py in place."""
    repos = repos or load_settings()
    repo = assert_images_repo(repo, repos)
    component = component_name(name)
    if component_status(repo, component) == "exact":
        raise ValueError(f"{component} already exists outside feat/{component}; not scaffolding a second copy")
    if component_status(repo, component) == "new":
        ensure_feature_branch(repo, component, repos)
    package = package_name(component)
    text = _summary(summary)
    root = Path(repo) / component
    files = {
        "Dockerfile": _dockerfile(component, package),
        "README.md": _readme(component, text),
        "pyproject.toml": _pyproject(component, package, text),
        **_package_sources(component, package, text),
    }
    wrapper, metrics = _runtime(component)
    files["run_wrapper.py"] = wrapper
    files["app_metrics.py"] = metrics
    written = []
    for relative, content in files.items():
        path = root / relative
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        written.append(str(path.relative_to(repo)))
    workflow = Path(repo) / ".github" / "workflows" / f"{component}-image-build.yml"
    if not workflow.exists():
        workflow.parent.mkdir(parents=True, exist_ok=True)
        workflow.write_text(_workflow(component, package))
        written.append(str(workflow.relative_to(repo)))
    return {"component": component, "package": package, "wrote": written}


def _insert_after(text, marker, addition):
    if addition.strip() in text:
        return text
    if marker not in text:
        raise ValueError(f"could not find {marker!r} while registering the component")
    return text.replace(marker, marker + addition, 1)


def _insert_before(text, marker, addition):
    if addition.strip() in text:
        return text
    if marker not in text:
        raise ValueError(f"could not find {marker!r} while registering the component")
    return text.replace(marker, addition + marker, 1)


def _extend_loop(text, start, token, joiner):
    """Add `token` to the first shell loop that starts with `start`, before `; do`."""
    if token in text:
        return text
    match = re.search(rf"{start}.*?; do\n", text, re.S)
    if not match:
        raise ValueError(f"release.yml has no '{start}' loop to extend")
    body = match.group(0)
    updated = body.replace("; do\n", f"{joiner}{token}; do\n", 1)
    return text.replace(body, updated, 1)


def register_component(repo, name, summary="", repos=None):
    """Wire the new image into release, tests, and the docs that list components."""
    repos = repos or load_settings()
    repo = assert_images_repo(repo, repos)
    component = component_name(name)
    package = package_name(component)
    text = _summary(summary or component)
    root = Path(repo)

    readme = root / "README.md"
    readme_text = readme.read_text()
    row = f"| [`{component}`]({component}/) | {text} | Docker image |\n"
    readme_text = _insert_before(readme_text, "\n## Documentation\n", row)
    test_row = f"| `{component}` | `uv sync && uv run pytest` |\n"
    readme_text = _insert_before(
        readme_text,
        "| `monitoring`, `winscheduler` | `python -m unittest discover -s tests` |\n",
        test_row,
    )
    readme.write_text(readme_text)

    template = root / ".github" / "PULL_REQUEST_TEMPLATE.md"
    template.write_text(
        _insert_before(
            template.read_text(),
            "- [ ] None — docs, CI or config only\n",
            f"- [ ] `{component}`\n",
        )
    )

    branching = root / "docs" / "branching-and-release.md"
    branching.write_text(
        _insert_after(
            branching.read_text(),
            "| `winscheduler` | `winscheduler-vX.Y.Z` |\n",
            f"| `{component}` | `{component}-vX.Y.Z` |\n",
        )
    )

    release = root / ".github" / "workflows" / "release.yml"
    release_text = release.read_text()
    release_text = _insert_after(
        release_text,
        "            toolsimage winscheduler\n",
        f"            {component}\n",
    )
    job = (
        f"  {component}:\n"
        f"    name: {component}\n"
        f"    needs: guard\n"
        f"    if: needs.guard.outputs.component == '{component}'\n"
        f"    uses: ./.github/workflows/{component}-image-build.yml\n"
        f"    with:\n"
        f"      environment: production\n"
        f"      release_version: ${{{{ needs.guard.outputs.version }}}}\n"
        f"    secrets: inherit\n"
        f"    permissions:\n"
        f"      contents: read\n"
        f"      id-token: write\n\n"
    )
    release_text = _insert_before(release_text, "  report:\n", job)
    release_text = _insert_before(
        release_text,
        "    if: always() && needs.guard.result == 'success'\n",
        f"      - {component}\n",
    )
    env_name = component.replace("-", "_").upper()
    release_text = _insert_after(
        release_text,
        "          WINSCHEDULER: ${{ needs.winscheduler.result }}\n",
        f"          {env_name}: ${{{{ needs['{component}'].result }}}}\n",
    )
    release_text = _extend_loop(
        release_text,
        "for pair in",
        f'"{component}:${env_name}"',
        " \\\n                        ",
    )
    release_text = _extend_loop(
        release_text,
        "for result in",
        f'"${env_name}"',
        " ",
    )
    release.write_text(release_text)

    tests = root / ".github" / "workflows" / "python-tests.yml"
    tests_text = tests.read_text()
    path_line = f'      - "{component}/**"\n'
    marker = '      - ".github/workflows/python-tests.yml"\n'
    if path_line not in tests_text:
        if marker not in tests_text:
            raise ValueError("python-tests.yml has no path filter to extend")
        tests_text = tests_text.replace(marker, path_line + marker)
    if f"\n  {component}:\n" not in tests_text:
        tests_text += f"""
  {component}:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: {CHECKOUT}

      - name: Set up Python
        uses: {SETUP_PYTHON}
        with:
          python-version: "3.13"

      - name: Install uv
        run: pip install uv

      - name: Install dependencies
        working-directory: {component}
        run: uv sync

      - name: Run tests
        working-directory: {component}
        run: uv run pytest

  {component}-lint:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: {CHECKOUT}

      - name: Set up Python
        uses: {SETUP_PYTHON}
        with:
          python-version: "3.13"

      - name: Install uv
        run: pip install uv

      - name: Install dependencies
        working-directory: {component}
        run: uv sync

      - name: ruff check
        working-directory: {component}
        run: uv run ruff check {package} tests

      - name: mypy
        if: always()
        working-directory: {component}
        run: uv run mypy {package}
"""
    tests.write_text(tests_text)
    workflow = root / ".github" / "workflows" / f"{component}-image-build.yml"
    if not workflow.exists():
        workflow.write_text(_workflow(component, package))
    return {"component": component, "registered": True}


def _source_still_unimplemented(repo, component):
    package = package_name(component)
    path = Path(repo) / component / package / "extractor.py"
    if not path.is_file():
        return True
    return "raise NotImplementedError" in path.read_text()


def pull_request_body(component, summary):
    text = _summary(summary)
    return f"""## What this changes

Adds the `{component}` image. {text}

Deployment configuration is not in this pull request. A later pull request will add it when the configuration repository is provided.

## Components touched

- [x] `{component}`

## Documentation

- [x] README updated
- [ ] Confluence integration card to update
- [ ] Extraction layer inventory to update

## Validated in development

Not yet. Merging builds the image and runs the unit tests. The tests fake the source and do not call CDF.

## Release

- [x] Needs a release once validated — tag: `{component}-v0.1.0`
- [ ] No release needed
"""


def commit_and_pull_request(repo, name, summary, *, dry_run=False, repos=None):
    """Commit the feature branch, push it, and return the link that opens the development pull request."""
    repos = repos or load_settings()
    repo = assert_images_repo(repo, repos)
    component = component_name(name)
    if component_status(repo, component) == "exact":
        raise ValueError(f"{component} is already on this branch's base; refusing a second pull request")
    if _branch(repo) != f"feat/{component}":
        raise ValueError(f"check out feat/{component} before opening the pull request")
    if _source_still_unimplemented(repo, component):
        raise ValueError(
            f"{component} still raises NotImplementedError in read_rows. "
            "Implement the source read before opening the pull request."
        )
    title = f"Add {component}"
    body = pull_request_body(component, summary)
    _git(repo, "add", "-A")
    if not _git(repo, "status", "--porcelain").stdout.strip():
        raise ValueError("nothing to commit")
    message = f"Add {component}.\n\n{body}"
    log.info("  git   committing on feat/%s", component)
    _git(repo, "commit", "-m", message)
    if dry_run:
        return {
            "component": component,
            "branch": f"feat/{component}",
            "repository": repos["images_repo"],
            "pushed": False,
            "config_pr": "deferred",
        }
    log.info("  git   pushing feat/%s to %s over SSH", component, repos["images_repo"])
    _git(repo, "push", "-u", "origin", f"feat/{component}")
    return {
        "component": component,
        "branch": f"feat/{component}",
        "repository": repos["images_repo"],
        "pushed": True,
        "open_pull_request_at": compare_url(repos["images_repo"], f"feat/{component}", title, body),
        "config_pr": "deferred",
    }


def compare_url(repository, branch, title, body=""):
    """GitHub page that opens the pull request for a pushed branch, with the title and body filled in."""
    params = {"expand": 1, "title": title}
    if body:
        params["body"] = body
    return f"https://github.com/{repository}/compare/main...{branch}?{urlencode(params)}"


def make_tools(repo, repos=None):
    """LangChain tools bound to one images checkout and the customer file."""
    from langchain_core.tools import tool

    repos = repos or load_settings()

    @tool
    def plan_ias_component(name: str, summary: str) -> dict:
        """Plan a new image component in ep-sdp-cdf-ias-images.
        Creates feat/<component> from main when the component is new.
        Status exact means stop. Configuration is not part of this pull request."""
        return plan_component(repo, name, summary, repos)

    @tool
    def scaffold_ias_component(name: str, summary: str) -> dict:
        """Write the image component from the baked-in pattern. Does not overwrite extractor.py."""
        return scaffold_component(repo, name, summary, repos)

    @tool
    def register_ias_component(name: str, summary: str = "") -> dict:
        """Add the component to the image workflows, release list, README, and pull request template."""
        return register_component(repo, name, summary, repos)

    @tool
    def open_development_pr(name: str, summary: str) -> dict:
        """Commit feat/<component>, push it, and return the link that opens the development pull request.
        Refuses while read_rows is still unimplemented. Does not open a configuration pull request."""
        return commit_and_pull_request(repo, name, summary, repos=repos)

    return plan_ias_component, scaffold_ias_component, register_ias_component, open_development_pr
