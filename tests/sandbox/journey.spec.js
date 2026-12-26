import { test, expect } from "@playwright/test";
test("Avery · intake to handoff with preserved decisions", async ({
  page: p,
}, info) => {
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (e) => {
    if (e.type() === "error") errors.push(e.text());
  });
  p.on("request", (r) => {
    if (
      new URL(r.url()).origin !== "http://127.0.0.1:4198" ||
      r.url().includes("/api/")
    )
      errors.push("nonstatic");
  });
  await p.goto("/");
  const button = (name) => p.getByRole("button", { name, exact: true }),
    click = (name) => button(name).click();
  const nav = (t) => p.locator("nav").getByText(t, { exact: false }).click();
  const role = (i) => p.getByLabel("Switch demo role").selectOption(String(i));
  const avery = () =>
    p.locator(".clientRow").filter({ hasText: "Avery Stone" }).click();
  const field = (name, v) => p.getByLabel(name, { exact: true }).fill(v);
  const has = (text) => expect(p.locator("body")).toContainText(text);
  const shot = async (name) => {
    await p.evaluate(() => window.scrollTo(0, 0));
    expect(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      name,
    ).toBeTruthy();
    if (info.project.name === "desktop")
      await p.screenshot({
        path: "docs/portfolio/sandbox/" + name + ".png",
        fullPage: true,
      });
  };
  await click("Continue as Taxpayer");
  await shot("taxpayer");
  await expect(p.locator("input[type=file]")).toHaveCount(0);
  await nav("Intake");
  for (let j = 0; j < 5; j++) {
    const questions = p.locator(".question select");
    for (let k = 0; k < (await questions.count()); k++) {
      const q = questions.nth(k),
        key = await q.getAttribute("name");
      await q.selectOption(
        ["bankInterest", "workedForEmployers"].includes(key)
          ? "yes"
          : ["employerCount", "interestAccountCount"].includes(key)
            ? "2"
            : "no",
      );
    }
    await click(j === 4 ? "Submit intake" : "Next section");
  }
  await p.reload();
  await expect(p.locator(".item")).toHaveCount(6);
  for (let j = 0; j < 5; j++)
    await p.locator(".item").nth(j).getByText("Submit sample").click();
  await role(1);
  await avery();
  await has("1 outstanding");
  await click("Request document");
  await click("Send request");
  await role(0);
  await nav("Messages");
  await has("Please submit");
  await field("Send reply", "Replacement is attached");
  await click("Send reply");
  await nav("Documents");
  await click("Submit First Harbor Savings · Corrected");
  await role(1);
  await avery();
  await nav("Messages");
  await has("Replacement is attached");
  await click("Close request");
  await nav("Documents");
  const inspect = async (i) =>
    p.locator(".item").nth(i).getByText("Inspect").click();
  await inspect(5);
  await p.locator(".fields button").filter({ hasText: "issuer name" }).click();
  await field("New accepted value", "FIRST HARBOR SAVINGS");
  await field("Reason or internal note", "Match statement capitalization");
  await click("Save changes");
  await field("Reason or internal note", "Private reviewer reminder");
  await click("Save internal note");
  await click("Reanalyze sample");
  await has("correction remains");
  await field("Reason or internal note", "Read the printed issuer");
  await click("Retain correction");
  await click("Verify document");
  await p.locator('.paper button[aria-label="Locate interest"]').click();
  await p.locator(".paper img").evaluate((img) => img.decode());
  await expect(p.locator(".fields button[aria-pressed=true]")).toContainText(
    "416.49",
  );
  await click("Zoom in");
  await click("Fit width");
  await shot("evidence");
  await click("Exclude duplicate");
  await click("Use corrected statement");
  for (const i of [0, 2, 3]) {
    await nav("Documents");
    await inspect(i);
    await click("Verify document");
  }
  await nav("Dashboard");
  await shot("preparer");
  await avery();
  await nav("Reconciliation");
  for (const t of [
    "$124,600.00",
    "$1,700.61",
    "$1,498.61",
    "+$202.00",
    "$214.49",
    "Superseded",
    "Excluded duplicate",
  ])
    await has(t);
  await shot("reconciliation");
  await click("✧ Copilot");
  await click("Explain interest difference");
  await expect(p.locator(".assistant")).toContainText("$202.00");
  await p
    .locator(".assistant")
    .getByText("First Harbor Savings · Corrected ↗")
    .click();
  await has("FIRST HARBOR SAVINGS");
  await nav("Review");
  await expect(button("Submit for senior review")).toBeDisabled();
  await nav("Reconciliation");
  await click("Edit interest income draft");
  await field("Independent draft amount", "1700.61");
  await field("Reason for draft change", "Use reviewed replacement");
  await click("Save draft");
  await has("Matched");
  await nav("Review");
  await click("Submit for senior review");
  await expect(button("Approve return")).toHaveCount(0);
  await role(0);
  await nav("Messages");
  await expect(p.locator("body")).not.toContainText(
    "Private reviewer reminder",
  );
  await expect(p.locator("nav")).not.toContainText("Notes");
  await role(2);
  await shot("reviewer");
  await avery();
  await has("Private reviewer reminder");
  await field("Request changes", "Explain the replacement");
  await click("Request changes");
  await role(1);
  await avery();
  await nav("Review");
  await has("Explain the replacement");
  await field("Address and resubmit", "Matched the bank account");
  await click("Address and resubmit");
  await role(2);
  await avery();
  await click("Approve return");
  await click("Send for client confirmation");
  await role(0);
  await click("Confirm simulated return");
  await role(1);
  await avery();
  await nav("Review");
  await click("Complete simulated filing");
  await p.reload();
  await has("Simulated filing completed");
  await has("Private reviewer reminder");
  await role(2);
  await avery();
  await field("Reopen return", "Check new statement");
  await click("Reopen return");
  await has("Changes requested");
  p.once("dialog", (d) => d.accept());
  await click("Reset demo");
  await click("Continue as Taxpayer");
  await has("6 outstanding");
  expect(errors).toEqual([]);
});

