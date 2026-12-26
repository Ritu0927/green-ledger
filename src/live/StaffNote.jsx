import React, { useState } from "react";
import { useWork, useMutation, Problem } from "./state";

export function StaffNote({ target = {} }) {
  const { root, v, refresh, user, client } = useWork(),
    m = useMutation(refresh);
  const [saved, set] = useState(false);
  if (client || v.stage === "APPROVED") return null;
  const label = user.role === "reviewer" ? "Reviewer comment" : "Internal note";
  return (
    <details>
      <summary>{label} · staff only</summary>
      <form
        className="bar"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          if (
            await m.save(root + "/notes", {
              revision: v.revision,
              reason: form.elements.reason.value,
              ...target,
            })
          ) {
            form.reset();
            set(true);
          }
        }}
      >
        <textarea
          required
          minLength={3}
          maxLength={500}
          name="reason"
          aria-label={label}
          onChange={() => set(false)}
        />
        <button disabled={m.busy} className="button secondary">
          Save internal note
        </button>
        {saved && <span role="status">Saved to timeline</span>}
        {m.error && <Problem error={m.error} />}
      </form>
    </details>
  );
}
