# /// script
# requires-python = ">=3.11"
# ///
"""Builds Solstia's site into `site/build/`.

    npm ci --prefix site
    temper build -b js
    uv run site/build.py
    python3 -m http.server --bind 127.0.0.1 -d site/build

The page is static: everything on it is built in here, and its small
scripts only switch the language tabs and run the map, the converter,
the calendar, and the reader. Type-checks those scripts with TypeScript
first (`--no-check` skips that, for a quick look).

Nothing Solstia gives on the page is typed by hand. The build runs it,
or takes it from what CI checks:

- The page runs Solstia's JavaScript build (`sol.js` for the text,
  `map.js` to draw, `app.js` to wire them up). The build runs the same
  `sol.js` in Node (`playground-node.mjs`) against the built `lib/`, for
  every command line in `demos/run.py`'s `CASES`, and fails unless what
  it prints is exactly that line's transcript in
  `demos/tour/expected.txt`, which CI checks every language's tour
  prints. What the page shows before any script runs is from that run,
  and its examples are among those lines.
- The tour's code is the `snippet:` parts of each language's tour in
  `demos/tour/`, and its output from `expected.txt`.
- The map is Natural Earth's time zone bands and coastlines and the tz
  database's zone cities (all public domain), packed into
  `site/data/zones-map.json` by `scripts/mapdata.py`.

A snippet is the lines between a comment `snippet: NAME` and a comment
`end snippet`, each alone on its line, dedented. The build fails if one
is missing, or if a page has a slot left unfilled.
"""

import difflib
import gzip
import hashlib
import html
import importlib.util
import json
import re
import shlex
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = SITE / "build"
TOUR = ROOT / "demos" / "tour"
DATA = SITE / "data"
MAP = DATA / "zones-map.json"
JS = ROOT / "temper.out" / "js"
REPO = "https://github.com/temperlang/solstia"

# Each language's tour, in the site's (alphabetical) order: name, id, its
# folder in demos/tour/, the tour, its line comment, and the file naming
# the generated library as a dependency.
LANGUAGES = [
    ("C++", "cpp", "cpp", "tour.cpp", "//", "CMakeLists.txt"),
    ("C#", "cs", "csharp", "Program.cs", "//", "Tour.csproj"),
    ("Java", "java", "java", "src/main/java/Tour.java", "//", "build.gradle.kts"),
    ("JavaScript", "js", "js", "tour.js", "//", "package.json"),
    ("Lua", "lua", "lua", "tour.lua", "--", "paths.lua"),
    ("Python", "py", "py", "tour.py", "#", "pyproject.toml"),
    ("Rust", "rs", "rust", "src/main.rs", "//", "Cargo.toml"),
]
DEFAULT_LANGUAGE = "py"

# The tour's command lines the sections show, by snippet: the first of
# demos/run.py's CASES that starts so, or of each, for a tuple.
RUNS = {
    "at": "sol at 2026-03-08T07:00:00Z",
    "transitions": ("sol transitions Australia/Lord_Howe", "sol transitions Pacific/Apia"),
    "month": "sol month Pacific/Apia",
    "read": ("sol read '2026-03-08T02:30:00[", "sol read '2026-07-04T12:00:00-05:00["),
    "between": "sol between '2026",
}

# What the vast time section shows, each a tour command line.
VAST = [
    "sol between -13800000000-01-01T00:00:00Z",
    "sol read -13800000000-01-01",
    "sol read +5000000000-06-21",
    "sol transitions Europe/London 1000000000",
]

