"""DEV template, env file, and extractors.csv row for one extractor image.

ias/config_agent.py calls these functions. Generated trees are left for `make configs`.
PROD/ is never written.
"""
import re
from pathlib import Path

import yaml

from . import images as ias_images

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ias_images.DEFAULT_CONFIG
CSV_HEADER = (
    "EXACTTYPE;ENVIRONMENTS;DATASOURCE;SUBSOURCE;DESCRIPTION;FREQUENCY;"
    "SITE;LOCATION;COGNITEPROJECT;STATUS"
)
DEPLOYMENT_FIELDS = (
    "datasource",
    "subsource",
    "description",
    "frequency",
    "site",
    "location",
    "cognite_project",
    "status",
    "extraction_pipeline_id",
    "source_url",
    "username_secret",
    "password_secret",
    "tables",
)
SECRET_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _owner_name(value, path, field):
    repo = str(value or "").strip()
    if repo.count("/") != 1 or not all(repo.split("/")):
        raise ValueError(f"{path} {field} must be owner/name, not {repo!r}")
    return repo


def _plain(value, path, field):
    text = " ".join(str(value or "").split())
    if not text:
        raise ValueError(f"{path} config.deployment.{field} is empty")
    if ";" in text:
        raise ValueError(f"{path} config.deployment.{field} cannot contain ';'")
    return text


def load_config_settings(path=None):
    """Read config.repo, checkout, and the DEV deployment from the customer file."""
    path = Path(path or DEFAULT_CONFIG)
    if not path.is_file():
        raise ValueError(f"repository config {path} does not exist")
    data = yaml.safe_load(path.read_text()) or {}
    config = data.get("config") or {}
    repo = _owner_name(config.get("repo"), path, "config.repo")
    environment = str(config.get("environment") or "").strip()
    if environment != "DEV":
        raise ValueError(f"{path} config.environment must be DEV, not {environment!r}")
    raw_component = str(config.get("component") or "").strip()
    if not raw_component:
        raise ValueError(f"{path} config.component is empty")
    component = ias_images.component_name(raw_component)
    deployment = config.get("deployment") or {}
    if not isinstance(deployment, dict):
        raise ValueError(f"{path} config.deployment must be a mapping")
    fields = {}
    for field in DEPLOYMENT_FIELDS:
        if field == "tables":
            continue
        fields[field] = _plain(deployment.get(field), path, field)
    if fields["status"] not in {"active", "inactive"}:
        raise ValueError(f"{path} config.deployment.status must be active or inactive")
    if not fields["source_url"].startswith(("https://", "http://")):
        raise ValueError(f"{path} config.deployment.source_url must be an http(s) URL")
    for secret in ("username_secret", "password_secret"):
        if not SECRET_NAME.fullmatch(fields[secret]) or "://" in fields[secret]:
            raise ValueError(f"{path} config.deployment.{secret} must be a Key Vault secret name")
    tables = deployment.get("tables") or []
    if not isinstance(tables, list) or not tables:
        raise ValueError(f"{path} config.deployment.tables must list at least one table")
    clean_tables = []
    for table in tables:
        name = _plain(table, path, "tables")
        clean_tables.append(name)
    checkout = config.get("checkout") or None
    return {
        "config_repo": repo,
        "checkout": str(checkout) if checkout else None,
        "environment": "DEV",
        "component": component,
        "deployment": {**fields, "tables": clean_tables},
        "path": str(path),
    }


def assert_config_repo(repo, settings=None):
    """Refuse a checkout whose origin is not config.repo from the customer file."""
    settings = settings or load_config_settings()
    repo = Path(repo)
    if not repo.is_dir():
        raise ValueError(f"config repo {repo} is not a directory")
    ias_images._git(repo, "rev-parse", "--is-inside-work-tree")
    remote = ias_images._git(repo, "remote", "get-url", "origin").stdout.strip()
    if ias_images._remote_slug(remote).lower() != settings["config_repo"].lower():
        raise ValueError(
            f"origin {remote!r} is not {settings['config_repo']}. "
            "Set config.repo in the customer file to the configuration repository."
        )
    return repo


