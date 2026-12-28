"""Toolkit extractor agent for one customer and one Toolkit repo.

The IAS image and configuration agents are a separate package:
python -m ias.image_agent, python -m ias.config_agent, and python -m ias.master.
"""
import argparse
import os
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend  # verify names against your deepagents version
from deepagents.middleware.filesystem import FilesystemPermission

from cursor_run import ROOT, api_key, cursor_tool, finish, log, run_with_progress, setup_logging
from toolkit import ontology
from toolkit import repo as repo_checks
from toolkit.tools import make_tools

ORCHESTRATOR_PROMPT = """You deliver custom extractors for Cognite Data Fusion as a Cognite Toolkit project,
inside the target repo you are given.
A custom extractor is a cognite-extractor-utils package in extractors/<source>/ plus Toolkit files
the project deploys: extraction pipeline, remote config, and RAW table. cdf deploy publishes those
files into the CDF project. The extractor process runs outside CDF and loads that remote config.
Use build-cdf-function only when the plan's pattern_skill is build-cdf-function.
For each task:
1. Delegate to extractor-writer. It calls plan_extractor for any source (the source does not have to
   be in the customer file), then existing_for, then rules_for, then writes only the paths in the plan.
   If existing_for reports a partial match, stop and report it. Do not build.
   If extractor code already exists, edit it. If the module exists, add the pipeline files there.
   Do not create modules/sourcesystem/. Do not turn a custom-extractor plan into a CDF Function.
2. Delegate to extractor-tester: run cdf build for the plan environments and write and run the tests.
3. Delegate to extractor-reviewer: review against the rules.
4. If the review reports BLOCKERS above 0, send the findings back to extractor-writer
   and repeat. Stop after 3 rounds and report what is still failing.
Finish with the review table, the extractor package path, and the pipeline files that deploy to CDF.
Never change rules yourself. Never run cdf deploy."""

DENY_AGENT_WRITES = FilesystemPermission(operations=["write"], paths=["/agent/**"], mode="deny")


def prepare(customer_file, target_repo=None):
    """Load one customer and refuse the wrong repo, a protected branch, or a dirty tree."""
    target_repo = Path(target_repo or os.environ.get("CDF_TARGET_REPO", "")).resolve()
    cdf = ontology.load(ROOT / "ontology" / "cdf.yaml")
    customer = ontology.load(customer_file)
    ontology.validate(cdf, customer)  # fail fast on a bad customer file
    repo_checks.check_repo(target_repo, customer)  # fail fast on the wrong repo, branch or dirty tree
    tools = make_tools(cdf, customer, target_repo)
    return target_repo, tools


def build_agent(customer_file, target_repo=None, model="anthropic:claude-sonnet-4-6"):
    target_repo, (plan_extractor, resolve_target, rules_for, existing_for) = prepare(
        customer_file, target_repo
    )

    writer = {
        "name": "extractor-writer",
        "description": "Plans any custom extractor, checks the repo, reads the rules and writes the CDF Function.",
        "system_prompt": "Use the resolve-target skill, then the skill named in pattern_skill "
                         "(build-cdf-function, build-standard-extractor or build-custom-extractor). "
                         "Call plan_extractor, existing_for and rules_for before writing anything. "
                         "Write files only at the paths plan_extractor returns.",
        "tools": [plan_extractor, resolve_target, rules_for, existing_for],
        "skills": ["/agent/skills/"],
        "permissions": [DENY_AGENT_WRITES],
    }
    tester = {
        "name": "extractor-tester",
        "description": "Runs cdf build on the Toolkit project and tests custom extractor code.",
        "system_prompt": "Use the write-extractor-tests skill. Report failures by rule ID.",
        "tools": [rules_for],
        "skills": ["/agent/skills/"],
        "permissions": [DENY_AGENT_WRITES],
    }
    reviewer = {
        "name": "extractor-reviewer",
        "description": "Reviews the Toolkit module and extractor against the rules. Read-only.",
        "system_prompt": "Use the review-against-rules skill. You may not edit files.",
        "tools": [rules_for, existing_for],
        "skills": ["/agent/skills/"],
        "permissions": [FilesystemPermission(operations=["write"], paths=["/**"], mode="deny")],
    }

    # The repo is the working root. The agent's own skills and memory are mounted under /agent/.
    backend = CompositeBackend(
        default=FilesystemBackend(root_dir=target_repo, virtual_mode=True),
        routes={"/agent/": FilesystemBackend(root_dir=ROOT, virtual_mode=True)},
    )
    return create_deep_agent(
        model=model,
        system_prompt=ORCHESTRATOR_PROMPT,
        tools=[plan_extractor, resolve_target, rules_for, existing_for],
        subagents=[writer, tester, reviewer],
        skills=["/agent/skills/"],
        memory=["/agent/AGENTS.md"],
        # Running tests and cdf build needs a backend that can execute code:
        # use a sandbox in production (LocalShellBackend is for trusted local dev only).
        backend=backend,
    )


