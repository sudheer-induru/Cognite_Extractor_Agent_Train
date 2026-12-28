"""Build docs/Extractor Agent Code Guide.pdf.

    uv run --no-project --with reportlab python docs/build_code_guide.py
"""
import math
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path(__file__).parent / "Extractor Agent Code Guide.pdf"
WIDTH = A4[0] - 2 * 18 * mm

NAVY = colors.HexColor("#1F3A5F")
INK = colors.HexColor("#1E1E1E")
MUTED = colors.HexColor("#5B6573")
LINE = colors.HexColor("#C9D2DD")
KIND = {
    "input": (colors.HexColor("#FFF4D6"), colors.HexColor("#C99A2E")),
    "command": (colors.HexColor("#E3ECF8"), colors.HexColor("#3A6EA5")),
    "agent": (colors.HexColor("#E6F0FF"), colors.HexColor("#2F5FA8")),
    "code": (colors.HexColor("#EEF1F4"), colors.HexColor("#6B7785")),
    "model": (colors.HexColor("#F1E8FB"), colors.HexColor("#7A4FB0")),
    "output": (colors.HexColor("#E4F4E8"), colors.HexColor("#3C8A52")),
    "stop": (colors.HexColor("#FDE8E6"), colors.HexColor("#B8463A")),
}

styles = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.5,
                      leading=13.5, textColor=INK, spaceAfter=5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8.5, leading=11.5, spaceAfter=0)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.3, leading=11, spaceAfter=0)
CELL_HEAD = ParagraphStyle("cellhead", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)
H1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=17,
                    leading=21, textColor=NAVY, spaceBefore=4, spaceAfter=8)
H2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12.5,
                    leading=16, textColor=NAVY, spaceBefore=10, spaceAfter=5)
CAPTION = ParagraphStyle("caption", parent=SMALL, textColor=MUTED, alignment=TA_CENTER, spaceBefore=3,
                         spaceAfter=10)
CODE = ParagraphStyle("code", fontName="Courier", fontSize=8.2, leading=10.6, textColor=INK,
                      backColor=colors.HexColor("#F4F6F8"), borderColor=LINE, borderWidth=0.5,
                      borderPadding=6, leftIndent=6, rightIndent=6, spaceBefore=4, spaceAfter=10)
TITLE = ParagraphStyle("title", parent=H1, fontSize=26, leading=31, alignment=TA_CENTER, spaceAfter=10)
SUBTITLE = ParagraphStyle("subtitle", parent=BODY, fontSize=12, leading=16, alignment=TA_CENTER,
                          textColor=MUTED)


def p(text, style=BODY):
    return Paragraph(text, style)


def code(text):
    return Preformatted(text.strip("\n"), CODE)


def table(rows, widths, head=True):
    data = [[Paragraph(str(c), CELL_HEAD if head and i == 0 else CELL) for c in row]
            for i, row in enumerate(rows)]
    t = Table(data, colWidths=[w * WIDTH for w in widths], repeatRows=1 if head else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if head:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
        style += [("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F8FA")])]
    t.setStyle(TableStyle(style))
    return t


# ---------------------------------------------------------------- drawing helpers

def box(d, x, y, w, h, lines, kind, size=8.2):
    fill, stroke = KIND[kind]
    d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=fill, strokeColor=stroke, strokeWidth=1))
    lead = size + 2.6
    top = y + h / 2 + (len(lines) - 1) * lead / 2 - size / 3
    for i, text in enumerate(lines):
        font = "Helvetica-Bold" if i == 0 else "Helvetica"
        d.add(String(x + w / 2, top - i * lead, text, fontName=font, fontSize=size,
                     fillColor=INK, textAnchor="middle"))


def arrow(d, x1, y1, x2, y2, color=MUTED, label=None, dashed=False, label_dx=4, label_dy=3):
    line = Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=1.1)
    if dashed:
        line.strokeDashArray = [3, 2]
    d.add(line)
    angle = math.atan2(y2 - y1, x2 - x1)
    size = 5.5
    left = (x2 - size * math.cos(angle - 0.42), y2 - size * math.sin(angle - 0.42))
    right = (x2 - size * math.cos(angle + 0.42), y2 - size * math.sin(angle + 0.42))
    d.add(Polygon([x2, y2, *left, *right], fillColor=color, strokeColor=color, strokeWidth=0.5))
    if label:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        d.add(String(mx + label_dx, my + label_dy, label, fontName="Helvetica-Oblique", fontSize=7.2,
                     fillColor=color))


