# CDF Extractor Agent

An LLM agent that turns a plain-language request such as *"Pull temperatures from the plant weather API into CDF datapoints"* into a reviewed **Cognite Toolkit** function. The source does not have to be listed in advance. For this bootcamp repo the function is written where `cdf deploy` already ships code.

It is built on [Deep Agents](https://github.com/langchain-ai/deepagents). The agent does not rely on the model's memory for rules. Patterns, rules and customer facts live in YAML, and the agent looks them up through tools.

> **Status:** prototype. Customer values in `ontology/customer-x.yaml` are placeholders. The Deep Agents imports in `agent.py` are marked "verify names against your deepagents version". The repo has no dependency file yet (see [Requirements](#requirements)).

## Contents

- [What it produces](#what-it-produces)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Quick start (users)](#quick-start-users)
- [Safety guarantees](#safety-guarantees)
- [Project layout](#project-layout)
- [Developer guide](#developer-guide)
- [IAS image repository](#ias-image-repository)
- [Troubleshooting](#troubleshooting)

## What it produces

Everything is written into the customer's **target Toolkit repo**, never into this project:

For this repo (`ontology/ice-cream.yaml`), a new custom extractor is two parts:

```
extractors/<source>/                      the extractor process (not deployed by Toolkit)
  pyproject.toml
  src/<source>_extractor/extractor.py
ice-cream-dataops/modules/bootcamp/<module>/
  extraction_pipelines/<pipeline>.ExtractionPipeline.yaml
  extraction_pipelines/<pipeline>.config.yaml    remote config CDF stores for that pipeline
  raw/                                           RAW table the extractor writes
```

`cdf deploy --env=test` publishes the pipeline, config, and RAW table to `cdf-bootcamp-71-test`.
You then run the extractor process with that project's credentials. It downloads the remote config.
The password stays an environment variable.

Sources already marked `cdf-function` in the customer file, such as the ice cream API datapoints
loader, stay functions. A new module is created only when the plan says `new_module`.

The agent **never runs `cdf deploy`**. You review the output and deploy it yourself.

## How it works

```
 request ──▶ Orchestrator
               │ 1. extractor-writer   plan_extractor → check repo → read rules → write extractor + pipeline
               │ 2. extractor-tester   cdf build + unit tests
               │ 3. extractor-reviewer check every rule, read-only, ends with "BLOCKERS: N"
               └ 4. BLOCKERS > 0? send findings back to the writer (max 3 rounds)
```

Three tools back the agents:

| Tool | Purpose |
|---|---|
| `plan_extractor(...)` | Plans any custom extractor and returns the package path plus the pipeline files Toolkit deploys |
| `resolve_target(source, table)` | Maps a source table already in the customer file |
| `rules_for(view, pattern)` | Lists the core and customer rules that apply, with overrides |
| `existing_for(source)` | Checks the repo for existing work: `none`, `partial` or `exact` |

If `existing_for` returns **`partial`**, the agent stops and reports what it found. It does not build a second module.

## Requirements

- Python 3.10+
- `deepagents`, `langchain-core`, `pyyaml` (`pytest` for tests). No versions are pinned yet; pin them once the Deep Agents API is confirmed.
- An Anthropic API key in `ANTHROPIC_API_KEY` (the default model is `anthropic:claude-sonnet-4-6`)
- `git`
- Cognite Toolkit CLI (`cdf`) for the build step. Without it the tester marks `R-TK-09` as *not run*, and the reviewer counts that as a failure.
- A sandboxed execution backend for production runs. `LocalShellBackend` is for trusted local development only.

## Quick start (users)

1. **Prepare the target repo.** It must be a local clone of the customer's Toolkit repo, on a **working branch** (not `main` or `master`) with **no uncommitted changes**, and its `origin` remote must match the customer file's `toolkit.repo`.

2. **Set your credentials.**
   ```bash
   export ANTHROPIC_API_KEY=...
   export CDF_TARGET_REPO=/path/to/customer-toolkit-repo   # or pass --repo
   ```

3. **Run the agent** from this directory. Check out a working branch first. `main` is refused.
   ```bash
   python agent.py --request "Pull temperatures from the plant weather API into CDF datapoints"
   ```
   That uses `ontology/ice-cream.yaml` and the workspace that contains `ice-cream-dataops/`.
   Pass `--customer` and `--repo` to point at another Toolkit project.

4. **Read the result.** The final message contains the review table (Rule | Result | Finding) and the paths of the module and extractor code. Look at `git diff` in the target repo, then review, commit and deploy through your normal process.

**Reading the review.** Rules are reported by ID (for example `R-TK-03`). `BLOCKERS: 0` means no blocker failed. `N/A (view not in repo)` for `R-MODEL-01` and `R-MODEL-02` means the view's Toolkit YAML wasn't in the repo, so those rules were not checked.

## Safety guarantees

- **One customer per run.** The agent uses only the named customer's facts.
- **Fail fast.** A bad customer file, the wrong repo, a protected branch or a dirty tree stops the run before the model is called.
- **No pattern switching.** The customer file chooses `standard-extractor` or `custom-extractor`. The agent never changes it.
- **No secrets in files.** Secrets appear only as `${ENV_VAR}` placeholders.
- **Read-only agent assets.** Skills, rules and memory are mounted under `/agent/` with write denied. The reviewer cannot write anywhere.
- **No deployment.** `cdf deploy` is never run.

## Project layout

```
agent.py            Toolkit extractor command
toolkit/            customer facts, plans, repo checks, and agent tools
ias/                image agent, configuration agent, and the master that runs both
cursor_run.py       shared Cursor setup
AGENTS.md           standing instructions loaded as the agent's memory
ontology/           customer and rule YAML
skills/             step-by-step playbooks
tests/              pytest suite
docs/               design notes
```

## Developer guide

### Run the tests

```bash
pip install pytest pyyaml
python -m pytest -q
```

The suite covers the deterministic code (`ontology.py`, `repo.py`). It does not call a model. Prompts, skills and subagent behaviour are not covered by automated tests.

### Add a customer

1. Copy `ontology/customer-x.yaml` to `ontology/<customer>.yaml`.
2. Fill in:
   - `spaces`: space → layer (`source`, `enterprise` or `solution`)
   - `toolkit`: `repo`, `modules_root`, `extractors_root`, `environments`
   - `sources`: each with a `pattern` and `access`
   - `targets`: view, `implements`, `from` (source and table), `id_convention`, `raw`
   - customer `rules`, and `overrides` (each needs a `note` giving the reason)
3. Run with `--customer ontology/<customer>.yaml`. `ontology.validate` rejects unknown patterns, unknown sources, undeclared spaces and overrides of unknown rules.

### Add or change a rule

Edit `ontology/cdf.yaml` (or the customer file for `CX-*` rules). Each rule needs:

| Field | Values |
|---|---|
| `id` | unique, for example `R-TK-10` |
| `severity` | `blocker` or `warning` |
| `check` | `static`, `unit`, `data` or `review` |
| `applies_to` | scopes: `global`, `layer:<l>`, `view:<v>`, `concept:<c>`, `pattern:<p>`, `source:<s>` |
| `text` | the requirement |

Rules are picked up automatically by `rules_for`. If the rule needs a new test or review step, update the matching skill in `skills/`. Add a test to `tests/test_ontology.py` for any new scope logic.

### Add a pattern

Add it under `patterns:` in `cdf.yaml` with an `id`, `description` and `skill`. Write the skill in `skills/<name>/SKILL.md`, and add rules scoped to `pattern:<id>`.

### Edit skills and prompts

- Skills are markdown with `name` and `description` frontmatter. The description decides when a subagent loads it.
- The Toolkit orchestrator prompt is in `agent.py`. The IAS prompts are in `ias/image_agent.py` and `ias/config_agent.py`. Standing rules are in `AGENTS.md`.
- Reference rules by ID in skills. Do not copy rule text, so there is one source of truth.

### Design notes

- Anything that can be deterministic stays in plain Python (`ontology.py`, `repo.py`), not in prompts.
- Writer, tester and reviewer are separate so the reviewer is independent and read-only.
- `skills/build-toolkit-module/templates/` holds the Toolkit file templates the writer copies.

## IAS image repository

The IAS commands live in the `ias` package. `agent.py` and `toolkit/` are the Toolkit extractor. `ias/images.py` and `ias/config.py` hold the repository changes those commands make. Both agents read `ontology/ice-cream.yaml`. The component shape is stored in this project, so the person running it does not need a reference copy of either repository. They do need git access to push the branches.

```yaml
images:
  repo: TotalEnergiesCode/ep-sdp-cdf-ias-images
  checkout: /path/to/ep-sdp-cdf-ias-images
config:
  repo: TotalEnergiesCode/ep-sdp-cdf-ias-extractors
  checkout: /path/to/ep-sdp-cdf-ias-extractors
  environment: DEV
  component: mysql-orders
  deployment:
    datasource: ORDERS
    subsource: main
    description: mysql orders dev
    frequency: "0 */2 * * *"
    site: DENMARK
    location: HQ
    cognite_project: data-platform-europe-dev
    status: active
    extraction_pipeline_id: exp_mysql_orders
    source_url: https://example.invalid/orders
    username_secret: mysql-orders-user
    password_secret: mysql-orders-password
    tables:
      - orders
```

```bash
python -m ias.image_agent \
  --request "Add an extractor that reads MySQL orders into CDF RAW"

python -m ias.config_agent \
  --request "Add the DEV configuration for the MySQL orders extractor"

python -m ias.master \
  --request "Add an extractor that reads MySQL orders into CDF RAW"
```

`images.repo` and `config.repo` are `owner/name`. Each `checkout` is the local clone of that repository. Pass `--repo` to one agent when its checkout field is empty. `python -m ias.master` uses both checkout fields and runs the image agent first. If that run does not finish, the configuration agent does not start.

While it runs, each command prints timestamped progress lines: the master's step, each of our tools with its result (`tool` / `done` / `FAIL`), the model's edits and shell commands (`model ...`), short notes from the model (`model says`), and the git branch, commit, and push. At the end the master prints the link that opens each pull request. Set `CDF_AGENT_LOG=debug` to also see the files the model reads.

The image checkout must be a clean `main` whose `origin` matches `images.repo`. That agent branches `feat/<component>`, pushes it, and prints the link that opens the pull request. It does not touch the configuration repository.

The configuration checkout must be a clean `main` whose `origin` matches `config.repo`. That agent branches `feat/<component>-config` and writes only under `DEV/`: the template, the env file, and one `extractors.csv` row. `environment` must be `DEV`. Secret fields are Key Vault secret names. `PROD/` is not written. The pull request says to run `make configs` so the generated trees can be regenerated.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `target repo remote ... does not match customer repo` | Wrong clone, or `toolkit.repo` in the customer file is still a placeholder |
| `target repo is on protected branch` | Check out a working branch first |
| `target repo has uncommitted changes` | Commit or stash before running |
| `override targets unknown rule` / `needs a reason in 'note'` | Fix the `overrides` block in the customer file |
| `no target for <source>.<table>` | Add a `targets` entry for that table |
| `ImportError` from `deepagents` | Imports in `agent.py` don't match your installed version |
| `R-TK-09` reported as not run | The `cdf` CLI isn't installed |
| Run stops with a partial match | Existing code for the source lives elsewhere; tell the agent which to extend |
