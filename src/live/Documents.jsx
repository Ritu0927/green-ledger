import { StaffNote } from "./StaffNote";
import React, { useState, useEffect, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, pending, money, cents, actor } from "./api";
import { Button, useWork, useRead, useMutation, Problem, when } from "./state";

export function status(d) {
  if (!d.job) return "Uploaded";
  if (d.job.error === "Unsupported" && d.job.state === "FAILED")
    return "Unsupported";
  if (d.job.state === "COMPLETED")
    return d.state && d.state !== "active"
      ? d.state
      : d.corrected
        ? "Corrected"
        : "Completed";
  return d.job.state.replaceAll("_", " ");
}
function Upload() {
  const { root, refresh } = useWork();
  const [files, set] = useState([]),
    [busy, setBusy] = useState(false),
    lock = useRef(false);
  function select(input) {
    if (!lock.current)
      set(
        Array.from(input, (f) => ({
          f,
          key: crypto.randomUUID(),
          state:
            f.size > 12 * 1024 ** 2
              ? "Over 12 MiB"
              : f.type !== "application/pdf"
                ? "PDF required"
                : "Ready",
        })),
      );
  }
  async function send() {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    for (const item of files.filter((x) => x.state === "Ready" || x.retry)) {
      const update = (patch) =>
        set((rows) =>
          rows.map((x) => (x.key === item.key ? { ...x, ...patch } : x)),
        );
      try {
        update({ state: "Uploading…" });
        const form = new FormData();
        form.append("file", item.f);
        const d = await api(root + "/documents", {
          method: "POST",
          body: form,
          key: item.key,
        });
        update({ state: "Uploaded · requesting analysis" });
        await api("/documents/" + d.id + "/analyze", {
          method: "POST",
          key: item.key + "-analysis",
        });
        update({ state: "Submitted", retry: false });
      } catch (e) {
        update({ state: e.message, retry: !e.status || e.status >= 500 });
      }
    }
    lock.current = false;
    setBusy(false);
    refresh();
  }
  return (
    <section className="panel stack">
      <h2>Submit statements</h2>
      <label
        className="drop"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          select(e.dataTransfer.files);
        }}
      >
        Drop synthetic PDFs here or choose files
        <input
          type="file"
          multiple
          accept="application/pdf"
          disabled={busy}
          onChange={(e) => {
            select(e.target.files);
            e.target.value = "";
          }}
        />
        <small>
          12 MiB and 12 pages per file · Never submit real taxpayer information
        </small>
      </label>
      {!!files.length && (
        <>
          <div role="status">
            {files.map((x) => (
              <div className="between" key={x.key}>
                {x.f.name}
                <span>{x.state}</span>
              </div>
            ))}
          </div>
          <Button
            disabled={
              busy || !files.some((x) => x.state === "Ready" || x.retry)
            }
            onClick={send}
          >
            Upload and analyze
          </Button>
        </>
      )}
    </section>
  );
}
export function Documents() {
  const { v, user, client, id, refresh, tasks } = useWork();
  const [params, setParams] = useSearchParams(),
    selected = params.get("doc");
  const d = v.documents.find((x) => x.id === selected);
  const m = useMutation(refresh);
  const choose = (x) => setParams({ eng: id, doc: x.id });
  return (
    <>
      {!d && user.role !== "reviewer" && <Upload />}
      {m.error && <Problem error={m.error} retry={refresh} />}
      {selected && !d && (
        <p role="alert">Document unavailable in this engagement.</p>
      )}
      {!d ? (
        <section className="panel stack">
          <div className="between">
            <h2>Statements ({v.documents.length})</h2>
            <Button secondary onClick={refresh}>
              Check status
            </Button>
          </div>
          {!v.documents.length && (
            <p>No statements uploaded. Submitted PDFs will appear here.</p>
          )}
          {v.documents.map((x, i) => (
            <div className="row between statement" key={x.id}>
              <div>
                <b>{x.issuer || x.name}</b>
                <p className="muted">
                  Submission {i + 1} · {x.form || "PDF"} · {x.pages}{" "}
                  {x.pages === 1 ? "page" : "pages"}
                </p>
              </div>
              <span className={x.state === "active" ? "ok" : "warn"}>
                {status(x)}
              </span>
              {tasks.some(
                (t) => t.detail.evidence.includes(x.id) && t.rule !== "X08",
              ) && <small>Review required</small>}
              <Button secondary onClick={() => choose(x)}>
                {client ? "Preview" : "Inspect"}
              </Button>
            </div>
          ))}
        </section>
      ) : (
        <>
          <div className="between">
            <Button secondary onClick={() => setParams({ eng: id })}>
              All documents
            </Button>
            <select
              aria-label="Document version"
              value={d.id}
              onChange={(e) => setParams({ eng: id, doc: e.target.value })}
            >
              {v.documents.map((x, i) => (
                <option key={x.id} value={x.id}>
                  {i + 1} · {x.issuer || x.name} · {status(x)}
                </option>
              ))}
            </select>
            {!pending(d.job) && (!client || !d.job) && (
              <Button
                disabled={m.busy}
                onClick={() => m.save("/documents/" + d.id + "/analyze")}
              >
                {d.job ? "Reanalyze" : "Analyze"}
              </Button>
            )}
            {d.job?.state === "FAILED" && !client && d.job.attempts < 3 && (
              <Button
                disabled={m.busy}
                onClick={() => m.save("/jobs/" + d.job.id + "/retry")}
              >
                Retry job
              </Button>
            )}
          </div>
          {d.job?.state === "FAILED" && (
            <p className="problem">
              {status(d)} · {d.job.attempts} attempts.{" "}
              {d.job.attempts >= 3
                ? "Retry limit reached. Review the source before starting again."
                : "Check the PDF and processing service."}
            </p>
          )}
          {d.parent && (
            <div className="notice">
              This submission is {d.state} and excluded.{" "}
              <Link to={"?eng=" + id + "&doc=" + d.parent}>
                Open selected version →
              </Link>
            </div>
          )}
          <Review
            key={d.id + params.get("obs")}
            d={d}
            target={params.get("obs")}
          />
        </>
      )}
    </>
  );
}
export function boxStyle(box, width, height) {
  const [x, y, u, v] = box;
  return {
    left: (x * 100) / width + "%",
    top: (y * 100) / height + "%",
    width: ((u - x) * 100) / width + "%",
    height: ((v - y) * 100) / height + "%",
  };
}
function Preview({ d, fields, current, pick }) {
  const [page, show] = useState(1),
    [zoom, scale] = useState(100),
    [url, set] = useState(null),
    [size, measure] = useState(),
    [error, fail] = useState();
  const path = "/documents/" + d.id;
  const { refresh, version } = useWork();
  useEffect(() => {
    if (current?.page_number) show(current.page_number);
  }, [current?.observation_id]);
  useEffect(() => {
    const c = new AbortController();
    let object;
    set(null);
    measure(null);
    fail(null);
    api(path + "/preview?page=" + page, { signal: c.signal, binary: true })
      .then((blob) => {
        if (!c.signal.aborted) {
          object = URL.createObjectURL(blob);
          set(object);
        }
      })
      .catch((e) => {
        if (!c.signal.aborted) fail(e);
      });
    return () => {
      c.abort();
      if (object) URL.revokeObjectURL(object);
    };
  }, [page, path, version]);
  async function download() {
    try {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        await api(path + "/download", { binary: true }),
      );
      a.download = d.name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (e) {
      fail(e);
    }
  }
  return (
    <section className="panel stack preview">
      <div className="bar">
        <Button secondary disabled={page === 1} onClick={() => show(page - 1)}>
          Previous
        </Button>
        {page} / {d.pages}
        <Button
          secondary
          disabled={page >= d.pages}
          onClick={() => show(page + 1)}
        >
          Next
        </Button>
        <Button secondary onClick={() => scale(100)}>
          Fit
        </Button>
        <Button
          secondary
          disabled={zoom >= 250}
          onClick={() => scale(zoom + 25)}
        >
          Zoom +
        </Button>
        <Button secondary onClick={download}>
          Download
        </Button>
      </div>
      {error && <Problem error={error} retry={refresh} />}
      <div className="paper">
        <div style={{ position: "relative", width: zoom + "%" }}>
          {url && (
            <img
              alt="Private statement preview"
              src={url}
              onLoad={(e) =>
                measure([
                  e.target.naturalWidth / 1.5,
                  e.target.naturalHeight / 1.5,
                ])
              }
            />
          )}
          {size &&
            fields
              .filter((o) => o.bounding_box && o.page_number === page)
              .map((o) => (
                <button
                  className={"region " + (current === o ? "selected" : "")}
                  aria-label={
                    "Locate " +
                    o.canonical_field_name +
                    " " +
                    (o.occurrence + 1)
                  }
                  key={o.observation_id}
                  style={boxStyle(o.bounding_box, ...size)}
                  onClick={() => pick(o, true)}
                />
              ))}
        </div>
      </div>
    </section>
  );
}
const pretty = (o) =>
  o.canonical_field_name.replaceAll("_", " ") +
  (o.occurrence ? " " + (o.occurrence + 1) : "");
