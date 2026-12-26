import { expect, test } from "@playwright/test";

const button = (root, name) => root.getByRole("button", { name, exact: true });
const link = (page, name) => page.getByRole("link", { name });

async function login(page, name) {
  await button(page.getByRole("listitem").filter({ hasText: name + "@demo.invalid" }), "Use this account").click();
  await button(page, "Sign in").click();
  await expect(button(page, "Open account menu")).toBeVisible();
}

async function switchTo(page, name) {
  await button(page, "Open account menu").click();
  await button(page, "Sign out").click();
  await login(page, name);
}

test.beforeEach(async ({ page }) => {
  await page.goto("/login");
});

test("a protected deep link and bad credentials never show firm records", async ({ page }) => {
  await page.goto("/documents");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email").fill("avery@demo.invalid");
  await page.getByLabel("Password").fill("incorrect");
  await button(page, "Sign in").click();
  await expect(page.getByText("Invalid email or password.")).toBeVisible();
  await expect(page.locator("main")).toHaveCount(0);
});

test("client cannot inherit a staff selection, navigate to another return or view internal tasks", async ({ page }) => {
  await login(page, "maya");
  await page.locator("header select").first().selectOption("client-008");
  await expect(page.locator("header select").first()).toHaveValue("client-008");
  await switchTo(page, "avery");
  await expect(page.locator("nav a")).toHaveCount(1);
  await expect(page.locator("header select")).toHaveCount(0);
  for (const path of ["/dashboard", "/documents", "/return-workspace", "/admin-settings", "/client-workspace?clientId=client-008"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: "Client Workspace", exact: true })).toBeVisible();
    await expect(page.locator("main")).toContainText("Avery Stone");
    await expect(page.locator("body")).not.toContainText(/Ochre Bay|June bank statement|Verify interest income|Review mortgage-interest mapping/);
  }
});

test("intake reveals conditional questions, persists progress and lists both employers", async ({ page }) => {
  await login(page, "avery");
  await button(page, "Continue survey").click();
  const home = page.locator(".survey-question-card").filter({ hasText: "Were you a homeowner at any point during the year?" });
  await button(home, "Yes").click();
  await expect(page.getByText("Did any of your home loan payments include interest?")).toBeVisible();
  await page.reload();
  await button(page, "Continue survey").click();
  await button(home, "No").click();
  await expect(page.getByText("Did any of your home loan payments include interest?")).toHaveCount(0);
  for (let step = 0; step < 2; step++) {
    for (const card of await page.locator(".survey-question-card").all()) await button(card, "No").click();
    await button(page, "Next").click();
  }
  await button(page, "Submit survey").click();
  await expect(page.locator(".workflow-item").filter({ hasText: "Upload W-2 from Employer" })).toHaveCount(2);
});

test("return link overrides the document filter and verification leaves a separate request", async ({ page }) => {
  await login(page, "noah");
  await link(page, "Documents").click();
  await expect(page.locator(".workspace-main")).toContainText("Larkspur Funds");
  await link(page, "Return Workspace").click();
  await button(page, "First Harbor Bank 1099-INT").click();
  await expect(page.locator(".workspace-main")).toContainText("First Harbor Bank");
  const interest = page.locator(".analysis-table-row").filter({ hasText: "Interest income" });
  await button(interest, "Verify field").click();
  await expect(interest).toContainText("Verified");
  const alerts = page.locator(".review-alerts-list li");
  await expect(alerts).toHaveCount(1);
  await expect(alerts).toContainText("Possible missing final");
  await button(alerts, "Request information").click();
  await button(page, "Confirm request").click();
  await expect(button(alerts, "Request information")).toBeDisabled();
  await link(page, "Return Workspace").click();
  await expect(page.locator(".source-evidence-panel")).toContainText("Verified by Noah Vale");
  await switchTo(page, "avery");
  const requests = page.locator(".workflow-item").filter({ hasText: "Upload final 1099-INT" });
  await expect(requests).toHaveCount(1);
  await button(requests, "Upload document").click();
  await expect(requests).toContainText("Submitted");
  await expect(button(requests, "Upload document")).toHaveCount(0);
});

test("correction requires a reason and preserves the original in the editor", async ({ page }) => {
  await login(page, "noah");
  await link(page, "Return Workspace").click();
  await button(page, "First Harbor Bank 1099-INT").click();
  const row = page.locator(".analysis-table-row").filter({ hasText: "Interest income" });
  await button(row, "Correct extraction").click();
  await row.locator("input:enabled").fill("$1,284.10");
  await button(row, "Save").click();
  await expect(row).toContainText("Corrected value and reason are required");
  await row.locator("textarea").fill("Compared with replacement statement");
  await button(row, "Save").click();
  await expect(row).toContainText("Corrected");
  await expect(row.locator("textarea")).toHaveCount(0);
  await button(row, "Correct extraction").click();
  await expect(row.locator("input:disabled")).toHaveValue("$1,284.12");
  await expect(row.locator("input:enabled")).toHaveValue("$1,284.10");
});

test("a batch processes two selected forms then opens the first exception", async ({ page }) => {
  await login(page, "noah");
  await link(page, "Documents").click();
  await page.getByLabel("Filter by attention status").selectOption({ label: "All Documents" });
  for (const name of [/Millpond Mortgage/, /Alder Quay University/]) await page.getByRole("checkbox", { name }).check();
  const panel = page.locator(".workspace-main");
  await button(panel, "Analyze selected").click();
  await expect(panel).toContainText("2 documents processed");
  await expect(panel).toContainText("2 need review");
  await button(panel, "Review exceptions").click();
  await expect(panel.getByRole("heading", { name: /Millpond Mortgage/ })).toBeVisible();
});

test("a reviewer resolves an escalation and the admin can inspect its history", async ({ page }) => {
  await login(page, "noah");
  await link(page, "Documents").click();
  await button(page.locator(".review-alerts-list"), "Escalate").click();
  const editor = page.locator(".document-action-panel").filter({ has: page.locator("textarea") });
  await editor.locator("textarea").fill("Check foreign tax paid");
  await button(editor, "Escalate").click();
  await expect(page.getByText("Escalated", { exact: true }).first()).toBeVisible();
  await switchTo(page, "maya");
  await page.locator("main input").fill("Larkspur Funds");
  await button(page, "Complete review").click();
  await expect(page.locator(".data-table-row")).toHaveCount(0);
  await switchTo(page, "jordan");
  await expect(page.locator("main")).toContainText("Completed reviewer task");
  await expect(page.locator("main")).toContainText("Check foreign tax paid");
  await expect(page.locator("nav a")).toHaveCount(1);
});
