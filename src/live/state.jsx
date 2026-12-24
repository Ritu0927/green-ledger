import React, {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { api, list } from "./api";
export const Context = createContext(null);
export const useWork = () => useContext(Context);
export function useRead(path, version = 0, many = false) {
  const [state, set] = useState({});
  useEffect(() => {
    if (!path) return;
    const c = new AbortController();
    const read = many ? list(path, c.signal) : api(path, { signal: c.signal });
    read
      .then((data) => {
        if (!c.signal.aborted) set({ path, data, version });
      })
      .catch((error) => {
        if (!c.signal.aborted) set({ path, error });
      });
    return () => c.abort();
  }, [path, version, many]);
  return state.path === path ? state : {};
}
export function Problem({ error, retry }) {
  return (
    <div className="panel problem" role="alert">
      {error.message}{" "}
      {error.request && <small>Ref {error.request.slice(0, 8)}</small>}{" "}
      {retry && (
        <button className="button secondary" onClick={retry}>
          Retry
        </button>
      )}
    </div>
  );
}
export function useMutation(refresh) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(null),
    lock = useRef(false),
    last = useRef({});
  async function save(path, body, method = "POST") {
    if (lock.current) return false;
    lock.current = true;
    setBusy(true);
    setError(null);
    const fp = JSON.stringify([path, body, method]);
    if (last.current.fp !== fp) last.current = { fp, key: crypto.randomUUID() };
    try {
      const result = await api(path, { body, method, key: last.current.key });
      last.current = {};
      refresh?.();
      return result;
    } catch (e) {
      setError(e);
      return false;
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return { save, busy, error };
}
export function Button({ children, secondary = false, ...props }) {
  return (
    <button
      type="button"
      className={"button" + (secondary ? " secondary" : "")}
      {...props}
    >
      {children}
    </button>
  );
}
export const when = (d) =>
  new Date(d).toLocaleString("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  });
