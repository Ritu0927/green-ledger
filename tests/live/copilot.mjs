/* global console, document, innerWidth, fetch */
import { URL } from "node:url";
import { chromium, expect } from "@playwright/test";
import process from "node:process";
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import assert from "node:assert/strict";
assert.equal(process.env.GL_ENV, "development");
const tenant = "qa" + randomBytes(6).toString("hex");
execFileSync("backend/local.sh", [
  "run",
  "python",
  "-c",
  `from backend.seed import seed; seed(["${tenant}"])`,
]);
const browser = await chromium.launch();
try {
  const p = await browser.newPage({ viewport: { width: 1440, height: 1024 } });
  const errors = [];
  p.on("pageerror", (err) => errors.push(err.message));
  p.setDefaultTimeout(20000);
  const b = (name) => p.getByRole("button", { name, exact: true });
  const login = async (firm) => {
    await p.goto("http://127.0.0.1:5179/login");
    await p.getByLabel("Email").fill("prep@" + firm + ".invalid");
    await p.getByLabel("Password").fill(process.env.GL_DEMO_PASSWORD);
    await b("Sign in").click();
    await expect(b("Sign out")).toBeVisible();
    await p.goto(
      "http://127.0.0.1:5179/dashboard?eng=" + firm + "-avery-2025",
      { waitUntil: "networkidle" },
    );
    await b("Open Copilot").click();
  };
  const ask = async (question) => {
    await p.getByLabel("Ask Copilot", { exact: true }).fill(question);
    await b("Ask").click();
    await expect(p.locator(".cp-answer").first()).toContainText(question, {
      timeout: 40000,
    });
  };
  await login("elm");
  await ask("Why is interest income different from the draft?");
  await expect(p.locator(".cp-total")).toContainText("+$202.00");
  await p
    .locator(".copilot")
    .screenshot({ path: "backend/.local/test/copilot-comparison.png" });
  const thread = await p.getByLabel("Conversation history").inputValue();
  assert.ok(thread);
  await p.reload();
  await b("Open Copilot").click();
  await p.getByLabel("Conversation history").selectOption(thread);
  await expect(p.locator(".cp-total")).toContainText("$1,700.61");
  await ask("Show me the original");
  const source = p.locator(".cp-sources a").first();
  await expect(source).toContainText("$214.49");
  const obs = new URL(
    await source.getAttribute("href"),
    p.url(),
  ).searchParams.get("obs");
  await source.click();
  await expect(p.locator(".field.picked")).toHaveAttribute(
    "id",
    "field-" + obs,
  );
  await b("Open Copilot").click();
  await ask("What changed after reanalysis?");
  await expect(p.locator(".cp-answer")).toContainText("retain");
  await p
    .locator(".copilot")
    .screenshot({ path: "backend/.local/test/copilot-reanalysis.png" });
  await p.goto("http://127.0.0.1:5179/dashboard?eng=elm-other-2025");
  await b("Open Copilot").click();
  await expect(p.locator(".copilot")).not.toContainText("Savings");
  await ask("What wages are recorded?");
  await expect(p.locator(".cp-answer")).toContainText("Insufficient");
  await b("Sign out").click();
  await expect(b("Sign in")).toBeVisible();
  await login(tenant);
  await ask("Draft a clarification request about missing documents");
  const requests = () =>
    p.evaluate(
      async () =>
        (
          await (
            await fetch("http://127.0.0.1:8187/api/v1/requests", {
              credentials: "include",
            })
          ).json()
        ).length,
    );
  assert.equal(await requests(), 0);
  await b("Confirm and send to client").click();
  await expect(p.locator(".copilot")).toContainText("Request sent");
  assert.equal(await requests(), 1);
  await p.setViewportSize({ width: 390, height: 844 });
  assert.ok(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  );
  assert.deepEqual(errors, []);
  console.log(
    "PASS live Copilot, history, citations, reanalysis, client switch, draft confirmation, mobile",
  );
} finally {
  await browser.close();
}
