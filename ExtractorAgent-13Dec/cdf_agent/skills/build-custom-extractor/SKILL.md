---
name: build-custom-extractor
description: Write a custom Python extractor on cognite-extractor-utils and the Toolkit pipeline that cdf deploy publishes to the CDF project. Use when the plan's pattern is custom-extractor.
---

# Build a custom extractor

This is a long-running extractor on cognite-extractor-utils. It is not a CDF Function.
`cdf deploy` publishes the pipeline, its remote config, and the RAW table into the CDF project.
The extractor process runs outside CDF and downloads that config when it starts.

If `pattern_skill` is `build-cdf-function`, follow that skill instead. That pattern is only for
sources the customer file already marks as CDF Functions.

Use the paths from the plan. Do not create `modules/sourcesystem/`.

## What lands in the CDF project (R-TK-04, R-CUS-02)

Write these under `toolkit_module` from the plan:

```
<toolkit_module>/extraction_pipelines/<pipeline_external_id>.ExtractionPipeline.yaml
<toolkit_module>/extraction_pipelines/<pipeline_external_id>.config.yaml
<toolkit_module>/raw/<raw_db>.<raw_table>.Table.yaml          when the table is not already declared
```

`<pipeline_yaml>` and `<pipeline_config_yaml>` in the plan are those two files.
`config.<env>.yaml` already selects `ice_cream_api`. Do not rewrite it when `new_module` is false.
When `new_module` is true, add `selected_path` to every file in `config_files` and add the module variables there.

Extraction pipeline:

```yaml
externalId: <pipeline_external_id>
name: <plan name>
description: Custom extractor for <source or external_id>
dataSetExternalId: {{ <dataset_variable> }}
rawTables:
  - dbName: <raw.db>
    tableName: <raw.table>
source: <source or external_id>
```

Remote config. This file is what the project stores for the extractor. Secret values are `${ENV_VAR}` only.

```yaml
externalId: <pipeline_external_id>
description: Remote configuration for the <external_id> extractor
config:
  source:
    # Same fields as the typed config. Example for MySQL:
    host: ${MYSQL_HOST}
    port: 3306
    database: ${MYSQL_DATABASE}
    username: ${MYSQL_USER}
    password: ${MYSQL_PASSWORD}
  raw:
    db: <raw.db>
    table: <raw.table>
  state_store: {}
```

Replace the `source:` fields with the plan's access method. A REST source uses a URL, not MySQL fields.
If the module's auth group lists RAW tables one by one, add `<raw.table>` to that database. The ice cream
group currently allows only `assets` in `ice-cream-factory-db`.

## Extractor package (R-CUS-01, R-CUS-02)

Write the code at `custom_code_dir` from the plan (`extractors/<source>/`). Never put it under `modules/`.

```
extractors/<source>/
  pyproject.toml
  src/<source>_extractor/extractor.py    copy template.py from this skill folder
  tests/test_extractor.py
```

`pyproject.toml` depends on `cognite-extractor-utils` and `cognite-sdk`. Add a database driver only when
the source needs one (`mysql-connector-python` for MySQL).

In `extractor.py`:

1. Keep the `Extractor` class, typed config, state store, and `RawUploadQueue`.
2. Set the source fields to match the pipeline `config.source` block.
3. Build the row key from the source primary key (R-RAW-02). Upsert by that key (R-RAW-01).
4. Point remote config at `pipeline_external_id` so the process loads settings from the CDF project.
5. Log counts read, written, rejected, and failed (R-OBS-01).

In the module `README.md`, add the run command. The process needs the CDF project credentials
(`cdf-bootcamp-71-test` for the test environment) plus the source `${ENV_VAR}` names. No secret values.

Do not copy rule text into code comments. Rule IDs only.
