"""CDF Function extractor. Set the constants and read_source for the plan. Keep handle().

The folder name is the function external id. Cognite calls handle(client, data).
Do not construct a CogniteClient here. Do not put secrets in this file.
"""
from cognite.client import CogniteClient
from cognite.client.config import global_config
from cognite.client.data_classes import ExtractionPipelineRun, Row

global_config.disable_pypi_version_check = True

# Source columns that identify one row, in order. A missing value makes row_key return None.
KEY_FIELDS = ()

# Plan destination: "raw", "datapoints", or "instances".
DESTINATION = "raw"

# Plan pipeline_external_id, or None when the plan does not report runs.
PIPELINE_EXTERNAL_ID = None

# Used only when DESTINATION is "raw".
RAW_DB = None
RAW_TABLE = None


def row_key(row):
    parts = [row.get(field) for field in KEY_FIELDS]
    if not KEY_FIELDS or any(part in (None, "") for part in parts):
        return None
    return "-".join(str(part) for part in parts)


def read_source(data):
    """Return a list of dicts from the source described in the plan."""
    raise NotImplementedError


def write_raw(client, rows):
    accepted = []
    rejected = 0
    for row in rows:
        key = row_key(row)
        if key is None:
            rejected += 1
            continue
        accepted.append(Row(key=key, columns={**row, "externalId": key}))
    if accepted:
        client.raw.rows.insert(RAW_DB, RAW_TABLE, accepted, ensure_parent=True)
    return len(accepted), rejected


def write_datapoints(client, rows):
    accepted = []
    rejected = 0
    for row in rows:
        if row.get("timestamp") in (None, "") or not row.get("external_id"):
            rejected += 1
            continue
        accepted.append(row)
    if accepted:
        client.time_series.data.insert_multiple(datapoints=accepted)
    return len(accepted), rejected


def write_instances(client, rows):
    accepted = []
    rejected = 0
    for row in rows:
        if row_key(row) is None:
            rejected += 1
            continue
        accepted.append(row)
    if accepted:
        client.data_modeling.instances.apply(nodes=accepted)
    return len(accepted), rejected


WRITERS = {
    "raw": write_raw,
    "datapoints": write_datapoints,
    "instances": write_instances,
}


def report_run(client, status, message=None):
    if not PIPELINE_EXTERNAL_ID:
        return
    client.extraction_pipelines.runs.create(
        run=ExtractionPipelineRun(
            extpipe_external_id=PIPELINE_EXTERNAL_ID,
            status=status,
            message=str(message) if message is not None else None,
        )
    )


def handle(client: CogniteClient = None, data=None):
    data = data or {}
    counts = {"read": 0, "written": 0, "rejected": 0, "failed": 0}
    report_run(client, "seen")
    try:
        rows = read_source(data)
        counts["read"] = len(rows)
        written, rejected = WRITERS[DESTINATION](client, rows)
        counts["written"] = written
        counts["rejected"] = rejected
        print(f"run complete: {counts}")
        report_run(client, "success", counts)
    except Exception as exc:
        counts["failed"] = counts["read"] or 1
        print(f"run failed: {counts} {exc}")
        report_run(client, "failure", exc)
        raise
    return counts
