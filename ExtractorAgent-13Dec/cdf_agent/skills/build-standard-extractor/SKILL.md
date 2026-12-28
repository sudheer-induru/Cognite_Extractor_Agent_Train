---
name: build-standard-extractor
description: Configure a Cognite-provided extractor (SAP, DB, OPC UA, PI and others) through the extraction pipeline config. Use when the plan's pattern is standard-extractor. Write no extraction code.
---

# Build with a standard extractor

Run `build-toolkit-module` first for everything except the `config:` content. This skill only fills that in.

## Steps
1. Pick the Cognite extractor that fits the plan's source type and access method
   (for example the SAP extractor for OData). If none fits, stop and report it. Do not
   switch to custom code yourself; the customer chooses that pattern (R-STD-01).
2. Start from the matching library module (`cdf_sap_extractor`, `cdf_db_extractor`) if it is in
   the project; adapt it and list every change from it in the module `README.md` (R-STD-02).
   If it is not in the project, write the config from the extractor's documented schema.
3. Fill `extraction_pipelines/<source>.config.yaml` `config:` with the extractor's own settings:
   source connection, the table or entity to read, the RAW destination from the plan, logger.
   - Connection details come from variables or `${ENV_VAR}` (R-TK-02, R-TK-07).
   - Use the access method and auth from the plan exactly.
   - Keep RAW close to source shape (R-RAW-03).
4. Keep the extractor's own run reporting to the extraction pipeline enabled (R-OBS-01).
5. State in `README.md` how the extractor is run (Docker or service) and which env vars it needs.

Do not copy rule text into config comments. Rule IDs only.
