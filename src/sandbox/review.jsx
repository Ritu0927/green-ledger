import React, { useEffect, useRef, useState } from "react";
import { money, cents } from "../live/api";
import { boxStyle } from "../live/Documents";
import { when } from "../live/state";
import { useCase } from "./shared";
import { answer, records, roles, title, display, exclusion } from "./workflow";

export function Desk() {
  const {
      doc: i,
      c,
      role,
      open,
      go,
      update,
      mark,
      edit,
      guard,
      tell,
    } = useCase(),
    d = c.docs[i],
    r = records[i];
  const [field, set] = useState(r.main),
    [zoom, scale] = useState(100),
    [draft, write] = useState(""),
    [reason, note] = useState("");
  const f = r.fields[field],
    current = d.accepted[field] ?? f.value,
    region = useRef(null);
  const select = (k) => {
    if (!guard()) return;
    mark(false);
    note("");
    write("");
    set(k);
  };
  useEffect(() => {
    if (zoom > 100)
      region.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [field, zoom]);
  const change = (event, fn) => {
    if (update(event, (x) => fn(x.docs[i], x))) {
      note("");
      write("");
    }
  };
  function correct() {
    try {
      const v =
        typeof f.value === "number"
          ? field === "tax_year"
            ? Number(draft)
            : cents(draft)
          : draft.trim();
      if (field === "tax_year" && !/^\d{4}$/.test(draft))
        throw Error("Enter a four-digit year.");
      if (field === "tax_year" && v !== 2025)
        throw Error(
          "Wrong year for this engagement. Reject the statement instead.",
        );
      if (!draft.trim() || v === current)
        throw Error("Enter a different accepted value.");
      change(
        field +
          " · Machine " +
          f.raw +
          " · " +
          display(current, field) +
          " → " +
          display(v, field) +
          " · " +
          reason,
        (a) => {
          a.accepted[field] = v;
          a.verified = false;
          a.conflicts = a.conflicts.filter((k) => k !== field);
        },
      );
    } catch (e) {
      tell(e.message);
    }
  }
  const text = reason.trim(),
    locked = !edit || d.rejected;
  return (
    <>
      <div className="between">
        <select
          aria-label="Select statement"
          value={i}
          onChange={(e) => open(+e.target.value)}
        >
          {c.ids
            .filter((j) => c.docs[j].received)
            .map((j) => (
              <option key={j} value={j}>
                {title(j)}
              </option>
            ))}
        </select>
        <div className="bar">
          <button onClick={() => go("Documents")}>All documents</button>
          <button onClick={() => go("Reconciliation")}>Reconciliation</button>
        </div>
      </div>
      <div className="desk">
        <section className="panel stack">
          <div className="between">
            <b>Page 1 of 1</b>
            <div className="bar">
              <button
                aria-label="Zoom out"
                disabled={zoom <= 75}
                onClick={() => scale(zoom - 25)}
              >
                −
              </button>
              <button onClick={() => scale(100)}>Fit width</button>
              <button
                aria-label="Zoom in"
                disabled={zoom >= 225}
                onClick={() => scale(zoom + 25)}
              >
                +
              </button>
              <a href={r.pdf} target="_blank" rel="noreferrer">
                PDF ↗
              </a>
            </div>
          </div>
          <div className="viewer">
            <div className="paper" style={{ width: zoom + "%" }}>
              <img src={r.png} alt={title(i) + " synthetic statement"} />
              {Object.entries(r.fields).map(([k, o]) => (
                <button
                  aria-label={"Locate " + k}
                  key={k}
                  ref={field === k ? region : null}
                  aria-pressed={field === k}
                  style={boxStyle(o.box, ...r.size)}
                  onClick={() => select(k)}
                />
              ))}
            </div>
          </div>
          <small>
            Saved native extraction · {zoom}% · Select a highlighted value or a
            field.
          </small>
        </section>
        <section className="panel stack">
          <div className="between">
            <h2>
              {r.main === "wages" ? "W-2" : "1099-INT"} · {title(i)}
            </h2>
            <span className="tag">
              {exclusion(c, i) || (d.verified ? "Verified" : "In review")}
            </span>
          </div>
          <div className="fields">
            <div>
              <b>Field</b>
              <b>Machine</b>
              <b>Accepted</b>
            </div>
            {Object.entries(r.fields)
              .sort(([k], [l]) => Number(l === r.main) - Number(k === r.main))
              .map(([k, x]) => (
                <button
                  key={k}
                  aria-pressed={field === k}
                  onClick={() => select(k)}
                >
                  <span>
                    {k.replaceAll("_", " ")}
                    <small>
                      {d.conflicts.includes(k)
                        ? "Conflict"
                        : d.rejected
                          ? "Rejected"
                          : k in d.accepted
                            ? "Corrected"
                            : d.checked.includes(k) || d.verified
                              ? "Verified"
                              : "Proposed"}
                    </small>
                  </span>
                  <span>{x.raw}</span>
                  <b>
                    {k in d.accepted || d.verified || d.checked.includes(k)
                      ? display(d.accepted[k] ?? x.value, k)
                      : "—"}
                  </b>
                </button>
              ))}
          </div>
          <strong>
            {f.label || field} · {display(current, field)}
          </strong>
          {d.conflicts.includes(field) && (
            <div className="warning">
              Reanalysis differs from the saved correction. The correction
              remains in place.
            </div>
          )}
          {!locked && (
            <label>
              New accepted value
              <input
                placeholder="Enter correction"
                value={draft}
                onChange={(e) => {
                  write(e.target.value);
                  mark(true);
                }}
              />
            </label>
          )}
          <label>
            Reason or internal note
            <textarea
              maxLength={500}
              value={reason}
              onChange={(e) => {
                note(e.target.value);
                mark(true);
              }}
            />
          </label>
          <div className="bar">
            {!locked && (
              <>
                <button
                  className="primary"
                  disabled={!text || !draft.trim()}
                  onClick={correct}
                >
                  Save changes
                </button>
                <button
                  disabled={!!draft || !!reason || d.conflicts.includes(field)}
                  onClick={() =>
                    change("Verified " + field, (a) => {
                      if (!a.checked.includes(field)) a.checked.push(field);
                    })
                  }
                >
                  Verify field
                </button>
                {d.conflicts.includes(field) && (
                  <button
                    disabled={!text || !!draft}
                    onClick={() =>
                      change(
                        "Retained correction for " + field + " · " + text,
                        (a) =>
                          (a.conflicts = a.conflicts.filter(
                            (k) => k !== field,
                          )),
                      )
                    }
                  >
                    Retain correction
                  </button>
                )}
                <button
                  disabled={!text || !!draft}
                  onClick={() =>
                    change("Rejected " + field + " · " + text, (a, x) => {
                      a.rejected = true;
                      a.verified = false;
                      a.checked = [];
                      if (i === 0 || i === 1) x.duplicate = false;
                      if (i === 4 || i === 5) x.corrected = false;
                      x.messages.unshift({
                        doc: i,
                        thread: [
                          {
                            role,
                            text:
                              "Please resubmit " +
                              title(i) +
                              ". We need a clear copy to verify " +
                              field.replaceAll("_", " ") +
                              ".",
                            time: Date.now(),
                          },
                        ],
                      });
                    })
                  }
                >
                  Reject
                </button>
                <button
                  disabled={!!reason || !!draft}
                  onClick={() =>
                    go("Messages", {
                      request: i,
                      draftText:
                        "Please clarify " +
                        field.replaceAll("_", " ") +
                        " on " +
                        title(i) +
                        ".",
                    })
                  }
                >
                  Request clarification
                </button>
                <button
                  disabled={
                    !text ||
                    !!draft ||
                    c.escalations.some((x) => x.doc === i && x.field === field)
                  }
                  onClick={() =>
                    change("Escalated " + field + " · " + text, (_, x) =>
                      x.escalations.push({
                        text,
                        doc: i,
                        field,
                        time: Date.now(),
                      }),
                    )
                  }
                >
                  Escalate
                </button>
              </>
            )}
            <button
              disabled={!text || !!draft}
              onClick={() =>
                change("Internal note on " + field, (_, x) =>
                  x.notes.unshift({
                    doc: i,
                    role,
                    time: Date.now(),
                    scope: title(i) + " / " + field,
                    text,
                  }),
                )
              }
            >
              Save internal note
            </button>
          </div>
          {!locked && (
            <div className="bar">
              <button
                className="primary"
                disabled={
                  !!draft || !!reason || !!d.conflicts.length || d.verified
                }
                onClick={() =>
                  change("Verified document", (a) => (a.verified = true))
                }
              >
                Verify document
              </button>
              <button
                disabled={!!draft || !!reason}
                onClick={() =>
                  change(
                    "Replayed saved analysis · retained human values",
                    (a) => {
                      a.conflicts = Object.keys(a.accepted).filter(
                        (k) => a.accepted[k] !== r.fields[k].value,
                      );
                      if (a.conflicts.length) a.verified = false;
                    },
                  )
                }
              >
                Reanalyze sample
              </button>
            </div>
          )}
          {d.conflicts.map((k) => (
            <button key={k} onClick={() => select(k)}>
              Review conflict · {k}
            </button>
          ))}
          {c.notes
            .filter((n) => n.doc === i)
            .map((n) => (
              <p key={n.time}>
                {roles[n.role]} · {when(n.time)} · {n.text}
              </p>
            ))}
        </section>
      </div>
      <Relations />
    </>
  );
}
function Relations() {
  const { c, edit, update, open, dirty } = useCase();
  return [
    [0, 1, "duplicate", "Exclude duplicate", "Repeated W-2"],
    [4, 5, "corrected", "Use corrected statement", "Savings replacement"],
  ].map(([a, b, key, label, heading]) => {
    if (![a, b].every((i) => c.docs[i]?.received && !c.docs[i].rejected))
      return null;
    const active = c[key];
    return (
      <section className="panel stack" key={key}>
        <h3>{heading}</h3>
        <div className="bar">
          {[a, b].map((i) => (
            <button key={i} onClick={() => open(i)}>
              {title(i)} ·{" "}
              {money(
                c.docs[i].accepted[records[i].main] ??
                  records[i].fields[records[i].main].value,
              )}
            </button>
          ))}
        </div>
        <div className="between">
          <span>
            {key === "duplicate"
              ? active
                ? "Repeat excluded."
                : "Repeat held out until reviewed."
              : active
                ? "Original superseded. Only the replacement contributes."
                : "Original included until the replacement is selected."}
          </span>
          {edit && (
            <button
              disabled={dirty}
              onClick={() =>
                update(
                  (active ? "Reopened " : label + " · ") + heading,
                  (d) => {
                    d[key] = !active;
                  },
                )
              }
            >
              {active ? "Reopen " + heading : label}
            </button>
          )}
        </div>
      </section>
    );
  });
}
export function Finance() {
  const { s, edit, open, c, update, tell, mark, dirty } = useCase(),
    [editing, set] = useState("");
  return (
    <>
      <section className="panel stack">
        <h2>Draft comparison</h2>
        <p>
          Evidence minus the independent draft. A blank draft is optional.
          Provisional totals need document review.
        </p>
        {s.lines.map((l) => (
          <article className="line" key={l.key}>
            <div className="between">
              <h3>{l.label}</h3>
              <span className={l.diff ? "warning" : "tag"}>
                {l.provisional ? "Provisional · " : ""}
                {l.diff == null
                  ? "No draft"
                  : l.diff
                    ? "Difference"
                    : "Matched"}
              </span>
            </div>
            <div className="amounts">
              {[
                ["Evidence", l.amount],
                ["Draft", l.draft],
                ["Difference", l.diff],
              ].map(([k, v]) => (
                <div key={k}>
                  <small>{k}</small>
                  <b>
                    {v > 0 && k === "Difference" ? "+" : ""}
                    {money(v)}
                  </b>
                </div>
              ))}
            </div>
            {l.entries.map((x) => (
              <div key={x.i} className="between">
                <button
                  disabled={!c.docs[x.i].received}
                  onClick={() => open(x.i)}
                >
                  {title(x.i)}
                </button>
                <span>
                  {x.why ||
                    (c.docs[x.i].verified
                      ? "Verified"
                      : "Pending verification")}{" "}
                  · {c.docs[x.i].received ? money(x.value) : "—"}
                </span>
              </div>
            ))}
            {edit && editing !== l.key && (
              <button disabled={dirty} onClick={() => set(l.key)}>
                Edit {l.label.toLowerCase()} draft
              </button>
            )}
            {edit && editing === l.key && (
              <form
                className="stack"
                onChange={() => mark(true)}
                onSubmit={(e) => {
                  e.preventDefault();
                  const { amount, reason } = e.currentTarget.elements;
                  try {
                    const value = cents(amount.value);
                    if (!reason.value.trim()) throw Error("Enter a reason");
                    if (
                      update(
                        l.label +
                          " draft · " +
                          money(l.draft) +
                          " → " +
                          money(value) +
                          " · " +
                          reason.value,
                        (d) => (d.draft[l.key] = value),
                      )
                    )
                      set("");
                  } catch (err) {
                    tell(err.message);
                  }
                }}
              >
                <label>
                  Independent draft amount
                  <input
                    name="amount"
                    required
                    inputMode="decimal"
                    defaultValue={
                      l.draft == null ? "" : (l.draft / 100).toFixed(2)
                    }
                  />
                </label>
                <label>
                  Reason for draft change
                  <input name="reason" required maxLength={350} />
                </label>
                <div className="bar">
                  <button className="primary">Save draft</button>
                  <button
                    type="button"
                    onClick={() => {
                      mark(false);
                      set("");
                    }}
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}
          </article>
        ))}
      </section>
      <Relations />
    </>
  );
}
export function Copilot() {
  const { c, doc, open, edit, go } = useCase(),
    [q, set] = useState(""),
    [result, reply] = useState(null);
  const ask = (x) => {
    set(x);
    reply(answer(c, x, doc));
  };
  return (
    <section className="panel stack assistant">
      <div className="between">
        <h2>Green Ledger Copilot</h2>
        <small>Rule-based sandbox · No live AI</small>
      </div>
      <div className="bar">
        {[
          "Explain interest difference",
          "Show wages",
          "Check duplicate",
          "What is missing?",
          ...(edit ? ["Draft clarification"] : []),
        ].map((x) => (
          <button key={x} onClick={() => ask(x)}>
            {x}
          </button>
        ))}
      </div>
      <form
        className="bar"
        onSubmit={(e) => {
          e.preventDefault();
          ask(q);
        }}
      >
        <input
          aria-label="Ask Copilot"
          placeholder="Ask about this return"
          value={q}
          required
          onChange={(e) => set(e.target.value)}
        />
        <button>Ask</button>
      </form>
      {result && (
        <>
          <p>{result.text}</p>
          <div className="bar">
            {result.ids?.map((i) => (
              <button key={i} onClick={() => open(i)}>
                {title(i)} ↗
              </button>
            ))}
            {edit && result.draft && (
              <button
                onClick={() =>
                  go("Messages", { request: doc, draftText: result.draft })
                }
              >
                Review message draft
              </button>
            )}
          </div>
        </>
      )}
    </section>
  );
}
