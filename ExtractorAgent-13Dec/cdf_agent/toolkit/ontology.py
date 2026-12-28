"""Ontology loading and lookup. Pure functions: no LLM, no I/O beyond YAML."""
import yaml

from . import planner

LAYERS = {"source", "enterprise", "solution"}


def layer_of(view, customer):
    """Data model layer of a view's space, or None if the space is not declared."""
    return customer.get("spaces", {}).get(view.split(".", 1)[0])


def load(path):
    with open(path) as f:
        return yaml.safe_load(f)


def validate(cdf, customer):
    """Fail fast on a customer file that points at things that do not exist."""
    core_ids = {r["id"] for r in cdf["rules"]}
    patterns = {p["id"] for p in cdf["patterns"]}
    sources = {s["id"] for s in customer["sources"]}
    for o in customer.get("overrides", []):
        if o["rule"] not in core_ids:
            raise ValueError(f"override targets unknown rule {o['rule']}")
        if not o.get("note"):
            raise ValueError(f"override of {o['rule']} needs a reason in 'note'")
    for s in customer["sources"]:
        if s["pattern"] not in patterns:
            raise ValueError(f"source {s['id']} uses unknown pattern {s['pattern']}")
    for t in customer["targets"]:
        if t["from"]["source"] not in sources:
            raise ValueError(f"target {t['view']} reads unknown source")
    for space, layer in customer.get("spaces", {}).items():
        if layer not in LAYERS:
            raise ValueError(f"space {space} has unknown layer {layer!r}")
    for t in customer["targets"]:
        if layer_of(t["view"], customer) is None:
            raise ValueError(f"target {t['view']} is in a space not listed under 'spaces'")
    toolkit = customer.get("toolkit", {})
    for key in ("repo", "modules_root"):
        if not toolkit.get(key):
            raise ValueError(f"customer toolkit block needs '{key}'")
    if not toolkit.get("extractors_root") and not toolkit.get("function_dirname"):
        raise ValueError("customer toolkit block needs 'extractors_root' or 'function_dirname'")


def resolve_target(source, table, customer, cdf=None):
    """Map a source table to its target view, pattern, Toolkit module and conventions."""
    src = next((s for s in customer["sources"] if s["id"] == source), None)
    if src is None:
        raise KeyError(f"source {source} is not in the customer ontology")
    target = next(
        (t for t in customer["targets"]
         if t["from"]["source"] == source and t["from"]["table"].upper() == table.upper()),
        None,
    )
    if target is None:
        raise KeyError(f"no target for {source}.{table}")
    if src["pattern"] == "cdf-function":
        # Same path contract as a free-form extractor: code lands in the module function folder.
        return planner.plan_custom_extractor(
            {
                "source": source,
                "table": table,
                "external_id": target.get("function_external_id") or "",
                "destination": target.get("destination") or "raw",
                "view": target["view"],
                "module": target.get("module") or src.get("module") or "",
            },
            customer,
            cdf,
        )
    toolkit = customer["toolkit"]
    modules_root = toolkit["modules_root"]
    skill = None
    if cdf is not None:
        skill = next((p.get("skill") for p in cdf["patterns"] if p["id"] == src["pattern"]), None)
    return {
        "view": target["view"],
        "implements": target["implements"],
        "pattern": src["pattern"],
        "pattern_skill": skill,
        "toolkit_module": f"{modules_root}/{source}",
        "environments": toolkit.get("environments", ["dev", "prod"]),
        "organization_dir": toolkit.get("organization_dir"),
        "custom_code_dir": f"{toolkit['extractors_root']}/{source}" if src["pattern"] == "custom-extractor" else None,
        "source_access": src["access"],
        "id_convention": target.get("id_convention"),
        "raw": target.get("raw"),
    }


def _collect_rules(scopes, cdf, customer):
    overrides = {o["rule"]: o["note"] for o in customer.get("overrides", [])}
    result = []
    for origin, rules in (("cdf", cdf["rules"]), ("customer", customer.get("rules", []))):
        for rule in rules:
            if scopes & set(rule["applies_to"]):
                item = {k: rule[k] for k in ("id", "severity", "check", "text")}
                item["origin"] = origin
                if rule["id"] in overrides:
                    item["override"] = overrides[rule["id"]]
                result.append(item)
    return sorted(result, key=lambda r: r["id"])


def rules_for(view, pattern, cdf, customer):
    """Rules that apply to a target view and extractor pattern."""
    target = next((t for t in customer["targets"] if t["view"] == view), None)
    if target is None:
        raise KeyError(f"view {view} is not in the customer ontology")

    scopes = {
        "global",
        f"view:{view}",
        f"concept:{target['implements']}",
        f"pattern:{pattern}",
        f"source:{target['from']['source']}",
    }
    layer = layer_of(view, customer)
    if layer:
        scopes.add(f"layer:{layer}")
    return _collect_rules(scopes, cdf, customer)


def rules_for_unlisted(pattern, cdf, customer, source=""):
    """Rules for an extractor whose view is not declared in the customer file."""
    scopes = {"global", f"pattern:{pattern}"}
    if source:
        scopes.add(f"source:{source}")
    return _collect_rules(scopes, cdf, customer)
