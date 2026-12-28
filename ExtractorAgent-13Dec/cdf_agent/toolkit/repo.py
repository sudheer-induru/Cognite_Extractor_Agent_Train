"""Target repo checks. Read-only: inspects the repo, never changes it."""
import re
import subprocess
from pathlib import Path

from . import planner

PROTECTED_BRANCHES = {"main", "master"}


def _git(repo, *args):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if out.returncode != 0:
        raise ValueError(f"git {' '.join(args)} failed in {repo}: {out.stderr.strip()}")
    return out.stdout.strip()


def check_repo(repo, customer):
    """Refuse a repo that is not the customer's, is on a protected branch, or has uncommitted changes."""
    repo = Path(repo)
    if not repo.is_dir():
        raise ValueError(f"target repo {repo} is not a directory")
    _git(repo, "rev-parse", "--is-inside-work-tree")
    expected = customer["toolkit"]["repo"]
    remote = _git(repo, "remote", "get-url", "origin")
    if expected not in remote:
        raise ValueError(f"target repo remote {remote!r} does not match customer repo {expected!r}")
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if branch in PROTECTED_BRANCHES:
        raise ValueError(f"target repo is on protected branch {branch!r}; check out a working branch first")
    toolkit = customer.get("toolkit", {})
    # A previous agent run leaves tracked edits. allow_dirty lets the next run start.
    if not toolkit.get("allow_dirty"):
        status_args = ["status", "--porcelain"]
        if toolkit.get("ignore_untracked"):
            status_args.append("--untracked-files=no")
        if _git(repo, *status_args):
            raise ValueError("target repo has uncommitted changes; commit or stash them first")
    return {"repo": str(repo), "branch": branch}


def _others_for_source(repo, base, source, module):
    return sorted(
        str(p.parent.parent.relative_to(repo))
        for p in base.glob("modules/**/extraction_pipelines/*.ExtractionPipeline.yaml")
        if module not in p.parents and f"source: {source}" in p.read_text()
    )


def _find_function(repo, source, customer, external_id, module):
    """Status is about this function, not about the module existing."""
    tk = customer["toolkit"]
    repo = Path(repo)
    base = repo / (tk.get("organization_dir") or "")
    module_name = module or planner.module_name_for(customer, source) or tk.get("default_module")
    module_rel = planner.repo_path(customer, planner.selected_path(customer, module_name)) if module_name else None
    module_path = repo / module_rel if module_rel else None
    module_exists = bool(module_path and module_path.is_dir())

    function_dir = None
    function_yaml = None
    if external_id:
        dirname = tk["function_dirname"]
        hits = sorted(p for p in base.glob(f"modules/**/{dirname}/{external_id}") if p.is_dir())
        if hits:
            function_dir = hits[0].relative_to(repo).as_posix()
        needle = re.compile(rf"^\s*externalId:\s*{re.escape(external_id)}\s*$", re.M)
        for yaml_path in sorted(base.glob("modules/**/functions.Function.yaml")):
            if needle.search(yaml_path.read_text()):
                function_yaml = yaml_path.relative_to(repo).as_posix()
                break

    extractor_code = None
    if source and tk.get("extractors_root"):
        code_path = repo / tk["extractors_root"] / source
        if code_path.is_dir():
            extractor_code = code_path.relative_to(repo).as_posix()

    others = _others_for_source(repo, base, source, module_path or Path())
    if function_dir or extractor_code:
        status = "exact"
    elif function_yaml or others:
        status = "partial"
    else:
        status = "none"
    return {
        "status": status,
        "module": module_rel if module_exists else None,
        "module_exists": module_exists,
        "function_dir": function_dir,
        "function_yaml": function_yaml,
        "extractor_code": extractor_code,
        "other_modules_for_source": others,
    }


def find_existing(repo, source, customer, external_id=None, module=None):
    """What the target repo already has for this source or function."""
    tk = customer["toolkit"]
    if tk.get("function_dirname"):
        return _find_function(repo, source, customer, external_id, module)

    repo = Path(repo)
    base = repo / (tk.get("organization_dir") or "")
    module_path = base / tk["modules_root"] / source
    code = repo / tk["extractors_root"] / source
    others = _others_for_source(repo, base, source, module_path)
    if module_path.is_dir():
        status = "exact"
    elif others or code.is_dir():
        status = "partial"
    else:
        status = "none"
    return {
        "status": status,
        "module": str(module_path.relative_to(repo)) if module_path.is_dir() else None,
        "module_exists": module_path.is_dir(),
        "function_dir": None,
        "function_yaml": None,
        "extractor_code": str(code.relative_to(repo)) if code.is_dir() else None,
        "other_modules_for_source": others,
    }