def run_with_cursor(request, customer_file, target_repo=None, model="composer-2.5"):
    """Run the extractor task with a Cursor user API key (CURSOR_API_KEY)."""
    from cursor_sdk import Agent, AgentDefinition, AgentOptions, CursorAgentError, LocalAgentOptions

    key = api_key()
    target_repo, tool_fns = prepare(customer_file, target_repo)
    names = ("plan_extractor", "resolve_target", "rules_for", "existing_for")
    custom_tools = {name: cursor_tool(fn) for name, fn in zip(names, tool_fns)}

    message = (
        f"{ORCHESTRATOR_PROMPT}\n\n"
        "Call plan_extractor, existing_for, and rules_for yourself before any writes. "
        f"Read the skills under {ROOT / 'skills'}. Never run cdf deploy.\n\n"
        f"Request:\n{request}"
    )
    try:
        with Agent.create(
            AgentOptions(
                model=model,
                api_key=key,
                name="cdf-extractor",
                agents={
                    "extractor-writer": AgentDefinition(
                        description="Plans any custom extractor, checks the repo, reads the rules and writes the files.",
                        prompt="Call plan_extractor, existing_for and rules_for before writing anything. "
                        "Write files only at the paths plan_extractor returns. "
                        "Follow the skill named in pattern_skill.",
                    ),
                    "extractor-tester": AgentDefinition(
                        description="Runs cdf build on the Toolkit project and tests custom extractor code.",
                        prompt="Use the write-extractor-tests skill. Report failures by rule ID. Do not run cdf deploy.",
                    ),
                    "extractor-reviewer": AgentDefinition(
                        description="Reviews the Toolkit module and extractor against the rules. Read-only.",
                        prompt="Use the review-against-rules skill. You may not edit files.",
                    ),
                },
                local=LocalAgentOptions(
                    cwd=target_repo,
                    dirs=[ROOT],
                    custom_tools=custom_tools,
                ),
            )
        ) as agent:
            log.info("Toolkit agent: started with model %s. Writer, tester, then reviewer.", model)
            result = run_with_progress(agent, message, custom_tools)
    except CursorAgentError as exc:
        raise SystemExit(f"Cursor agent did not start: {exc.message}") from exc
    return finish(result, "Toolkit agent")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Plan and write a custom CDF extractor.")
    ap.add_argument("--request", required=True, help="What to extract, in plain language")
    ap.add_argument("--repo", help="Target Toolkit repo")
    ap.add_argument("--customer", default=str(ROOT / "ontology" / "ice-cream.yaml"))
    ap.add_argument("--model", default=os.environ.get("CURSOR_MODEL", "composer-2.5"),
                    help="Cursor model id (default: composer-2.5)")
    args = ap.parse_args()
    setup_logging()
    repo = args.repo or str(ROOT.parents[1])
    run_with_cursor(args.request, args.customer, repo, model=args.model)
