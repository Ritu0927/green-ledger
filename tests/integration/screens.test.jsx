// @vitest-environment jsdom
import React from "react";
import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../../src/context/AuthContext";
import { AppProvider } from "../../src/app/appContext";
import { AppRouter } from "../../src/app/router";
import { demoUsers } from "../../src/data/demoUsers";
import { mockData } from "../../src/data/mockData";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

function open(role, path) {
  localStorage.setItem("green-ledger-demo-user-id", demoUsers.find(user => user.role === role).id);
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider><AppProvider><AppRouter /></AppProvider></AuthProvider>
    </MemoryRouter>
  );
}

it.each([
  ["client", "/admin-settings", "Client Workspace"],
  ["admin", "/documents", "Admin and Role Settings"],
  ["preparer", "/admin-settings", "CPA Dashboard"],
  ["reviewer", "/admin-settings", "CPA Dashboard"]
])("redirects forbidden deep links for the %s and explains why", async (role, path, title) => {
  open(role, path);
  expect(await screen.findByRole("heading", { name: title, level: 1 })).toBeTruthy();
  expect(screen.getByText("You do not have access to that page.")).toBeTruthy();
  expect(screen.getAllByRole("link").some(link => link.getAttribute("href") === path)).toBe(false);
});

it("does not expose other clients or internal work in the client view", () => {
  open("client", "/collaboration");
  const main = screen.getByRole("main").textContent;
  expect(main).toContain("Avery Stone");
  for (const client of mockData.clients.slice(1)) expect(main).not.toContain(client.name);
  for (const message of mockData.messages.filter(m => m.channel === "Internal" || m.clientId !== "client-001")) {
    expect(main).not.toContain(message.excerpt);
  }
  fireEvent.click(screen.getByRole("button", { name: "Continue survey" }));
  expect(screen.getByText("Housing, education, and deductions")).toBeTruthy();
});

it("limits dashboard results and the client selector to preparer assignments", () => {
  open("preparer", "/dashboard");
  const allowed = demoUsers.find(u => u.role === "preparer").allowedClientIds;
  const picker = screen.getAllByRole("combobox")[0];
  expect(within(picker).getAllByRole("option").map(option => option.value)).toEqual(allowed);
  for (const c of mockData.clients.filter(c => !allowed.includes(c.id))) {
    expect(screen.getByRole("main").textContent).not.toContain(c.name);
  }
});

it("requires a numeric return value and a reason before changing an editable field", async () => {
  open("preparer", "/return-workspace");
  const edit = screen.getByRole("button", { name: "Correct value" });
  expect(edit.disabled).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Credits" }));
  fireEvent.click(edit);
  const value = screen.getByLabelText("Current value");
  const save = screen.getByRole("button", { name: "Save correction" });
  fireEvent.change(value, { target: { value: "unknown" } });
  fireEvent.click(save);
  expect(screen.getByText("Enter a numeric corrected value.")).toBeTruthy();
  fireEvent.change(value, { target: { value: "$3,150" } });
  fireEvent.click(save);
  expect(screen.getByText("Correction reason is required.")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Correction reason"), { target: { value: "Checked receipt" } });
  fireEvent.click(save);
  expect(await screen.findByText(/Correction saved/)).toBeTruthy();
  expect(screen.getByText(/Return value changed from.*Checked receipt/)).toBeTruthy();
});

it("keeps the reviewer read-only for prepared amounts", () => {
  open("reviewer", "/return-workspace");
  fireEvent.change(screen.getAllByRole("combobox")[0], { target: { value: "client-001" } });
  fireEvent.click(screen.getByRole("button", { name: "Credits" }));
  expect(screen.getByRole("button", { name: "Correct value" }).disabled).toBe(true);
});

it("uses the signed-in reviewer for verification and keeps the related evidence request", async () => {
  open("reviewer", "/documents");
  fireEvent.change(screen.getAllByRole("combobox")[0], { target: { value: "client-001" } });
  fireEvent.change(screen.getByLabelText("Filter by attention status"), { target: { value: "Missing Information" } });
  fireEvent.click(screen.getByRole("option", { name: /First Harbor Bank/ }));
  const row = screen.getByRole("button", { name: "Interest income" }).closest(".analysis-table-row");
  fireEvent.click(within(row).getByRole("button", { name: "Verify field" }));
  await screen.findByText("Field verified.");
  fireEvent.click(screen.getByRole("link", { name: /Return Workspace/ }));
  expect(await screen.findByText(/Verified by Maya Chen/)).toBeTruthy();
  expect(screen.getByText("1 unresolved")).toBeTruthy();
});
