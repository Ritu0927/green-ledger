import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Button, useRead, useWork, when } from "./state";
import { api, money, lines } from "./api";
import "./copilot.css";

export function Freshness() {
  const { root, refresh, v, version } = useWork();
  const [stale, setStale] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let snapshot;
    setStale(false);
    async function check() {
      if (document.hidden) return;
      try {
        const r = await api(root + "/pulse", { signal: controller.signal });
        if (
          (snapshot != null && snapshot !== r.snapshot) ||
          r.revision !== v.revision
        )
          setStale(true);
        snapshot = r.snapshot;
      } catch (e) {
        if ([403, 404].includes(e.status)) refresh();
      }
    }
    check();
    const timer = setInterval(check, 15000);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [root, version, v.revision, refresh]);
  return stale ? (
    <aside className="notice bar" role="status">
      New activity is available. Save any edits before refreshing.
      <Button secondary onClick={refresh}>
        Refresh engagement
      </Button>
    </aside>
  ) : null;
}

function Reply({ turn, confirm, busy }) {
  const { id } = useWork(),
    a = turn.answer;
  return (
    <article className="cp-answer">
      <div className="between">
        <strong>{turn.question}</strong>
        <small>{when(turn.created)}</small>
      </div>
      <h3>{a.title}</h3>
      {a.abstained && (a.sources.length > 0 || a.totals.length > 0) && (
        <p className="warn">
          Check the supporting records before relying on this answer.
        </p>
      )}
      {a.totals.map((x) => (
        <div key={x.line} className="cp-total">
          <Link to={"/return-workspace?eng=" + id + "&line=" + x.line}>
            {lines[x.line]}
            <small>{x.status.replaceAll("_", " ")}</small>
          </Link>
          <span>
            <small>Evidence</small>
            {money(x.evidence)}
          </span>
          <span>
            <small>Draft</small>
            {money(x.draft)}
          </span>
          <span>
            <small>Difference</small>
            {x.difference > 0 ? "+" : ""}
            {money(x.difference)}
          </span>
        </div>
      ))}
      {a.facts.map((x, i) => (
        <p key={i}>{x}</p>
      ))}
      {!!a.sources.length && (
        <div className="cp-sources" aria-label="Source statements">
          {a.sources.map((x) => (
            <Link
              key={x.observation + ":" + x.decision}
              to={
                "/documents?eng=" +
                id +
                "&doc=" +
                x.document +
                "&obs=" +
                x.observation +
                "&snapshot=1"
              }
            >
              <span>
                {x.label}
                <small>
                  {x.field.replaceAll("_", " ")} · {x.state}
                </small>
              </span>
              <span>
                {typeof x.value === "number" && x.field !== "tax_year"
                  ? money(x.value)
                  : (x.value ?? "Missing")}
                <small>Page {x.page ?? "—"} ↗</small>
              </span>
            </Link>
          ))}
        </div>
      )}
      {a.proposal && (
        <div className="notice stack">
          <p>{a.proposal}</p>
          {turn.sent ? (
            "Request sent"
          ) : (
            <Button disabled={busy} onClick={() => confirm(turn)}>
              Confirm and send to client
            </Button>
          )}
        </div>
      )}
      <p className="cp-next">{a.next_step}</p>
      <details>
        <summary>Evidence trail</summary>
        {a.tools.join(" → ") || "No evidence retrieved"} · {a.model} · Saved
        snapshot {turn.snapshot}
      </details>
    </article>
  );
}
function Conversation() {
  const { root } = useWork(),
    path = root + "/copilot";
  const { data, error } = useRead(path);
  const [turns, setTurns] = useState([]),
    [thread, setThread] = useState(""),
    [q, setQ] = useState(""),
    [busy, setBusy] = useState(false),
    [problem, setProblem] = useState("");
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);
  const history = [...turns, ...(data || [])].filter(
    (t, i, arr) => arr.findIndex((x) => x.id === t.id) === i,
  );
  const current = history.filter((t) => t.thread === thread);
  const suggestions = current.length
    ? ["Show me the original", "Who reviewed it?", "Explain that more simply"]
    : [
        "Compare interest with the draft",
        "Which employers contributed wages?",
        "What blocks approval?",
        "Which documents are missing?",
      ];
  async function ask(question, turn) {
    if (request.current) return;
    request.current = new AbortController();
    setBusy(true);
    setProblem("");
    try {
      const res = await api(
        turn ? path + "/" + turn.id + "/confirm" : path + "/v2",
        {
          method: "POST",
          body: turn ? undefined : { question, thread: thread || null },
          signal: request.current.signal,
        },
      );
      if (turn) setTurns((old) => [{ ...turn, sent: res.sent }, ...old]);
      else {
        setThread(res.thread);
        setTurns((old) => [res, ...old]);
        setQ("");
      }
    } catch (e) {
      setProblem(
        e.status === 503
          ? "Local inference unavailable. Check Ollama and retry."
          : e.message,
      );
    } finally {
      setBusy(false);
      request.current = null;
    }
  }
  return (
    <div className="stack">
      <div className="bar">
        <select
          disabled={busy}
          aria-label="Conversation history"
          value={thread}
          onChange={(e) => {
            setThread(e.target.value);
            setQ("");
            setProblem("");
          }}
        >
          <option value="">Conversation history</option>
          {history
            .filter(
              (x, i) => history.findIndex((y) => x.thread === y.thread) === i,
            )
            .map((x) => (
              <option key={x.thread} value={x.thread}>
                {x.question.slice(0, 58)} · {when(x.created)}
              </option>
            ))}
        </select>
        <Button
          secondary
          disabled={busy}
          onClick={() => {
            setThread("");
            setQ("");
            setProblem("");
          }}
        >
          New conversation
        </Button>
      </div>
      <form
        className="bar"
        onSubmit={(e) => {
          e.preventDefault();
          ask(q.trim());
        }}
      >
        <input
          autoComplete="off"
          aria-label="Ask Copilot"
          required
          minLength={3}
          maxLength={500}
          disabled={busy}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ask about a discrepancy, statement or review…"
        />
        <Button type="submit" disabled={busy || q.trim().length < 3}>
          Ask
        </Button>
      </form>
      <div className="bar">
        {suggestions.map((x) => (
          <button
            className="cp-prompt"
            key={x}
            disabled={busy}
            onClick={() => ask(x)}
          >
            {x}
          </button>
        ))}
      </div>
      {busy && <p role="status">Checking authorized records…</p>}
      {(problem || error) && <p role="alert">{problem || error.message}</p>}
      {current.map((t) => (
        <Reply
          key={t.id}
          turn={t}
          busy={busy}
          confirm={(item) => ask("", item)}
        />
      ))}
    </div>
  );
}
export function Copilot({ name }) {
  const [open, setOpen] = useState(false);
  const { v } = useWork();
  return (
    <section className="panel stack copilot" data-open={open}>
      <div className="between">
        <div>
          <h2>Ledger Copilot</h2>
          <small>
            {name} · {v.year} · Local AI · Check cited sources
          </small>
        </div>
        <Button
          aria-expanded={open}
          secondary={open}
          onClick={() => setOpen(!open)}
        >
          {open ? "Close Copilot" : "Open Copilot"}
        </Button>
      </div>
      {open && <Conversation />}
    </section>
  );
}
