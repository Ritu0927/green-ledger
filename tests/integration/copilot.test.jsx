// @vitest-environment jsdom
import React from "react";
import { MemoryRouter } from "react-router-dom";
import { render, cleanup, screen, fireEvent } from "@testing-library/react";
import { it, expect, vi, afterEach } from "vitest";
import { Context } from "../../src/live/state";
import { Copilot } from "../../src/live/Copilot";
import { api } from "../../src/live/api";
vi.mock("../../src/live/api", async (original) => ({
  ...(await original()),
  api: vi.fn(),
}));
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});
function panel(id) {
  return (
    <MemoryRouter>
      <Context.Provider
        key={id}
        value={{ root: "/engagements/" + id, id, v: { year: 2025 } }}
      >
        <Copilot name={id} />
      </Context.Provider>
    </MemoryRouter>
  );
}
const ask = () => {
  fireEvent.click(screen.getByText("Open Copilot"));
  fireEvent.click(screen.getByText("Compare interest with the draft"));
};
const turn = {
  id: "demo",
  thread: "thread",
  created: "2025-01-01",
  question: "Test",
  answer: {
    title: "Supporting statement",
    next_step: "Check source",
    tools: [],
    facts: [],
    sources: [
      {
        document: "d1",
        observation: "o1",
        field: "interest",
        state: "included",
        label: "Sample Bank",
        page: 1,
        value: 0,
      },
    ],
    totals: [],
  },
};
it("opens the specific historical reading and discards context on engagement switch", async () => {
  api.mockResolvedValueOnce([]).mockResolvedValueOnce(turn);
  const ui = render(panel("one"));
  ask();
  const link = await screen.findByRole("link");
  expect(link.getAttribute("href")).toBe(
    "/documents?eng=one&doc=d1&obs=o1&snapshot=1",
  );
  expect(link.textContent).toContain("$0.00");
  ui.rerender(panel("two"));
  expect(screen.queryByText("Supporting statement")).toBeNull();
});
it("requires confirmation and preserves the proposal on conflict", async () => {
  api
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce({
      ...turn,
      answer: { ...turn.answer, proposal: "Check this copy" },
    })
    .mockRejectedValueOnce(
      Object.assign(new Error("Stale revision"), { status: 409 }),
    );
  render(panel("one"));
  ask();
  const send = await screen.findByText("Confirm and send to client");
  expect(api).toHaveBeenCalledTimes(2);
  fireEvent.click(send);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Stale revision",
  );
  expect(screen.getByText("Check this copy")).toBeTruthy();
  expect(api.mock.calls[2][0]).toBe("/engagements/one/copilot/demo/confirm");
});
it("does not fabricate an answer during local model outage", async () => {
  api
    .mockResolvedValueOnce([])
    .mockRejectedValueOnce(Object.assign(new Error(), { status: 503 }));
  render(panel("one"));
  ask();
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Local inference unavailable",
  );
  expect(screen.queryByRole("link")).toBeNull();
});
