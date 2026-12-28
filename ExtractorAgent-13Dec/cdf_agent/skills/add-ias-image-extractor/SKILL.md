---
name: add-ias-image-extractor
description: Add one new extractor image to ep-sdp-cdf-ias-images and open the development pull request. Use when the task is a new component in that repository. Configuration for a deployment is a later pull request.
---

# Add an IAS image extractor

The pattern lives in this skill and in `templates/`. Do not look for a local checkout of
`ep-sdp-cdf-ias-images` to copy from. The person running the agent has git access to that
repository and nothing else.

This run opens **one** pull request into `main` of the repository named by `images.repo`
in the customer file (`images.repo`). It adds a top-level component that builds its own Docker image. It does not
add schedules, CDF project names, site names, or secret values. Those belong to a second
pull request once a configuration repository is provided. Say that in the pull request
body and stop there.

## Steps

1. Call `plan_ias_component(name, summary)` with a short component name (for example
   `mysql-orders`) and one sentence describing what the source is.
   - `new`: the tool creates `feat/<component>` from `main`.
   - `in_progress`: keep editing that branch.
   - `exact`: the component is already in the repository. Stop and report the path. Do not add a second copy.
2. Call `scaffold_ias_component(name, summary)`. It writes the component directory:
   image, wrapper, package, tests, and the image workflow's inputs. If `extractor.py`
   already exists, it leaves it alone.
3. Implement the source read in `<component>/<package>/extractor.py`. Replace
   `read_rows`. When you are done, that file must not contain `raise NotImplementedError`.
   Keep row keys equal to the source primary key. Upsert through `RawUploadQueue`.
   Secrets stay in the runtime config as `!keyvault` or `${ENV}`. Do not put a secret,
   a CDF project, a schedule, or a host name that belongs to one deployment in any file.
4. Describe the run in the component `README.md`: what a run does for any deployment.
   The README must not say which environments exist, which project they use, or when they run.
5. Add or extend tests under `<component>/tests/` so the new read is covered with fakes.
   Tests must not call CDF or the source system.
6. Call `register_ias_component(name)`. That wires the image workflow, the release list,
   the test workflow, the root README, the pull request template, and the branching doc.
   Leave the generated component-versions block in the root README unchanged.
7. Call `open_development_pr(name, summary)`. It commits, pushes `feat/<component>` over SSH, and
   returns `open_pull_request_at`, the GitHub link that opens the pull request. Report that link.
   It refuses while `read_rows` is still unimplemented.

Do not run `cdf deploy`. Do not open a configuration pull request in this run.