# The examples beside the converter, the calendar, and the reader: a
# label, and the tour command line they show, whose output the build
# checks. The first of each is what the page starts with.
AT_CHIPS = [
    ("New York skips 2:00", "sol at 2026-03-08T07:00:00Z"),
    ("The second 1:30 in New York", "sol at '2026-11-01T01:30:00-05:00"),
]
MONTH_CHIPS = [
    ("New York, March 2026", "sol month America/New_York 2026 3"),
    ("Lord Howe Island, April 2026", "sol month Australia/Lord_Howe 2026 4"),
    ("Samoa, December 2011", "sol month Pacific/Apia 2011 12"),
]
READ_CHIPS = [
    ("A zoned time in a gap", "sol read '2026-03-08T02:30:00["),
    ("RFC 3339", "sol read 1996-12-19T16:39:57-08:00"),
    ("A date-time", "sol read 2026-03-08T02:30"),
    ("A duration", "sol read PT90M0.5S"),
    ("February 29th, 1985", "sol read 1985-02-29"),
    ("The wrong offset", "sol read '2026-07-04T12:00:00-05:00["),
]

# The library's entry points, by the import map's names, from which the
# build copies every module they import.
IMPORTS = {
    "solstia": "solstia/index.js",
    "@temperlang/core": "temper-core/index.js",
    "@temperlang/std/json": "std/json.js",
    "@temperlang/std/temporal": "std/temporal.js",
}
ENTRIES = ["solstia"]

# The page's own scripts, copied as they are.
SCRIPTS = ["app.js", "map.js", "sol.js"]


def esc(text):
    return html.escape(text, quote=True)


def rel(path):
    return path.relative_to(ROOT).as_posix()


def snippets(path, comment):
    """Every snippet in a file, by name: each of its blocks, dedented,
    joined by a blank line, in order."""
    found = {}
    name = None
    block = []
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if text.startswith(f"{comment} snippet: "):
            if name is not None:
                raise SystemExit(f"{rel(path)}: snippet {text!r} starts inside snippet {name!r}.")
            name, block = text.removeprefix(f"{comment} snippet: "), []
        elif text == f"{comment} end snippet":
            if name is None:
                raise SystemExit(f"{rel(path)}: `{comment} end snippet` outside a snippet.")
            found.setdefault(name, []).append(textwrap.dedent("\n".join(block)).strip("\n"))
            name = None
        elif name is not None:
            block.append(line)
    if name is not None:
        raise SystemExit(f"{rel(path)}: snippet {name!r} has no `{comment} end snippet`.")
    return {name: re.sub(r"\n{3,}", "\n\n", "\n\n".join(blocks)) + "\n" for name, blocks in found.items()}


def snippet(path, name, comment):
    found = snippets(path, comment)
    if name not in found:
        raise SystemExit(f"{rel(path)} needs a `{comment} snippet: {name}` block.")
    return found[name]


# A small highlighter, after the one on Argmas's site, run here so the
# page needs no script for it.
KEYWORDS = set(
    (
        "and as auto bool break case catch class const continue def do double else elif end except export "
        "false final fn for foreach from function if import in include instanceof int let local match mut new None nil "
        "not null of or orelse panic private public return self static string struct switch then this throw true "
        "True False try type typename use using var void while Some Ok Err"
    ).split()
)


def highlight(source, comment):
    """Source as HTML, with comments, strings, numbers, keywords, and
    type-like names in spans."""
    comment_pattern = {"#": r"#[^\n]*", "--": r"--[^\n]*"}.get(comment, r"//[^\n]*|/\*[\s\S]*?\*/")
    token = re.compile(
        rf"({comment_pattern})|"
        r'("""[\s\S]*?"""|\$?"(?:[^"\\\n]|\\.)*"|f?\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`)|'
        r"\b(\d+(?:\.\d+)?(?:e\d+)?)\b|([A-Za-z_]\w*)"
    )
    out = []
    last = 0
    for m in token.finditer(source):
        out.append(esc(source[last : m.start()]))
        text, is_comment, is_string, is_number, word = m[0], m[1], m[2], m[3], m[4]
        if is_comment:
            cls = "comment"
        elif is_string:
            cls = "string"
        elif is_number:
            cls = "number"
        elif word in KEYWORDS:
            cls = "keyword"
        elif re.match(r"[A-Z][a-z]", word):
            cls = "type"
        else:
            cls = None
        out.append(f'<span class="tok-{cls}">{esc(text)}</span>' if cls else esc(text))
        last = m.end()
    out.append(esc(source[last:]))
    return "".join(out)


