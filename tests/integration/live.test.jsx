// @vitest-environment jsdom
import React from "react";
import { it, vi, expect, afterEach } from "vitest";
import { render, screen, cleanup, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "../../src/live/App";
import { session } from "../../src/live/api";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  session();
});
function open(path) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}
it("restores an admin session without mounting the financial workspace", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json({ role: "admin", id: "admin", csrf: "stub" }),
  );
  open("/documents");
  expect(await screen.findByText(/Access denied/)).toBeTruthy();
  expect(screen.queryByText("Source evidence")).toBeNull();
});
it("does not show simulated users or private records during outage", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockRejectedValueOnce(new Error())
      .mockResolvedValueOnce(new Response("", { status: 401 })),
  );
  open("/dashboard");
  fireEvent.click(await screen.findByText("Retry"));
  expect(await screen.findByLabelText("Password")).toBeTruthy();
  expect(screen.queryByText(/Demo accounts/)).toBeNull();
});
it("clears the loaded workspace when authentication expires", async () => {
  vi.stubGlobal("fetch", async (url) =>
    Response.json(
      url.endsWith("/auth/me")
        ? { role: "admin", id: "admin", csrf: "stub" }
        : { users: [], engagements: [], assignments: [] },
    ),
  );
  open("/admin-settings");
  await screen.findByText("Firm access");
  fireEvent(window, new Event("session-ended"));
  await screen.findByText(/Session ended/);
  expect(screen.queryByText("Firm access")).toBeNull();
});