def vflow(steps, main_w=240, side_w=160, gap=17):
    """Vertical flow. Each step: (lines, kind, side) where side is None or (label, lines, kind)."""
    line_h = 10.8
    heights = [14 + line_h * len(lines) for lines, _, _ in steps]
    total = sum(heights) + gap * (len(steps) - 1) + 8
    width = WIDTH
    d = Drawing(width, total)
    main_x = 10
    side_x = main_x + main_w + 78
    y = total - 4
    for (lines, kind, side), h in zip(steps, heights):
        y -= h
        box(d, main_x, y, main_w, h, lines, kind)
        if side:
            label, side_lines, side_kind = side
            sh = 12 + line_h * len(side_lines)
            sy = y + h / 2 - sh / 2
            box(d, side_x, sy, side_w, sh, side_lines, side_kind, size=7.8)
            arrow(d, main_x + main_w, y + h / 2, side_x, y + h / 2, color=KIND[side_kind][1],
                  label=label, dashed=True, label_dx=-(side_x - main_x - main_w) / 2 + 4, label_dy=4)
        y -= gap
        if y > 0:
            arrow(d, main_x + main_w / 2, y + gap, main_x + main_w / 2, y + 1)
    return d


def overview():
    d = Drawing(WIDTH, 300)
    cols = {"cust": 1, "cmd": 87, "agent": 181, "code": 277, "out": 375}
    w = {"cust": 72, "cmd": 80, "agent": 82, "code": 84, "out": WIDTH - 377}
    lanes = {"img": 228, "cfg": 148, "tk": 40}
    h = 50

    box(d, cols["cust"], 40, w["cust"], 238, ["Customer file", "ontology/", "ice-cream.yaml", "",
                                              "images:", "config:", "toolkit:", "sources:"], "input")

    box(d, cols["cmd"], 148, w["cmd"], 130, ["python -m", "ias.master", "", "1. image agent",
                                             "2. config agent", "", "stops if step 1", "does not finish"],
        "command")
    box(d, cols["cmd"], lanes["tk"], w["cmd"], h + 14, ["python", "agent.py", "Toolkit", "extractor"],
        "command")

    box(d, cols["agent"], lanes["img"], w["agent"], h, ["ias/", "image_agent.py", "Cursor agent"], "agent")
    box(d, cols["agent"], lanes["cfg"], w["agent"], h, ["ias/", "config_agent.py", "Cursor agent"], "agent")
    box(d, cols["agent"], lanes["tk"], w["agent"], h + 14, ["writer, tester,", "reviewer", "Cursor agents"],
        "agent")

    box(d, cols["code"], lanes["img"], w["code"], h, ["ias/images.py", "plan, scaffold,", "register, open PR"],
        "code")
    box(d, cols["code"], lanes["cfg"], w["code"], h, ["ias/config.py", "validate, scaffold,", "open PR"], "code")
    box(d, cols["code"], lanes["tk"], w["code"], h + 14, ["toolkit/", "plan, rules,", "repo checks"], "code")

    box(d, cols["out"], lanes["img"], w["out"], h, ["Image pull request", "images.repo", "feat/<component>"],
        "output")
    box(d, cols["out"], lanes["cfg"], w["out"], h, ["DEV config pull request", "config.repo",
                                                    "feat/<component>-config"], "output")
    box(d, cols["out"], lanes["tk"], w["out"], h + 14, ["Toolkit repo", "working branch", "files + review",
                                                       "(no PR, no deploy)"], "output")

    edge = cols["cust"] + w["cust"]
    arrow(d, edge, 213, cols["cmd"], 213)
    arrow(d, edge, lanes["tk"] + 32, cols["cmd"], lanes["tk"] + 32)
    mid_cmd = cols["cmd"] + w["cmd"]
    arrow(d, mid_cmd, lanes["img"] + 25, cols["agent"], lanes["img"] + 25, label="1", label_dx=-4)
    arrow(d, mid_cmd, lanes["cfg"] + 25, cols["agent"], lanes["cfg"] + 25, label="2", label_dx=-4)
    arrow(d, mid_cmd, lanes["tk"] + 32, cols["agent"], lanes["tk"] + 32)
    for lane, extra in (("img", 25), ("cfg", 25), ("tk", 32)):
        y = lanes[lane] + extra
        arrow(d, cols["agent"] + w["agent"], y, cols["code"], y)
        arrow(d, cols["code"] + w["code"], y, cols["out"], y)
    d.add(String(cols["agent"], 12, "IAS commands can also run alone: python -m ias.image_agent  |  "
                 "python -m ias.config_agent", fontName="Helvetica-Oblique", fontSize=7.6, fillColor=MUTED))
    return d


