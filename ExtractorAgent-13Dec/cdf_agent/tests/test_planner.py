import ast
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from toolkit import ontology, planner  # noqa: E402

ROOT = Path(__file__).parent.parent
CDF = ontology.load(ROOT / "ontology" / "cdf.yaml")
ICE = ontology.load(ROOT / "ontology" / "ice-cream.yaml")


def test_ice_cream_customer_is_valid():
    ontology.validate(CDF, ICE)


def test_known_datapoints_extractor_lands_on_the_existing_function():
    plan = ontology.resolve_target("ice_cream_factory_api", "datapoints", ICE, CDF)
    assert plan["pattern"] == "cdf-function"
    assert plan["pattern_skill"] == "build-cdf-function"
    assert plan["external_id"] == "icapi_datapoints_extractor"
    assert plan["destination"] == "datapoints"
    assert plan["new_module"] is False
    assert plan["custom_code_dir"] == (
        "ice-cream-dataops/modules/bootcamp/ice_cream_api/functions/icapi_datapoints_extractor"
    )
    assert plan["function_yaml"].endswith("functions/functions.Function.yaml")
    assert plan["selected_path"] == "modules/bootcamp/ice_cream_api"
    assert plan["dataset_variable"] == "icapi_ds_external_id"
    assert plan["pipeline_external_id"] == "ep_icapi_datapoints"


def test_unknown_source_uses_the_default_module():
    plan = planner.plan_custom_extractor(
        {
            "external_id": "weather_readings",
            "destination": "datapoints",
            "source": "weather_api",
            "source_type": "rest",
        },
        ICE,
        CDF,
    )
    assert plan["module"] == "ice_cream_api"
    assert plan["new_module"] is False
    assert plan["pattern"] == "custom-extractor"
    assert plan["pattern_skill"] == "build-custom-extractor"
    assert plan["custom_code_dir"] == "extractors/weather_api"
    assert plan["pipeline_config_yaml"] == (
        "ice-cream-dataops/modules/bootcamp/ice_cream_api/extraction_pipelines/"
        "ep_weather_readings.config.yaml"
    )
    assert plan["config_files"] == [
        "ice-cream-dataops/config.test.yaml",
        "ice-cream-dataops/config.prod.yaml",
    ]


def test_new_module_is_under_bootcamp_not_sourcesystem():
    plan = planner.plan_custom_extractor(
        {
            "external_id": "lab_samples",
            "destination": "raw",
            "module": "quality_lab",
            "source": "lims",
            "table": "samples",
        },
        ICE,
        CDF,
    )
    assert plan["new_module"] is True
    assert plan["selected_path"] == "modules/bootcamp/quality_lab"
    assert plan["toolkit_module"] == "ice-cream-dataops/modules/bootcamp/quality_lab"
    assert "sourcesystem" not in plan["toolkit_module"]
    assert plan["raw"] == {"db": "quality-lab-db", "table": "samples"}
    assert plan["dataset_variable"] == "quality_lab_ds_external_id"
    assert plan["pattern"] == "custom-extractor"
    assert plan["custom_code_dir"] == "extractors/lims"
    assert plan["pipeline_yaml"].startswith("ice-cream-dataops/modules/bootcamp/quality_lab/")


def test_source_and_table_derive_an_external_id():
    plan = planner.plan_custom_extractor(
        {"source": "weather_api", "table": "Temperature", "destination": "raw"},
        ICE,
        CDF,
    )
    assert plan["external_id"] == "weather_api_temperature"


def test_bad_external_id_and_destination_are_rejected():
    with pytest.raises(ValueError, match="snake_case"):
        planner.plan_custom_extractor({"external_id": "Ice Cream"}, ICE, CDF)
    with pytest.raises(ValueError, match="destination"):
        planner.plan_custom_extractor(
            {"external_id": "weather_readings", "destination": "files"},
            ICE,
            CDF,
        )


def test_cdf_function_rules_replace_extractor_utils_rules():
    rules = {r["id"] for r in ontology.rules_for(
        "icapi_dm_space.CogniteTimeSeries", "cdf-function", CDF, ICE
    )}
    assert {"R-FN-01", "R-FN-02", "R-FN-04", "R-TK-01", "R-TK-09"} <= rules
    assert "R-CUS-01" not in rules
    assert "R-TK-04" not in rules
    assert "R-REUSE-01" in rules


def test_unlisted_view_still_gets_function_rules():
    rules = {r["id"] for r in ontology.rules_for_unlisted("cdf-function", CDF, ICE)}
    assert "R-FN-01" in rules
    assert "R-MODEL-01" not in rules


def test_handler_template_keeps_the_function_entry_point():
    source = (ROOT / "skills" / "build-cdf-function" / "template.py").read_text()
    tree = ast.parse(source)
    names = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    assert {"handle", "row_key", "read_source", "write_raw", "write_datapoints"} <= names
