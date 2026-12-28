---
name: build-toolkit-module
description: Create the Cognite Toolkit module (data set, RAW tables, access group, extraction pipeline and config, transformation) for one source system. Use for every extractor task, whatever the pattern.
---

# Build the Toolkit module

If the plan's `pattern_skill` is `build-cdf-function`, stop and follow that skill. It places the extractor
in the module the Toolkit already deploys. The layout below is only for `standard-extractor` and
`custom-extractor`.

Read `/plans/<external_id>.md` first (or `/plans/<source>.md` when the plan has no external id). Use the module
path from the plan. If the repo check says `exact`, edit the existing module in place and create only what is
missing. `config.<env>.yaml` files usually exist already: add the module to `selected`, do not replace the file.
Templates are in `templates/` in this skill folder. Copy, then replace the `<...>` markers.

## Layout (rules R-TK-01, R-TK-03)
```
/
  config.<env>.yaml            one per environment in the plan; environment values only
  modules/sourcesystem/<source>/
    module.toml
    default.config.yaml        defaults for every {{ variable }} used in the module
    README.md                  purpose, pattern, variables, deploy steps
    data_sets/<source>.DataSet.yaml
    raw/<source>.Database.yaml and <source>.<table>.Table.yaml
    auth/<source>.extractor.Group.yaml
    extraction_pipelines/<source>.ExtractionPipeline.yaml
    extraction_pipelines/<source>.config.yaml
    transformations/<source>_<table>.Transformation.yaml and .sql
```
Custom extractors also get `/extractors/<source>/` (see build-custom-extractor).
The Toolkit reads only the resource directories above; keep code out of `modules/`.

## Steps
1. Create `module.toml` and `default.config.yaml`. Put every environment value (project, spaces, data set,
   hostnames, group sourceId) in `default.config.yaml` and reference it as `{{ variable }}` (R-TK-02).
2. Declare the data set, the RAW database and the table(s) from the plan's `raw` block (R-TK-05).
3. Declare an access group for the extractor: write on its data set and its RAW database only (R-TK-06).
4. Write the `ExtractionPipeline.yaml` with `dataSetExternalId` and `rawTables` (R-TK-04). Write the `.config.yaml`
   with the same base name. Its `config:` content depends on the pattern: see build-standard-extractor or
   build-custom-extractor.
5. Write the transformation (R-TK-08): SQL reads the RAW table and maps to the target view using the plan's ID
   convention. The `.Transformation.yaml` points at the view and the data set.
6. Secrets appear only as `${ENV_VAR}` placeholders (R-TK-07). Never put a value in `default.config.yaml`.
7. Write `config.<env>.yaml` for each environment with `environment:` (name, project, type, selected) and
   the module variables that differ from the defaults.
8. Do not run `cdf deploy`. The tester runs `cdf build` (R-TK-09).

Do not copy rule text into YAML comments. Rule IDs only.
