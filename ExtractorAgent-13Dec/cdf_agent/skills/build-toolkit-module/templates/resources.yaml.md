# Resource templates

Each block is one file. File name in the heading.

## data_sets/<source>.DataSet.yaml
```yaml
- externalId: {{ dataset_external_id }}
  name: <source> source data
  description: Data landed from <source> by the <source> extractor
```

## raw/<source>.Database.yaml
```yaml
dbName: {{ raw_db }}
```

## raw/<source>.<table>.Table.yaml
```yaml
dbName: {{ raw_db }}
tableName: {{ raw_table }}
```

## auth/<source>.extractor.Group.yaml
```yaml
name: gp_extractor_<source>
sourceId: {{ extractor_group_source_id }}
metadata:
  origin: cognite-toolkit
capabilities:
  - dataSetsAcl:
      actions: [READ]
      scope:
        idScope: { ids: ["{{ dataset_external_id }}"] }
  - rawAcl:
      actions: [READ, WRITE]
      scope:
        tableScope:
          dbsToTables:
            {{ raw_db }}: []
  - extractionPipelinesAcl:
      actions: [READ]
      scope:
        idScope: { ids: ["{{ pipeline_external_id }}"] }
```

## extraction_pipelines/<source>.ExtractionPipeline.yaml
```yaml
externalId: {{ pipeline_external_id }}
name: src:<source>
dataSetExternalId: {{ dataset_external_id }}
description: <pattern> extractor for <source>
rawTables:
  - dbName: {{ raw_db }}
    tableName: {{ raw_table }}
source: <source>
schedule: <Continuous | On trigger | cron>
metadata:
  origin: cognite-toolkit
```

## extraction_pipelines/<source>.config.yaml
Same base name as the pipeline file. `config:` is checked by the extractor, not the Toolkit.
```yaml
externalId: {{ pipeline_external_id }}
description: Remote configuration for the <source> extractor
config:
  # Pattern-specific. See build-standard-extractor or build-custom-extractor.
```

## transformations/<source>_<table>.Transformation.yaml
```yaml
externalId: tr_<source>_<table>
name: <source>:<table> to <view>
dataSetExternalId: {{ dataset_external_id }}
ignoreNullFields: true
isPublic: true
conflictMode: upsert
destination:
  type: nodes
  view:
    space: {{ schema_space }}
    externalId: {{ view_external_id }}
    version: {{ view_version }}
  instanceSpace: {{ instance_space }}
authentication:
  clientId: ${TRANSFORMATION_CLIENT_ID}
  clientSecret: ${TRANSFORMATION_CLIENT_SECRET}
```

## transformations/<source>_<table>.sql
Same base name as the YAML. Read from `{{ raw_db }}.{{ raw_table }}` via `` `{{ raw_db }}`.`{{ raw_table }}` ``.
```sql
select
  concat(<id convention from the plan>) as externalId,
  -- one line per view property, from the source column
  <...>
from `{{ raw_db }}`.`{{ raw_table }}`
```

## config.<env>.yaml
```yaml
environment:
  name: <env>
  project: <change_me>
  type: <dev | staging | prod>
  selected:
    - modules/sourcesystem/<source>
variables:
  modules:
    sourcesystem:
      <source>:
        extractor_group_source_id: <change_me>
```
