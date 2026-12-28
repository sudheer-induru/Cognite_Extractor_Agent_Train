---
name: write-extractor-tests
description: Test a generated Toolkit project. Runs cdf build for every pattern and writes unit tests for custom extractors. Use after the module and extractor have been written.
---

# Write extractor tests

1. Call `rules_for(view, pattern)` and list the rules whose check is `unit`.
2. Toolkit build (R-TK-09, every pattern): from the repo root run `cdf build --env=<env>` for each
   environment in the plan. If the Toolkit CLI is not installed, say so and mark R-TK-09 as not run.
   Never run `cdf deploy`.
3. Pattern `cdf-function`: write `/tests/extractors/test_<external_id>.py`. Do not put tests inside
   `functions/<external_id>/` or they will be deployed. Cover R-FN-04 and R-FN-05:
   - `row_key` is stable for the same row and is `None` when a key field is missing;
   - writing the same sample batch twice leaves the same destination state.
   Import the handler by putting its directory on `sys.path`. Use a fake client. Never call a real CDF project.
4. Pattern `custom-extractor`: create `/extractors/<source>/tests/test_extractor.py` with one test per
   unit rule (key and instance id, including a null key, and a replay of one sample batch).
   Use an in-memory fake for the RAW upload queue.
5. Save all output to `/plans/<external_id>.RESULT.txt`.
6. Report failures by rule ID.
