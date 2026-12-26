import { StaffNote } from "./StaffNote";
import React, { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { money, cents, lines, actor } from "./api";
import { Button, useWork, useRead, useMutation, Problem, when } from "./state";

const labels = {
  X01: "Expected statement missing",
  X06: "Confirm ownership",
  X07: "Recipient does not match",
  X08: "Duplicate submission excluded",
  X09: "Statements disagree",
  X10: "Check tax year",
  X11: "Corrected statement received",
  X18: "Check source evidence",
  X20: "New reading conflicts with acceptance",
  X22: "Draft differs from evidence",
};
const signed = (v) => (v > 0 ? "+" + money(v) : money(v));
export function Returns() {
  const { finance, id, v, user, root, version, refresh } = useWork();
  const [params] = useSearchParams();
  const history = useRead(root + "/return-entries?order=desc", version, true);
  return (
    <>
      <section className="panel stack">
        <div className="between">
          <h2>Evidence reconciliation</h2>
          <span className="eyebrow">Draft · {v.year} · USD</span>
        </div>
        <p className="muted">
          Difference = evidence − draft. A positive amount means the evidence is
          higher. Machine readings remain provisional until accepted.
        </p>
        <div className="amounts eyebrow">
          <span>Return field</span>
          <span>Evidence</span>
          <span>Draft</span>
          <span>Difference</span>
          <span>Result</span>
        </div>
        {Object.entries(finance.lines).map(([k, l]) => (
          <details
            className="line"
            key={k}
            open={params.get("line") === k || l.status === "MISMATCH"}
          >
            <summary className="amounts">
              <b>
                {lines[k]} <small>· {k}</small>
              </b>
              <span data-label="Evidence">{money(l.cents)}</span>
              <span data-label="Draft">{money(l.entered)}</span>
              <strong
                data-label="Difference"
                className={l.difference ? "problem" : ""}
              >
                {signed(l.difference)}
              </strong>
              <small className={l.status === "MATCHED" ? "ok" : "warn"}>
                {l.status === "UNAVAILABLE" && l.cents != null
                  ? "NO DRAFT"
                  : l.status.replaceAll("_", " ")}{" "}
                ▾
              </small>
            </summary>
            <div className="stack notice">
              <div className="between">
                <b>
                  {l.entries.filter((x) => x.status === "included").length}{" "}
                  included sources
                </b>
                <Link to={"/dashboard?eng=" + id + "&rule=X22"}>
                  View discrepancies →
                </Link>
              </div>
              {l.entries.map((c) => {
                const doc = v.documents.find((d) => d.id === c.version);
                return (
                  <div className="between row" key={c.version}>
                    <div>
                      <b>{doc?.issuer || doc?.name}</b>
                      <p>
                        {c.status} · {c.reason}
                        {doc?.corrected ? " · corrected statement" : ""}
                      </p>
                    </div>
                    <div>
                      {money(c.amount ?? c.extracted)}
                      {c.accepted_by && (
                        <small> · Professionally accepted</small>
                      )}
                      {c.accepted != null && (
                        <p>Extracted {money(c.extracted)}</p>
                      )}
                    </div>
                    <Link
                      to={
                        "/documents?eng=" +
                        id +
                        "&doc=" +
                        c.version +
                        "&obs=" +
                        (c.observation || "")
                      }
                    >
                      View evidence →
                    </Link>
                  </div>
                );
              })}
              {user.role === "preparer" && (
                <Draft field={k} revision={finance.revision} />
              )}
              {history.error && (
                <Problem error={history.error} retry={refresh} />
              )}
              {history.data
                ?.filter((x) => x.line === k)
                .map((x) => (
                  <small key={x.id}>
                    {x.status} · {money(x.cents)} · {actor(x.actor)} ·{" "}
                    {when(x.created)} · {x.reason}
                  </small>
                ))}
            </div>
          </details>
        ))}
      </section>
      <Queue />
    </>
  );
}
function Draft({ field, revision }) {
  const { root, refresh } = useWork(),
    m = useMutation(refresh);
  const [error, set] = useState("");
  async function save(e) {
    e.preventDefault();
    const form = e.currentTarget;
    try {
      set("");
      const result = await m.save(
        root + "/return-entries/" + field,
        {
          cents: cents(form.elements.amount.value),
          reason: form.elements.reason.value,
          revision,
        },
        "PUT",
      );
      if (result) form.reset();
    } catch (err) {
      set(err.message);
    }
  }
  return (
    <form className="bar" onSubmit={save}>
      <input
        required
        aria-label={"Draft " + field}
        name="amount"
        inputMode="decimal"
        placeholder="Draft dollars"
      />
      <input
        required
        minLength={3}
        name="reason"
        aria-label={"Reason " + field}
        placeholder="Source or adjustment reason"
      />
      <Button disabled={m.busy} type="submit">
        Save draft
      </Button>
      {error && <p role="alert">{error}</p>}
      {m.error && <Problem error={m.error} retry={refresh} />}
    </form>
  );
}
export function Queue() {
  const { tasks } = useWork(),
    [params] = useSearchParams();
  const [severity, setSeverity] = useState(""),
    [state, setState] = useState(""),
    [doc, setDoc] = useState("");
  const { v } = useWork();
  const [rule, filter] = useState(params.get("rule") || ""),
    [query, search] = useState("");
  const matches = tasks.filter(
    (t) =>
      (!severity || t.detail.severity === severity) &&
      (!state || t.status === state) &&
      (!doc || JSON.stringify(t.detail).includes(doc)) &&
      (!rule || t.rule === rule) &&
      JSON.stringify(t).toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <section className="panel stack">
      <div className="between">
        <h2>Review queue ({matches.length})</h2>
        <div className="bar">
          <input
            aria-label="Search issues"
            placeholder="Status, role or evidence"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
          <select
            aria-label="Exception category"
            value={rule}
            onChange={(e) => filter(e.target.value)}
          >
            <option value="">All categories</option>
            {Object.entries(labels).map(([key, label]) => (
              <option key={key} value={key}>
                {key} · {label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="bar">
        <select
          aria-label="Severity"
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
        >
          <option value="">All severities</option>
          <option value="C">Critical</option>
          <option value="H">High</option>
          <option value="M">Moderate</option>
        </select>
        <select
          aria-label="Task status"
          value={state}
          onChange={(e) => setState(e.target.value)}
        >
          <option value="">All statuses</option>
          <option>OPEN</option>
          <option>ESCALATED</option>
        </select>
        <select
          aria-label="Filter statement"
          value={doc}
          onChange={(e) => setDoc(e.target.value)}
        >
          <option value="">All statements</option>
          {v.documents.map((d, i) => (
            <option key={d.id} value={d.id}>
              {i + 1} · {d.issuer || d.name}
            </option>
          ))}
        </select>
      </div>
      {!matches.length && (
        <p className="muted">No active items match these filters.</p>
      )}
      {matches.map((t) => (
        <Issue key={t.id} t={t} />
      ))}
    </section>
  );
}
function Issue({ t }) {
  const { id, v, user, refresh } = useWork(),
    m = useMutation(refresh);
  const [sent, set] = useState("");
  const info = t.detail,
    code = t.rule,
    base = "/exceptions/" + t.id;
  const source =
    v.documents.find((x) => info.key.includes(x.id)) ||
    v.documents.find((x) => info.evidence.includes(x.id));
  const link =
    code === "X22"
      ? "/return-workspace?eng=" + id + "&line=" + info.evidence[0]
      : source
        ? "/documents?eng=" +
          id +
          "&doc=" +
          source.id +
          (code === "X20"
            ? "&obs=" + info.evidence[0]
            : code === "X18"
              ? "&field=" + encodeURIComponent(info.key.split("/").at(-1))
              : "")
        : "/client-workspace?eng=" + id;
  return (
    <details className="row issue" data-rule={code}>
      <summary>
        <b>
          {code} · {labels[code]}
        </b>{" "}
        <span className="muted">
          {source?.issuer || lines[info.evidence[0]]} · {info.role} · {t.status}
        </span>
      </summary>
      <StaffNote target={{ task: t.id }} />
      <div className="stack notice">
        <p>
          {code === "X22"
            ? "Compare the draft with included statements."
            : info.detail}{" "}
          ·{" "}
          {{ H: "High", C: "Critical", M: "Moderate" }[info.severity] ||
            info.severity}{" "}
          · {info.block}
        </p>
        <p>{info.resolution}</p>
        <Link to={link}>Inspect evidence →</Link>
        <form
          className="bar"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget,
              action = e.nativeEvent.submitter.value;
            const text = f.elements.note.value;
            if (
              await m.save(
                base + "/" + action,
                action === "requests" ? { message: text } : { reason: text },
              )
            ) {
              set(action === "requests" ? "Request sent" : "Queue updated");
              f.reset();
            }
          }}
        >
          <input
            required
            name="note"
            aria-label="Message or reason"
            minLength={3}
            maxLength={500}
            placeholder="Message or internal reason"
          />
          <Button type="submit" value="requests" disabled={m.busy}>
            Request information
          </Button>
          {t.status === "OPEN" && (
            <Button secondary type="submit" value="escalate" disabled={m.busy}>
              Escalate
            </Button>
          )}
          {user.role === "reviewer" && t.rule === "X08" && (
            <Button secondary type="submit" value="resolve" disabled={m.busy}>
              Acknowledge exclusion
            </Button>
          )}
        </form>
        {sent && <p role="status">{sent}</p>}
        {m.error && <Problem error={m.error} retry={refresh} />}
      </div>
    </details>
  );
}
export function Inbox() {
  const { threads, client, refresh } = useWork(),
    m = useMutation(refresh);
  return (
    <section className="panel stack">
      <div className="between">
        <h2>Client messages</h2>
        <Button secondary onClick={refresh}>
          Refresh inbox
        </Button>
      </div>
      {!threads.length && <p>No requests yet.</p>}
      {threads.map((t) => (
        <div key={t.id} className="row stack">
          <div className="between">
            <b>{t.message}</b>
            <small>
              {when(t.created)} · {t.status}
            </small>
          </div>
          {t.response && <p>Reply · {t.response}</p>}
          {client && t.status === "PENDING" && (
            <form
              className="bar"
              onSubmit={(e) => {
                e.preventDefault();
                m.save("/requests/" + t.id + "/respond", {
                  revision: t.revision,
                  message: e.currentTarget.elements.message.value,
                });
              }}
            >
              <input
                required
                minLength={3}
                maxLength={500}
                name="message"
                aria-label="Client reply"
                placeholder="Your reply"
              />
              <Button type="submit" disabled={m.busy}>
                Send reply
              </Button>
            </form>
          )}
          {!client && t.status === "ANSWERED" && (
            <Button
              secondary
              disabled={m.busy}
              onClick={() =>
                m.save("/requests/" + t.id + "/close", { revision: t.revision })
              }
            >
              Close request
            </Button>
          )}
        </div>
      ))}
      {m.error && <Problem error={m.error} retry={refresh} />}
    </section>
  );
}
export function Stage() {
  const { user, v, refresh, root } = useWork(),
    m = useMutation(refresh);
  const actions =
    v.stage === "APPROVED"
      ? user.role === "reviewer"
        ? ["CHANGES"]
        : []
      : user.role === "preparer" && v.stage !== "REVIEW"
        ? ["REVIEW"]
        : user.role === "reviewer" && v.stage === "REVIEW"
          ? ["CHANGES", "APPROVED"]
          : [];
  return (
    <section className="panel stack">
      <h2>Engagement review · {v.stage}</h2>
      {!!actions.length && (
        <form
          className="bar"
          onSubmit={(e) => {
            e.preventDefault();
            m.save(root + "/stage", {
              reason: e.currentTarget.elements.reason.value,
              revision: v.revision,
              stage_revision: v.stage_revision,
              stage: e.nativeEvent.submitter.value,
            });
          }}
        >
          <input
            name="reason"
            aria-label="Review note"
            placeholder="Review note"
            required
            minLength={3}
          />
          {actions.map((a) => (
            <Button type="submit" value={a} key={a} disabled={m.busy}>
              {
                {
                  REVIEW: "Submit for review",
                  CHANGES:
                    v.stage === "APPROVED"
                      ? "Reopen review"
                      : "Return for changes",
                  APPROVED: "Approve review",
                }[a]
              }
            </Button>
          ))}
        </form>
      )}
      {m.error && <Problem error={m.error} retry={refresh} />}
    </section>
  );
}
export function Timeline() {
  const { root, version, refresh, v, id } = useWork(),
    [filter, set] = useState("");
  const { data, error } = useRead(root + "/timeline?order=desc", version, true);
  const titles = {
    Asset: "Statement registered",
    Run: "Extraction recorded",
    ReturnEntry: "Draft entry updated",
    Decision: "Professional decision",
    upload: "Statement uploaded",
    claimed: "Processing started",
    queued: "Processing requested",
    request: "Information requested",
    response: "Client replied",
    closed: "Request closed",
    resolved: "Issue resolved",
  };
  return (
    <section className="panel stack">
      <div className="between">
        <h2>Audit timeline</h2>
        <StaffNote />
        <input
          aria-label="Filter timeline"
          placeholder="Event or actor"
          value={filter}
          onChange={(e) => set(e.target.value)}
        />
      </div>
      {error && <Problem error={error} retry={refresh} />}
      <div className="timeline">
        {data
          ?.filter((e) =>
            [e.kind, titles[e.kind], labels[e.kind], e.detail, e.actor]
              .join(" ")
              .toLowerCase()
              .includes(filter.toLowerCase()),
          )
          .map((e) => (
            <div className="row between" key={e.id}>
              <div>
                <b>{labels[e.kind] || titles[e.kind] || e.kind}</b> ·{" "}
                {actor(e.actor)}
                <p className="muted">{e.detail}</p>
              </div>
              {v.documents.some((d) => d.id === e.target) && (
                <Link to={"/documents?eng=" + id + "&doc=" + e.target}>
                  Source
                </Link>
              )}
              <small>{when(e.created)}</small>
            </div>
          ))}
      </div>
    </section>
  );
}
