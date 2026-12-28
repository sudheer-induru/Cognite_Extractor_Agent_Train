import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from toolkit import ontology  # noqa: E402

ROOT = Path(__file__).parent.parent / "ontology"
CDF = ontology.load(ROOT / "cdf.yaml")
CUSTOMER = ontology.load(ROOT / "customer-x.yaml")


def ids(rules):
    return {r["id"] for r in rules}


def test_customer_file_is_valid():
    ontology.validate(CDF, CUSTOMER)


def test_resolve_target():
    t = ontology.resolve_target("sap_plant1", "equi", CUSTOMER)
    assert t["view"] == "cx_enterprise.Pump"
    assert t["pattern"] == "custom-extractor"
    assert t["source_access"]["extraction"] == "odata-v4"
    assert t["toolkit_module"] == "modules/sourcesystem/sap_plant1"
    assert t["custom_code_dir"] == "extractors/sap_plant1"
    assert ontology.resolve_target("sap_plant1", "equi", CUSTOMER, CDF)["pattern_skill"] == "build-custom-extractor"


def test_rules_include_core_pattern_concept_and_customer():
    rules = ontology.rules_for("cx_enterprise.Pump", "custom-extractor", CDF, CUSTOMER)
    got = ids(rules)
    assert {"R-MODEL-02", "R-ID-01", "R-RAW-01", "CX-SAP-AUTH-01", "CX-SAP-PULL-01"} <= got


def test_override_is_attached_and_origin_marked():
    rules = {r["id"]: r for r in ontology.rules_for("cx_enterprise.Pump", "custom-extractor", CDF, CUSTOMER)}
    assert "plant code" in rules["R-ID-01"]["override"]
    assert rules["CX-SAP-AUTH-01"]["origin"] == "customer"


def test_layer_of_reads_the_space_mapping():
    assert ontology.layer_of("cx_enterprise.Pump", CUSTOMER) == "enterprise"
    assert ontology.layer_of("cx_solution.PumpView", CUSTOMER) == "solution"
    assert ontology.layer_of("nope.X", CUSTOMER) is None


def test_solution_layer_rule_skips_enterprise_targets():
    got = ids(ontology.rules_for("cx_enterprise.Pump", "custom-extractor", CDF, CUSTOMER))
    assert "R-MODEL-02" in got
    assert "R-MODEL-01" not in got


def test_solution_layer_rule_applies_to_solution_targets():
    target = {"view": "cx_solution.PumpView", "implements": "CogniteAsset",
              "from": {"source": "sap_plant1", "table": "EQUI"}}
    customer = {**CUSTOMER, "targets": [*CUSTOMER["targets"], target]}
    ontology.validate(CDF, customer)
    got = ids(ontology.rules_for("cx_solution.PumpView", "custom-extractor", CDF, customer))
    assert {"R-MODEL-01", "R-MODEL-02"} <= got


def test_target_in_undeclared_space_is_rejected():
    target = {**CUSTOMER["targets"][0], "view": "other_space.Pump"}
    with pytest.raises(ValueError):
        ontology.validate(CDF, {**CUSTOMER, "targets": [target]})


def test_unrelated_pattern_rules_are_excluded():
    got = ids(ontology.rules_for("cx_enterprise.Pump", "api-to-raw", CDF, CUSTOMER))
    assert "R-RAW-01" not in got


def test_toolkit_rules_apply_to_both_patterns():
    for pattern in ("standard-extractor", "custom-extractor"):
        got = ids(ontology.rules_for("cx_enterprise.Pump", pattern, CDF, CUSTOMER))
        assert {f"R-TK-0{i}" for i in range(1, 10)} <= got


def test_standard_pattern_has_no_custom_code_rules():
    got = ids(ontology.rules_for("cx_enterprise.Pump", "standard-extractor", CDF, CUSTOMER))
    assert "R-STD-01" in got
    assert not {"R-CUS-01", "R-CUS-02", "R-RAW-01", "R-EXT-02", "R-TEST-01"} & got


def test_custom_pattern_has_custom_code_rules():
    got = ids(ontology.rules_for("cx_enterprise.Pump", "custom-extractor", CDF, CUSTOMER))
    assert {"R-CUS-01", "R-CUS-02", "R-RAW-01", "R-EXT-02", "R-TEST-01"} <= got
    assert "R-STD-01" not in got


def test_customer_can_choose_standard_extractor():
    customer = {**CUSTOMER, "sources": [{**CUSTOMER["sources"][0], "pattern": "standard-extractor"}]}
    ontology.validate(CDF, customer)
    t = ontology.resolve_target("sap_plant1", "EQUI", customer, CDF)
    assert t["pattern_skill"] == "build-standard-extractor"
    assert t["custom_code_dir"] is None


def test_rule_text_is_not_truncated_at_commas():
    rules = {r["id"]: r for r in CDF["rules"]}
    assert rules["R-ID-01"]["text"].endswith("row-number based")
    assert "ADR-014" in CUSTOMER["rules"][0]["reason"]


def test_unknown_view_raises():
    with pytest.raises(KeyError):
        ontology.rules_for("cx_enterprise.Nope", "custom-extractor", CDF, CUSTOMER)


def test_override_of_unknown_rule_is_rejected():
    bad = {**CUSTOMER, "overrides": [{"rule": "R-NOPE", "note": "x"}]}
    with pytest.raises(ValueError):
        ontology.validate(CDF, bad)


def test_override_without_reason_is_rejected():
    bad = {**CUSTOMER, "overrides": [{"rule": "R-ID-01", "note": ""}]}
    with pytest.raises(ValueError):
        ontology.validate(CDF, bad)


def test_customer_toolkit_block_is_required():
    bad = {**CUSTOMER, "toolkit": {"repo": "x", "modules_root": "modules"}}
    with pytest.raises(ValueError):
        ontology.validate(CDF, bad)


def test_reuse_rule_applies_to_every_pattern():
    for pattern in ("standard-extractor", "custom-extractor"):
        assert "R-REUSE-01" in ids(ontology.rules_for("cx_enterprise.Pump", pattern, CDF, CUSTOMER))
