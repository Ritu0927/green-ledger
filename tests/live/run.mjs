/* global console, fetch, document, innerWidth */
import { chromium, expect } from "@playwright/test";
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import { setTimeout as delay } from "node:timers/promises";
import { performance } from "node:perf_hooks";
import process from "node:process";
import assert from "node:assert/strict";
const cli = "backend/local.sh",
  local = (...args) =>
    execFileSync(cli, args, {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    });
if (process.env.GL_ENV !== "test" || process.env.GL_TARGET !== "test")
  throw Error(
    "Use GL_TARGET=test backend/local.sh run node tests/live/run.mjs",
  );
const root = "backend/.local/test/browser";
fs.mkdirSync(root, { recursive: true });
const ui = "http://127.0.0.1:5197",
  api = "http://127.0.0.1:8197/api/v1";
const pass = process.env.GL_DEMO_PASSWORD;
const fixture = "backend/tests/fixtures/";
const tenant = "live" + Date.now(),
  scan = tenant + "scan",
  e = tenant + "-avery-2025";
const env = { ...process.env };
for (const k of Object.keys(env))
  if (k.startsWith("GL_") || k.startsWith("VITE_")) delete env[k];
env.GL_TARGET = "test";
env.VITE_DATA_MODE = "live";
env.VITE_API_BASE = api;
let web, server, worker, browser;
const start = (cmd, args) => spawn(cmd, args, { stdio: "ignore", env });
async function stop(child) {
  if (!child || child.exitCode !== null || child.signalCode) return;
  await new Promise((resolve) => {
    child.once("exit", resolve);
    child.kill("SIGTERM");
  });
}
async function ready(url, child) {
  for (let i = 0; i < 80; i++) {
    if (child.exitCode !== null) throw Error("Service failed to start");
    if ((await fetch(url).catch(() => null))?.ok) return;
    await delay(200);
  }
  throw Error("Readiness timeout");
}
async function services() {
  server = start(cli, ["api"]);
  worker = start(cli, ["worker"]);
  await ready(api + "/ready", server);
}
const stats = {},
  checked = [],
  errors = [];
async function check(name, fn) {
  let t = performance.now();
  await fn();
  stats[name] = Math.round(performance.now() - t);
  checked.push(name);
  console.log("PASS", name, stats[name]);
}
const b = (p, name) => p.getByRole("button", { name, exact: true });
const see = (p, text) =>
  expect(
    p.getByText(text, { exact: false }).filter({ visible: true }).first(),
  ).toBeVisible({ timeout: 12000 });
const link = (p, text) =>
  p
    .getByRole("link", { name: new RegExp(text) })
    .first()
    .click();