def legend():
    d = Drawing(WIDTH, 22)
    items = [("Input", "input"), ("Command", "command"), ("Agent", "agent"), ("Python code", "code"),
             ("Model step", "model"), ("Result", "output"), ("Stop", "stop")]
    x = 4
    for label, kind in items:
        fill, stroke = KIND[kind]
        d.add(Rect(x, 6, 12, 10, rx=2, ry=2, fillColor=fill, strokeColor=stroke))
        d.add(String(x + 16, 8, label, fontName="Helvetica", fontSize=7.8, fillColor=INK))
        x += 22 + len(label) * 4.6 + 12
    return d


# ---------------------------------------------------------------- content

def cover():
    return [
        Spacer(1, 60 * mm),
        p("CDF Extractor Agent", TITLE),
        p("Code guide: agents, flow, files, and how to run them", SUBTITLE),
        Spacer(1, 10 * mm),
        p("ExtractorAgent-13Dec/cdf_agent", SUBTITLE),
        p("22 December 2026", SUBTITLE),
        Spacer(1, 30 * mm),
        table([
            ["What this document covers"],
            ["The four commands in this project, the order the agents run in, what each Python file does, "
             "what the customer file must contain, what each pull request contains, why a run stops, "
             "and the exact steps to run and test it."],
        ], [1.0]),
        PageBreak(),
    ]


def section_overview():
    return [
        p("1. What this project is", H1),
        p("This project holds agents that write extractor code and configuration for Cognite Data Fusion (CDF). "
          "Plain Python does every check and every file write. The model is only asked to fill in the part that "
          "depends on the source system, which is the code that reads rows."),
        p("There are two separate jobs in one folder:"),
        table([
            ["Job", "Command", "What it produces"],
            ["TotalEnergies extractor image", "python -m ias.image_agent",
             "One pull request on <b>images.repo</b> that adds a new Docker image component."],
            ["TotalEnergies DEV deployment", "python -m ias.config_agent",
             "One pull request on <b>config.repo</b> that adds the DEV template, env file, and "
             "extractors.csv row."],
            ["Both, in order", "python -m ias.master",
             "Runs the image agent, then the configuration agent, with the same component name."],
            ["Ice-cream Toolkit extractor", "python agent.py",
             "Extractor code and Toolkit YAML in a local Toolkit repo branch. No pull request, no deploy."],
        ], [0.25, 0.27, 0.48]),
        Spacer(1, 6),
        p("For the TotalEnergies work, run <b>python -m ias.master</b>. Use the image or configuration command "
          "alone only when you want one of the two pull requests."),
        p("1.1 How the pieces connect", H2),
        legend(),
        overview(),
        p("Figure 1. Every command reads the customer file. The master starts the image agent first and the "
          "configuration agent second.", CAPTION),
        PageBreak(),
    ]


def section_layout():
    return [
        p("2. Folder layout", H1),
        code("""
cdf_agent/
  agent.py              Toolkit extractor command (python agent.py)
  cursor_run.py         CURSOR_API_KEY, .env loading, tool wrapping, run result check
  toolkit/              Toolkit extractor logic
    ontology.py         load and validate YAML, map a source to its view, list rules
    planner.py          paths and names for any extractor
    repo.py             read-only checks on the Toolkit repo
    tools.py            wraps the functions above as agent tools
  ias/                  TotalEnergies agents
    image_agent.py      image agent command and prompt
    images.py           everything the image agent writes
    config_agent.py     configuration agent command and prompt
    config.py           everything the configuration agent writes
    master.py           runs the image agent, then the configuration agent
  ontology/
    cdf.yaml            shared patterns and rules (no customer facts)
    ice-cream.yaml      the customer file used by every command
    customer-x.yaml     example customer file
  skills/               step-by-step playbooks the agents read
  tests/                pytest suite (no model calls, no CDF calls)
  docs/                 design notes and this guide
  AGENTS.md             standing rules every agent reads
  README.md             user and developer guide
"""),
        p("Two rules hold across the folder. The agents never change their own skills, rules, or prompts. "
          "Nothing in this project runs <font face='Courier'>cdf deploy</font>."),
        PageBreak(),
    ]


