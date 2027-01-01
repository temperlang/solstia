# Demos

## Tour

`tour/` has the same small program in each supported language: `sol`,
a command about time. `sol at TIME ZONE...` prints an instant (RFC
3339) or zoned date-time (RFC 9557) in each tz zone, with its
abbreviation. `sol transitions ZONE YEAR` prints each change of offset
there that year, as the wall clock sees it, gap or overlap. `sol month
ZONE YEAR MONTH` prints a month's calendar there, marks the days that
aren't 24 hours long (`*`, or `--` for a skipped day), and lists their
lengths and the month's transitions. `sol read TEXT` says what the
text is (a zoned date-time, an offset date-time, a plain date-time, a
date, or a duration) and its parts; `sol between TIME TIME`, the exact
duration from one to the other. A mistake goes to standard error, with
where it is in the text, and exit status 2.

`run.py` runs each one with the command lines in its `CASES` and
compares the transcript with `tour/expected.txt`, so the tours double
as a cross-language test of zones, transitions, day lengths, parsing,
formatting, and vast years. The site (`site/`) shows the tours'
snippets in every language, and checks its own JavaScript against the
same transcript.

First build the libraries from the repo's top, with
[Temper](https://temperlang.dev/):

    temper build -b cpp -b csharp -b java -b js -b lua -b py -b rust

Each tour uses the generated library in `temper.out/` by relative path,
beside Temper's runtime and std. Build and run one from its directory:

| Language | In `tour/…` | Commands |
|---|---|---|
| C++ | `cpp` | `cmake -B build && cmake --build build --target tour && ./build/tour month Pacific/Apia 2011 12` |
| C# | `csharp` | `dotnet run -- month Pacific/Apia 2011 12` |
| Java | `java` | `./gradlew installDist && build/install/tour/bin/tour month Pacific/Apia 2011 12` |
| JavaScript | `js` | `npm ci && node --preserve-symlinks tour.js month Pacific/Apia 2011 12` |
| Lua | `lua` | `lua -l paths tour.lua month Pacific/Apia 2011 12` |
| Python | `py` | `uv run tour.py month Pacific/Apia 2011 12` |
| Rust | `rust` | `cargo run -- month Pacific/Apia 2011 12` |

Or run them all and compare each with `expected.txt`:

    uv run demos/run.py [LANGUAGE ...]

CI does the same for each backend, after its tests, and for Lua on Lua
5.1 and LuaJIT too (set `LUA` to choose the interpreter). After changing
a tour's output on purpose, `uv run demos/run.py --write py` rewrites
`expected.txt` from one language; then check the rest match it.

On Lua 5.1 and LuaJIT, which have no integers, `Int64` values are
temper-core's tables, so the Lua tour makes and reads them with
temper-core's functions (`int32_toint64`, `int64_tofloat64`), and its
`tostring` for their digits. Java's Gradle build compiles the generated
sources along with the tour, so the generated Maven project needn't be
installed first. JavaScript's `--preserve-symlinks` lets the generated
packages, which `npm ci` links into the tour's `node_modules`, find each
other there.
