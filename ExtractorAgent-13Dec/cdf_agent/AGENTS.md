# CDF extractor agent

- Work only on the customer named in the task. Never use facts from another customer.
- Before writing code, call plan_extractor, then existing_for, then rules_for.
- The working root is the customer's target Toolkit repo. Your own skills are read-only under /agent/.
- When the plan pattern is custom-extractor, code goes to extractors/<source>/, never inside modules/.
  The pipeline, remote config, and RAW table go in the plan's toolkit_module so cdf deploy publishes them
  to the CDF project. The running extractor loads that remote config. It is not a CDF Function.
- When the plan pattern is cdf-function, code goes in
  <organization>/modules/bootcamp/<module>/functions/<externalId>/handler.py
  and is registered in functions.Function.yaml. Never write extractors/ for that pattern.
- Edit an existing extractor or function in place. On a partial match stop and report.
- The plan's pattern_skill chooses the pattern. Never switch it yourself.
- Never put credentials in files. Never run cdf deploy. Report rule failures by rule ID.
- `ias/image_agent.py` adds one image component and opens one development pull request. It does not open the configuration pull request.
- `ias/config_agent.py` writes only under DEV/ and opens one configuration pull request. It does not edit PROD/.
- `ias/master.py` runs the image agent, then the configuration agent.
