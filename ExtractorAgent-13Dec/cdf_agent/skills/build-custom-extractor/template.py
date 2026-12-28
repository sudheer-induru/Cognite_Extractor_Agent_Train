"""Custom extractor template on cognite-extractor-utils. Replace the TODOs; keep the structure.

Check the Extractor and upload queue signatures against the installed cognite-extractor-utils
version; they change between major versions.
"""
import logging
from dataclasses import dataclass

from cognite.client.data_classes import Row
from cognite.extractorutils import Extractor
from cognite.extractorutils.configtools import BaseConfig, StateStoreConfig
from cognite.extractorutils.uploader import RawUploadQueue

log = logging.getLogger("extractor")
BATCH_SIZE = 1000


@dataclass
class SourceConfig:
    # Match the pipeline config `source:` block. No secret values in this file.
    # MySQL example: host, port, database, username. Password stays ${MYSQL_PASSWORD} in the config.
    host: str
    database: str
    username: str


@dataclass
class RawConfig:
    db: str
    table: str


@dataclass
class Config(BaseConfig):
    # Mirrors the `config:` block of extraction_pipelines/<source>.config.yaml.
    source: SourceConfig
    raw: RawConfig
    state_store: StateStoreConfig = StateStoreConfig()


def row_key(row):
    # TODO: source primary key columns
    return str(row["EQUNR"])


def instance_id(row):
    # TODO: customer ID convention from the plan, e.g. "{plant}-{equipment_no}"
    return f"{row['WERKS']}-{row['EQUNR']}"


def read_batches(config, states):
    # TODO: use the access method from the plan (for example OData v4).
    # Read from the last high watermark in `states` if the source has a change marker.
    raise NotImplementedError


def run(cognite, states, config, stop_event):
    counts = {"read": 0, "written": 0, "rejected": 0, "failed": 0}
    with RawUploadQueue(cognite, max_queue_size=BATCH_SIZE) as queue:  # batching, retry, backoff
        for batch in read_batches(config, states):
            if stop_event.is_set():
                break
            counts["read"] += len(batch)
            for r in batch:
                if not r.get("EQUNR"):
                    counts["rejected"] += 1
                    continue
                # Upsert by key so a rerun gives the same table state.
                queue.add_to_upload_queue(
                    config.raw.db, config.raw.table, Row(row_key(r), {**r, "externalId": instance_id(r)})
                )
                counts["written"] += 1
        queue.upload()
    # TODO: store the new high watermark in `states` once the upload succeeded, then states.synchronize()
    log.info("run complete: %s", counts)


def main():
    with Extractor(
        name="<source>-extractor",
        description="<source> to CDF RAW",
        config_class=Config,
        version="0.1.0",
        run_handle=run,
        # Remote config: load extraction_pipelines/<pipeline>.config.yaml from the CDF project.
        # TODO: set the config type to remote and the pipeline external id from the plan.
    ) as extractor:
        extractor.run()


if __name__ == "__main__":
    main()
