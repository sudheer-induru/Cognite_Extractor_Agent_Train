---
name: review-against-rules
description: Review a generated Toolkit module and extractor against the applicable core and customer rules and produce a report keyed by rule ID. Use as the final step before declaring work done.
---

# Review against rules

You review only. Do not edit code.

1. Call `rules_for(view, pattern)` and `existing_for(source, external_id, module)` using the plan.
   Check R-REUSE-01: an existing external id was edited in place. A new external id was added to the
   existing module instead of a second module. Read the override note when one is present.
2. Read the plan `/plans/<external_id>.md`. For `cdf-function`, read the plan's `handler`, `function_yaml`,
   `toolkit_module`, and `config_files`. For `custom-extractor`, read `/extractors/<source>/`.
   Also read `/plans/<external_id>.RESULT.txt`.
3. For each rule, decide Pass, Fail or Warn using the rule's check type. Cite the file and line.
   For R-TK-04 and R-TK-05, compare the pipeline, config, RAW and transformation files against each other.
   R-TK-04 does not apply to `cdf-function`. A CDF Function must not have a pipeline `.config.yaml`.
4. Return a table: Rule | Result | Finding. Include customer rules and any override note.
5. Rules R-MODEL-01 and R-MODEL-02 govern view definitions. If the target view's Toolkit YAML is not in the repo,
   report them as `N/A (view not in repo)`. R-TK-08 is `N/A` when the plan destination is datapoints and the
   plan has no target view. Do not mark these Pass and do not count them.
6. End with `BLOCKERS: <count>`. Any failed blocker rule counts. Any other blocker that was not run counts as failed.