async function shot(p, name) {
  await p.evaluate(() => document.fonts.ready);
  if (["replacement","decision","conflict","evidence","ocr"].includes(name)){
    await expect(p.locator(".region.selected")).toBeVisible()
    await p.locator(".paper img").evaluate(img=>img.decode())
  }
  await p.screenshot({
    path: root + "/" + name + ".png",
    animations: "disabled",
  });
}
async function page() {
  const p = await browser.newPage({ viewport: { width: 1540, height: 1040 } });
  p.setDefaultTimeout(10000);
  p.on("pageerror", (err) => errors.push(err.name));
  p.on("response", async (r) => {
    if (!r.url().startsWith(api) || r.request().method() === "OPTIONS") return;
    const name = r.url().split("?")[0].split("/").at(-1);
    if (
      [
        "workspace",
        "review",
        "documents",
        "reconciliation",
        "decisions",
        "login",
        "preview",
        "analyze",
        "timeline",
      ].includes(name) &&
      r.ok()
    ) {
      await r.finished().catch(() => {});
      const t = r.request().timing();
      if (t.responseEnd >= 0)
        (stats["http " + name] ??= []).push(Math.round(t.responseEnd));
    }
    if (r.status() >= 500) console.log("HTTP", r.status(), name);
  });
  return p;
}
async function sign(p, role, firm = tenant) {
  await p.goto(ui + "/login");
  await p.getByLabel("Email").fill(role + "@" + firm + ".invalid");
  await p.getByLabel("Password").fill(pass);
  await b(p, "Sign in").click();
  await expect(b(p, "Sign out")).toBeVisible();
}
async function upload(p, paths) {
  await p.locator("input[type=file]").setInputFiles(paths);
  await b(p, "Upload and analyze").click();
  await expect(p.getByText("Submitted", { exact: true })).toHaveCount(
    paths.length,
    { timeout: 30000 },
  );
}
async function processed(p, n) {
  await expect(p.getByText("Completed", { exact: true })).toHaveCount(n, {
    timeout: 90000,
  });
}
async function survey(p) {
  for (let i = 0; i < 5; i++) {
    await see(p, i + 1 + ". ");
    const form = p.locator(".question select");
    for (let j = 0; j < (await form.count()); j++) {
      const q = form.nth(j),
        k = await q.getAttribute("name");
      await q.selectOption(
        ["employerCount", "interestAccountCount"].includes(k)
          ? "2"
          : ["workedForEmployers", "bankInterest"].includes(k)
            ? "yes"
            : "no",
      );
    }
    if (!i) {
      await b(p, "Save progress").click();
      await see(p, "Saved · revision");
      await p.reload();
      await expect(p.locator("[name=addressChanged]")).toHaveValue("no");
      await shot(p, "survey");
    }
    await b(p, i === 4 ? "Submit intake" : "Next section").click();
  }
  await see(p, "Review responses");
}
const amount = async (p) => {
  await see(p, "$124,600.00");
  await see(p, "$1,700.61");
};
const issue = (p, code) =>
  p.locator(".issue").filter({ hasText: code }).first();
const field = (p, text) =>
  p.locator(".field").filter({ hasText: text }).first();
