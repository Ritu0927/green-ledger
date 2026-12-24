import { Copilot, Freshness } from "./Copilot";
import React, { useState, useEffect } from "react";
import {
  Link,
  Navigate,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import {
  getDefaultRouteForRole,
  getRoleConfig,
  getNavigationForRole,
  canAccessRoute,
} from "../utils/permissions";
import { Navigation } from "../components/Navigation";
import { SummaryCard } from "../components/SummaryCard";
import { api, session, pending } from "./api";
import { Context, useRead, Problem, Button, useMutation } from "./state";
import { Intake } from "./Intake";
import { Documents } from "./Documents";
import { Returns, Queue, Timeline, Inbox, Stage } from "./Workflow";
import "./live.css";

function Login({ enter, message }) {
  const [error, setError] = useState(message),
    [busy, setBusy] = useState(false);
  return (
    <div className="signed-out-shell">
      <section className="panel signed-out-panel login-panel">
        <div className="brand-mark">G</div>
        <p className="eyebrow">Financial document review</p>
        <h1>Green Ledger</h1>
        <p className="muted">Sign in to your workspace.</p>
        <form
          className="login-form"
          onSubmit={async (e) => {
            e.preventDefault();
            if (busy) return;
            setBusy(true);
            try {
              enter(
                await api("/auth/login", {
                  method: "POST",
                  body: Object.fromEntries(new FormData(e.currentTarget)),
                }),
              );
            } catch (e) {
              setError(e.message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <label className="form-field">
            Email
            <input name="email" autoComplete="username" type="email" required />
          </label>
          <label className="form-field">
            Password
            <input
              name="password"
              autoComplete="current-password"
              type="password"
              required
            />
          </label>
          {error && (
            <p role="alert" className="form-error">
              {error}
            </p>
          )}
          <Button type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </form>
        <p className="muted">Local development · Synthetic documents only</p>
      </section>
    </div>
  );
}
export default function App() {
  const [user, setUser] = useState(),
    [error, setError] = useState(),
    [attempt, setAttempt] = useState(0),
    [message, setMessage] = useState("");
  const { pathname } = useLocation();
  function enter(u) {
    session(u?.csrf);
    setUser(u);
  }
  useEffect(() => {
    const c = new AbortController();
    const expire = () => {
      enter(null);
      setMessage("Session ended. Sign in again.");
    };
    window.addEventListener("session-ended", expire);
    api("/auth/me", { signal: c.signal })
      .then((u) => {
        if (!c.signal.aborted) enter(u);
      })
      .catch((e) => {
        if (!c.signal.aborted) {
          if (e.status === 401) enter(null);
          else setError(e);
        }
      });
    return () => {
      c.abort();
      window.removeEventListener("session-ended", expire);
    };
  }, [attempt]);
  useEffect(() => {
    if (!user) return;
    const validate = async () => {
      try {
        const me = await api("/auth/me");
        if (me.csrf !== user.csrf) enter(null);
      } catch (e) {
        if (e.status === 401) enter(null);
      }
    };
    const timer = setInterval(validate, 60000);
    window.addEventListener("focus", validate);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", validate);
    };
  }, [user]);
  if (error)
    return (
      <Problem
        error={error}
        retry={() => {
          setError(null);
          setAttempt((x) => x + 1);
        }}
      />
    );
  if (user === undefined) return <p role="status">Restoring session…</p>;
  if (!user)
    return pathname === "/login" ? (
      <Login enter={enter} message={message} />
    ) : (
      <Navigate to="/login" replace />
    );
  const home = getDefaultRouteForRole(user.role);
  const alias = {
    "/": home,
    "/login": home,
    "/client-home": "/client-workspace",
    "/cpa-dashboard": "/dashboard",
    "/collaboration": "/client-workspace",
  }[pathname];
  if (alias) return <Navigate to={alias} replace />;
  return (
    <Shell
      key={user.id}
      user={user}
      logout={async () => {
        try {
          await api("/auth/logout", { method: "POST" });
          enter(null);
          setMessage("");
        } catch (e) {
          enter(null);
          setError(e);
        }
      }}
    />
  );
}
function Shell({ user, logout }) {
  const { pathname } = useLocation(),
    nav = useNavigate(),
    [params] = useSearchParams();
  const role = user.role,
    admin = role === "admin",
    config = getRoleConfig(role);
  const [version, tick] = useState(0),
    refresh = React.useCallback(() => tick((x) => x + 1), []),
    [directory, reset] = useState(0);
  const engagements = useRead(admin ? null : "/engagements", directory, true),
    clients = useRead(admin ? null : "/clients", directory, true);
  const rows = engagements.data?.map((e) => ({
    ...e,
    name: clients.data?.find((c) => c.id === e.client)?.name,
  }));
  const id = params.get("eng") || rows?.[0]?.id;
  const chosen = rows?.find((x) => x.id === id);
  const error = engagements.error || clients.error;
  const query = id ? "?eng=" + encodeURIComponent(id) : "";
  return (
    <div className="app-shell live">
      <Navigation
        navItems={getNavigationForRole(role)}
        currentUser={{ roleLabel: config.label }}
        query={query}
      />
      <div className="app-main">
        <header className="topbar">
          <div className="bar">
            {chosen && (
              <label>
                Engagement{" "}
                <select
                  aria-label="Engagement"
                  value={id}
                  onChange={(e) => nav(pathname + "?eng=" + e.target.value)}
                >
                  {rows.map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.name} · {e.year}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <span className="eyebrow">Live · Synthetic only</span>
          </div>
          <div className="bar">
            {config.label}
            <Button secondary onClick={logout}>
              Sign out
            </Button>
          </div>
        </header>
        <main className="page-shell">
          {!canAccessRoute(role, pathname) ? (
            <section className="panel">
              Access denied.{" "}
              <Link to={getDefaultRouteForRole(role)}>Return to workspace</Link>
            </section>
          ) : (
            <>
              <section className="page-header between">
                <div>
                  <p className="eyebrow">
                    {admin
                      ? "Firm administration"
                      : chosen?.name || config.label}
                  </p>
                  <h1>{config.pageTitles[pathname]}</h1>
                </div>
                <Button
                  secondary
                  onClick={() => {
                    reset((x) => x + 1);
                    refresh();
                  }}
                >
                  Refresh
                </Button>
              </section>
              {admin ? (
                <Admin version={version} refresh={refresh} />
              ) : error ? (
                <Problem error={error} retry={() => reset((x) => x + 1)} />
              ) : !rows || !clients.data ? (
                <p>Loading assignments…</p>
              ) : !chosen ? (
                <p role="alert">
                  No assigned engagement available.{" "}
                  <Link to={pathname}>Check assignments</Link>
                </p>
              ) : (
                <Workspace
                  key={id + pathname}
                  {...{ user, rows, id, version, pathname, refresh }}
                />
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
function Admin({ version, refresh }) {
  const { data, error } = useRead("/directory", version),
    m = useMutation(refresh);
  if (error) return <Problem error={error} retry={refresh} />;
  if (!data) return <p>Loading directory…</p>;
  return (
    <>
      <section className="panel">
        <h2>Firm access</h2>
        <p className="muted">
          {data.users.length} accounts · {data.engagements.length} engagements.
          Assign financial access to active staff only.
        </p>
        {data.users.map((u) => (
          <div key={u.id} className="between row">
            <span>{u.email}</span>
            <span>
              {u.role} · {u.active ? "Active" : "Inactive"}
            </span>
          </div>
        ))}
      </section>
      {m.error && <Problem error={m.error} />}
      {data.engagements.map((e) => (
        <section className="panel" key={e.id}>
          <h3>
            {e.name} · {e.year}
          </h3>
          {data.users
            .filter(
              (u) => ["preparer", "reviewer"].includes(u.role) && u.active,
            )
            .map((u) => {
              const revoke = data.assignments.some(
                (a) => a.eng === e.id && a.actor === u.id,
              );
              return (
                <div key={u.id} className="between row">
                  {u.email}
                  <Button
                    secondary
                    disabled={m.busy}
                    onClick={() =>
                      m.save("/engagements/" + e.id + "/assign", {
                        actor: u.id,
                        revoke,
                      })
                    }
                  >
                    {revoke ? "Revoke" : "Assign"}
                  </Button>
                </div>
              );
            })}
        </section>
      ))}
    </>
  );
}
function Workspace({ user, rows, id, version, pathname, refresh }) {
  const root = "/engagements/" + id,
    client = user.role === "client",
    dashboard = pathname === "/dashboard",
    returns = pathname === "/return-workspace";
  const [poll, setPoll] = useState(0),
    [cycle, setCycle] = useState(0);
  const view = useRead(root + "/workspace", version + "-" + poll);
  const pendingJobs = view.data?.documents.some((d) => pending(d.job));
  const jobs = view.data?.revision;
  const tasks = useRead(
    client || !view.data ? null : "/review-queue?engagement=" + id,
    version + ":" + jobs,
    true,
  );
  const threads = useRead(
    client || dashboard ? "/requests?engagement=" + id : null,
    version,
    true,
  );
  const finance = useRead(
    returns && view.data ? root + "/reconciliation" : null,
    version + ":" + jobs,
  );
  const [search, setSearch] = useState("");
  useEffect(() => {
    setCycle(0);
  }, [version]);
  useEffect(() => {
    if (!pendingJobs || cycle >= 55) return;
    const t = setTimeout(
      () => {
        setPoll((x) => x + 1);
        setCycle((x) => x + 1);
      },
      Math.min(600 * 1.35 ** cycle, 5000),
    );
    return () => clearTimeout(t);
  }, [pendingJobs, cycle]);
  const v = view.data,
    err = view.error || threads.error || tasks.error || finance.error;
  if (err) return <Problem error={err} retry={refresh} />;
  if (
    !v ||
    ((client || dashboard) && !threads.data) ||
    (!client && !tasks.data) ||
    (returns && !finance.data)
  )
    return (
      <p className="panel loading-workspace" role="status">
        Loading workspace…
      </p>
    );
  const open = v.items.filter((i) => !i.fulfilled).length;
  return (
    <Context.Provider
      value={{
        user,
        id,
        root,
        v,
        refresh,
        version,
        tasks: tasks.data || [],
        threads: threads.data,
        finance: finance.data,
        client,
      }}
    >
      <Freshness />
      {!client && <Copilot name={rows.find((e) => e.id === id)?.name} />}
      {pendingJobs && (
        <div role="status" className="notice">
          {cycle >= 55
            ? "Polling paused. Check worker readiness and refresh."
            : cycle > 7
              ? "Waiting for processing. Check the local worker if this persists."
              : "Processing documents…"}
        </div>
      )}
      {(dashboard || client) && (
        <section className="stats">
          <SummaryCard
            label="Outstanding items"
            value={open}
            meta={v.items.length + " checklist items"}
            tone="accent"
          />
          <SummaryCard
            label="Documents"
            value={v.documents.length}
            meta={
              v.documents.filter((d) => pending(d.job)).length + " in process"
            }
          />
          <SummaryCard
            label={client ? "Requests" : "Review queue"}
            value={
              client
                ? threads.data.filter((t) => t.status === "PENDING").length
                : tasks.data.length
            }
            meta={
              client
                ? "Awaiting response"
                : tasks.data.filter((t) => t.rule === "X22").length +
                  " draft alerts · " +
                  threads.data.filter((t) => t.status === "ANSWERED").length +
                  " replies"
            }
          />
          <SummaryCard label="Stage" value={v.stage} meta="Engagement review" />
        </section>
      )}
      {dashboard && (
        <>
          <section className="panel stack">
            <div className="between">
              <h2>Assigned engagements ({rows.length})</h2>
              <input
                aria-label="Search clients"
                placeholder="Search clients"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="bar">
              {rows
                .filter((e) =>
                  e.name?.toLowerCase().includes(search.toLowerCase()),
                )
                .map((e) => (
                  <Link
                    className={"button " + (id === e.id ? "" : "secondary")}
                    key={e.id}
                    to={"?eng=" + e.id}
                  >
                    {e.name} · {e.year}
                  </Link>
                ))}
              <Link to={"/client-workspace?eng=" + id}>View intake →</Link>
            </div>
          </section>
          <Queue />
          <Stage />
        </>
      )}
      {pathname === "/client-workspace" && <Intake />}
      {(pathname === "/documents" || client) && <Documents />}
      {returns && <Returns />}
      {(dashboard || client) && <Inbox />}
      {!client && dashboard && <Timeline />}
    </Context.Provider>
  );
}