def _prod_changes(repo):
    status = ias_images._git(repo, "status", "--porcelain").stdout
    dirty = []
    for line in status.splitlines():
        path = line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if path.startswith("PROD/") or path == "PROD":
            dirty.append(path)
    return dirty


def ensure_config_branch(repo, component, settings=None):
    """Branch feat/<component>-config from a clean main."""
    repo = assert_config_repo(repo, settings)
    if _prod_changes(repo):
        raise ValueError("PROD/ has uncommitted changes. This agent does not write production configuration.")
    branch = f"feat/{component}-config"
    current = ias_images._branch(repo)
    if current == branch:
        return branch
    if ias_images._git(repo, "status", "--porcelain").stdout.strip():
        raise ValueError("config repo has uncommitted changes; commit or stash them before starting")
    if current != "main":
        raise ValueError(
            f"config repo is on {current!r}; check out main with a clean tree before configuring {component}"
        )
    if ias_images._git(repo, "rev-parse", "--verify", "--quiet", branch, check=False).returncode == 0:
        ias_images.log.info("  git   checking out existing branch %s", branch)
        ias_images._git(repo, "checkout", branch)
    else:
        ias_images.log.info("  git   creating branch %s from main", branch)
        ias_images._git(repo, "checkout", "-b", branch)
    return branch


def _env_filename(deployment):
    return (
        f"{deployment['location']}_{deployment['site']}_{deployment['datasource']}_"
        f"{deployment['subsource']}_d.env"
    )


def _template():
    return """extractor:
  source:
    base-url: "{{ source_url }}"
    username: !keyvault {{ username_secret }}
    password: !keyvault {{ password_secret }}
  state-store:
    raw:
      database: "{{ state_store_database | default('extractor_state') }}"
      table: {{ state_store_table | default('state') }}
  tables:
{%- for table in tables | default([]) %}
    - id: {{ table }}
      enabled: true
      destination:
        database: "{{ destination_database | default('raw') }}"
        table: {{ table }}
{%- endfor %}

cognite:
  extraction-pipeline:
    external-id: {{ extraction_pipeline_id }}
"""


def _env_file(deployment):
    tables = "\n".join(f"  - {table}" for table in deployment["tables"])
    return (
        f"extraction_pipeline_id: {deployment['extraction_pipeline_id']}\n"
        f"source_url: {deployment['source_url']}\n"
        f"username_secret: {deployment['username_secret']}\n"
        f"password_secret: {deployment['password_secret']}\n"
        f"destination_database: raw_{deployment['datasource'].lower()}\n"
        "state_store_database: extractor_state\n"
        "state_store_table: state\n"
        "tables:\n"
        f"{tables}\n"
    )


def _csv_row(component, deployment):
    return ";".join(
        [
            component,
            "d",
            deployment["datasource"],
            deployment["subsource"],
            deployment["description"],
            deployment["frequency"],
            deployment["site"],
            deployment["location"],
            deployment["cognite_project"],
            deployment["status"],
        ]
    )


def _ensure_csv(repo, row):
    path = Path(repo) / "DEV" / "extractors.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(CSV_HEADER + "\n")
    text = path.read_text()
    if not text.endswith("\n"):
        text += "\n"
    exact = row.split(";", 1)[0]
    lines = [line for line in text.splitlines() if line.strip()]
    if any(line.split(";", 1)[0] == exact for line in lines):
        return False
    if lines and lines[0] != CSV_HEADER:
        raise ValueError(f"{path} does not start with the extractors.csv header")
    path.write_text(text + row + "\n")
    return True


