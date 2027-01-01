# /// script
# requires-python = ">=3.11"
# ///
"""Runs Solstia's tour in each language and checks the output matches.

Usage, from anywhere in the repo, after building the libraries:

    temper build -b cpp -b csharp -b java -b js -b lua -b py -b rust
    uv run demos/run.py [LANGUAGE ...]

Each `demos/tour/<language>/` builds with that language's usual tools,
as demos/README.md shows, into a program named `sol`. This builds it,
then runs it once for each command line in CASES, and writes a
transcript: each command line, what the program printed to standard
output and to standard error, and its exit status. Every language's
transcript must be exactly `demos/tour/expected.txt`. Exits non-zero on
any failure.
"""

import argparse
import difflib
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOUR = ROOT / "demos" / "tour"

# Builds C#'s tour. No build servers, which would stay running after.
DOTNET_BUILD = ["dotnet", "build", "-v", "q", "--nologo", "-nodeReuse:false", "-p:UseSharedCompilation=false"]

# Node finds the generated packages' own imports beside them in the
# tour's node_modules, where `npm ci` links them, not where they are.
NODE = ["node", "--preserve-symlinks"]

# Per language, run in its directory: the commands that build the tour,
# and the command that runs it, to which each case's arguments are added.
LANGUAGES = {
    "cpp": (
        [
            ["cmake", "-B", "build", "-DCMAKE_BUILD_TYPE=Release"],
            ["cmake", "--build", "build", "--target", "tour", "-j", "2"],
        ],
        ["build/tour"],
    ),
    # Building first keeps compiler warnings out of the tour's output.
    "csharp": ([DOTNET_BUILD], ["dotnet", "run", "--no-build", "--"]),
    # installDist puts a launcher script in build/install, so each case
    # runs without Gradle.
    "java": ([["./gradlew", "-q", "--no-daemon", "installDist"]], ["build/install/tour/bin/tour"]),
    # ci, not install: it re-copies the generated library after a rebuild.
    "js": ([["npm", "ci", "--silent", "--no-audit", "--no-fund"]], [*NODE, "tour.js"]),
    "lua": ([], [os.environ.get("LUA", "lua"), "-l", "paths", "tour.lua"]),
    "py": ([["uv", "sync", "-q"]], ["uv", "run", "-q", "--no-sync", "tour.py"]),
    "rust": ([["cargo", "build", "-q", "--release"]], ["target/release/tour"]),
}

# The command lines the tour runs, as `sol` would be run from a shell.
CASES = [
    # An instant in six zones, at the moment New York's clocks skip 2:00.
    "sol at 2026-03-08T07:00:00Z America/New_York America/Los_Angeles Europe/London Asia/Kolkata "
    "Australia/Lord_Howe Pacific/Chatham",
    # RFC 9557 text: the second 1:30 of New York's autumn overlap.
    "sol at '2026-11-01T01:30:00-05:00[America/New_York]' UTC Asia/Tokyo",
    # A year's transitions: an hour, half an hour (Lord Howe Island),
    # Samoa's skipped day, none, and London's by today's rule a billion
    # years on.
    "sol transitions America/New_York 2026",
    "sol transitions Australia/Lord_Howe 2026",
    "sol transitions Pacific/Apia 2011",
    "sol transitions Asia/Kolkata 2026",
    "sol transitions Europe/London 1000000000",
    # Months with days that aren't 24 hours long.
    "sol month America/New_York 2026 3",
    "sol month Australia/Lord_Howe 2026 4",
    "sol month Pacific/Apia 2011 12",
    # Reading each kind of text.
    "sol read '2026-03-08T02:30:00[America/New_York]'",
    "sol read 1996-12-19T16:39:57-08:00",
    "sol read 2026-03-08T02:30",
    "sol read -13800000000-01-01",
    "sol read +5000000000-06-21",
    "sol read PT90M0.5S",
    # Exact durations: New York's 23-hour day, and back to 13.8 billion
    # years ago.
    "sol between '2026-03-07T09:00:00-05:00[America/New_York]' '2026-03-08T09:00:00-04:00[America/New_York]'",
    "sol between -13800000000-01-01T00:00:00Z 2027-01-01T00:00:00Z",
    # Mistakes.
    "sol read 1985-02-29T00:00:00Z",
    "sol read '2026-07-04T12:00:00-05:00[America/New_York]'",
    "sol at 2026-01-01T00:00:00Z Mars/Olympus_Mons",
    "sol month America/New_York 2026 13",
    "sol",
]


def run(args, dir):
    """Runs one command in `dir`, returning what it printed."""
    return subprocess.run(args, cwd=dir, capture_output=True, encoding="utf-8")


def build(language):
    for args in LANGUAGES[language][0]:
        result = run(args, TOUR / language)
        if result.returncode != 0:
            raise RuntimeError(f"{' '.join(args)} failed:\n{result.stderr}{result.stdout}")


def split(line):
    """A case's arguments after `sol`."""
    words = shlex.split(line)
    assert words[0] == "sol", line
    return words[1:]


def transcript(language):
    """Runs every case, returning the transcript."""
    dir = TOUR / language
    command = LANGUAGES[language][1]
    out = []
    for line in CASES:
        result = run([*command, *split(line)], dir)
        out.append(f"$ {line}\n")
        out.append(result.stdout)
        if result.stderr:
            out.append("(standard error)\n")
            out.append(result.stderr)
        out.append(f"(exit status {result.returncode})\n\n")
    return "".join(out).replace("\r\n", "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("languages", nargs="*", metavar="LANGUAGE", help=", ".join(LANGUAGES))
    parser.add_argument("--write", action="store_true", help="write the first language's transcript as expected.txt")
    options = parser.parse_args()
    languages = options.languages or list(LANGUAGES)
    unknown = set(languages) - set(LANGUAGES)
    if unknown:
        parser.error(f"unknown: {', '.join(sorted(unknown))}")
    failed = []
    for language in languages:
        try:
            build(language)
            actual = transcript(language)
            if options.write:
                (TOUR / "expected.txt").write_text(actual, encoding="utf-8")
                print(f"{language}: wrote expected.txt")
                options.write = False
                continue
            expected = (TOUR / "expected.txt").read_text(encoding="utf-8")
            if actual == expected:
                print(f"{language}: ok, {len(CASES)} command lines match")
                continue
            print(f"{language}: output differs")
            sys.stdout.writelines(
                difflib.unified_diff(
                    expected.splitlines(keepends=True), actual.splitlines(keepends=True), "expected.txt", language
                )
            )
        except (RuntimeError, OSError) as error:
            print(f"{language}: error\n{error}")
        failed.append(language)
    if failed:
        print(f"Failed: {' '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