def code_block(source, comment, label):
    return f'<pre class="source" tabindex="0" aria-label="{esc(label)}"><code>{highlight(source, comment)}</code></pre>'


def term(line, stdout="", stderr="", status=None):
    """A terminal: the command line, what it printed, standard error in its
    own color, and the exit status."""
    out = [f'<span class="cmd"><span class="prompt" aria-hidden="true">$ </span>{esc(line)}</span>\n']
    out.append(esc(stdout))
    if stderr:
        out.append(f'<span class="stderr">{esc(stderr)}</span>')
    if status is not None:
        out.append(f'<span class="status status-{"ok" if status == 0 else "err"}">exit status {status}</span>')
    return f'<pre class="term" tabindex="0" aria-label="What {esc(line)} prints">{"".join(out)}</pre>'


def tabs(group, labels):
    out = ['<div class="tabs" role="tablist" aria-label="Language">']
    for name, id in labels:
        on = id == DEFAULT_LANGUAGE
        out.append(
            f'<button type="button" role="tab" id="tab-{group}-{id}" data-lang="{id}" aria-controls="panel-{group}-{id}" '
            f'aria-selected="{str(on).lower()}" tabindex="{0 if on else -1}">{esc(name)}</button>'
        )
    out.append("</div>")
    return "".join(out)


def panel(group, id, body):
    hidden = "" if id == DEFAULT_LANGUAGE else " hidden"
    return f'<div class="lang-panel" role="tabpanel" id="panel-{group}-{id}" aria-labelledby="tab-{group}-{id}"{hidden}>{body}</div>'


def lang_code(name):
    """Tabs with each language's snippet `name`, from its tour."""
    out = [tabs(name, [(n, id) for n, id, *_ in LANGUAGES])]
    for lang, id, folder, tour, comment, _ in LANGUAGES:
        source = snippet(TOUR / folder / tour, name, comment)
        link = f'<a href="{REPO}/blob/main/demos/tour/{folder}/{tour}"><code>demos/tour/{folder}/{tour}</code></a>'
        out.append(panel(name, id, code_block(source, comment, f"{lang}, from the tour") + f'<p class="run">From {link}</p>'))
    return "".join(out)


# The tour's transcript, and the page's runs checked against it.