def section_master():
    steps = [
        (["Read ontology/ice-cream.yaml", "--customer can point at another file"], "input", None),
        (["master.plan()", "load images settings and DEV config settings"], "code",
         ("invalid", ["A field is missing or wrong", "SystemExit names the field"], "stop")),
        (["Check images.checkout and config.checkout", "both must be local clone paths"], "code",
         ("empty", ["SystemExit: set the checkout", "to the local clone"], "stop")),
        (["Add the component name to the request", "\"The component name is mysql-orders-extractor\""], "code",
         None),
        (["Run the image agent", "ias/image_agent.run(...)"], "agent",
         ("not finished", ["SystemExit", "configuration agent never starts"], "stop")),
        (["Run the configuration agent", "ias/config_agent.run(...)"], "agent",
         ("not finished", ["SystemExit", "image PR is already open"], "stop")),
        (["Two pull requests", "image PR, then DEV configuration PR"], "output", None),
    ]
    return [
        p("3. Master flow", H1),
        p("<font face='Courier'>python -m ias.master</font> reads the customer file once, checks it, and passes "
          "the same settings to both agents. The component name comes from <b>config.component</b> and is "
          "normalised to end in <font face='Courier'>-extractor</font>, so <font face='Courier'>mysql-orders</font> "
          "becomes <font face='Courier'>mysql-orders-extractor</font> in both repositories."),
        vflow(steps),
        p("Figure 2. Master flow. Each agent run must report <i>finished</i> before the next step starts.", CAPTION),
        p("The master has no logic of its own beyond ordering. If you rerun it after the image pull request is "
          "already open, the image agent finds the branch in progress, and the pull request step reuses the open "
          "pull request instead of opening a second one."),
        PageBreak(),
    ]


def section_image():
    steps = [
        (["Check the clone", "origin must equal images.repo"], "code",
         ("wrong origin", ["Stop: origin is not", "images.repo"], "stop")),
        (["plan_ias_component", "name, package, status new / in_progress / exact"], "code",
         ("exact", ["Stop and report", "the existing directory"], "stop")),
        (["Branch feat/<component> from main", "only when the component is new"], "code",
         ("dirty / not main", ["Stop: commit or stash,", "check out main"], "stop")),
        (["scaffold_ias_component", "Dockerfile, package, tests, runtime, workflow",
          "existing files are never overwritten"], "code", None),
        (["Model writes read_rows", "the only source-specific code",
          "removes raise NotImplementedError"], "model", None),
        (["register_ias_component", "README, PR template, branching doc,",
          "release.yml, python-tests.yml"], "code",
         ("marker missing", ["Stop: the repo does not", "have the images layout"], "stop")),
        (["open_development_pr", "commit, push feat/<component> (SSH),", "print the link that opens the PR"], "code",
         ("read_rows empty", ["Refuse: implement the", "source read first"], "stop")),
        (["Image pull request on images.repo"], "output", None),
    ]
    return [
        p("4. Image agent flow", H1),
        p("<font face='Courier'>python -m ias.image_agent</font> starts one Cursor agent inside the clone of "
          "<b>images.repo</b>. The agent has four tools. Each tool is a Python function in "
          "<font face='Courier'>ias/images.py</font>, so the checks run the same way every time."),
        vflow(steps),
        p("Figure 3. Image agent flow. Grey steps are Python. The purple step is the only one the model writes.",
          CAPTION),
        PageBreak(),
    ]


def section_config():
    steps = [
        (["load_config_settings", "repo owner/name, environment DEV, component,",
          "all 13 deployment fields, secret names"], "code",
         ("bad field", ["Stop before any write", "message names the field"], "stop")),
        (["Check the clone", "origin must equal config.repo"], "code",
         ("wrong origin", ["Stop: origin is not", "config.repo"], "stop")),
        (["Branch feat/<component>-config", "from a clean main"], "code",
         ("PROD/ dirty", ["Stop: this agent does", "not write PROD/"], "stop")),
        (["scaffold_ias_config", "DEV/templates/<component>/generic.j2",
          "DEV/env/<component>/<LOC>_<SITE>_<DS>_<SUB>_d.env", "one row in DEV/extractors.csv"], "code", None),
        (["open_config_pr", "check PROD/ again, commit, push (SSH),", "print the link that opens the PR"], "code",
         ("PROD/ staged", ["Refuse: DEV only"], "stop")),
        (["DEV configuration pull request", "body asks for make configs"], "output", None),
    ]
    return [
        p("5. Configuration agent flow", H1),
        p("<font face='Courier'>python -m ias.config_agent</font> starts one Cursor agent inside the clone of "
          "<b>config.repo</b>. Every deployment fact comes from the customer file. The model does not choose a "
          "site, schedule, CDF project, or secret."),
        vflow(steps),
        p("Figure 4. Configuration agent flow. All writes are under DEV/. A second run does not add a second "
          "extractors.csv row.", CAPTION),
        p("Generated folders such as <font face='Courier'>baseconfigs/</font> and "
          "<font face='Courier'>acajobdefs/</font> are not edited. The pull request body says to run "
          "<font face='Courier'>make configs</font> so <font face='Courier'>config-drift-check</font> passes."),
        PageBreak(),
    ]


