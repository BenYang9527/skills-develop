import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import process from "node:process";
import test from "node:test";
import { fileURLToPath, URL } from "node:url";
import ts from "typescript";
import { measureNPath } from "./npath.mjs";

function scores(body, all = true) {
  const file = ts.createSourceFile(
    "test.ts",
    body,
    ts.ScriptTarget.Latest,
    true,
  );
  return measureNPath([file], all).npath.map((r) => r.value);
}

test("boundary, early returns and large results", () => {
  const branch = "if (x) x++;";
  const sample = [
    "function edge(x) {" + branch.repeat(5) + "}",
    "function over(x) {" + branch.repeat(6) + "}",
    "function guards(x) {" + "if (x) return;".repeat(6) + "}",
    "function big(x) {" + branch.repeat(54) + "}",
  ].join("\n");
  assert.deepEqual(scores(sample), ["32", "64", "7", String(2n ** 54n)]);
  assert.deepEqual(scores(sample, false), ["64", String(2n ** 54n)]);
});

test("short circuit, loop back edge, switch and closures", () => {
  assert.deepEqual(
    scores(`
    function a(x,y) { if(x && y) return 1; return 2; }
    function b(xs) { for(const x of xs) if(x) return 1; if(xs) return 2; }
    function c(x) { switch(x) {case 1: break; case 2: return 2;} }
    function d(x) { return () => x ? 1 : 2; }
  `),
    ["3", "4", "3", "1", "2"],
  );
});

test("the same six decisions count inside nested expressions", () => {
  const args = Array.from({ length: 6 }, (_, i) => "b[" + i + "] ? 1 : 0").join(
    ",",
  );
  assert.deepEqual(
    scores(
      "function a(b){return f(" +
        args +
        ")} function c(b){if(f(" +
        args +
        ")) return;}",
    ),
    ["64", "128"],
  );
});

test("the CLI reports all locations on request and fails on incomplete input", (t) => {
  const dir = mkdtempSync(join(tmpdir(), "npath-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const cli = fileURLToPath(new URL("npath.mjs", import.meta.url));
  const entry = join(dir, "linked.mjs");
  if (process.platform !== "win32") symlinkSync(cli, entry);
  const scan = (...files) =>
    spawnSync(
      process.execPath,
      [process.platform === "win32" ? cli : entry, "--all", ...files],
      {
        cwd: dir,
        encoding: "utf8",
      },
    );
  writeFileSync(join(dir, "a.ts"), "function a() {}");
  writeFileSync(join(dir, "bad.ts"), "function broken(");
  writeFileSync(join(dir, "types.ts"), "type A = number;");
  assert.deepEqual(JSON.parse(scan("a.ts").stdout), {
    functions: 1,
    npath: [{ id: "a.ts:1:1", name: "a", value: "1" }],
  });
  for (const files of [[], ["types.ts"], ["a.ts", "bad.ts"], ["missing.ts"]]) {
    const result = scan(...files);
    assert.notEqual(result.status, 0);
    assert.equal(result.stdout, "");
  }
});

test("switch tests run until the first match and are skipped on fall-through", () => {
  const args = Array.from({ length: 6 }, (_, i) => `b[${i}] ? 1 : 0`).join(",");
  assert.deepEqual(
    scores(`
    function a(x,b) {const n=pack(${args}); switch(x){case n:return 1;default:return 0;}}
    function b(x,b) {switch(x){case pack(${args}):return 1;default:return 0;}}
    function c(x,b) {switch(x){case 1:x++;default:x++;case b ? 2:3:return 1;}}
  `),
    ["128", "128", "5"],
  );
});

test("default parameters are evaluated in the function, computed names in the parent", () => {
  const args = Array.from({ length: 6 }, (_, i) => `b[${i}] ? 1 : 0`).join(",");
  assert.deepEqual(
    scores(`
    function f(b,n=pack(${args})){return n;}
    function g(b){return {[pack(${args})](){return 1;}};}
  `),
    ["64", "64", "1"],
  );
});

test("unsupported control flow fails even outside functions and after a return", () => {
  for (const source of [
    "function f(){return; label:while(false)break label;}",
    "label:while(false)break label; function f(){}",
    "function f(){return; with({}) {} }",
  ]) {
    assert.throws(() => scores(source), /test\.ts:1:.*不支持/);
  }
});
