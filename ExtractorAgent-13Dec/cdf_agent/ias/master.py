"""Master. Runs the image agent, then the configuration agent.

Both agents use the component name and the checkout paths in the customer file.
If the image run does not finish, the configuration agent does not start.
"""
import argparse
import os

from cursor_run import ROOT, log, setup_logging

from . import config as ias_config
from . import images as ias_images
from .config_agent import run as run_config_agent
from .image_agent import run as run_image_agent


def plan(path=None):
    """The two pull requests, image first, then DEV configuration."""
    path = path or ias_images.DEFAULT_CONFIG
    images = ias_images.load_settings(path)
    config = ias_config.load_config_settings(path)
    if not images["checkout"]:
        raise ValueError("images.checkout is empty. Set it to the local clone of images.repo.")
    if not config["checkout"]:
        raise ValueError("config.checkout is empty. Set it to the local clone of config.repo.")
    return {
        "component": config["component"],
        "images": images,
        "config": config,
        "steps": [
            {"agent": "images", "repo": images["checkout"], "remote": images["images_repo"]},
            {"agent": "config", "repo": config["checkout"], "remote": config["config_repo"]},
        ],
    }


def run(request, customer_file, model="composer-2.5"):
    """Run the image agent. Run the configuration agent only after that run finishes."""
    log.info("Master: reading %s", customer_file)
    steps = plan(customer_file)
    log.info("Master: component %s. Image repo %s, config repo %s.",
             steps["component"], steps["steps"][0]["remote"], steps["steps"][1]["remote"])
    named = f"The component name is {steps['component']}. Use that exact name.\n\n{request}"
    log.info("Master: step 1 of 2, image agent.")
    run_image_agent(named, steps["steps"][0]["repo"], model=model, repos=steps["images"])
    log.info("Master: step 2 of 2, configuration agent.")
    result = run_config_agent(named, steps["steps"][1]["repo"], model=model, settings=steps["config"])
    log.info("Master: both agents finished.")
    print(summary(steps))
    return result


def summary(steps):
    """The two pushed branches and the GitHub link that opens each pull request."""
    component = steps["component"]
    lines = ["", "Branches pushed. Open each pull request from its link:"]
    for label, step, branch, title in (
        ("Image", steps["steps"][0], f"feat/{component}", f"Add {component}"),
        ("DEV configuration", steps["steps"][1], f"feat/{component}-config",
         f"Add DEV configuration for {component}"),
    ):
        lines.append(f"  {label} ({branch}): {ias_images.compare_url(step['remote'], branch, title)}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run the image agent, then the DEV configuration agent.")
    ap.add_argument("--request", required=True, help="What to extract, in plain language")
    ap.add_argument("--customer", default=str(ROOT / "ontology" / "ice-cream.yaml"))
    ap.add_argument("--model", default=os.environ.get("CURSOR_MODEL", "composer-2.5"))
    args = ap.parse_args(argv)
    setup_logging()
    try:
        run(args.request, args.customer, model=args.model)
    except ValueError as exc:
        log.info("Master: stopped. %s", exc)
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
