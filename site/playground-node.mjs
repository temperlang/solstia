// Runs the page's `sol` (sol.js) in Node, as the page runs it, on argument
// lists given as JSON on standard input, and prints what each gave, as
// JSON. build.py runs it on the built site for the tour's command lines,
// and checks the results against the tour's transcript.
//
//     echo '[["read", "PT1H"]]' | node site/playground-node.mjs site/build
//
// Loads Solstia from the built site's `lib/`, the files the page loads,
// resolving the page's import map names the same way.

import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { pathToFileURL } from "node:url";
import { sol } from "./sol.js";

const build = pathToFileURL(`${process.argv[2] ?? "site/build"}/`);
// The page's import map, from its index.html, so Node loads what the page
// loads, the same way.
const page = readFileSync(new URL("index.html", build), "utf8");
const map = JSON.parse(/<script type="importmap">([\s\S]*?)<\/script>/.exec(page)?.[1] ?? "{}").imports ?? {};
registerHooks({
  resolve: (specifier, context, next) => {
    if (Object.hasOwn(map, specifier)) return { url: new URL(map[specifier], build).href, shortCircuit: true };
    return next(specifier, context);
  },
});

const solstia = await import("solstia");
const runs = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(runs.map((/** @type {string[]} */ args) => sol(solstia, args)), null, 1));