def scaffold_config(repo, settings=None):
    """Write the DEV template, env file, and one extractors.csv row."""
    settings = settings or load_config_settings()
    repo = assert_config_repo(repo, settings)
    component = settings["component"]
    ensure_config_branch(repo, component, settings)
    deployment = settings["deployment"]
    written = []
    template = Path(repo) / "DEV" / "templates" / component / "generic.j2"
    env = Path(repo) / "DEV" / "env" / component / _env_filename(deployment)
    for path, content in ((template, _template()), (env, _env_file(deployment))):
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        written.append(str(path.relative_to(repo)))
    if _ensure_csv(repo, _csv_row(component, deployment)):
        written.append("DEV/extractors.csv")
    if _prod_changes(repo):
        raise ValueError("scaffold touched PROD/. Refusing to continue.")
    return {
        "component": component,
        "environment": "DEV",
        "repository": settings["config_repo"],
        "wrote": written,
        "prod": "untouched",
    }


def pull_request_body(settings):
    component = settings["component"]
    deployment = settings["deployment"]
    return f"""## What this changes

Adds the DEV configuration for `{component}`.

Run `make configs` before merge so the generated DEV files match this template, env file, and `extractors.csv` row. This pull request does not edit those generated trees by hand.

## Environments touched

- [x] `DEV/` — goes to development on merge
- [ ] `PROD/` — goes to production on merge, after approval
- [ ] Neither — scripts, workflows or docs only

## Generated files

- [ ] Regenerated and committed, or nothing generated changed

`make configs` still needs to be run for `{deployment['location']}` / `{deployment['site']}`.

## Test plan

Read `DEV/templates/{component}/generic.j2`, `DEV/env/{component}/`, and the new `DEV/extractors.csv` row. Confirm no path under `PROD/` changed.

## Validated in development

Not yet, will check after merge.

## Needs doing outside this repo

- [x] This does not change what is deployed in `PROD/`
"""


def commit_and_pull_request(repo, *, dry_run=False, settings=None):
    """Commit feat/<component>-config, push it, and return the link that opens the DEV pull request."""
    settings = settings or load_config_settings()
    repo = assert_config_repo(repo, settings)
    component = settings["component"]
    branch = f"feat/{component}-config"
    if ias_images._branch(repo) != branch:
        raise ValueError(f"check out {branch} before opening the configuration pull request")
    if _prod_changes(repo):
        raise ValueError("PROD/ has changes. This pull request is DEV only.")
    title = f"Add DEV configuration for {component}"
    body = pull_request_body(settings)
    ias_images._git(repo, "add", "-A")
    if _prod_changes(repo):
        raise ValueError("PROD/ was staged. This pull request is DEV only.")
    if not ias_images._git(repo, "status", "--porcelain").stdout.strip():
        raise ValueError("nothing to commit")
    ias_images.log.info("  git   committing on %s (DEV/ only)", branch)
    ias_images._git(repo, "commit", "-m", f"{title}.\n\n{body}")
    if dry_run:
        return {
            "component": component,
            "branch": branch,
            "repository": settings["config_repo"],
            "environment": "DEV",
            "pushed": False,
        }
    ias_images.log.info("  git   pushing %s to %s over SSH", branch, settings["config_repo"])
    ias_images._git(repo, "push", "-u", "origin", branch)
    return {
        "component": component,
        "branch": branch,
        "repository": settings["config_repo"],
        "environment": "DEV",
        "pushed": True,
        "open_pull_request_at": ias_images.compare_url(settings["config_repo"], branch, title, body),
    }


def make_tools(repo, settings=None):
    """LangChain tools bound to one configuration checkout and the customer file."""
    from langchain_core.tools import tool

    settings = settings or load_config_settings()

    @tool
    def plan_ias_config() -> dict:
        """Read the DEV deployment from the customer file. Does not write PROD configuration."""
        return {
            "component": settings["component"],
            "repository": settings["config_repo"],
            "environment": "DEV",
            "branch": f"feat/{settings['component']}-config",
            "deployment": settings["deployment"],
        }

    @tool
    def scaffold_ias_config() -> dict:
        """Write the DEV template, env file, and extractors.csv row for the customer deployment."""
        return scaffold_config(repo, settings)

    @tool
    def open_config_pr() -> dict:
        """Commit feat/<component>-config, push it, and return the link that opens the DEV pull request."""
        return commit_and_pull_request(repo, settings=settings)

    return plan_ias_config, scaffold_ias_config, open_config_pr
