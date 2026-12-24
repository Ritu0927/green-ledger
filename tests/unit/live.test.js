// @vitest-environment jsdom
import { it, expect, vi, afterEach } from "vitest";
import { api, cents, money, session, list, pending } from "../../src/live/api";
import { boxStyle } from "../../src/live/Documents";
afterEach(() => {
  session();
  vi.unstubAllGlobals();
});
it("preserves cents, negative values and missing versus zero", () => {
  expect(cents("$1,498.61")).toBe(149861);
  expect(cents("-0.03")).toBe(-3);
  expect(cents("0")).toBe(0);
  expect(money(null)).toBe("—");
  expect(money(0)).toBe("$0.00");
  for (const raw of ["", "0.006", "10,23", "1e4"])
    expect(() => cents(raw)).toThrow();
});
it("projects the supplied PDF page into a scalable overlay", () => {
  expect(boxStyle([10, 20, 30, 80], 100, 200)).toEqual({
    left: "10%",
    top: "10%",
    width: "20%",
    height: "30%",
  });
  expect(boxStyle([120, 10, 180, 30], 200, 100)).toEqual({
    left: "60%",
    top: "10%",
    width: "30%",
    height: "20%",
  });
});
it("stops polling terminal jobs", () => {
  for (const state of ["QUEUED", "PROCESSING", "RETRY_PENDING"])
    expect(pending({ state })).toBe(true);
  for (const state of ["COMPLETED", "FAILED", "CANCELLED"])
    expect(pending({ state })).toBe(false);
});
it("passes the current CSRF value, abort signal and retry key without storing secrets", async () => {
  session("test-only");
  const fetcher = vi.fn(async () => Response.json({ ok: true }));
  vi.stubGlobal("fetch", fetcher);
  const signal = new AbortController().signal;
  await api("/action", {
    method: "POST",
    body: { revision: 4 },
    key: "test-key",
    signal,
  });
  const init = fetcher.mock.calls[0][1];
  expect(init.credentials).toBe("include");
  expect(init.signal).toBe(signal);
  expect(init.headers["X-CSRF-Token"]).toBe("test-only");
  expect(init.headers["Idempotency-Key"]).toBe("test-key");
  expect(localStorage.length).toBe(0);
});
it("terminates a protected session on 401 and discards error bodies", async () => {
  const end = vi.fn();
  window.addEventListener("session-ended", end, { once: true });
  vi.stubGlobal(
    "fetch",
    async () => new Response("private details", { status: 401 }),
  );
  await expect(api("/clients")).rejects.toThrow("Session expired");
  expect(end).toHaveBeenCalledOnce();
});
it.each([403, 409, 413, 415, 422, 429, 503])(
  "translates HTTP %i without leaking response content or retrying",
  async (status) => {
    const f = vi.fn(
      async () =>
        new Response("private stack", {
          status,
          headers: { "X-Request-ID": "ref" },
        }),
    );
    vi.stubGlobal("fetch", f);
    await expect(api("/upload", { method: "POST" })).rejects.toMatchObject({
      status,
      request: "ref",
      message: expect.not.stringContaining("private stack"),
    });
    expect(f).toHaveBeenCalledOnce();
  },
);
it("loads all pages, retaining the engagement filter", async () => {
  const f = vi
    .fn()
    .mockResolvedValueOnce(Response.json(Array(200).fill({ id: "sample" })))
    .mockResolvedValueOnce(Response.json([{ id: "last" }]));
  vi.stubGlobal("fetch", f);
  expect(await list("/requests?engagement=test")).toHaveLength(201);
  expect(f.mock.calls[1][0]).toContain("engagement=test&limit=200&offset=200");
});
it("fails closed on invalid JSON, network outage and cancellation", async () => {
  const f = vi
    .fn()
    .mockResolvedValueOnce(new Response("bad"))
    .mockRejectedValueOnce(new Error("offline"))
    .mockRejectedValueOnce(new DOMException("stop", "AbortError"));
  vi.stubGlobal("fetch", f);
  await expect(api("/clients")).rejects.toThrow("Invalid response");
  await expect(api("/clients")).rejects.toThrow("Service unavailable");
  await expect(api("/clients")).rejects.toMatchObject({ name: "AbortError" });
});