def section_toolkit():
    steps = [
        (["prepare()", "load cdf.yaml and the customer file", "ontology.validate"], "code",
         ("invalid", ["Stop: unknown rule, pattern,", "source, or space"], "stop")),
        (["repo.check_repo", "origin contains toolkit.repo", "not on main or master"], "code",
         ("wrong repo/branch", ["Stop before the", "model is called"], "stop")),
        (["extractor-writer", "plan_extractor, existing_for, rules_for", "writes only the planned paths"],
         "model", ("partial match", ["Stop and report", "the other module"], "stop")),
        (["extractor-tester", "cdf build, unit tests"], "model", None),
        (["extractor-reviewer", "read-only, report by rule ID"], "model",
         ("blockers > 0", ["Back to the writer", "at most 3 rounds"], "stop")),
        (["Review table and file paths", "no cdf deploy"], "output", None),
    ]
    return [
        p("6. Toolkit extractor flow (agent.py)", H1),
        p("<font face='Courier'>python agent.py</font> is the original ice-cream agent. It works on a local "
          "Cognite Toolkit repo, not on the TotalEnergies repositories. It plans the extractor from "
          "<font face='Courier'>ontology/ice-cream.yaml</font> and the shared rules in "
          "<font face='Courier'>ontology/cdf.yaml</font>."),
        vflow(steps),
        p("Figure 5. Toolkit extractor flow. Writer, tester, and reviewer are separate so the review is "
          "independent.", CAPTION),
        p("The pattern comes from the customer file. For the ice-cream API source the pattern is "
          "<font face='Courier'>cdf-function</font>, so code goes into the module function folder. A "
          "<font face='Courier'>custom-extractor</font> source goes to "
          "<font face='Courier'>extractors/&lt;source&gt;/</font> plus the pipeline YAML in the module."),
        PageBreak(),
    ]


def section_files():
    rows = [
        ["File", "What it does", "Main functions"],
        ["agent.py", "Toolkit extractor command. Builds the prompt and starts writer, tester, and reviewer.",
         "prepare, build_agent, run_with_cursor"],
        ["cursor_run.py", "Shared Cursor setup. Reads CURSOR_API_KEY from the shell or a gitignored .env. "
         "Wraps Python tools for Cursor. Stops when a run does not finish.",
         "load_dotenv, api_key, cursor_tool, finish"],
        ["toolkit/ontology.py", "Loads and validates YAML. Maps a source table to its view and module. "
         "Collects the rules for a view and pattern.", "load, validate, resolve_target, rules_for"],
        ["toolkit/planner.py", "Works out names and paths for any extractor: external id, module, "
         "function folder, pipeline YAML, RAW table.", "plan_custom_extractor, function_paths, slug"],
        ["toolkit/repo.py", "Read-only checks on the Toolkit repo: right origin, working branch, existing "
         "function or module.", "check_repo, find_existing"],
        ["toolkit/tools.py", "Turns the functions above into the four agent tools.", "make_tools"],
        ["ias/image_agent.py", "Image agent command. Holds the prompt and starts the Cursor agent in the "
         "images clone.", "run, main"],
        ["ias/images.py", "Settings, names, branch, every file of the image component, release and test "
         "wiring, commit and pull request.",
         "load_settings, component_name, plan_component, scaffold_component, register_component, "
         "commit_and_pull_request, make_tools"],
        ["ias/config_agent.py", "Configuration agent command. Holds the prompt and starts the Cursor agent "
         "in the configuration clone.", "run, main"],
        ["ias/config.py", "Validates the DEV deployment, writes the template, env file, and CSV row, "
         "protects PROD/, commits and opens the pull request.",
         "load_config_settings, assert_config_repo, ensure_config_branch, scaffold_config, "
         "commit_and_pull_request, make_tools"],
        ["ias/master.py", "Checks both checkouts and runs the two agents in order.", "plan, run, main"],
        ["ontology/cdf.yaml", "Shared patterns (standard-extractor, custom-extractor, cdf-function) and "
         "rules by ID.", "-"],
        ["ontology/ice-cream.yaml", "The customer file: Toolkit repo, sources, targets, and the images and "
         "config blocks.", "-"],
        ["skills/", "Playbooks the agents read. add-ias-image-extractor holds run_wrapper.py and "
         "app_metrics.py, copied into every image.", "-"],
        ["tests/", "pytest suite for planner, ontology, repo checks, image writer, and configuration writer.",
         "-"],
    ]
    return [
        p("7. File-by-file reference", H1),
        table(rows, [0.24, 0.46, 0.30]),
        Spacer(1, 8),
        p("7.1 Agent tools", H2),
        table([
            ["Tool", "Agent", "What it does"],
            ["plan_ias_component", "Image", "Names the component and package, reports new / in_progress / "
             "exact, creates feat/&lt;component&gt; for a new one."],
            ["scaffold_ias_component", "Image", "Writes the component files and image workflow. Skips files "
             "that already exist."],
            ["register_ias_component", "Image", "Adds the component to README, PR template, branching doc, "
             "release.yml, and python-tests.yml. Safe to run twice."],
            ["open_development_pr", "Image", "Refuses while read_rows is unimplemented. Commits, pushes, and "
             "opens or reuses the pull request."],
            ["plan_ias_config", "Config", "Returns the component, branch, and DEV deployment from the customer "
             "file."],
            ["scaffold_ias_config", "Config", "Writes the template, env file, and one CSV row under DEV/."],
            ["open_config_pr", "Config", "Checks PROD/, commits, pushes, and opens or reuses the pull request."],
            ["plan_extractor", "Toolkit", "Paths and names for any extractor, declared or not."],
            ["resolve_target", "Toolkit", "Maps a declared source table to its view, pattern, and module."],
            ["rules_for", "Toolkit", "Rules for a view and pattern, including customer overrides."],
            ["existing_for", "Toolkit", "Reports none, partial, or exact for an existing function or module."],
        ], [0.27, 0.12, 0.61]),
        PageBreak(),
    ]