test("Assigned cases, rejection privacy, escalation and unsaved work", async ({
  page: p,
}) => {
  await p.goto("/");
  const btn = (name) => p.getByRole("button", { name, exact: true });
  const nav = (name) =>
    p.locator("nav").getByText(name, { exact: false }).click();
  const role = (i) => p.getByLabel("Switch demo role").selectOption(String(i));
  await btn("Continue as Tax Preparer").click();
  await p.getByLabel("Search returns").fill("Sky");
  await expect(p.locator(".clientRow")).toHaveCount(1);
  await p.locator(".clientRow").click();
  await btn("Inspect").click();
  await p
    .getByLabel("Reason or internal note")
    .fill("Do not share this with client");
  p.once("dialog", (d) => d.dismiss());
  await nav("Notes");
  await expect(p.getByLabel("Reason or internal note")).toHaveValue(
    "Do not share this with client",
  );
  await btn("Reject").click();
  await role(0);
  await expect(p.locator("body")).toContainText("Rejected");
  await nav("Messages");
  await expect(p.locator("body")).not.toContainText("Do not share");
  await nav("Documents");
  await p.getByText("Submit sample").click();
  await role(1);
  await nav("Documents");
  await btn("Inspect").click();
  await p
    .getByLabel("Reason or internal note")
    .fill("Check the employer record");
  await btn("Escalate").click();
  await role(2);
  await p.locator(".clientRow").filter({ hasText: "Sky" }).click();
  await expect(p.locator("body")).toContainText("Check the employer record");
  await p.getByLabel("Resolve escalation").fill("Match confirmed");
  await btn("Resolve escalation").click();
  await expect(btn("Resolve escalation")).toHaveCount(0);
  await nav("Dashboard");
  await p.locator(".clientRow").filter({ hasText: "Robin" }).click();
  await expect(p.locator("body")).not.toContainText("Match confirmed");
  await expect(btn("Approve return")).toBeEnabled();
  await expect(btn("Submit for senior review")).toHaveCount(0);
});
test("Tour, evaluation and sandbox links", async ({ page: p }) => {
  await p.goto("/");
  await p.getByText(/Take a guided tour/).click();
  await expect(p.locator("#page")).toBeVisible();
  await p.locator('a[href="./evaluation.html"]').click();
  await expect(p.locator("#rows tr").first()).toBeVisible();
  await p.getByText("Sandbox", { exact: true }).click();
  await expect(p.getByText("Continue as Taxpayer")).toBeVisible();
});

test("Editing a monetary observation updates evidence without editing the draft", async ({
  page: p,
}) => {
  await p.goto("/");
  await p.getByText("Continue as Taxpayer").click();
  await p.getByRole("button", { name: "Submit First Harbor Bank" }).click();
  await p.getByLabel("Switch demo role").selectOption("1");
  await p.locator("nav").getByText("Documents").click();
  await p.getByText("Inspect", { exact: true }).click();
  await p.getByLabel("New accepted value").fill("1300.04");
  await p
    .getByLabel("Reason or internal note")
    .fill("Illustrative cents adjustment");
  await p.getByRole("button", { name: "Save changes" }).click();
  await p.reload();
  await expect(p.locator(".fields button[aria-pressed=true]")).toContainText(
    "1284.12",
  );
  await expect(p.locator(".fields button[aria-pressed=true]")).toContainText(
    "1,300.04",
  );
  await p.locator("nav").getByText("Reconciliation").click();
  await expect(p.locator(".amounts").last()).toContainText("$1,300.04");
  await expect(p.locator(".amounts").last()).toContainText("$1,498.61");
  await expect(p.locator(".amounts").last()).toContainText("-$198.57");
});
