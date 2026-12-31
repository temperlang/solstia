# Time zone table sizes

How big phase 2's zone tables would be, measured against tz 2026f,
and what other libraries ship. For the plan's open question on how
much history to bundle, now decided: the full history (decision 12).

## Built

`scripts/tzdb.py` packs the default build as estimated below, in
varints of five bits per character rather than base64 of bytes, with
the rule pre-parsed to numbers: `src/tzdb.temper.md` is 113 KB, of
which ids are 9 KB. Solstia's generated code, without tests, before
and after zones (the data, `TimeZone`, and `ZonedDateTime`):

| Backend | Before | After | Growth |
| --- | --- | --- | --- |
| C++ (`init.cpp`, `init.hpp`) | 113 KB | 255 KB | 142 KB |
| C# | 76 KB | 205 KB | 129 KB |
| Java | 81 KB | 208 KB | 127 KB |
| JavaScript | 67 KB | 196 KB | 128 KB |
| Lua | 81 KB | 212 KB | 131 KB |
| Python | 55 KB | 180 KB | 124 KB |
| Rust (`mod.rs`) | 93 KB | 277 KB | 184 KB |

The oracle tests (`src/tzdb-oracle.temper.md`, 1.4 MB) go only into
each backend's tests.

## What others ship

Measured on this machine, except where noted:

| Library | Data | Size |
| --- | --- | --- |
| Python `zoneinfo` | the system's files, or the `tzdata` package (2026f): 625 TZif files, links as copies | 505 KB on disk |
| Java (Temurin 21) | `lib/tzdb.dat` (2026f), full history | 104 KB |
| ICU 74 (C, C++, Java, used by browsers and Node) | `zoneinfo64.res`, full history; names and Windows mappings are another 87 KB | 151 KB |
| C# NodaTime 3.3 | `Tzdb.nzd`, embedded in its 532 KB DLL | 130 KB |
| C# .NET itself | none: the system's files on Linux and macOS, the registry on Windows (not measured) | 0 |
| JS Temporal polyfills | none: zones come through `Intl.DateTimeFormat`, the engine's ICU (not measured) | 0 |
| Rust chrono-tz 0.10 | 7.3 MB of generated Rust source; a stripped release binary that looks up one zone grew by | 1.9 MB |
| Lua | none | 0 |
| zic's own source form | `tzdata.zi`, every zone's rules as text (gzip: 25 KB) | 105 KB |

## Solstia's estimate

A generator from compiled TZif files to one string per zone: each
zone's offsets (with abbreviations from a shared table), its
transitions as deltas in minutes (seconds where needed) packed with
the offset's index in varints, and the POSIX rule for the future, all
in base64 so every backend's source can hold it. Zones that agree over
the kept span share one string. These estimates came from a sketch;
the built generator is above.

tz 2026f, default build (345 zones, 253 links):

| History | Zones | Transitions | Packed | As text | Text, gzip |
| --- | --- | --- | --- | --- | --- |
| Full | 345 | 17,085 | 79 KB | 105 KB | 33 KB |
| Since 1970 | 324 | 11,787 | 49 KB | 65 KB | 15 KB |
| Since 2000 | 219 | 3,464 | 17 KB | 22 KB | 6 KB |

Names add 5.5 KB for canonical zones and 3.6 KB more for links, so
keeping every link (`US/Eastern`, `Asia/Calcutta`) is cheap: canonical
only isn't a size question. The full history with `backzone` (447
zones, each with its own pre-1970 history) is 125 KB packed and
166 KB as text.

The largest zone string is 1.6 KB (`Asia/Hebron`, whose future is
listed, not a rule), well under Java's 64 KB per constant and MSVC's
16 KB per literal, so one string per zone works everywhere and decodes
lazily, one zone at a time. As integer lists instead, the source would
be 2.4 times larger, and worse compiled: Java's array initializers
become bytecode with a 64 KB per-method limit, and Lua has constant
limits per function.

Full history, about 115 KB of text with names, per backend:

- **C++, Rust:** about 115 KB of read-only data (chrono-tz adds 1.9 MB).
- **C#:** about 230 KB in the DLL, since its strings are UTF-16.
- **Java:** about 115 KB in class files, less in a jar.
- **JS:** about 115 KB of source, 37 KB gzipped on the wire.
- **Lua, Python:** about 115 KB of source.

## Recommendation

- **Solstia:** full history, all zones and links, from the default
  build: about 115 KB, near Java's and NodaTime's, under ICU's. Vast
  time and scientific use are why Solstia exists, and a bundled table
  gives the same pre-1970 answers on every backend, which host
  databases don't: this machine's system files are built with
  `backzone` (447 zones), Python's `tzdata` without (345). A
  generator option for since 1970 or since 2000 (about 74 KB or
  31 KB) can come if someone needs it smaller; `backzone` is a
  possible opt-in later.
- **std:** connect to the host's database where there is one (Java,
  C#, JS through `Intl`, Python, C++20's `std::chrono::tzdb`), and
  bundle only where none is (Lua, Rust). If it bundles, since 1970,
  the start of the tz project's own accuracy goal: about 74 KB, or
  19 KB gzipped for JS.