def section_customer():
    return [
        p("8. The customer file", H1),
        p("Every command reads <font face='Courier'>ontology/ice-cream.yaml</font>. The two IAS blocks are at "
          "the end of the file:"),
        code("""
images:
  repo: TotalEnergiesCode/ep-sdp-cdf-ias-images      # GitHub owner/name
  checkout:                                         # local clone of that repo
config:
  repo: TotalEnergiesCode/ep-sdp-cdf-ias-extractors
  checkout:
  environment: DEV                                  # only DEV is accepted
  component: mysql-orders                           # becomes mysql-orders-extractor
  deployment:
    datasource: ORDERS
    subsource: main
    description: mysql orders dev
    frequency: "0 */2 * * *"
    site: DENMARK
    location: HQ
    cognite_project: data-platform-europe-dev
    status: active                                  # active or inactive
    extraction_pipeline_id: exp_mysql_orders
    source_url: https://example.invalid/orders      # http(s) URL
    username_secret: mysql-orders-user              # Key Vault secret name
    password_secret: mysql-orders-password          # Key Vault secret name
    tables:
      - orders
"""),
        table([
            ["Field", "Meaning", "Checked by the code"],
            ["repo", "GitHub owner/name that receives the pull request.", "Must be owner/name. The clone's "
             "origin must match it."],
            ["checkout", "Path of the local git clone of that repo. Not a URL.", "Required by the master. "
             "The single commands also accept --repo."],
            ["environment", "Which tree is written.", "Must be DEV."],
            ["component", "Shared name for the image and the configuration.", "Lowercase, starts with a "
             "letter, -extractor is added."],
            ["deployment.*", "Facts for the CSV row and env file.", "All 13 fields are required. No field may "
             "contain ';'."],
            ["*_secret", "Key Vault secret names.", "Letters, digits, dot, dash, underscore. No URL, no value."],
        ], [0.18, 0.42, 0.40]),
        Spacer(1, 6),
        p("The deployment values above are samples so validation passes. Replace them with the real DEV "
          "deployment before you open a configuration pull request."),
        PageBreak(),
    ]


def section_outputs():
    return [
        p("9. What each pull request contains", H1),
        p("9.1 Image pull request (branch feat/mysql-orders-extractor)", H2),
        code("""
mysql-orders-extractor/
  Dockerfile                       python:3.13-slim, UID 1234
  README.md
  pyproject.toml                   uv, hatch, ruff, mypy, pytest
  .python-version  .pre-commit-config.yaml  mysql-orders-extractor.sh
  run_wrapper.py  app_metrics.py   copied from the skill templates
  mysql_orders_extractor/
    __init__.py  _version.py  py.typed  __main__.py
    config.py                      typed config, base-url, tables, state store
    extractor.py                   read_rows (written by the model), RAW upload
  tests/test_extractor.py
.github/workflows/mysql-orders-extractor-image-build.yml

Edited: README.md, .github/PULL_REQUEST_TEMPLATE.md,
        docs/branching-and-release.md, .github/workflows/release.yml,
        .github/workflows/python-tests.yml
"""),
        p("9.2 DEV configuration pull request (branch feat/mysql-orders-extractor-config)", H2),
        code("""
DEV/templates/mysql-orders-extractor/generic.j2
DEV/env/mysql-orders-extractor/HQ_DENMARK_ORDERS_main_d.env
DEV/extractors.csv   + one row (wrapped here, one line in the file):
  mysql-orders-extractor;d;ORDERS;main;mysql orders dev;0 */2 * * *;
  DENMARK;HQ;data-platform-europe-dev;active
"""),
        p("The template reads the same keys the image config reads: "
          "<font face='Courier'>extractor.source.base-url</font>, username and password as "
          "<font face='Courier'>!keyvault</font> names, tables, RAW destination, state store, and "
          "<font face='Courier'>cognite.extraction-pipeline.external-id</font>. Nothing under PROD/ is created "
          "or edited."),
        PageBreak(),
    ]