const display = (o, value) =>
  value == null
    ? "Missing"
    : o.data_type === "cents"
      ? money(value)
      : String(value);
function Relationship({ d, revision }) {
  const { v, refresh, user } = useWork(),
    m = useMutation(refresh);
  if (user.role !== "reviewer" || !d.state?.includes("conflict")) return null;
  return (
    <details className="panel">
      <summary>Review document relationship</summary>
      <form
        className="bar"
        onSubmit={(e) => {
          e.preventDefault();
          m.save("/documents/" + d.id + "/relationships", {
            revision,
            ...Object.fromEntries(new FormData(e.currentTarget)),
          });
        }}
      >
        <select name="target" aria-label="Related statement">
          {v.documents
            .filter((x) => x.form === d.form && x.id !== d.id)
            .map((x) => (
              <option value={x.id} key={x.id}>
                {x.name} · {x.issuer}
              </option>
            ))}
        </select>
        <select name="kind" aria-label="Relationship">
          {["independent", "duplicate", "alternative", "supersedes"].map(
            (k) => (
              <option key={k}>{k}</option>
            ),
          )}
        </select>
        <input
          name="reason"
          placeholder="Basis for decision"
          required
          minLength={3}
        />
        <Button type="submit" disabled={m.busy}>
          Record relationship
        </Button>
      </form>
      {m.error && <Problem error={m.error} retry={refresh} />}
    </details>
  );
}
function Review({ d, target }) {
  const [query] = useSearchParams();
  const { client, refresh, version } = useWork();
  const { data, error } = useRead(
    client ? null : "/documents/" + d.id + "/review",
    version + ":" + d.job?.state,
  );
  const [run, setRun] = useState(""),
    [field, select] = useState(target);
  if (error) return <Problem error={error} retry={refresh} />;
  if (!client && !data) return <p>Loading source evidence…</p>;
  const active =
    data?.runs.find((r) => r.id === run) ||
    (query.get("snapshot") === "1" &&
      data?.runs.find((r) =>
        r.fields.some((o) => o.observation_id === target),
      )) ||
    data?.runs[0];

  const prior = data?.runs
    .flatMap((r) => r.fields)
    .find((o) => o.observation_id === field);
  const fields = active?.fields || [],
    current =
      fields.find((o) => o.observation_id === field) ||
      fields.find((o) => o.canonical_field_name === query.get("field")) ||
      fields.find((o) => o.conflict) ||
      fields.find(
        (o) =>
          o.canonical_field_name === prior?.canonical_field_name &&
          o.occurrence === prior?.occurrence,
      ) ||
      fields.find((o) =>
        ["wages", "interest"].includes(o.canonical_field_name),
      ) ||
      fields[0];
  function pick(o, focus) {
    select(o.observation_id);
    if (focus) document.getElementById("field-" + o.observation_id)?.focus();
  }
  return (
    <>
      {data && <Relationship d={d} revision={data.revision} />}
      <div className="between">
        <h2>
          {d.form} · {d.issuer || d.name}
        </h2>
        <b>{status(d)}</b>
        {!client && <StaffNote key={d.id} target={{ document: d.id }} />}
      </div>
      <div className={client ? "" : "split"}>
        <Preview {...{ d, fields, current, pick }} />
        {active && (
          <section className="panel stack readings">
            <div className="between">
              <h3>Source evidence</h3>
              <select
                aria-label="Processing history"
                value={active.id}
                onChange={(e) => {
                  setRun(e.target.value);
                  select(null);
                }}
              >
                {data.runs.map((r, i) => (
                  <option key={r.id} value={r.id}>
                    {i ? "Earlier" : "Latest"} · {when(r.created)}
                  </option>
                ))}
              </select>
            </div>
            <p className="muted">
              {active.route.join(" → ")} · {active.duration} ms
            </p>
            {data.changes && (
              <details open>
                <summary>Changes in replacement</summary>
                {Object.entries(data.changes).map(([k, v]) => (
                  <p key={k}>
                    {k} ·{" "}
                    {v
                      .map((value) =>
                        fields.find((o) => o.canonical_field_name === k)
                          ?.data_type === "cents"
                          ? money(value)
                          : value,
                      )
                      .join(" → ")}
                  </p>
                ))}
              </details>
            )}
            {current && (
              <Decision
                onSave={() => select(current.observation_id)}
                key={current.observation_id + data.revision}
                o={current}
                data={data}
                historical={active !== data.runs[0]}
              />
            )}
            <div className="field-list">
              {fields.map((o) => (
                <button
                  key={o.observation_id}
                  id={"field-" + o.observation_id}
                  className={"field " + (o === current ? "picked" : "")}
                  onClick={() => pick(o, false)}
                >
                  <span>{pretty(o)}</span>
                  <b>{display(o, o.normalized_value)}</b>
                  <small>
                    {o.conflict
                      ? "Conflict"
                      : o.accepted
                        ? "Accepted"
                        : o.action?.payload.action ||
                          (o.normalized_value == null
                            ? o.extraction_status
                            : [
                                "Extracted",
                                "Information",
                                "Review",
                                "Blocking",
                              ][o.priority])}
                  </small>
                </button>
              ))}
            </div>
          </section>
        )}
      </div>
    </>
  );
}
function Decision({ o, data, historical, onSave }) {
  const { user, refresh } = useWork(),
    m = useMutation(refresh);
  const [action, choose] = useState(o.conflict ? "retain" : "verify"),
    [error, setError] = useState("");
  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      const raw = form.get("value");
      const accepted =
        action === "correct"
          ? o.data_type === "cents"
            ? cents(raw)
            : o.data_type === "year"
              ? Number(raw)
              : raw
          : action === "verify"
            ? o.normalized_value
            : action === "retain"
              ? o.accepted.payload.accepted
              : null;
      if (
        await m.save("/observations/" + o.observation_id + "/decisions", {
          action,
          accepted,
          reason: form.get("reason"),
          revision: data.revision,
        })
      )
        onSave();
    } catch (e) {
      setError(e.message);
    }
  }
  return (
    <div className="notice stack">
      <div className="between">
        <b>{pretty(o)}</b>
        <StaffNote key={o.observation_id} target={{ observation: o.observation_id }} />
        <span>
          {o.detected_label} · {o.extraction_method}
        </span>
      </div>
      <p>
        Machine · {o.raw_value || "—"} → {display(o, o.normalized_value)}
      </p>
      <p>
        Accepted ·{" "}
        {o.accepted
          ? display(o, o.accepted.payload.accepted) +
            " by " +
            actor(o.accepted.actor)
          : "Awaiting professional review"}
      </p>
      {o.conflict && (
        <b className="problem">
          X20 · New reading conflicts with prior acceptance
        </b>
      )}
      {o.review_reason && <p>{o.review_reason}</p>}
      <details>
        <summary>Reading details and decisions</summary>
        <p>
          {o.extraction_status} ·{" "}
          {o.bounding_box ? "Page " + o.page_number : "No source region"} ·
          heuristic score {o.candidate_score}
        </p>
        {o.alternative_candidates.map((x, i) => (
          <p key={i}>
            Alternative · {x.raw} ({x.relation})
          </p>
        ))}
        {data.decisions
          .filter(
            (e) =>
              e.payload.field ===
              o.canonical_field_name + (o.occurrence ? "#" + o.occurrence : ""),
          )
          .map((e) => (
            <p className="row" key={e.id}>
              {actor(e.actor)} · {when(e.timestamp)} · {e.payload.action} ·{" "}
              {display(o, e.payload.accepted)} · {e.reason}
            </p>
          ))}
      </details>
      {historical ? (
        <p>Historical reading · select the latest run to review.</p>
      ) : o.conflict && user.role !== "reviewer" ? (
        <p>Reviewer decision required</p>
      ) : (
        <form onSubmit={submit} className="bar">
          <select
            aria-label="Decision"
            value={action}
            onChange={(e) => choose(e.target.value)}
          >
            {[
              "verify",
              "correct",
              "reject",
              "request",
              "escalate",
              "reopen",
              ...(o.conflict ? ["retain"] : []),
            ].map((a) => (
              <option value={a} key={a}>
                {a === "retain"
                  ? "Retain prior acceptance"
                  : a === "request"
                    ? "Request information"
                    : a}
              </option>
            ))}
          </select>
          {action === "correct" && (
            <input
              required
              aria-label="Correction"
              placeholder="Corrected value"
              name="value"
            />
          )}
          <input
            name="reason"
            aria-label="Decision reason"
            placeholder="Reason for decision"
            required
            minLength={3}
            maxLength={500}
          />
          <Button
            type="submit"
            disabled={
              m.busy || (action === "verify" && o.normalized_value == null)
            }
          >
            Save decision
          </Button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      {m.error && <Problem error={m.error} retry={refresh} />}
    </div>
  );
}
