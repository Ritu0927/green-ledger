import saved from "./samples/records.json";
import { generateChecklistFromSurvey } from "../utils/generateChecklistFromSurvey";
import {
  clientSurveySections,
  getVisibleQuestions,
} from "../data/clientSurveySchema";
import { money } from "../live/api";

export const roles = ["Taxpayer", "Tax Preparer", "Senior Reviewer"];
export const records = saved.records;
export const display = (value, key) =>
  typeof value === "number" && key !== "tax_year"
    ? money(value)
    : String(value);
export function title(i) {
  const r = records[i];
  return (
    r.fields.issuer_name.value +
    ({ 1: " · Repeat", 4: " · Original", 5: " · Corrected" }[i] || "")
  );
}
export function seed() {
  return [[0, 1, 2, 3, 4, 5], [6], [7]].map((ids, index) => {
    const name = records[ids[0]].fields.recipient.value;
    const answers = {
      workedForEmployers: index === 1 ? "yes" : "no",
      bankInterest: index === 2 ? "yes" : "no",
      employerCount: "1",
      interestAccountCount: "1",
    };
    for (const section of clientSurveySections)
      for (const q of getVisibleQuestions(section, answers))
        answers[q.id] ??= "no";
    return {
      name,
      ids,
      survey: { answers: index ? answers : {}, submitted: !!index },
      extra: [],
      docs: Object.fromEntries(
        ids.map((id) => [
          id,
          {
            received: !!index,
            verified: index === 2,
            accepted: {},
            checked: [],
            conflicts: [],
            rejected: false,
          },
        ]),
      ),
      draft: index ? {} : { interest: saved.draft },
      messages: [],
      notes: [],
      log: [],
      escalations: [],
      phase: index === 2 ? "Ready for review" : "",
      duplicate: false,
      corrected: false,
    };
  });
}
export function requirements(c) {
  const list = generateChecklistFromSurvey({
    client: { id: c.name, name: c.name },
    answers: c.survey.answers,
  }).items;
  const wages = c.ids.filter(
    (i) => records[i].main === "wages" && i !== 1,
  ).length;
  return list.filter((x) => {
    const k = x.requirementKey;
    if (k.startsWith("income-w2")) return Number(k.split("-")[2] || 1) > wages;
    if (k === "income-1099-int")
      return !c.ids.some((i) => records[i].main === "interest");
    if (k === "income-interest-account-count")
      return (
        parseInt(c.survey.answers.interestAccountCount) >
        new Set(
          c.ids
            .filter((i) => records[i].main === "interest")
            .map((i) => records[i].fields.account.value),
        ).size
      );
    return true;
  });
}
export function exclusion(c, i) {
  if (!c.docs[i].received) return "Missing";
  if (c.docs[i].rejected) return "Rejected";
  if (i === 1) return c.duplicate ? "Excluded duplicate" : "Possible duplicate";
  if (i === 4 && c.corrected) return "Superseded";
  if (i === 5 && !c.corrected) return "Replacement pending";
  return "";
}
export function financial(c) {
  return [...new Set(c.ids.map((i) => records[i].main))].map((key) => {
    const ids = c.ids.filter((i) => records[i].main === key);
    const entries = ids.map((i) => ({
      i,
      why: exclusion(c, i),
      value: c.docs[i].accepted[key] ?? records[i].fields[key].value,
    }));
    const included = entries.filter((x) => !x.why);
    const amount = included.length
      ? included.reduce((a, x) => a + x.value, 0)
      : null;
    const draft = c.draft[key];
    return {
      key,
      label: key === "wages" ? "Wages" : "Interest income",
      entries,
      amount,
      draft,
      diff: draft != null && amount != null ? amount - draft : null,
      provisional: entries.some(
        (x) =>
          !["Excluded duplicate", "Superseded"].includes(x.why) &&
          (x.why || !c.docs[x.i].verified),
      ),
    };
  });
}
export function status(c) {
  const missing = c.ids.filter(
    (i) => !c.docs[i].received || c.docs[i].rejected,
  );
  const extra = requirements(c).filter(
    (x) => !c.extra.includes(x.requirementKey),
  );
  const open = c.messages.filter((m) => !m.closed);
  const waiting = open.some((m) => m.thread.at(-1).role !== 0);
  const lines = financial(c);
  const issues = lines.filter((x) => x.diff != null && x.diff !== 0);
  const pending = c.ids.filter(
    (i) =>
      c.docs[i].received &&
      !c.docs[i].rejected &&
      (c.docs[i].conflicts.length ||
        (!["Excluded duplicate", "Superseded"].includes(exclusion(c, i)) &&
          (!c.docs[i].verified || !!exclusion(c, i)))),
  );
  const blockers = [
    !c.survey.submitted && "Finish intake",
    (missing.length || extra.length) && "Supply outstanding documents",
    open.length && "Close outstanding requests",
    pending.length && "Review statements and relationships",
    issues.length && "Resolve draft differences",
    c.escalations.length && "Resolve escalations",
  ].filter(Boolean);
  const stage =
    c.phase ||
    (!c.survey.submitted
      ? "Intake"
      : waiting
        ? "Waiting for taxpayer"
        : missing.length || extra.length
          ? "Waiting for documents"
          : c.log.some((e) => e.role === 1)
            ? "In preparation"
            : "Ready for preparation");
  return {
    missing,
    extra,
    open,
    waiting,
    lines,
    issues,
    pending,
    blockers,
    stage,
  };
}
export const transitions = {
  submit: [1, "Ready for review", ["", "Changes requested"]],
  return: [2, "Changes requested", ["Ready for review"]],
  approve: [2, "Approved", ["Ready for review"]],
  release: [2, "Awaiting client confirmation", ["Approved"]],
  confirm: [0, "Ready for filing handoff", ["Awaiting client confirmation"]],
  finish: [1, "Simulated filing completed", ["Ready for filing handoff"]],
  reopen: [
    2,
    "Changes requested",
    [
      "Approved",
      "Awaiting client confirmation",
      "Ready for filing handoff",
      "Simulated filing completed",
    ],
  ],
};
export function transition(c, role, action, reason) {
  const [who, next, from] = transitions[action];
  if (
    role !== who ||
    !from.includes(c.phase) ||
    (["submit", "approve", "release", "confirm", "finish"].includes(action) &&
      status(c).blockers.length) ||
    (["reopen", "return"].includes(action) && !reason?.trim())
  )
    throw Error("Resolve outstanding work before this transition.");
  c.phase = next;
}
export function answer(c, question, selected) {
  const q = question.toLowerCase(),
    s = status(c);
  let line = s.lines.find(
    (l) => l.key === (/wage|payroll|employ/.test(q) ? "wages" : "interest"),
  );
  if (/miss|outstanding|next|block|approve/.test(q))
    return {
      text:
        [
          ...s.blockers,
          ...s.missing.map(title),
          ...s.extra.map((x) => x.title),
        ].join(" · ") ||
        "No open checks. See Review for the next authorized step.",
    };
  if (/draft.*(request|clarif)|clarif|ask client/.test(q))
    return {
      draft:
        "Please confirm which " +
        title(selected) +
        " statement is final and whether a replacement was issued.",
      text: "Review the draft before sending it to the taxpayer.",
    };
  if (/duplicate|repeat/.test(q))
    return c.docs[1]?.received && c.docs[0]?.received
      ? {
          text:
            "The two Acme submissions show the same employer, recipient and wages. " +
            (c.duplicate
              ? "The repeat was excluded."
              : "Confirm the match before review. Compare any edits first."),
          ids: [0, 1],
        }
      : { text: "Both submissions are needed to compare the copies." };
  if (/selected|this document/.test(q) && c.docs[selected]?.received)
    return {
      text:
        title(selected) +
        " · " +
        (exclusion(c, selected) ||
          (c.docs[selected].verified ? "Verified" : "Needs verification")),
      ids: [selected],
    };
  if (
    line &&
    /interest|difference|discrep|wage|income|savings|payroll|employ/.test(q)
  ) {
    const ids = line.entries
      .filter((x) => c.docs[x.i].received)
      .map((x) => x.i);
    if (ids.length)
      return {
        text: [
          line.label +
            (line.provisional ? " (provisional)" : "") +
            " · " +
            money(line.amount),
          line.draft != null
            ? "Draft " + money(line.draft)
            : "No draft entered",
          line.diff != null ? "Difference " + money(line.diff) : "",
          line.key === "interest" && c.corrected
            ? "The replacement counts once. The earlier statement is excluded. The basis of the draft is independent."
            : "",
          ...line.entries
            .filter((x) => ids.includes(x.i))
            .map(
              (x) =>
                title(x.i) +
                " · " +
                money(x.value) +
                " · " +
                (x.why || "Included"),
            ),
        ]
          .filter(Boolean)
          .join("\n"),
        ids,
      };
  }
  return {
    text: "I need more evidence or a clearer question. Ask about missing records, wages, interest, or a duplicate.",
  };
}

const assets = import.meta.glob("./samples/*.{pdf,png}", {
  eager: true,
  query: "?url",
  import: "default",
});
for (const r of records)
  for (const ext of ["pdf", "png"])
    r[ext] = assets["./samples/" + r.key + "." + ext];
