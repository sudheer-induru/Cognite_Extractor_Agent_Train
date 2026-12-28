---
name: resolve-target
description: Map an extraction task (source system and table) to the target CDF view, extractor pattern, Toolkit module path and access method. Use at the start of any extractor or RAW load task.
---

# Resolve target

Use this at the start of every extractor task. The source does not have to be in the customer file.

1. From the request, take the external id if the user gave one, otherwise a source and a table.
   Take the destination (`raw`, `datapoints` or `instances`) and the module when the user named one.
2. Call `plan_extractor(...)` with those values. Leave empty arguments empty so declared targets keep
   their destination and function id. This works for a source the customer file has never seen.
3. Call `existing_for(source, external_id, module)` with the values from the plan (R-REUSE-01):
   - `exact`: that function folder already exists. Edit it. Do not add a second copy.
   - `none` and `module_exists`: add the function inside that module. Do not create another module.
   - `none` and `new_module`: create the module at `toolkit_module` and select `selected_path`.
   - `partial`: stop. Report `function_yaml` and `other_modules_for_source`. Do not build.
4. Call `rules_for(view, pattern)`. If the plan has no view, pass an empty view.
5. Write the plan to `/plans/<external_id>.md` with every path and convention `plan_extractor` returned,
   the repo status, and the blocker rule ids.
6. If `plan_extractor` raises, stop and report the error. Do not invent a path.
7. Follow `pattern_skill` from the plan. Do not switch the pattern.
