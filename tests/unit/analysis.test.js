import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { analyzeDocument, compareDocumentToReturn, reanalyzeDocument } from "../../src/services/mockAiService";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

it("replays a classification with evidence independently of simulated latency", async () => {
  const runs = Promise.all([analyzeDocument("doc-001"), reanalyzeDocument("doc-001")]);
  await vi.runAllTimersAsync();
  const [first, second] = await runs;
  expect(first).toEqual(second);
  expect(first).toMatchObject({ documentType: "1099-INT", issuer: "First Harbor Bank", taxYear: 2025 });
  expect(first.extractedFields[0]).toMatchObject({ value: "$1,284.12", sourceLocation: "Page 1 · Box 1", confidence: 0.82 });
  expect(first.insights).toHaveLength(2);
});

it("does not fabricate evidence for an unknown document", async () => {
  const result = analyzeDocument("missing");
  await vi.runAllTimersAsync();
  expect(await result).toMatchObject({ documentType: "Unknown", extractedFields: [], insights: [] });
});

it("compares source precision with the prepared amount", async () => {
  const result = compareDocumentToReturn("doc-001", "ret-2026-001");
  await vi.runAllTimersAsync();
  expect(await result).toMatchObject({ extractedValue: "$1,284.12", returnValue: "$1,284" });
});
