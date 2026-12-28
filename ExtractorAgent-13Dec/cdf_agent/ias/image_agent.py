"""Image agent.

Reads images.repo from the customer file, writes one component in that clone,
and opens one pull request. It does not write the configuration repository.
"""
import argparse
import os

from cursor_run import ROOT, api_key, cursor_tool, finish, log, run_with_progress, setup_logging

from . import images as ias_images

PROMPT = """You add one extractor image to ep-sdp-cdf-ias-images.
The pattern is in the add-ias-image-extractor skill. Do not search for another checkout to copy.
The person running you has push access. They do not have the image repository as a reference tree.
For each task:
1. Call plan_ias_component. If status is exact, stop and report the existing directory.
2. Call scaffold_ias_component.
3. Implement read_rows for the requested source. Remove every `raise NotImplementedError`.
   Keep RAW keys equal to the source primary key. Upsert with RawUploadQueue.
   Do not write schedules, CDF project names, site names, or secret values.
4. Call register_ias_component.
5. Call open_development_pr. It commits and pushes the branch. Report the branch and the
   open_pull_request_at link. Do not try to open the pull request another way.
That pull request is the development pull request. Leave configuration for a later run.
Do not open a second pull request. Do not run cdf deploy."""


def run(request, images_repo, model="composer-2.5", repos=None):
    """Add one image component and open the development pull request."""
    from cursor_sdk import Agent, AgentDefinition, AgentOptions, CursorAgentError, LocalAgentOptions

    key = api_key()
    repos = repos or ias_images.load_settings()
    images_repo = ias_images.assert_images_repo(images_repo, repos)
    log.info("Image agent: clone %s, origin %s, model %s", images_repo, repos["images_repo"], model)
    log.info("Image agent: the model plans, scaffolds, writes read_rows, registers, then pushes. "
             "This usually takes a few minutes.")
    tool_fns = ias_images.make_tools(images_repo, repos)
    names = ("plan_ias_component", "scaffold_ias_component", "register_ias_component", "open_development_pr")
    custom_tools = {name: cursor_tool(fn) for name, fn in zip(names, tool_fns)}
    message = (
        f"{PROMPT}\n\n"
        f"Read the skill at {ROOT / 'skills' / 'add-ias-image-extractor' / 'SKILL.md'}.\n"
        f"The development repository is {repos['images_repo']} from the customer file.\n\n"
        f"Request:\n{request}"
    )
    try:
        with Agent.create(
            AgentOptions(
                model=model,
                api_key=key,
                name="ias-image-extractor",
                agents={
                    "extractor-writer": AgentDefinition(
                        description="Scaffolds the image, implements the source read, and opens the development pull request.",
                        prompt="Call plan_ias_component, then scaffold_ias_component. "
                        "Implement read_rows and remove NotImplementedError. "
                        "Then register_ias_component and open_development_pr. "
                        "Do not open a configuration pull request.",
                    ),
                },
                local=LocalAgentOptions(
                    cwd=images_repo,
                    dirs=[ROOT],
                    custom_tools=custom_tools,
                ),
            )
        ) as agent:
            log.info("Image agent: started.")
            result = run_with_progress(agent, message, custom_tools)
    except CursorAgentError as exc:
        raise SystemExit(f"Cursor agent did not start: {exc.message}") from exc
    return finish(result, "Image agent")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Add an extractor image and open the development pull request.")
    ap.add_argument("--request", required=True, help="What to extract, in plain language")
    ap.add_argument("--repo", help="Local clone of images.repo. Used when images.checkout is empty.")
    ap.add_argument("--customer", default=str(ROOT / "ontology" / "ice-cream.yaml"))
    ap.add_argument("--model", default=os.environ.get("CURSOR_MODEL", "composer-2.5"))
    args = ap.parse_args(argv)
    setup_logging()
    repos = ias_images.load_settings(args.customer)
    repo = args.repo or repos["checkout"] or os.environ.get("IAS_IMAGES_REPO", "")
    if not repo:
        raise SystemExit(
            f"Set images.checkout in {args.customer} or pass --repo for a local clone of {repos['images_repo']}."
        )
    run(args.request, repo, model=args.model, repos=repos)


if __name__ == "__main__":
    main()
