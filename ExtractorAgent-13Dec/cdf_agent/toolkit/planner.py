"""Plan any custom extractor onto the paths Cognite Toolkit will deploy.

A CDF Function extractor is a folder named after its external id, inside a module
that config.<env>.yaml already selects. The folder name, functions.Function.yaml
and functionPath have to agree, or cdf deploy will not ship the code.
"""
import re

DESTINATIONS = {"raw", "datapoints", "instances"}
EXTERNAL_ID = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


def slug(text):
    raw = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    if not raw or not raw[0].isalpha():
        raw = f"ext_{raw}" if raw else "ext"
    return raw[:63]


def module_name_for(customer, source):
    for src in customer.get("sources", []):
        if src["id"] == source and src.get("module"):
            return src["module"]
    return None


def declared_target(customer, source, table):
    if not source or not table:
        return None
    return next(
        (
            t for t in customer.get("targets", [])
            if t["from"]["source"] == source and t["from"]["table"].upper() == table.upper()
        ),
        None,
    )


def _source(customer, source_id):
    if not source_id:
        return None
    return next((s for s in customer.get("sources", []) if s["id"] == source_id), None)


def selected_path(customer, module_name):
    """Path stored in config.<env>.yaml `selected`, relative to the organization dir."""
    info = (customer.get("modules") or {}).get(module_name) or {}
    if info.get("path"):
        return info["path"]
    root = customer["toolkit"]["modules_root"].rstrip("/")
    return f"{root}/{module_name}"


def repo_path(customer, relative):
    """Path relative to the git repo root. Includes the organization dir when set."""
    org = customer["toolkit"].get("organization_dir") or ""
    if org:
        return f"{org}/{relative}"
    return relative


def function_paths(customer, module_name, external_id):
    selected = selected_path(customer, module_name)
    module = repo_path(customer, selected)
    folder = customer["toolkit"].get("function_dirname", "functions")
    code = f"{module}/{folder}/{external_id}"
    return {
        "selected_path": selected,
        "toolkit_module": module,
        "custom_code_dir": code,
        "handler": f"{code}/handler.py",
        "requirements": f"{code}/requirements.txt",
        "function_yaml": f"{module}/{folder}/functions.Function.yaml",
        "schedule_yaml": f"{module}/{folder}/schedules.Schedule.yaml",
    }


def _pattern(customer, cdf, source_id):
    src = _source(customer, source_id)
    if src and src.get("pattern"):
        pattern = src["pattern"]
    else:
        pattern = customer.get("toolkit", {}).get("default_pattern") or "cdf-function"
    skill = None
    if cdf is not None:
        skill = next((p.get("skill") for p in cdf.get("patterns", []) if p["id"] == pattern), None)
    return pattern, skill, src


def _pipeline_id(spec, declared, external_id, destination):
    if destination not in {"raw", "datapoints"}:
        return None
    return (
        spec.get("pipeline_external_id")
        or (declared or {}).get("pipeline_external_id")
        or f"ep_{external_id}"
    )


