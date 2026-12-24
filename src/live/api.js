export const base =
  import.meta.env.VITE_API_BASE || "http://127.0.0.1:8187/api/v1";
let csrf = "";
export function session(token) {
  csrf = token || "";
}
export const messages = {
  401: "Session expired. Sign in again.",
  403: "Access denied. Refresh your session or check permissions.",
  404: "Record unavailable or assignment revoked.",
  409: "Conflict. Check unresolved evidence or refresh to inspect the latest revision.",
  413: "File exceeds 12 MiB.",
  415: "Select a valid PDF.",
  422: "Check your entries. PDFs must be readable and no longer than 12 pages.",
  429: "Too many attempts. Try again in five minutes.",
};
export async function api(
  path,
  { method = "GET", body, key, signal, binary = false } = {},
) {
  const headers = {};
  const login = path === "/auth/login";
  if (csrf && !login) headers["X-CSRF-Token"] = csrf;
  if (method !== "GET" && !path.startsWith("/auth/"))
    headers["Idempotency-Key"] = key || crypto.randomUUID();
  if (body instanceof FormData) headers["X-Synthetic-Only"] = "yes";
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(base + path, {
      method,
      headers,
      body,
      credentials: "include",
      signal,
      cache: "no-store",
    });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new Error("Service unavailable. Check the local server and retry.", {
      cause: e,
    });
  }
  if (!res.ok) {
    if (res.status === 401 && !login && path !== "/auth/me")
      window.dispatchEvent(new Event("session-ended"));
    const msg =
      login && res.status === 401
        ? "Invalid email or password, or account inactive."
        : messages[res.status] || "Service unavailable. Please retry.";
    throw Object.assign(new Error(msg), {
      status: res.status,
      request: res.headers.get("X-Request-ID"),
    });
  }
  if (binary) return res.blob();
  const value = await res.json().catch(() => null);
  if (!value || typeof value !== "object")
    throw new Error("Invalid response from server.");
  return value;
}
export async function list(path, signal) {
  const values = [];
  for (;;) {
    const rows = await api(
      path +
        (path.includes("?") ? "&" : "?") +
        "limit=200&offset=" +
        values.length,
      { signal },
    );
    if (!Array.isArray(rows)) throw new Error("Invalid collection.");
    values.push(...rows);
    if (rows.length < 200) return values;
  }
}
export const pending = (j) =>
  ["PROCESSING", "RETRY_PENDING", "QUEUED"].includes(j?.state);
export const lines = {
  "1a": "Wages",
  "25a": "W-2 withholding",
  "2b": "Interest income",
  "2a": "Tax-exempt interest",
  "INT-withheld": "Interest withholding",
};
export const money = (v) =>
  v == null
    ? "—"
    : new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
      }).format(v / 100);
export function cents(str) {
  const match = /^(-?)\$?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?$/.exec(
    str.trim(),
  );
  if (!match) throw new Error("Use dollars and up to two decimal places.");
  const amount = Number(
    match[2].replaceAll(",", "") + (match[3] || "").padEnd(2, "0"),
  );
  if (!Number.isSafeInteger(amount) || amount > 1e14)
    throw new Error("Amount outside supported range.");
  return match[1] ? -amount : amount;
}
export function actor(id) {
  return (
    {
      prep: "Assigned preparer",
      review: "Assigned reviewer",
      avery: "Client",
      other: "Client",
      admin: "Administrator",
      spare: "Additional preparer",
    }[id.split("-").at(-1)] || id
  );
}