async function main() {
  for (const url of [api + "/health", ui])
    if (await fetch(url).catch(() => null))
      throw Error(
        "Stop the existing project stack before running the live suite",
      );
  local("migrate");
  local(
    "run",
    "python",
    "-c",
    'from backend.seed import seed;seed(["' + tenant + '","' + scan + '"])',
  );
  web = start("node", [
    "node_modules/vite/bin/vite.js",
    "--strictPort",
    "--port",
    "5197",
  ]);
  await ready(ui, web);
  await services();
  browser = await chromium.launch();
  const client = await page(),
    prep = await page(),
    review = await page();
  await client.goto(ui);
  await see(client, "Sign in to");
  await client.setViewportSize({width:1040,height:740})
  await shot(client, "login");
  await client.setViewportSize({width:1540,height:1040})
  await check("Client login", async () => {
    await sign(client, "avery");
    await see(client, "Guided intake");
  });
  await check("Survey save restore and submit", () => survey(client));
  await shot(client, "client-dashboard");
  await client.locator("#checklist").scrollIntoViewIfNeeded();
  await client
    .locator("#checklist")
    .screenshot({ path: root + "/checklist.png" });
  const files = fs
    .readdirSync(fixture + "native")
    .sort()
    .map((n, i) => ({
      name: "Statement " + (i + 1) + ".pdf",
      mimeType: "application/pdf",
      buffer: fs.readFileSync(fixture + "native/" + n),
    }));
  assert.equal(files.length, 6);
  await check("Upload six and enqueue", () => upload(client, files));
  await client
    .getByRole("heading", { name: "Submit statements" })
    .evaluate((el) => el.scrollIntoView({ block: "start" }));
  await shot(client, "processing");
  await check("Native batch wait", async () => {
    await expect(client.locator("text=Processing documents…")).toHaveCount(0, {
      timeout: 40000,
    });
    await expect(client.getByText("Received", { exact: true })).toHaveCount(4, {
      timeout: 40000,
    });
  });
  await check("Preparer dashboard", async () => {
    await sign(prep, "prep");
    await see(prep, "X08");
  });
  await shot(prep, "dashboard");
  await check("Client change", async () => {
    await prep
      .getByLabel("Engagement", { exact: true })
      .selectOption(tenant + "-other-2025");
    await see(prep, "No active items");
    await expect(prep.locator(".issue")).toHaveCount(0);
    await prep.getByLabel("Engagement", { exact: true }).selectOption(e);
    await see(prep, "X08");
  });
  await check("Document list", async () => {
    await link(prep, "Documents");
    await see(prep, "duplicate");
    await see(prep, "superseded");
  });
  await shot(prep, "duplicate");
  await b(prep, "Inspect").nth(1).click();
  await see(prep, "Changes in replacement");
  await shot(prep, "replacement");
  await check("Financial totals", async () => {
    await link(prep, "Return Workspace");
    await amount(prep);
    await prep.locator("summary").filter({ hasText: "Wages" }).click();
    await see(prep, "$89,400.00");
    await see(prep, "$35,200.00");
    await see(prep, "excluded · duplicate");
    await prep.locator("summary").filter({ hasText: "Wages" }).click();
  });
  await check("Independent mismatch", async () => {
    await prep
      .locator("summary")
      .filter({ hasText: "Interest income" })
      .click();
    await prep.getByLabel("Draft 2b").fill("1,498.61");
    await prep.getByLabel("Reason 2b").fill("Independent draft worksheet");
    await b(prep, "Save draft").click();
    await see(prep, "+$202.00");
    await see(prep, "X22");
    await see(prep, "$214.49");
    await see(prep, "$416.49");
    await see(prep, "$1,284.12");
    await see(prep, "excluded · superseded");
  });
  await shot(prep, "discrepancy");
  const source = prep
    .locator(".row")
    .filter({ hasText: "corrected statement" })
    .filter({ hasText: "$416.49" })
    .first();
  await check("Source navigation", async () => {
    await source.getByText("View evidence").click();
    await expect(prep.locator(".region.selected")).toBeVisible();
    await expect(prep.locator(".picked")).toContainText("interest");
  });
  await shot(prep, "evidence");
  await check("Evidence zoom and selection", async () => {
    const region = prep.locator(".region.selected"),
      before = await region.boundingBox();
    await b(prep, "Zoom +").click();
    assert(
      Math.abs((await region.boundingBox()).width / before.width - 1.25) < 0.02,
    );
    await b(prep, "Fit").click();
    await b(prep, "Locate issuer_name 1").click();
    await expect(prep.locator(".picked")).toContainText("issuer name");
  });
  await sign(review, "review");
  await review.goto(prep.url());
  await field(review, "issuer name").click();
  async function correction(p) {
    await p.getByLabel("Decision", { exact: true }).selectOption("correct");
    await p
      .getByLabel("Correction", { exact: true })
      .fill("FIRST HARBOR SAVINGS");
    await p
      .getByLabel("Decision reason")
      .fill("Standardize issuer capitalization");
  }
  await correction(review);
  await correction(prep);
  await check("Correction", async () => {
    await b(prep, "Save decision").click();
    await see(prep, "Accepted · FIRST HARBOR SAVINGS");
  });
  await shot(prep, "decision");
  await check("Stale reviewer prevented", async () => {
    await b(review, "Save decision").click();
    await see(review, "Conflict.");
  });
  await check("Reanalysis and X20", async () => {
    await b(prep, "Reanalyze").click();
    await see(prep, "X20 · New reading");
    await see(prep, "Accepted · FIRST HARBOR SAVINGS");
  });
  await shot(prep, "conflict");
  await check("Reviewer retains", async () => {
    await review.reload();
    await see(review, "X20 · New reading");
    await review
      .getByLabel("Decision reason")
      .fill("Confirmed original professional correction");
    await b(review, "Save decision").click();
    await expect(
      review.getByText("X20 · New reading", { exact: false }),
    ).toHaveCount(0);
    await see(review, "Accepted · FIRST HARBOR SAVINGS");
  });
  await link(prep, "CPA Dashboard");
  await see(prep, "X22");
  await issue(prep, "X22").locator("summary").click();
  await shot(prep, "queue");
  await check("X22 opens comparison", async () => {
    await issue(prep, "X22").getByText("Inspect evidence").click();
    await see(prep, "+$202.00");
    await link(prep, "CPA Dashboard");
  });
  await check("Request response close", async () => {
    const item = issue(prep, "X22");
    await item.locator("summary").click();
    await item
      .getByLabel("Message or reason")
      .fill("Please confirm the corrected statement.");
    await b(item, "Request information").click();
    await see(prep, "Request sent");
    await b(client, "Refresh inbox").click();
    await client
      .getByLabel("Client reply")
      .fill("The replacement statement is current.");
    await b(client, "Send reply").click();
    await see(client, "ANSWERED");
    await b(prep, "Refresh inbox").click();
    await b(prep, "Close request").click();
    await see(prep, "CLOSED");
  });
  await prep.getByLabel("Filter timeline").fill("decision");
  await see(prep, "Professional decision");
  await prep
    .locator(".timeline")
    .evaluate((el) => el.parentElement.scrollIntoView({ block: "center" }));
  await shot(prep, "audit");
  const other = await page();
  for (const [role, f] of [
    ["other", tenant],
    ["avery", scan],
    ["spare", tenant],
    ["admin", tenant],
  ])
    await check("Isolation " + role, async () => {
      await sign(other, role, f);
      await other.goto(ui + "/client-workspace?eng=" + e);
      await see(
        other,
        role === "admin" ? "Access denied" : "No assigned engagement",
      );
      await other.goto(ui + "/return-workspace?eng=" + e);
      await see(
        other,
        role === "spare" ? "No assigned engagement" : "Access denied",
      );
      await b(other, "Sign out").click();
      await see(other, "Sign in to");
    });
  const scanner = await page();
  await sign(scanner, "avery", scan);
  await check("Scan upload and OCR", async () => {
    await upload(scanner, [fixture + "scan.pdf"]);
    await processed(scanner, 1);
  });
  await sign(other, "prep", scan);
  await link(other, "Documents");
  await b(other, "Inspect").click();
  await see(other, "OCR_REQUIRED");
  await see(other, "$1,284.12");
  await expect(other.locator(".region.selected")).toBeVisible();
  await shot(other, "ocr");
  for (const width of [1280, 900, 390])
    await check("Responsive " + width, async () => {
      await other.setViewportSize({ width, height: 900 });
      await other.waitForTimeout(220);
      assert(
        await other.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
      );
      await shot(other, "width-" + width);
    });
  await check("OCR review signals", async () => {
    await expect(
      other.locator(".field").filter({ hasText: "issuer id" }),
    ).toContainText("AMBIGUOUS");
    await b(other, "Locate interest 1").click();
    await expect(other.locator(".picked")).toContainText("$1,284.12");
  });
  await check("Approval blocked and returned", async () => {
    await prep.getByLabel("Review note").fill("Ready for second review");
    await b(prep, "Submit for review").click();
    await see(prep, "Engagement review · REVIEW");
    await link(review, "CPA Dashboard");
    await review
      .getByLabel("Review note")
      .fill("Outstanding difference requires investigation");
    await b(review, "Approve review").click();
    await see(review, "Conflict.");
    await b(review, "Return for changes").click();
    await see(review, "Engagement review · CHANGES");
  });
  await check("Invalid upload and offline worker", async () => {
    await stop(worker);
    const blank = root + "/blank.pdf";
    local(
      "run",
      "python",
      "-c",
      'import pypdfium2 as p;d=p.PdfDocument.new();d.new_page(300,400);d.save("' +
        blank +
        '")',
    );
    await scanner
      .locator("input[type=file]")
      .setInputFiles(
        [
          blank,
          {
            name: "invalid.pdf",
            mimeType: "application/pdf",
            buffer: fs.readFileSync("backend/README.md"),
          },
        ].map((x) =>
          typeof x === "string"
            ? {
                name: "empty.pdf",
                mimeType: "application/pdf",
                buffer: fs.readFileSync(x),
              }
            : x,
        ),
      );
    await b(scanner, "Upload and analyze").click();
    await see(scanner, "Select a valid PDF");
    await see(scanner, "QUEUED");
    worker = start(cli, ["worker"]);
    await expect(scanner.getByText("Unsupported", { exact: true })).toBeVisible(
      { timeout: 30000 },
    );
  });
  await check("Admin revocation", async () => {
    const manager = await page();
    await sign(manager, "admin");
    const row = manager
      .locator("section.panel")
      .filter({ hasText: "Avery Stone" })
      .locator(".row")
      .filter({ hasText: "prep@" });
    await b(row, "Revoke").click();
    await expect(b(row, "Assign")).toBeVisible();
    await prep.goto(ui + "/documents?eng=" + e);
    await see(prep, "No assigned engagement");
    await b(row, "Assign").click();
    await expect(b(row, "Revoke")).toBeVisible();
    await manager.close();
  });
  await check("Sign out and restore", async () => {
    await b(prep, "Sign out").click();
    await sign(prep, "prep");
    await see(prep, "X22");
  });
  await check("Outage without fallback", async () => {
    await stop(worker);
    await stop(server);
    await prep.reload();
    await see(prep, "Service unavailable");
    await expect(prep.locator("main")).toHaveCount(0);
  });
  if (process.argv.includes("--restart")) {
    local(
      "run",
      "python",
      "-c",
      `from backend.app.db import engine
with engine.connect() as c:
 if c.exec_driver_sql("select count(*) from pg_stat_activity where backend_type='client backend' and pid<>pg_backend_pid()").scalar():raise SystemExit('Other clients connected')`,
    );
    local("stop");
    local("start");
    console.log("Restarted isolated PostgreSQL");
  }
  await services();
  await check("Persistence after restart", async () => {
    await b(prep, "Retry").click();
    await see(prep, "X22");
    await see(prep, "CLOSED");
    await see(prep, "Professional decision");
    await see(prep, "Engagement review · CHANGES");
    await link(prep, "Return Workspace");
    await amount(prep);
    await see(prep, "+$202.00");
    await review.goto(
      await source.getByText("View evidence").evaluate((el) => el.href),
    );
    await field(review, "issuer name").click();
    await see(review, "Accepted · FIRST HARBOR SAVINGS");
    await review
      .locator("summary")
      .filter({ hasText: "Reading details" })
      .click();
    await see(review, "Confirmed original professional correction");
  });
  await check("Expired session", async () => {
    local(
      "run",
      "python",
      "-c",
      `from backend.app.db import engine
from backend.app.tables import sessions
from sqlalchemy import update,func
with engine.begin() as db:db.execute(update(sessions).where(sessions.c.actor=='${tenant}-prep').values(expires=func.now()))`,
    );
    await b(prep, "Refresh").click();
    await see(prep, "Session ended");
  });
  const times = local(
    "run",
    "python",
    "-c",
    `from backend.app.db import engine
from sqlalchemy import select
from backend.app.tables import jobs as j
import json
with engine.connect() as c:print(json.dumps([list(x) for x in c.execute(select(j.c.eng,j.c.duration_ms,j.c.wait_ms).where(j.c.eng.in_(['${e}','${scan}-avery-2025']),j.c.state=='COMPLETED'))]))`,
  );
  for (const [eng, ms, wait] of JSON.parse(times)) {
    const group = eng === e ? "Native" : "OCR";
    (stats[group + " inference"] ??= []).push(ms);
    (stats[group + " wait"] ??= []).push(wait);
  }
  assert.deepEqual(errors, []);
  console.log("Passed checks", checked.length);
}
try {
  await main();
} catch (error) {
  console.log(
    "Failure",
    String(error).replaceAll(pass, "[redacted]").slice(0, 1100),
  );
  process.exitCode = 1;
} finally {
  fs.writeFileSync(
    root + "/metrics.json",
    JSON.stringify({ stats, checked, tenant }),
  );
  await browser?.close();
  await stop(worker);
  await stop(server);
  await stop(web);
}
