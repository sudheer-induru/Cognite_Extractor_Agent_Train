---
name: add-ias-extractor-config
description: Add the DEV configuration for one extractor image and open that pull request. Use after the image pull request, against the repository in config.repo. Never write PROD.
---

# Add IAS extractor configuration

The repository and the DEV deployment come from the customer file (`config.repo`, `config.component`, `config.deployment`). Do not invent a site, a schedule, a CDF project, or a secret value.

This run opens **one** pull request into `main` of `config.repo`. It writes only under `DEV/`.

## Steps

1. Call `plan_ias_config`. Use the component name it returns. Do not choose another one.
2. Call `scaffold_ias_config`. It writes:
   - `DEV/templates/<component>/generic.j2`
   - `DEV/env/<component>/<LOCATION>_<SITE>_<DATASOURCE>_<SUBSOURCE>_d.env`
   - one row in `DEV/extractors.csv`
3. Call `open_config_pr`. It commits and pushes `feat/<component>-config` over SSH and returns
   `open_pull_request_at`, the GitHub link that opens the pull request. Report that link.

Do not create or edit anything under `PROD/`. Do not hand-edit `baseconfigs/`, `acajobdefs/`, `acaappdefs/`, `serviceconfigs/`, or `openshiftdefs/`. Say in the pull request that `make configs` still has to regenerate those DEV files.

Secrets in the env file are Key Vault secret names. Do not put a password in a file.
