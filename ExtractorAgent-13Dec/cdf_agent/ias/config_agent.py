"""Configuration agent.

Reads config.repo and the DEV deployment from the customer file.
Writes the template, the env file, and one extractors.csv row, then opens one pull request.
It writes only under DEV/.
"""
import argparse
import os

from cursor_run import ROOT, api_key, cursor_tool, finish, log, run_with_progress, setup_logging

from . import config as ias_config

PROMPT = """You add the DEV configuration for one extractor image.
The pattern is in the add-ias-extractor-config skill. Do not search for another checkout to copy.
The person running you has push access. They do not have the configuration repository as a reference tree.
The component name and the deployment facts are already in the customer file. Do not invent a site,
a schedule, a CDF project, or a secret value.
For each task:
1. Call plan_ias_config.
2. Call scaffold_ias_config.
3. Call open_config_pr. It commits and pushes the branch. Report the branch and the
   open_pull_request_at link. Do not try to open the pull request another way.
Write only under DEV/. Do not create or edit anything under PROD/.
Do not hand-edit baseconfigs, acajobdefs, acaappdefs, serviceconfigs, or openshiftdefs.
Do not run cdf deploy."""


def run(request, config_repo, model="composer-2.5", settings=None):
    """Add the DEV configuration for one image and open that pull request."""
    from cursor_sdk import Agent, AgentDefinition, AgentOptions, CursorAgentError, LocalAgentOptions

    key = api_key()
    settings = settings or ias_config.load_config_settings()
    config_repo = ias_config.assert_config_repo(config_repo, settings)
    log.info("Config agent: clone %s, origin %s, model %s", config_repo, settings["config_repo"], model)
    log.info("Config agent: component %s, DEV only. The model plans, writes DEV files, then pushes.",
             settings["component"])
    tool_fns = ias_config.make_tools(config_repo, settings)
    names = ("plan_ias_config", "scaffold_ias_config", "open_config_pr")
    custom_tools = {name: cursor_tool(fn) for name, fn in zip(names, tool_fns)}
    message = (
        f"{PROMPT}\n\n"
        f"Read the skill at {ROOT / 'skills' / 'add-ias-extractor-config' / 'SKILL.md'}.\n"
        f"The configuration repository is {settings['config_repo']} from the customer file.\n"
        f"The component name is {settings['component']}.\n\n"
        f"Request:\n{request}"
    )
    try:
        with Agent.create(
            AgentOptions(
                model=model,
                api_key=key,
                name="ias-extractor-config",
                agents={
                    "config-writer": AgentDefinition(
                        description="Writes the DEV template, env file, and extractors.csv row, then opens the pull request.",
                        prompt="Call plan_ias_config, then scaffold_ias_config, then open_config_pr. "
                        "Write only under DEV/. Do not edit PROD/.",
                    ),
                },
                local=LocalAgentOptions(
                    cwd=config_repo,
                    dirs=[ROOT],
                    custom_tools=custom_tools,
                ),
            )
        ) as agent:
            log.info("Config agent: started.")
            result = run_with_progress(agent, message, custom_tools)
    except CursorAgentError as exc:
        raise SystemExit(f"Cursor agent did not start: {exc.message}") from exc
    return finish(result, "Config agent")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Add the DEV configuration and open that pull request.")
    ap.add_argument("--request", required=True, help="What to extract, in plain language")
    ap.add_argument("--repo", help="Local clone of config.repo. Used when config.checkout is empty.")
    ap.add_argument("--customer", default=str(ROOT / "ontology" / "ice-cream.yaml"))
    ap.add_argument("--model", default=os.environ.get("CURSOR_MODEL", "composer-2.5"))
    args = ap.parse_args(argv)
    setup_logging()
    settings = ias_config.load_config_settings(args.customer)
    repo = args.repo or settings["checkout"] or os.environ.get("IAS_CONFIG_REPO", "")
    if not repo:
        raise SystemExit(
            f"Set config.checkout in {args.customer} or pass --repo for a local clone of {settings['config_repo']}."
        )
    run(args.request, repo, model=args.model, settings=settings)


if __name__ == "__main__":
    main()
