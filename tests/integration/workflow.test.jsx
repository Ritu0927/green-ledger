// @vitest-environment jsdom
import React from "react";
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AppProvider, useAppContext } from "../../src/app/appContext";
import { AuthProvider, useAuth } from "../../src/context/AuthContext";

beforeEach(() => {
  localStorage.clear();
  vi.useFakeTimers();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

function session(email = "noah") {
  const { result } = renderHook(() => ({ ...useAppContext(), auth: useAuth() }), {
    wrapper: ({ children }) => <AuthProvider><AppProvider>{children}</AppProvider></AuthProvider>
  });
  const login = name => act(() => {
    result.current.auth.signOut();
    result.current.auth.signIn(name + "@demo.invalid", "offline-example");
  });
  login(email);
  async function run(method, ...args) {
    let value;
    await act(async () => {
      const pending = result.current[method](...args);
      await vi.runAllTimersAsync();
      value = await pending;
    });
    return value;
  }
  return { run, login, state: () => result.current, bank: () => result.current.documentAnalyses["doc-001"] };
}

it("keeps a client on their own engagement after a staff switch and rejects foreign work", async () => {
  const { run, login, state } = session("maya");
  await run("setActiveClientId", "client-008");
  expect(state().activeClient.id).toBe("client-008");
  login("avery");
  await run("setActiveClientId", "client-008");
  await run("setActiveReturnId", "ret-2026-008");
  expect(state().availableClients.map(c => c.id)).toEqual(["client-001"]);
  expect(state().activeReturn.clientId).toBe("client-001");
  expect(await run("submitClientDocumentRequest", "wf-task-006")).toBeNull();
  expect(await run("verifyDocumentField", "doc-001", "interestIncome")).toBeNull();
});

it("regenerates the same checklist on repeat submission", async () => {
  const { run, state } = session("avery");
  const first = await run("submitSurvey", "client-001");
  const second = await run("submitSurvey", "client-001");
  expect(second.items).toEqual(first.items);
  const items = state().mockData.workflowItems.filter(i => i.clientId === "client-001" && i.title.includes("W-2"));
  expect(items).toHaveLength(2);
});

it("distinguishes confidence from human verification and leaves the missing statement open", async () => {
  const { run, bank, state } = session();
  const payer = bank().extractedFields.find(f => f.name === "payerName");
  expect(payer.confidence).toBeGreaterThan(0.9);
  expect(payer.reviewStatus).not.toBe("Verified");
  expect(payer.verifiedBy).toBeUndefined();
  await run("verifyDocumentField", "doc-001", "interestIncome");
  expect(bank().extractedFields[0]).toMatchObject({ reviewStatus: "Verified", verifiedBy: "Noah Patel", verifiedAt: expect.any(String) });
  expect(bank().insights.map(i => i.reviewStatus)).toEqual(["Resolved", "Open"]);
  expect(state().mockData.auditEvents[0]).toMatchObject({ target: "doc-001", actor: "Noah Patel", fieldName: "interestIncome" });
});

it("preserves the original extraction and both correction reasons", async () => {
  const { run, bank, state } = session();
  await run("correctDocumentField", "doc-001", "interestIncome", "$1,284.10", "First check");
  await run("correctDocumentField", "doc-001", "interestIncome", "$1,284.11", "Second check");
  expect(bank().extractedFields[0]).toMatchObject({ originalValue: "$1,284.12", value: "$1,284.11", reviewStatus: "Corrected" });
  expect(bank().insights[1].reviewStatus).toBe("Open");
  expect(state().mockData.auditEvents.slice(0, 2).map(e => e.reason)).toEqual(["Second check", "First check"]);
  expect(state().mockData.tasks.filter(t => t.type === "Correction Review")).toHaveLength(1);
});

it("rejects invalid edits, missing fields and repeated verification without writing audit events", async () => {
  const { run, state } = session();
  await run("verifyDocumentField", "doc-001", "interestIncome");
  const count = state().mockData.auditEvents.length;
  expect(await run("verifyDocumentField", "doc-001", "missing")).toBeNull();
  expect(await run("verifyDocumentField", "doc-001", "interestIncome")).toBeNull();
  expect(await run("correctDocumentField", "doc-001", "interestIncome", "5", "late edit")).toBeNull();
  expect(await run("correctDocumentField", "doc-017", "amountPaid", "5", "  ")).toHaveProperty("error");
  expect(await run("escalateDocumentAlert", "alert-doc-001-1", "closed")).toBeNull();
  expect(await run("confirmInformationRequest", "unknown", "message", "2026-08-01")).toBeNull();
  expect(state().mockData.auditEvents).toHaveLength(count);
});

it("reuses an existing request across draft, confirmation, recommendation and submission", async () => {
  const { run, login, state, bank } = session();
  const alert = "alert-doc-001-2";
  const draft = await run("createInformationRequestDraft", alert);
  expect(await run("createInformationRequestDraft", alert)).toEqual(draft);
  expect(state().generatedRequestDrafts).toHaveLength(1);
  expect(await run("confirmInformationRequest", draft.id, " ", draft.dueDate)).toHaveProperty("error");
  await run("confirmInformationRequest", draft.id, "Send final copy", draft.dueDate);
  expect(await run("confirmInformationRequest", draft.id, "repeat", draft.dueDate)).toBeNull();
  expect(await run("createInformationRequestDraft", alert)).toBeNull();
  await run("acceptInsightRecommendation", "ai-001");
  expect(bank().insights.map(i => i.reviewStatus)).toEqual(["Open", "Waiting on Client"]);
  login("avery");
  const requests = state().mockData.documentRequests.filter(r => r.linkedDocumentId === "doc-001");
  expect(requests).toHaveLength(1);
  expect(requests[0].clientMessage).toBe("Send final copy");
  const work = state().mockData.workflowItems.filter(i => i.relatedDocumentId === "doc-001" && i.visibility === "Client");
  expect(work).toHaveLength(1);
  expect(await run("submitClientDocumentRequest", work[0].id)).toBe("doc-001");
  expect(await run("submitClientDocumentRequest", work[0].id)).toBeNull();
  expect(bank().insights.map(i => i.reviewStatus)).toEqual(["Open", "In Review"]);
  expect(state().activeReturn.status).toBe("In Preparation");
});

it("only the assigned reviewer can close an escalation once", async () => {
  const { run, login, state, bank } = session();
  const id = "alert-doc-001-1";
  expect(await run("escalateDocumentAlert", id, " ")).toHaveProperty("error");
  const task = await run("escalateDocumentAlert", id, "Check amount");
  expect(bank().insights[0].reviewStatus).toBe("Escalated");
  expect(await run("completeReviewerTask", task.id)).toBeNull();
  login("maya");
  expect(await run("completeReviewerTask", "task-001")).toBeNull();
  await run("completeReviewerTask", task.id);
  expect(bank().insights.map(i => i.reviewStatus)).toEqual(["Resolved", "Open"]);
  expect(state().mockData.auditEvents[0].actor).toBe("Maya Chen, CPA");
  expect(await run("completeReviewerTask", task.id)).toBeNull();
});

it("skips verified, unknown and out-of-scope documents during batch processing", async () => {
  const { run, state } = session();
  const results = await run("runBatchDocumentAnalysis", ["doc-013", "missing", "doc-003", "doc-016", "doc-020", "doc-020"]);
  expect(results.map(r => r.documentId)).toEqual(["doc-016", "doc-020"]);
  expect(state().batchAnalysisState).toMatchObject({ completed: 2, total: 2, isRunning: false });
  expect(state().documentAnalyses["doc-016"].insights[0].reviewStatus).toBe("Open");
  expect(await run("runBatchDocumentAnalysis", [])).toEqual([]);
});

it("does not clear a mapping decision simply because a high-confidence amount was checked", async () => {
  const { run, state } = session();
  await run("runDocumentAnalysis", "doc-016");
  await run("verifyDocumentField", "doc-016", "mortgageInterest");
  const analysis = state().documentAnalyses["doc-016"];
  expect(analysis.extractedFields[0].verifiedBy).toBe("Noah Patel");
  expect(analysis.insights[0].reviewStatus).toBe("Open");
});

it("keeps a failed document separate while completing the rest of the batch", async () => {
  const { run, state } = session();
  const results = await run("runBatchDocumentAnalysis", ["doc-019", "doc-020"]);
  expect(results.map(r => r.status)).toEqual(["failed", "analysis_complete"]);
  expect(state().analysisStatusByDocumentId).toMatchObject({ "doc-019": "Failed", "doc-020": "Needs Review" });
  expect(state().batchAnalysisState.isRunning).toBe(false);
  expect(state().mockData.auditEvents[0].target).toBe("doc-019");
});

it("rejects return edits on locked fields and by reviewers", async () => {
  const { run, login, state } = session();
  const edit = { returnId: "ret-2026-001", fieldId: "field-002", nextValue: "42", reason: "Review" };
  const count = state().mockData.auditEvents.length;
  expect(await run("saveFieldCorrection", edit)).toBe(false);
  login("maya");
  expect(await run("saveFieldCorrection", { ...edit, fieldId: "field-003" })).toBe(false);
  expect(state().mockData.auditEvents).toHaveLength(count);
});

it("continues after a rejected service call and retains prior evidence", async () => {
  const service = await import("../../src/services/mockAiService");
  const spy = vi.spyOn(service, "analyzeDocuments").mockRejectedValueOnce(new Error("Unavailable"));
  try {
    const { run, state, bank } = session();
    const previous = bank();
    const results = await run("runBatchDocumentAnalysis", ["doc-001", "doc-016"]);
    expect(results.map(r => r.status)).toEqual(["failed", "analysis_complete"]);
    expect(bank()).toEqual(previous);
    expect(state().batchAnalysisState).toEqual({ isRunning: false, total: 2, completed: 2 });
    expect(state().analysisStatusByDocumentId["doc-001"]).toBe("Failed");
  } finally {
    spy.mockRestore();
  }
});

it("requires an explicit decision even at the high-confidence boundary", async () => {
  const { run, state } = session();
  await run("runDocumentAnalysis", "doc-020");
  const field = () => state().documentAnalyses["doc-020"].extractedFields.find(f => f.name === "scholarships");
  expect(field()).toMatchObject({ confidence: 0.9, reviewStatus: "High confidence" });
  expect(field().verifiedBy).toBeUndefined();
  await run("verifyDocumentField", "doc-020", "scholarships");
  expect(field()).toMatchObject({ confidence: 0.9, reviewStatus: "Verified", verifiedBy: "Noah Patel" });
  expect(state().documentAnalyses["doc-020"].insights[0].reviewStatus).toBe("Open");
});

it("does not overwrite another open request for the same document", async () => {
  const { run, bank, state } = session();
  const first = await run("createInformationRequestDraft", "alert-doc-001-2");
  await run("confirmInformationRequest", first.id, "Provide final copy", first.dueDate);
  const other = await run("createInformationRequestDraft", "alert-doc-001-1");
  const result = await run("confirmInformationRequest", other.id, "Replace prior request", other.dueDate);
  expect(result.error).toMatch(/already has an open client request/);
  expect(state().mockData.documentRequests.find(r => r.linkedDocumentId === "doc-001").clientMessage).toBe("Provide final copy");
  expect(bank().insights.map(a => a.reviewStatus)).toEqual(["Open", "Waiting on Client"]);
});