def tour_cases():
    spec = importlib.util.spec_from_file_location("tour_run", ROOT / "demos" / "run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.CASES


def transcript_blocks():
    """expected.txt, by command line: what follows each `$ ` line, up to
    the next, without the blank line between."""
    blocks = {}
    line = None
    for text in (TOUR / "expected.txt").read_text(encoding="utf-8").splitlines(keepends=True):
        if text.startswith("$ "):
            line = text[2:].rstrip("\n")
            blocks[line] = ""
        elif line is not None:
            blocks[line] += text
    return {line: block.rstrip("\n") + "\n" for line, block in blocks.items()}


def args_of(line):
    words = shlex.split(line)
    assert words[0] == "sol", line
    return words[1:]


def run_page(cases):
    """Runs the built page's `sol` in Node, as the page does."""
    try:
        run = subprocess.run(
            ["node", str(SITE / "playground-node.mjs"), str(OUT)],
            input=json.dumps([args_of(line) for line in cases]),
            capture_output=True,
            encoding="utf-8",
        )
    except FileNotFoundError:
        raise SystemExit("The build needs Node (24 or later), to run the page's code.")
    if run.returncode:
        raise SystemExit(f"The page's code doesn't run as the page runs it:\n{run.stderr}")
    return json.loads(run.stdout)


def as_tour(found):
    """What the page's `sol` gave, written as run.py writes a transcript."""
    out = found["stdout"]
    if found["stderr"]:
        out += "(standard error)\n" + found["stderr"]
    return f"{out}(exit status {found['status']})\n"


def check_page(cases, found, blocks):
    """Fails unless each run, as the tour writes it, is what every
    language's tour prints."""
    for line, result in zip(cases, found, strict=True):
        expected, actual = blocks[line], as_tour(result)
        if actual != expected:
            diff = difflib.unified_diff(
                expected.splitlines(keepends=True), actual.splitlines(keepends=True), "expected.txt", "the page"
            )
            raise SystemExit(f"The page's sol gives otherwise for {line}:\n{''.join(diff)}")


def case(cases, start):
    """The first of the tour's command lines that starts so."""
    found = next((line for line in cases if line.startswith(start)), None)
    if found is None:
        raise SystemExit(f"No command line in demos/run.py's CASES starts {start!r}.")
    return found


def run_html(line, results):
    """A tour command line as a terminal, from the checked run."""
    found = results[line]
    return term(line, found["stdout"], found["stderr"], found["status"])


def chips_html(chips, cases):
    """Example buttons, each with its command line's arguments."""
    out = []
    for label, start in chips:
        args = args_of(case(cases, start))
        out.append(
            f'<li><button type="button" class="chip" data-args="{esc(json.dumps(args))}">{esc(label)}</button></li>'
        )
    return "\n".join(out)


def live_parts(cases, results):
    """The converter, calendar, and reader before any script runs: their
    first examples, and what the tour prints for them."""
    at = args_of(case(cases, AT_CHIPS[0][1]))
    month = args_of(case(cases, MONTH_CHIPS[0][1]))
    read = args_of(case(cases, READ_CHIPS[0][1]))
    return {
        "AT_TIME": esc(at[1]),
        "AT_ZONES": esc("\n".join(at[2:])),
        "AT_CHIPS": chips_html(AT_CHIPS, cases),
        "AT_OUTPUT": run_html(case(cases, AT_CHIPS[0][1]), results),
        "MONTH_ZONE": esc(month[1]),
        "MONTH_YEAR": esc(month[2]),
        "MONTH_MONTH": esc(month[3]),
        "MONTH_CHIPS": chips_html(MONTH_CHIPS, cases),
        "MONTH_OUTPUT": run_html(case(cases, MONTH_CHIPS[0][1]), results),
        "READ_TEXT": esc(read[1]),
        "READ_CHIPS": chips_html(READ_CHIPS, cases),
        "READ_OUTPUT": run_html(case(cases, READ_CHIPS[0][1]), results),
        "VAST_RUNS": "\n".join(run_html(case(cases, start), results) for start in VAST),
    }


# Markdown, the little the page needs of it.


def md_table(text, heading):
    """The rows of the first Markdown table after a line starting with
    `heading`, as lists of cells, without the divider."""
    lines = text.splitlines()
    at = next((i for i, line in enumerate(lines) if line.startswith(heading)), None)
    if at is None:
        raise SystemExit(f"No table after {heading!r}.")
    start = next(i for i in range(at, len(lines)) if lines[i].startswith("|"))
    end = next((i for i in range(start, len(lines)) if not lines[i].startswith("|")), len(lines))
    rows = []
    for line in lines[start:end]:
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if not all(set(c) <= set("-: ") for c in cells):
            rows.append(cells)
    return rows


def start_html():
    """Getting started in each language: build the library, then depend on
    it the way its tour does."""
    readme = (ROOT / "demos" / "README.md").read_text(encoding="utf-8")
    rows = {row[0]: row for row in md_table(readme, "| Language |")[1:]}
    backends = {"cpp": "cpp", "cs": "csharp", "java": "java", "js": "js", "lua": "lua", "py": "py", "rs": "rust"}
    out = [tabs("start", [(n, id) for n, id, *_ in LANGUAGES])]
    for lang, id, folder, _, _, manifest in LANGUAGES:
        if lang not in rows:
            raise SystemExit(f"demos/README.md's table has no {lang}.")
        if not (TOUR / folder / manifest).exists():
            raise SystemExit(f"demos/tour/{folder}/{manifest} doesn't exist.")
        commands = rows[lang][2].strip("`")
        tour = f"{REPO}/tree/main/demos/tour/{folder}"
        body = (
            '<ol class="steps">'
            f"<li>Build the {esc(lang)} library, from a clone of Solstia: "
            f'<pre class="output cmdline" tabindex="0"><code>temper build -b {backends[id]}</code></pre>'
            f"It lands in <code>temper.out/{backends[id]}/</code>.</li>"
            f'<li>Depend on it by path, as <a href="{tour}/{manifest}"><code>demos/tour/{folder}/{manifest}</code></a> does.</li>'
            f'<li>Or run the tour, in <a href="{tour}"><code>demos/tour/{folder}</code></a>: '
            f'<pre class="output cmdline" tabindex="0"><code>{esc(commands)}</code></pre></li>'
            "</ol>"
        )
        out.append(panel("start", id, body))
    return "".join(out)


# The map's data.


def map_parts():
    """Natural Earth's bands and coastlines and the tz cities, as
    scripts/mapdata.py packs them, for the map to fetch once it's drawn;
    without them, the map doesn't show."""
    if not MAP.exists():
        raise SystemExit(f"Pack the map first: uv run scripts/mapdata.py --tz path/to/tz ({rel(MAP)} is missing)")
    packed = json.loads(MAP.read_text(encoding="utf-8"))
    if not packed["source"].startswith("Made with Natural Earth"):
        raise SystemExit(f"{rel(MAP)} should credit Natural Earth.")
    shutil.copyfile(MAP, OUT / MAP.name)
    return {"MAP": MAP.name}


def tz_version():
    m = re.search(r'export let tzVersion = "([^"]+)";', (ROOT / "src" / "tzdb.temper.md").read_text(encoding="utf-8"))
    if not m:
        raise SystemExit("src/tzdb.temper.md has no tzVersion.")
    return m[1]


# Files.

# A module's static imports and exports from another module, and its
# imports for effect only, each a statement at the start of a line.
MODULE_REFS = re.compile(r'^(?:import|export)\b[^;"]*?\bfrom\s*"([^"]+)";|^import\s*"([^"]+)";', re.M)


def copy_library():
    """Copies the modules the page loads, from the import map's entries
    and everything they import, into `lib/`, without their source map
    comments, as the maps aren't copied. Fails on an import the map
    doesn't name."""
    todo = [JS / IMPORTS[name] for name in ENTRIES]
    seen = set()
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        text = path.read_text(encoding="utf-8")
        for m in MODULE_REFS.finditer(text):
            spec = m[1] or m[2]
            if spec.startswith("."):
                todo.append((path.parent / spec).resolve())
            elif spec in IMPORTS:
                todo.append(JS / IMPORTS[spec])
            else:
                raise SystemExit(f"{rel(path)} imports {spec}, which the page's import map doesn't name.")
        dest = OUT / "lib" / path.relative_to(JS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(re.sub(r"\n//# sourceMappingURL=\S+\s*$", "\n", text), encoding="utf-8")
    return sorted(OUT / "lib" / path.relative_to(JS) for path in seen)


def check_import_map(page):
    """The page's import map must name the same files as IMPORTS."""
    m = re.search(r'<script type="importmap">([\s\S]*?)</script>', page)
    imports = json.loads(m[1])["imports"] if m else {}
    if imports != {name: f"./lib/{path}" for name, path in IMPORTS.items()}:
        raise SystemExit(f"index.html's import map isn't IMPORTS: {imports}")


def link_modules(name):
    """Gives each `./x.js` that a built module imports its file's hash, as
    the page's references get theirs."""
    path = OUT / name
    text = path.read_text(encoding="utf-8")

    def hashed(m):
        digest = hashlib.sha256((OUT / m[2]).read_bytes()).hexdigest()[:10]
        return f'{m[1]}"./{m[2]}?v={digest}";'

    path.write_text(re.sub(r'^(import .* from )"\./([\w-]+\.js)";$', hashed, text, flags=re.M), encoding="utf-8")


def fill(page, parts, name):
    for key, value in parts.items():
        if f"<!--{key}-->" not in page:
            raise SystemExit(f"{name} has no <!--{key}-->.")
        page = page.replace(f"<!--{key}-->", value)
    left = re.findall(r"<!--[A-Z_]+-->", page)
    if left:
        raise SystemExit(f"Unfilled in {name}: {', '.join(left)}")
    # Each reference gets its file's hash, so browsers fetch changed files
    # instead of reusing cached ones.
    for ref in ["style.css", "app.js", MAP.name]:
        digest = hashlib.sha256((OUT / ref).read_bytes()).hexdigest()[:10]
        page = page.replace(f'"{ref}"', f'"{ref}?v={digest}"')
    return page


def sizes(files):
    data = b"".join(f.read_bytes() for f in files)
    return len(data), len(gzip.compress(data, 9))


def check_js():
    """Type-checks the page's scripts."""
    tsc = SITE / "node_modules" / ".bin" / "tsc"
    if not tsc.exists():
        raise SystemExit("Install the site's tools first (npm ci --prefix site), or pass --no-check.")
    if subprocess.run(["npm", "run", "-s", "check"], cwd=SITE).returncode:
        raise SystemExit("The page's scripts don't type-check.")


def main():
    if not (JS / "solstia" / "solstia.internal.js").exists():
        raise SystemExit("Build the library first: temper build -b js")
    if "--no-check" not in sys.argv[1:]:
        check_js()

    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    # GitHub Pages serves files as they are, without Jekyll.
    (OUT / ".nojekyll").touch()
    for name in ["style.css", *SCRIPTS]:
        shutil.copyfile(SITE / name, OUT / name)
    # Each module before those that import it, so its hash is final.
    link_modules("app.js")

    page = (SITE / "index.html").read_text(encoding="utf-8")
    check_import_map(page)
    lib = copy_library()
    # The Node run reads the import map from the built page, so it goes
    # in first, as it is; the full page replaces it below.
    (OUT / "index.html").write_text(page, encoding="utf-8")

    cases = tour_cases()
    blocks = transcript_blocks()
    found = run_page(cases)
    check_page(cases, found, blocks)
    results = dict(zip(cases, found))

    parts = {
        **live_parts(cases, results),
        **map_parts(),
        "TZ_VERSION": esc(tz_version()),
        "START": start_html(),
    }
    for name, starts in RUNS.items():
        starts = (starts,) if isinstance(starts, str) else starts
        parts[f"{name.upper()}_CODE"] = lang_code(name)
        parts[f"{name.upper()}_RUN"] = "\n".join(run_html(case(cases, start), results) for start in starts)
    (OUT / "index.html").write_text(fill(page, parts, "index.html"), encoding="utf-8")

    print(f"The page's sol matches the tour's transcript for all {len(cases)} of its command lines.")
    own = [OUT / "index.html", OUT / "style.css", *(OUT / s for s in SCRIPTS)]
    raw, gz = sizes(own)
    print(f"The page, with its style and scripts: {raw} bytes, {gz} gzipped")
    raw, gz = sizes(lib)
    print(f"Solstia and Temper's JS runtime, with the tz database: {raw} bytes, {gz} gzipped")
    raw, gz = sizes([OUT / MAP.name])
    print(f"The map's data: {raw} bytes, {gz} gzipped")
    print(f"Built {rel(OUT)}")


if __name__ == "__main__":
    main()
