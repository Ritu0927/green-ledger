import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import "../styles/tokens.css";
import "../styles/base.css";
import "../styles/layout.css";
import "../live/live.css";
import "./sandbox.css";
import { IntakeForm } from "../live/Intake";
import { when } from "../live/state";
import {
  roles,
  records,
  seed,
  title,
  status,
  transition,
  requirements,
} from "./workflow";
import { Desk, Finance, Copilot } from "./review";
import { Scope, useCase } from "./shared";
const storage = "gl.public.sandbox.v1";
const fresh = () => ({
  cases: seed(),
  role: null,
  index: 0,
  page: "Home",
  doc: 0,
});
function load() {
  try {
    return JSON.parse(sessionStorage.getItem(storage)) || fresh();
  } catch {
    return fresh();
  }
}
const brand = (
  <strong className="brand">
    <span>G</span>Green Ledger
  </strong>
);
const links = (
  <div className="links">
    <a href="./tour.html">Take a guided tour ↗</a>
    <a href="./evaluation.html">Technical evaluation ↗</a>
  </div>
);
const disclosure =
  "Simulated roles · Saved in this tab only. Use fictional data.";
function App() {
  const [state, set] = useState(load),
    [notice, tell] = useState(""),
    [dirty, mark] = useState(false),
    [pilot, show] = useState(false);
  const { role, page, doc, index, cases } = state,
    c = cases[index],
    s = status(c),
    staff = role > 0,
    edit = role === 1 && ["", "Changes requested"].includes(c.phase);
  const changing = useRef(false);
  useEffect(() => {
    function warn(e) {
      if (dirty) {
        e.preventDefault();
        e.returnValue = true;
      }
    }
    function leave(e) {
      if (
        dirty &&
        e.target.closest("a:not([target])") &&
        !confirm("Discard unsaved changes?")
      )
        e.preventDefault();
    }
    window.addEventListener("beforeunload", warn);
    document.addEventListener("click", leave);
    return () => {
      window.removeEventListener("beforeunload", warn);
      document.removeEventListener("click", leave);
    };
  }, [dirty]);
  function save(next, msg = "") {
    try {
      sessionStorage.setItem(storage, JSON.stringify(next));
    } catch {
      tell("Storage unavailable. Enable tab storage to save changes.");
      return false;
    }
    set(next);
    tell(msg);
    mark(false);
    return true;
  }
  function guard() {
    return !dirty || confirm("Discard unsaved changes?");
  }
  function go(page, patch = {}) {
    if (!guard()) return;
    save({ ...state, page, request: null, draftText: "", ...patch });
    show(false);
    window.scrollTo(0, 0);
  }
  function update(action, apply, patch = {}) {
    if (changing.current) return false;
    changing.current = true;
    queueMicrotask(() => (changing.current = false));
    const next = structuredClone(state),
      record = next.cases[index];
    try {
      apply(record);
      // No identity or login details belong in the public exercise.
      const content = JSON.stringify([record, action]);
      if (
        /\b\d{3}-\d{2}-\d{4}\b|[\w.+-]+@[\w.-]+\.[a-z]{2,}|password\s*[:=]|\b(?:\d[ -]?){15,19}\b/i.test(
          content,
        )
      )
        throw Error(
          "Remove personal identifiers or credentials. Use sample details only.",
        );
      record.log.unshift({
        action,
        role,
        time: Date.now(),
        doc: page === "Evidence" ? doc : null,
      });
      return save({ ...next, ...patch }, action + " · Saved");
    } catch (e) {
      tell(e.message);
      return false;
    }
  }
  function reset() {
    if (confirm("Reset all synthetic cases and clear this tab’s activity?")) {
      save(fresh());
      show(false);
    }
  }
  const open = (i) => go("Evidence", { doc: i });
  const ctx = {
    ...state,
    c,
    s,
    staff,
    edit,
    go,
    open,
    update,
    dirty,
    mark,
    tell,
    show,
    guard,
  };
  if (role === null)
    return (
      <main className="entry">
        {brand}
        <div className="welcome">
          <small>INTERACTIVE SANDBOX &nbsp; / &nbsp; TAX YEAR 2025</small>
          <h1>One return, three perspectives</h1>
          <p>
            Start with Avery Stone’s statements or explore an assigned return.
            Switch roles to carry the work forward.
          </p>
          <div className="choices">
            {roles.map((r, i) => (
              <button
                aria-label={"Continue as " + r}
                key={r}
                onClick={() => go("Home", { role: i })}
              >
                <b>Continue as {r}</b>
                <span>
                  {
                    [
                      "Complete intake, submit sample PDFs and reply to requests.",
                      "Review source fields and compare evidence with the draft.",
                      "Inspect decisions, request changes and sign off.",
                    ][i]
                  }
                </span>
                <em>Open workspace →</em>
              </button>
            ))}
          </div>
          <p>{disclosure} No account or live processing.</p>
          {links}
          <div role="status">{notice}</div>
        </div>
      </main>
    );
  const navigation = [
    "Home",
    ...(!staff ? ["Intake"] : []),
    "Documents",
    ...(staff ? ["Reconciliation", "Review", "Notes"] : []),
    "Messages",
    ...(staff ? ["Activity"] : []),
  ];
  return (
    <Scope.Provider value={ctx}>
      <div className="sandbox live">
        <aside>
          {brand}
          <nav>
            {navigation.map((p) => (
              <button
                key={p}
                aria-current={
                  (page === "Evidence" ? "Documents" : page) === p
                    ? "page"
                    : undefined
                }
                onClick={() => go(p)}
              >
                {p === "Home" ? "Dashboard" : p}
                {p === "Messages" && s.open.length
                  ? " (" + s.open.length + ")"
                  : ""}
              </button>
            ))}
          </nav>
          {links}
          <button onClick={reset}>Reset demo</button>
        </aside>
        <main>
          <header>
            <div>
              <small>SYNTHETIC SANDBOX · 2025</small>
              <b>{staff && page === "Home" ? roles[role] : c.name}</b>
            </div>
            <div className="bar">
              <select
                aria-label="Switch demo role"
                value={role}
                onChange={(e) => go("Home", { role: +e.target.value })}
              >
                {roles.map((r, i) => (
                  <option value={i} key={r}>
                    {r}
                  </option>
                ))}
              </select>
              <button onClick={() => go("Home", { role: null })}>
                Role menu
              </button>
            </div>
          </header>
          <div className="body">
            <div className="between">
              <span className="muted">{disclosure}</span>
              {staff && (
                <span className="bar">
                  {page === "Home" && <b>{c.name}</b>}
                  <button
                    className="pilot"
                    onClick={() => show(!pilot)}
                    aria-expanded={pilot}
                  >
                    ✧ Copilot
                  </button>
                </span>
              )}
            </div>
            <div className="between">
              <h1>
                {staff && page === "Home"
                  ? role === 1
                    ? "Assigned returns"
                    : "Senior review queue"
                  : c.name}
              </h1>
              {(!staff || page !== "Home") && (
                <span className="tag">{s.stage}</span>
              )}
            </div>
            <div role="status" className={notice ? "saved" : ""}>
              {notice}
            </div>
            {pilot && <Copilot key={index + "-" + c.log.length} />}
            <div key={[page, index, doc, role].join("-")} className="stack">
              {page === "Home" && staff ? (
                <Dashboard />
              ) : (
                <>
                  <Progress />
                  {page === "Home" && <Checklist />}
                  {page === "Intake" && <Survey />}
                  {page === "Documents" && <Checklist />}
                  {page === "Evidence" && staff && <Desk />}
                  {page === "Reconciliation" && staff && <Finance />}
                  {page === "Review" && staff && <Review />}
                  {page === "Messages" && <Messages />}
                  {page === "Notes" && staff && <Notes />}
                  {page === "Activity" && staff && <History />}
                </>
              )}
            </div>
          </div>
        </main>
      </div>
    </Scope.Provider>
  );
}
function Dashboard() {
  const { cases, go, role } = useCase(),
    [query, set] = useState("");
  const rows = cases
    .map((c, index) => ({ ...c, ...status(c), index }))
    .sort((a, b) =>
      role === 2
        ? Number(b.phase === "Ready for review") -
          Number(a.phase === "Ready for review")
        : 0,
    );
  const filtered = rows.filter((r) =>
    (r.name + " " + r.stage).toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <>
      <div className="metrics">
        {[
          ["Assigned", rows.length],
          ["Missing files", rows.reduce((a, x) => a + x.missing.length, 0)],
          [
            "Ready to prepare",
            rows.filter((x) => x.stage === "Ready for preparation").length,
          ],
          ["Awaiting reply", rows.filter((x) => x.waiting).length],
          [
            "Ready for review",
            rows.filter((x) => x.phase === "Ready for review").length,
          ],
        ].map(([n, v]) => (
          <div key={n}>
            <small>{n}</small>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <section className="panel stack">
        <div className="between">
          <h2>Client work</h2>
          <input
            aria-label="Search returns"
            placeholder="Search name or stage"
            value={query}
            onChange={(e) => set(e.target.value)}
          />
        </div>
        <div className="listHead">
          <span>Client</span>
          <span>Stage</span>
          <span>Missing</span>
          <span>Differences</span>
          <span>Open work</span>
        </div>
        {filtered.map((r) => (
          <button
            className="clientRow"
            key={r.name}
            onClick={() =>
              go(
                role === 2 || r.phase === "Ready for review"
                  ? "Review"
                  : r.open.length
                    ? "Messages"
                    : r.issues.length
                      ? "Reconciliation"
                      : "Documents",
                { index: r.index, doc: r.ids[0] },
              )
            }
          >
            <b>{r.name}</b>
            <span>{r.stage}</span>
            <span>
              <i>Missing </i>
              {r.missing.length + r.extra.length}
            </span>
            <span>
              <i>Differences </i>
              {r.issues.length}
            </span>
            <span>
              {r.escalations.length
                ? "Escalated"
                : r.open.length
                  ? "Messages"
                  : r.issues.length
                    ? "Compare draft"
                    : r.pending.length
                      ? r.pending.length + " to review"
                      : r.missing.length
                        ? "Request files"
                        : r.phase === "Ready for review"
                          ? "Inspect return"
                          : "Open return"}{" "}
              →
            </span>
          </button>
        ))}
        {!filtered.length && <p>No matching returns.</p>}
      </section>
    </>
  );
}
function Progress() {
  const { role, c, s, go, update, page: activePage } = useCase();
  const pending = s.missing.length + s.extra.length;
  const next = !c.survey.submitted
    ? ["Taxpayer", "Complete intake", "Intake"]
    : s.open.length
      ? [s.waiting ? "Taxpayer" : "Tax Preparer", "Review messages", "Messages"]
      : pending
        ? ["Taxpayer", "Supply records", "Documents"]
        : c.escalations.length
          ? ["Senior Reviewer", "Review escalation", "Review"]
          : s.pending.length
            ? ["Tax Preparer", "Verify evidence", "Documents"]
            : s.issues.length
              ? ["Tax Preparer", "Resolve difference", "Reconciliation"]
              : ["Tax Preparer", "Submit for review", "Review"];
  const [owner, label, page] =
    {
      "Ready for review": ["Senior Reviewer", "Review return", "Review"],
      Approved: ["Senior Reviewer", "Send for confirmation", "Review"],
      "Awaiting client confirmation": ["Taxpayer", "Confirm return", "Home"],
      "Ready for filing handoff": [
        "Tax Preparer",
        "Complete handoff",
        "Review",
      ],
      "Simulated filing completed": ["Complete", "No return was transmitted."],
      "Changes requested": ["Tax Preparer", "Address feedback", "Review"],
    }[c.phase] || next;
  return (
    <section className="panel between">
      <div>
        <small>
          {owner} · {c.ids.length - s.missing.length}/{c.ids.length} statements
          received
        </small>
        <h2>{label}</h2>
        {c.phase === "Awaiting client confirmation" && (
          <p>
            {s.lines
              .map((x) => x.label + " " + (x.amount / 100).toFixed(2))
              .join(" · ")}{" "}
            · Simulation only
          </p>
        )}
      </div>
      {role === 0 && c.phase === "Awaiting client confirmation" ? (
        <button
          className="primary"
          onClick={() =>
            update("Taxpayer confirmed simulated return", (d) =>
              transition(d, role, "confirm"),
            )
          }
        >
          Confirm simulated return
        </button>
      ) : (
        page &&
        roles[role] === owner &&
        page !== activePage && (
          <button className="primary" onClick={() => go(page)}>
            Open {page.toLowerCase()} →
          </button>
        )
      )}
    </section>
  );
}
function Survey() {
  const { c, update, mark } = useCase();
  if (c.phase && c.phase !== "Changes requested")
    return <section className="panel">Intake is locked during review.</section>;
  return (
    <section className="panel stack">
      <h2>Guided intake</h2>
      <p>
        {c.ids.length === 6
          ? "For Avery’s example, choose two employers and two interest accounts. "
          : ""}
        Other answers can add checklist items.
      </p>
      <IntakeForm
        initial={c.survey}
        onDirty={mark}
        refresh={() => {}}
        complete={() => {}}
        m={{
          save: (_, survey) => {
            survey.revision++;
            return (
              update(
                survey.submitted ? "Intake completed" : "Intake saved",
                (d) => {
                  d.survey = survey;
                },
                survey.submitted ? { page: "Documents" } : {},
              ) && survey
            );
          },
        }}
      />
    </section>
  );
}
function Checklist() {
  const { c, s, role, open, go, update, edit } = useCase();
  const can = role === 0 && (!c.phase || c.phase === "Changes requested");
  return (
    <section className="panel stack">
      <div className="between">
        <h2>Required documents</h2>
        <span>{s.missing.length} outstanding statements</span>
      </div>
      <p className="muted">
        The assigned records stay on the checklist when intake changes. Only
        bundled sample PDFs are available.
      </p>
      {c.ids.map((i) => {
        const d = c.docs[i],
          r = records[i],
          state = d.rejected
            ? "Rejected"
            : !d.received
              ? "Missing"
              : role === 0
                ? "Received"
                : i === 1 && c.duplicate
                  ? "Duplicate excluded"
                  : i === 4 && c.corrected
                    ? "Superseded"
                    : d.verified
                      ? "Verified"
                      : "Needs review";
        return (
          <div className="item" key={i}>
            <div>
              <b>{title(i)}</b>
              <small>
                {r.main === "wages" ? "W-2" : "1099-INT"} · Required
              </small>
            </div>
            <span className="tag">{state}</span>
            <div className="bar">
              <a href={r.pdf} target="_blank" rel="noreferrer">
                View PDF
              </a>
              {can && (!d.received || d.rejected) && (
                <button
                  className="primary"
                  aria-label={"Submit " + title(i)}
                  onClick={() =>
                    update("Submitted " + title(i), (x) => {
                      Object.assign(x.docs[i], {
                        received: true,
                        rejected: false,
                        verified: false,
                      });
                    })
                  }
                >
                  Submit sample
                </button>
              )}
              {role !== 0 &&
                (d.received ? (
                  <button onClick={() => open(i)}>Inspect</button>
                ) : (
                  edit &&
                  (s.open.some((m) => m.doc === i) ? (
                    <button onClick={() => go("Messages")}>View request</button>
                  ) : (
                    <button onClick={() => go("Messages", { request: i })}>
                      Request document
                    </button>
                  ))
                ))}
            </div>
          </div>
        );
      })}
      {requirements(c).map((x) => (
        <div key={x.id} className="item">
          <div>
            <b>{x.title}</b>
            <small>{x.description}</small>
          </div>
          {c.extra.includes(x.requirementKey) ? (
            "Confirmed"
          ) : can ? (
            <button
              onClick={() =>
                update("Sample confirmed: " + x.title, (d) =>
                  d.extra.push(x.requirementKey),
                )
              }
            >
              Confirm sample information
            </button>
          ) : (
            "Missing"
          )}
        </div>
      ))}
    </section>
  );
}
function Compose({ label, initial = "", submit }) {
  const { mark } = useCase();
  return (
    <form
      className="bar"
      onSubmit={(e) => {
        e.preventDefault();
        const box = e.currentTarget.elements.text;
        if (box.value.trim() && submit(box.value.trim())) box.value = "";
      }}
    >
      <textarea
        maxLength="500"
        name="text"
        aria-label={label}
        placeholder={label + " · fictional only"}
        required
        defaultValue={initial}
        onChange={(e) => mark(!!e.target.value)}
      />
      <button className="primary">{label}</button>
    </form>
  );
}
function Messages() {
  const { role, c, request, draftText, update, edit, open, dirty } = useCase();
  return (
    <section className="panel stack">
      <h2>Taxpayer messages</h2>
      {edit && (
        <Compose
          label="Send request"
          initial={
            draftText ||
            (request != null
              ? "Please submit the missing " + title(request) + " statement."
              : "")
          }
          submit={(text) =>
            update(
              "Information requested",
              (d) =>
                d.messages.unshift({
                  doc: request,
                  thread: [{ text, role, time: Date.now() }],
                }),
              { request: null, draftText: "" },
            )
          }
        />
      )}
      {!c.messages.length && <p>No requests yet.</p>}
      {c.messages.map((m, i) => (
        <article key={m.thread[0].time} className="thread">
          <b>
            {m.doc != null ? title(m.doc) : "General request"} ·{" "}
            {m.closed
              ? "Closed"
              : m.thread.at(-1).role === 0
                ? "Answered"
                : "Awaiting reply"}
          </b>
          {m.thread.map((t) => (
            <p key={t.time}>
              <small>
                {roles[t.role]} · {when(t.time)}
              </small>
              {t.text}
            </p>
          ))}
          {!m.closed && role !== 2 && (
            <Compose
              label={role === 0 ? "Send reply" : "Follow up"}
              submit={(text) =>
                update(
                  role === 0 ? "Taxpayer replied" : "Follow-up sent",
                  (d) =>
                    d.messages[i].thread.push({ role, text, time: Date.now() }),
                )
              }
            />
          )}
          {edit && !m.closed && (
            <button
              disabled={dirty}
              onClick={() =>
                update("Request closed", (d) => (d.messages[i].closed = true))
              }
            >
              Close request
            </button>
          )}
          {role > 0 && m.doc != null && c.docs[m.doc].received && (
            <button onClick={() => open(m.doc)}>Open statement</button>
          )}
        </article>
      ))}
    </section>
  );
}
function Notes() {
  const { role, update } = useCase();
  return (
    <section className="panel stack">
      <h2>Staff notes</h2>
      <Compose
        label={role === 2 ? "Add reviewer comment" : "Save client note"}
        submit={(text) =>
          update("Staff note saved", (d) =>
            d.notes.unshift({ text, role, time: Date.now() }),
          )
        }
      />
      <NoteList />
    </section>
  );
}
function NoteList() {
  const { c, open } = useCase();
  return c.notes.length ? (
    c.notes.map((n) => (
      <div key={n.time} className="thread">
        <small>
          {roles[n.role]} · {when(n.time)} · {n.scope || "Engagement"}
        </small>
        {n.text}{" "}
        {n.doc != null && (
          <button onClick={() => open(n.doc)}>Open evidence</button>
        )}
      </div>
    ))
  ) : (
    <p>No internal notes.</p>
  );
}
function Review() {
  const { role, c, s, update, go, open, edit, dirty } = useCase();
  function move(action, reason) {
    return update(action + " · " + (reason || c.name), (d) => {
      transition(d, role, action, reason);
      if (reason)
        d.notes.unshift({
          text: reason,
          role,
          time: Date.now(),
          scope: action,
        });
    });
  }
  return (
    <>
      <section className="panel stack">
        <h2>Review & handoff</h2>
        {s.blockers.map((b) => (
          <div key={b} className="warning">
            {b}
          </div>
        ))}
        <div className="bar">
          <button onClick={() => go("Reconciliation")}>
            Inspect reconciliation
          </button>
          <button onClick={() => go("Documents")}>Check statements</button>
          <button onClick={() => go("Activity")}>Decision history</button>
        </div>
        {c.escalations.map((x, i) => (
          <div className="thread" key={x.time}>
            <button onClick={() => open(x.doc)}>
              {title(x.doc)} · {x.field}
            </button>{" "}
            {x.text}
            {role === 2 && (
              <Compose
                label="Resolve escalation"
                submit={(text) =>
                  update("Escalation resolved: " + text, (d) => {
                    d.escalations.splice(i, 1);
                    d.notes.unshift({
                      ...x,
                      role,
                      text,
                      time: Date.now(),
                      scope: "Escalation resolution",
                    });
                  })
                }
              />
            )}
          </div>
        ))}
        {edit &&
          (c.phase === "Changes requested" ? (
            <Compose
              label="Address and resubmit"
              submit={(reason) => move("submit", reason)}
            />
          ) : (
            <button
              className="primary"
              disabled={dirty || !!s.blockers.length}
              onClick={() => move("submit")}
            >
              Submit for senior review
            </button>
          ))}
        {role === 2 && c.phase === "Ready for review" && (
          <>
            <Compose
              label="Request changes"
              submit={(reason) => move("return", reason)}
            />
            <button
              className="primary"
              disabled={dirty || !!s.blockers.length}
              onClick={() => move("approve")}
            >
              Approve return
            </button>
          </>
        )}
        {role === 2 && c.phase === "Approved" && (
          <button
            className="primary"
            disabled={dirty}
            onClick={() => move("release")}
          >
            Send for client confirmation
          </button>
        )}
        {role === 2 &&
          [
            "Approved",
            "Awaiting client confirmation",
            "Ready for filing handoff",
            "Simulated filing completed",
          ].includes(c.phase) && (
            <Compose
              label="Reopen return"
              submit={(reason) => move("reopen", reason)}
            />
          )}
        {role === 1 && c.phase === "Ready for filing handoff" && (
          <button
            className="primary"
            disabled={dirty}
            onClick={() => move("finish")}
          >
            Complete simulated filing
          </button>
        )}
        <small>
          Simulation only. No tax calculation or transmission to a tax
          authority.
        </small>
      </section>
      <Notes />
      <History />
    </>
  );
}
function History() {
  const { c, open } = useCase();
  return (
    <section className="panel stack">
      <h2>Activity & decisions</h2>
      {!c.log.length && <p>No activity in this session.</p>}
      {c.log.map((e, i) => (
        <div key={i} className="thread">
          <small>
            {when(e.time)} · {roles[e.role]}
          </small>
          {e.action}{" "}
          {e.doc != null && (
            <button onClick={() => open(e.doc)}>{title(e.doc)}</button>
          )}
        </div>
      ))}
    </section>
  );
}
createRoot(document.getElementById("root")).render(<App />);
