import { describe, expect, it } from "vitest";
import { canAccessRoute, getNavigationForRole, hasPermissionForRole, routePermissions } from "../../src/utils/permissions";
import { clientSurveySections, getVisibleQuestions, countCompletedSurveySections } from "../../src/data/clientSurveySchema";
import { buildExistingRequirementKeys, generateChecklistFromSurvey } from "../../src/utils/generateChecklistFromSurvey";
import { mockData } from "../../src/data/mockData";

describe("navigation and direct access", () => {
  const staff = ["/dashboard", "/return-workspace", "/documents"];
  it.each([
    ["client", ["/client-workspace"]],
    ["preparer", staff],
    ["reviewer", staff],
    ["admin", ["/admin-settings"]],
    ["unknown", []]
  ])("%s sees only allowed links", (role, links) => {
    expect(getNavigationForRole(role).map(item => item.to)).toEqual(links);
    const accessible = Object.keys(routePermissions).filter(path => canAccessRoute(role, path));
    expect(accessible).toEqual(links === staff ? ["/client-workspace", ...staff] : links);
    expect(canAccessRoute(role, "/unknown")).toBe(false);
  });

  it("separates return editing from review completion", () => {
    expect(hasPermissionForRole("reviewer", "editReturnValues")).toBe(false);
    expect(hasPermissionForRole("preparer", "approveReturns")).toBe(false);
    expect(hasPermissionForRole("reviewer", "approveReturns")).toBe(true);
    expect(hasPermissionForRole("preparer", "editReturnValues")).toBe(true);
  });
});

describe("intake rules", () => {
  const generate = (answers, existing = []) => generateChecklistFromSurvey({
    client: mockData.clients[0], answers, existingRequirementKeys: buildExistingRequirementKeys(existing)
  }).items;

  it.each([
    ["hasDependents", "dependentCount"],
    ["workedForEmployers", "employerCount"],
    ["bankInterest", "interestAccountCount"],
    ["ownedHome", "mortgageInterest"],
    ["contractorIncome", "businessExpenses"]
  ])("%s controls %s", (parent, child) => {
    const visible = answer => clientSurveySections.flatMap(section =>
      getVisibleQuestions(section, { [parent]: answer }).map(q => q.id));
    expect(visible("yes")).toContain(child);
    expect(visible("no")).not.toContain(child);
  });

  it("requires a count only when employment is selected", () => {
    const answers = { workedForEmployers: "no", contractorIncome: "no", unemploymentIncome: "no", retirementIncome: "no" };
    expect(countCompletedSurveySections(answers)).toBe(1);
    expect(countCompletedSurveySections({ ...answers, workedForEmployers: "yes", employerCount: " " })).toBe(0);
  });

  it.each([["1", 1], ["2", 2], ["3+", 3]])("creates distinct W-2 items for %s employers", (employerCount, count) => {
    const items = generate({ workedForEmployers: "yes", employerCount });
    expect(items).toHaveLength(count);
    expect(new Set(items.map(item => item.requirementKey)).size).toBe(count);
    expect(items.every(item => item.owner === "Avery Stone" && item.title.includes("W-2"))).toBe(true);
  });

  it("keeps the count question without duplicating a bank request", () => {
    expect(generate({ bankInterest: "yes" }, [{ title: "Upload final 1099-INT" }])
      .map(item => item.requirementKey)).toEqual(["income-interest-account-count"]);
  });

  it("ignores answers hidden after changing a parent response", () => {
    expect(generate({ ownedHome: "no", mortgageInterest: "yes", operatedBusiness: "no",
      contractorIncome: "no", businessExpenses: "yes", received1099Nec: "yes" })).toEqual([]);
  });
});

it("keeps every document, linked action and source field within its engagement", () => {
  const records = new Map([...mockData.returns, ...mockData.documents].map(item => [item.id, item]));
  for (const doc of mockData.documents) expect(records.get(doc.returnId).clientId).toBe(doc.clientId);
  for (const item of [...mockData.tasks, ...mockData.documentRequests, ...mockData.messages]) {
    const link = item.linkedDocumentId ?? item.linkedTo;
    if (link?.startsWith("doc-") || link?.startsWith("ret-")) expect(records.get(link).clientId).toBe(item.clientId);
  }
  for (const [returnId, groups] of Object.entries(mockData.returnFieldGroups)) {
    for (const field of groups.flatMap(group => group.fields)) {
      expect(records.get(field.sourceDocumentId).returnId).toBe(returnId);
    }
  }
});
