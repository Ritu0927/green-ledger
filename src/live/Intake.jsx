import React, { useEffect, useState } from "react";
import {
  clientSurveySections as sections,
  getVisibleQuestions,
} from "../data/clientSurveySchema";
import { Button, useWork, useMutation, Problem } from "./state";

export function Intake() {
  const { v, client, root, refresh } = useWork();
  const manual = useMutation(refresh);
  const [edit, setEdit] = useState(!v.survey.submitted);
  return (
    <>
      <section className="panel stack">
        <div className="between">
          <h2>Guided intake</h2>
          {client && v.survey.submitted && (
            <Button secondary onClick={() => setEdit(!edit)}>
              {edit ? "View summary" : "Revise answers"}
            </Button>
          )}
        </div>
        {client && edit ? (
          <Questions
            initial={v.survey}
            root={root}
            complete={() => {
              refresh();
              setEdit(false);
            }}
          />
        ) : (
          <>
            <p className="muted">
              {v.survey.submitted ? "Submitted" : "In progress"} · revision{" "}
              {v.survey.revision || 0}
            </p>
            <details>
              <summary>Review responses</summary>
              {sections
                .flatMap((s) => getVisibleQuestions(s, v.survey.answers || {}))
                .map((q) => (
                  <p className="row" key={q.id}>
                    {q.label} <b>{v.survey.answers?.[q.id] || "—"}</b>
                  </p>
                ))}
            </details>
          </>
        )}
      </section>
      <section className="panel stack" id="checklist">
        <div className="between">
          <h2>Document checklist</h2>
          <span>Tax year {v.year}</span>
        </div>
        <p className="muted">
          Expected sources remain on file when answers change. Only W-2 and
          1099-INT statements support automated review.
        </p>
        {!v.items.length && <p>No requested documents yet.</p>}
        {v.items.map((item, i) => (
          <div className="row between" key={i}>
            <div>
              <b>{item.label}</b>
              <p className="muted">
                {item.form && item.form + " · "}
                {item.reason}
              </p>
            </div>
            <span className={item.fulfilled ? "ok" : "warn"}>
              {item.fulfilled
                ? "Received"
                : item.form
                  ? "Outstanding"
                  : "Discuss with preparer"}
            </span>
            {!client &&
              item.documents.map((doc) => (
                <a
                  key={doc}
                  href={
                    "/documents?eng=" +
                    v.documents.find((x) => x.id === doc).eng +
                    "&doc=" +
                    doc
                  }
                >
                  Open statement →
                </a>
              ))}
            {!client && !item.form && !item.fulfilled && v.survey.submitted && (
              <form
                className="bar"
                onSubmit={(e) => {
                  e.preventDefault();
                  manual.save(root + "/checklist-confirmations", {
                    revision: v.survey.revision,
                    label: item.label,
                    reason: e.currentTarget.elements.reason.value,
                  });
                }}
              >
                <input
                  name="reason"
                  required
                  minLength={3}
                  aria-label="Review basis"
                  placeholder="Review basis"
                />
                <Button disabled={manual.busy} type="submit">
                  Confirm reviewed
                </Button>
              </form>
            )}
          </div>
        ))}
        {manual.error && <Problem error={manual.error} retry={refresh} />}
        {!!v.survey.removed?.length && (
          <p>
            Removed from survey suggestions after revision ·{" "}
            {v.survey.removed.join(", ")}
          </p>
        )}
      </section>
    </>
  );
}
function Questions({ initial, root, complete }) {
  const { refresh, v } = useWork();
  const m = useMutation();
  return <IntakeForm {...{initial, root, complete, refresh, v, m}} />;
}

export function IntakeForm({initial, root, complete, refresh, v, m, onDirty}) {
  const [answers, setAnswers] = useState(initial.answers || {}),
    [section, go] = useState(initial.section || 0),
    [revision, setRevision] = useState(initial.revision || 0),
    [dirty, mark] = useState(false);
  useEffect(() => { onDirty?.(dirty); }, [dirty, onDirty]);
  const current = sections[section],
    visible = sections.flatMap((s) => getVisibleQuestions(s, answers)),
    answered = visible.filter((q) => answers[q.id]).length;
  async function save(next, submitted = false) {
    const saved = await m.save(
      root + "/survey",
      { answers, section: next, revision, submitted },
      "PUT",
    );
    if (saved) {
      mark(false);
      setRevision(saved.revision);
      go(next);
      if (submitted) complete();
      else refresh();
    }
  }
  useEffect(() => {
    if (!dirty || m.busy || m.error) return;
    const t = setTimeout(() => save(section), 1200);
    return () => clearTimeout(t);
  }, [answers, dirty, m.busy, m.error, section]);
  return (
    <>
      <div className="between">
        <span>
          {answered} of {visible.length} applicable answers
        </span>
        <small role="status">
          {m.busy
            ? "Saving…"
            : dirty
              ? "Unsaved changes"
              : revision
                ? "Saved · revision " + revision
                : "New intake"}
        </small>
      </div>
      <progress value={answered} max={visible.length} />
      <h3>
        {section + 1}. {current.title}
      </h3>
      <p className="muted">{current.description}</p>
      {getVisibleQuestions(current, answers).map((q) => (
        <label className="between question" key={q.id}>
          {q.label}
          <select
            disabled={m.busy}
            aria-label={q.label}
            name={q.id}
            value={answers[q.id] || ""}
            onChange={(e) => {
              setAnswers({ ...answers, [q.id]: e.target.value });
              mark(true);
            }}
          >
            <option value="" disabled>
              Choose
            </option>
            {(q.options || ["yes", "no"]).map((x) => (
              <option key={x} value={x}>
                {x === "yes" ? "Yes" : x === "no" ? "No" : x}
              </option>
            ))}
          </select>
        </label>
      ))}
      {m.error && (
        <>
          <Problem error={m.error} />
          <Button
            secondary
            onClick={() => {
              setAnswers(v.survey.answers || {});
              setRevision(v.survey.revision || 0);
              mark(false);
            }}
          >
            Load refreshed answers
          </Button>
        </>
      )}
      <div className="bar">
        <Button
          secondary
          disabled={!section || m.busy}
          onClick={() => save(section - 1)}
        >
          Back
        </Button>
        <Button secondary disabled={m.busy} onClick={() => save(section)}>
          Save progress
        </Button>
        {section < sections.length - 1 ? (
          <Button disabled={m.busy} onClick={() => save(section + 1)}>
            Next section
          </Button>
        ) : (
          <Button
            disabled={m.busy || answered !== visible.length}
            onClick={() => save(section, true)}
          >
            Submit intake
          </Button>
        )}
      </div>
    </>
  );
}