def plan_custom_extractor(spec, customer, cdf=None):
    """Return the files and conventions for one extractor.

    spec keys (all optional except a way to name the function):
      external_id, name, module, destination (raw|datapoints|instances),
      source, table, source_type, view, schedule, raw_db, raw_table.
    Unknown sources are allowed. The customer file only supplies defaults.
    """
    spec = spec or {}
    source = spec.get("source") or ""
    table = spec.get("table") or ""
    declared = declared_target(customer, source, table)
    external_id = spec.get("external_id") or (declared or {}).get("function_external_id") or ""
    if not external_id and source and table:
        external_id = slug(f"{source}_{table}")
    if not external_id:
        raise ValueError("external_id is required, or pass source and table to derive one")
    if not EXTERNAL_ID.match(external_id):
        raise ValueError(
            f"external_id {external_id!r} must be snake_case: start with a letter, "
            "then letters, digits or underscores"
        )

    destination = spec.get("destination") or (declared or {}).get("destination") or "raw"
    if destination not in DESTINATIONS:
        raise ValueError(f"destination must be one of {sorted(DESTINATIONS)}")

    pattern, skill, src = _pattern(customer, cdf, source)
    module_name = (
        spec.get("module")
        or (declared or {}).get("module")
        or (src or {}).get("module")
        or customer.get("toolkit", {}).get("default_module")
    )
    if not module_name:
        if pattern == "custom-extractor" and source:
            module_name = source
        else:
            raise ValueError("module is required when the customer file has no default_module")

    modules = customer.get("modules") or {}
    info = modules.get(module_name) or {}
    if pattern == "cdf-function":
        paths = function_paths(customer, module_name, external_id)
    elif pattern == "custom-extractor":
        if not customer["toolkit"].get("extractors_root"):
            raise ValueError("customer toolkit block needs 'extractors_root' for a custom extractor")
        code_name = source or external_id
        code = f"{customer['toolkit']['extractors_root']}/{code_name}"
        selected = selected_path(customer, module_name)
        paths = {
            "selected_path": selected,
            "toolkit_module": repo_path(customer, selected) if customer["toolkit"].get("organization_dir") else selected,
            "custom_code_dir": code,
            "handler": None,
            "requirements": None,
            "function_yaml": None,
            "schedule_yaml": None,
        }
    else:
        selected = selected_path(customer, module_name)
        paths = {
            "selected_path": selected,
            "toolkit_module": repo_path(customer, selected),
            "custom_code_dir": None,
            "handler": None,
            "requirements": None,
            "function_yaml": None,
            "schedule_yaml": None,
        }

    declared_raw = (declared or {}).get("raw") or {}
    raw_db = spec.get("raw_db") or declared_raw.get("db") or info.get("raw_db")
    raw_table = spec.get("raw_table") or declared_raw.get("table")
    if destination == "raw":
        raw_table = raw_table or slug(table or external_id).replace("_", "-")
        raw_db = raw_db or f"{module_name.replace('_', '-')}-db"

    org = customer["toolkit"].get("organization_dir") or ""
    environments = customer["toolkit"].get("environments", ["test", "prod"])
    prefix = f"{org}/" if org else ""
    dataset_variable = info.get("dataset_variable") or f"{slug(module_name)}_ds_external_id"
    pipeline_external_id = _pipeline_id(spec, declared, external_id, destination)
    module_path = paths["toolkit_module"]
    pipeline_yaml = None
    pipeline_config_yaml = None
    if pipeline_external_id and module_path:
        pipeline_yaml = (
            f"{module_path}/extraction_pipelines/{pipeline_external_id}.ExtractionPipeline.yaml"
        )
        if pattern in {"custom-extractor", "standard-extractor"}:
            pipeline_config_yaml = (
                f"{module_path}/extraction_pipelines/{pipeline_external_id}.config.yaml"
            )

    return {
        "external_id": external_id,
        "name": spec.get("name") or external_id.replace("_", " "),
        "view": spec.get("view") or (declared or {}).get("view"),
        "implements": (declared or {}).get("implements"),
        "pattern": pattern,
        "pattern_skill": skill,
        "destination": destination,
        "module": module_name,
        "new_module": module_name not in modules,
        "source": source or None,
        "table": table or None,
        "source_type": spec.get("source_type") or (src or {}).get("type") or "rest",
        "source_access": (src or {}).get("access"),
        "id_convention": (declared or {}).get("id_convention"),
        "declared_function_external_id": (declared or {}).get("function_external_id"),
        "environments": environments,
        "organization_dir": org or None,
        "config_files": [f"{prefix}config.{env}.yaml" for env in environments],
        "dataset_variable": dataset_variable,
        "schedule_client_id_variable": info.get("schedule_client_id_variable"),
        "schedule_client_secret_variable": info.get("schedule_client_secret_variable"),
        "raw": {"db": raw_db, "table": raw_table} if destination == "raw" else None,
        "pipeline_external_id": pipeline_external_id,
        "pipeline_yaml": pipeline_yaml,
        "pipeline_config_yaml": pipeline_config_yaml,
        "schedule": spec.get("schedule") or None,
        **paths,
    }