def section_errors():
    return [
        p("10. Why a run stops", H1),
        p("Every stop happens in Python before anything is pushed. The message names what to fix."),
        table([
            ["Message (short)", "Cause", "Fix"],
            ["Set CURSOR_API_KEY", "No Cursor key in the shell or cdf_agent/.env.", "Export the key or put it "
             "in the gitignored .env."],
            ["images.checkout is empty", "The master needs both clone paths.", "Set images.checkout and "
             "config.checkout."],
            ["origin ... is not &lt;repo&gt;", "The clone points at another repository.", "Clone the repo named "
             "in the customer file, or fix the repo field."],
            ["has uncommitted changes", "The clone is dirty before branching.", "Commit or stash, then rerun."],
            ["is on 'x'; check out main", "New work must branch from main.", "git checkout main."],
            ["already exists outside feat/", "The component is already in main.", "Choose another name, or "
             "edit the existing one by hand."],
            ["still raises NotImplementedError", "read_rows was not written.", "Let the agent finish, or "
             "implement it, then rerun."],
            ["could not find '...' while registering", "The images clone lacks README sections or workflows.",
             "Use a clone that has the full images layout."],
            ["config.environment must be DEV", "Anything else is refused.", "Set environment: DEV."],
            ["config.deployment.&lt;field&gt; is empty", "A required DEV fact is missing.", "Fill the field "
             "with the real value."],
            ["must be a Key Vault secret name", "A secret field holds a URL or a value.", "Use the secret "
             "name only."],
            ["PROD/ has changes", "Something under PROD/ changed.", "Revert PROD/. This agent is DEV only."],
            ["git push ... failed", "The SSH key for that host has no write access.", "Check the SSH alias "
             "in the clone's origin and the key it uses."],
            ["Cursor agent run &lt;status&gt;", "The model run did not finish.", "Read the printed result, fix "
             "the cause, rerun. The master stops here."],
        ], [0.3, 0.36, 0.34]),
        PageBreak(),
    ]


def section_run():
    return [
        p("11. How to run it", H1),
        p("11.1 One-time setup", H2),
        code("""
cd ExtractorAgent-13Dec/cdf_agent
python3 -m venv .venv && source .venv/bin/activate
pip install cursor-sdk langchain-core pyyaml pytest
pip install deepagents          # only for python agent.py

export CURSOR_API_KEY=...        # or put it in cdf_agent/.env (gitignored)
"""),
        p("11.2 Clone the two repositories", H2),
        code("""
git clone git@github.com:TotalEnergiesCode/ep-sdp-cdf-ias-images.git
git clone git@github.com:TotalEnergiesCode/ep-sdp-cdf-ias-extractors.git
"""),
        p("Put the two clone paths in <b>images.checkout</b> and <b>config.checkout</b>. Both clones must be on "
          "a clean <font face='Courier'>main</font>."),
        p("11.3 Run", H2),
        code("""
# both pull requests, image first (recommended)
python -m ias.master --request "Add an extractor that reads MySQL orders into CDF RAW"

# only the image pull request
python -m ias.image_agent --request "Add an extractor that reads MySQL orders into CDF RAW"

# only the DEV configuration pull request
python -m ias.config_agent --request "Add the DEV configuration for the MySQL orders extractor"

# ice-cream Toolkit extractor (works on a Toolkit repo branch)
python agent.py --request "Pull temperatures from the plant weather API into CDF datapoints"
"""),
        table([
            ["Option", "Commands", "Meaning"],
            ["--request", "all", "What to extract, in plain language. Required."],
            ["--customer", "all", "Customer file. Default ontology/ice-cream.yaml."],
            ["--repo", "image, config, agent.py", "Clone path when the checkout field is empty."],
            ["--model", "all", "Cursor model id. Default composer-2.5, or CURSOR_MODEL."],
        ], [0.16, 0.26, 0.58]),
        p("11.4 After the run", H2),
        p("The command prints the agent's final message with the pull request link. Review the diff on GitHub. "
          "For the configuration pull request, run <font face='Courier'>make configs</font> in that clone and "
          "push the regenerated files before merge. Merging DEV/ deploys to development."),
        p("11.5 Tests", H2),
        code("""
python -m pytest -q tests
"""),
        p("The tests build temporary git repos and call the Python functions directly. They do not call a "
          "model, GitHub, or CDF. Two repo tests in tests/test_repo.py expect the ice-cream-dataops workspace "
          "next to this project and fail without it."),
        PageBreak(),
    ]


