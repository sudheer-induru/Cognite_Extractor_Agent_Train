---
name: build-cdf-function
description: Write any custom extractor as a Cognite Toolkit Function inside the module from the plan. Use when pattern_skill is build-cdf-function.
---

# Build a CDF Function extractor

This is the custom-extractor pattern for this Toolkit project. `cdf deploy` ships the function folder.
Do not create `extractors/` or `modules/sourcesystem/`. Do not use cognite-extractor-utils.

Read `/plans/<external_id>.md` first. Write files only at the paths in that plan.

## Where the code goes (R-FN-01, R-FN-02)

```
<toolkit_module>/functions/<external_id>/handler.py
<toolkit_module>/functions/<external_id>/requirements.txt
<toolkit_module>/functions/functions.Function.yaml    append one list item; do not remove existing functions
<toolkit_module>/functions/schedules.Schedule.yaml    only when the plan has a schedule
```

`<toolkit_module>` and `<external_id>` come from `plan_extractor`. The folder name equals `externalId`.
`functionPath` is `./handler.py`. Runtime is `py311`.

Copy `template.py` from this skill folder to `handler.py`, then replace the marked settings.
Copy this `requirements.txt` beside it:

```
cognite-sdk==7.89.0
```

Add another dependency only when the source client needs it.

## What to change in handler.py

- `KEY_FIELDS`: source columns that form the row key, in order (R-FN-04).
- `DESTINATION`: the plan destination, one of `raw`, `datapoints`, `instances`.
- `PIPELINE_EXTERNAL_ID`: the plan's `pipeline_external_id`, or `None` when the plan has none.
- `RAW_DB` and `RAW_TABLE`: from the plan `raw` block when destination is `raw`.
- `read_source`: the plan's access method. Return a list of dicts. No credentials in this file (R-FN-03).
- Delete the destination writers the plan does not use.

`handle(client, data)` stays the entry point. `client` is the CogniteClient the platform injects.
Do not construct another client.

## Register the function

Append to `functions.Function.yaml` if that file already exists. Create it if it does not.
Do not change existing list items.

```yaml
- name: <plan name>
  externalId: <external_id>
  owner: Bootcamp Team
  description: <one line from the plan>
  metadata:
    version: "1.0"
  runtime: py311
  functionPath: ./handler.py
  dataSetExternalId: {{ <dataset_variable> }}
```

`<dataset_variable>` is the plan field, for example `icapi_ds_external_id`.

When the plan includes `schedule`, append one item to `schedules.Schedule.yaml`:

```yaml
- name: <plan name>
  functionExternalId: <external_id>
  cronExpression: <schedule>
  data: {}
  authentication:
    clientId: {{ <schedule_client_id_variable> }}
    clientSecret: {{ <schedule_client_secret_variable> }}
```

Use the variable names from the plan. Never write a secret value.

## Module already exists (`module_exists` true, `new_module` false)

Add the function files above. Do not rewrite `module.toml`, the auth group, or `config.<env>.yaml`.

When `pipeline_external_id` is set and `extraction_pipelines/<pipeline_external_id>.ExtractionPipeline.yaml`
is missing, add it. Do not add a pipeline `.config.yaml` (R-FN-06).

```yaml
externalId: <pipeline_external_id>
name: <plan name>
description: <plan name>
dataSetExternalId: {{ <dataset_variable> }}
source: <source or external_id>
```

When destination is `raw` and the table is not already declared, add `raw/<db>.<table>.Table.yaml`
with `dbName` and `tableName` from the plan. Match `rawTables` on the pipeline to that db and table (R-TK-05).

## New module (`new_module` true)

Create `<toolkit_module>/module.toml` from the build-toolkit-module template.
Add `<selected_path>` under `selected` in every file in the plan's `config_files`. Do not replace those files.
Add variables for the new module next to the other bootcamp modules:

```yaml
<module>:
  <dataset_variable>: ds_<module>
  <schedule_client_id_variable>: ${<MODULE>_CLIENT_ID}
  <schedule_client_secret_variable>: ${<MODULE>_CLIENT_SECRET}
```

Secret values exist only as `${ENV_VAR}` (R-TK-07). Then add the data set, auth group, function, and,
when the destination needs them, the RAW table and extraction pipeline. Reuse the YAML shapes in
`build-toolkit-module/templates/resources.yaml.md`, with paths from the plan.

## Tests

Do not put tests inside the function folder. The tester writes them to `/tests/extractors/`.

## Plan file

Write `/plans/<external_id>.md` with: repo check status, external id, destination, pattern skill,
toolkit module, selected path, handler path, dataset variable, pipeline external id, schedule,
RAW db and table, and the blocker rule ids.