def section_test_repos():
    return [
        p("12. Testing against the Cognite test repositories", H1),
        p("Two empty repositories exist on the Cognite GitHub organisation for trying the agents without "
          "touching TotalEnergies:"),
        table([
            ["Repository", "Use as"],
            ["cognitedata/ep-sdp-cdf-ias-images-main", "images.repo"],
            ["cognitedata/ep-sdp-cdf-ias-extractors-main", "config.repo"],
        ], [0.6, 0.4]),
        Spacer(1, 6),
        p("They are empty, so they need a first commit before the agents can run. The image agent also needs "
          "the images layout, because its register step edits README.md, the pull request template, "
          "docs/branching-and-release.md, release.yml, and python-tests.yml. The configuration agent creates "
          "DEV/extractors.csv with its header when the file is missing."),
        p("Run this once from a working folder outside Agents_Experiemtation. SNAP is the folder that holds the "
          "two local snapshots."),
        code("""
SNAP=/path/to/Agents_Experiemtation

for REPO in ep-sdp-cdf-ias-images-main ep-sdp-cdf-ias-extractors-main; do
  git clone git@github-cognite:cognitedata/$REPO.git
  rsync -a --exclude .git --exclude .DS_Store "$SNAP/$REPO/" "$REPO/"
  git -C $REPO add -A
  git -C $REPO commit -m "Seed from the local snapshot"
  git -C $REPO branch -M main
  git -C $REPO push -u origin main
done
"""),
        p("Then set the customer file to the test repositories and their clone paths:"),
        code("""
images:
  repo: cognitedata/ep-sdp-cdf-ias-images-main
  checkout: /path/to/ep-sdp-cdf-ias-images-main
config:
  repo: cognitedata/ep-sdp-cdf-ias-extractors-main
  checkout: /path/to/ep-sdp-cdf-ias-extractors-main
"""),
        p("The origin check strips the host, so an SSH alias such as "
          "<font face='Courier'>git@github-cognite:cognitedata/...</font> matches "
          "<font face='Courier'>cognitedata/...</font>. The push uses your SSH key. No "
          "<font face='Courier'>gh</font> login is needed: the run prints a link that opens each pull request "
          "with the title and body filled in."),
        PageBreak(),
        p("13. Safety rules in one place", H1),
        table([
            ["Rule", "Where it is enforced"],
            ["One customer file per run.", "Every command loads one --customer file."],
            ["Right repository only.", "Origin check in images.py, config.py, and toolkit/repo.py."],
            ["Branch from a clean main; never commit to main.", "ensure_feature_branch, ensure_config_branch."],
            ["No secret values in files.", "Secret fields must be Key Vault names; templates use !keyvault."],
            ["DEV only for configuration.", "environment check, PROD/ checks before scaffold, before and after "
             "staging."],
            ["No unimplemented image in a pull request.", "open_development_pr refuses NotImplementedError."],
            ["No duplicate work.", "Existing files are skipped; CSV row and registrations are idempotent; an "
             "open pull request is reused."],
            ["No deployment.", "No code path runs cdf deploy."],
        ], [0.45, 0.55]),
    ]


def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.8)
    canvas.setFillColor(MUTED)
    if doc.page > 1:
        canvas.drawString(18 * mm, 10 * mm, "CDF Extractor Agent  |  Code guide")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.setStrokeColor(LINE)
        canvas.line(18 * mm, 13.5 * mm, A4[0] - 18 * mm, 13.5 * mm)
    canvas.restoreState()


def build():
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm, title="CDF Extractor Agent - Code guide",
                            author="CDF Extractor Agent")
    story = []
    for part in (cover, section_overview, section_layout, section_master, section_image, section_config,
                 section_toolkit, section_files, section_customer, section_outputs, section_errors,
                 section_run, section_test_repos):
        story.extend(part())
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return OUT


if __name__ == "__main__":
    print(build())
