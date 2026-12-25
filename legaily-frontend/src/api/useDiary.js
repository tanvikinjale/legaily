import { useCallback, useEffect, useRef, useState } from "react";
import { authFetch } from "./client";

const call = async (path, options) => {
  let res;
  try {
    res = await authFetch(`/api/diary${path}`, options);
  } catch {
    throw new Error("Could not reach the server. Check your connection.");
  }
  if (res.ok) return res.json();
  const body = await res.json().catch(() => null);
  const error = new Error(
    res.status === 409
      ? "This matter was changed or deleted somewhere else. Close this and open it again to see the latest."
      : res.status === 401
        ? "Your session has ended. Please sign in again."
        : "Could not save. Please try again."
  );
  error.status = res.status;
  error.detail = body;
  throw error;
};

/** The signed-in user's matters, kept in step with the server.
 *  `matters` is null until they have loaded. */
export default function useDiary(userId) {
  const [matters, setMatters] = useState(null);
  const [failed, setFailed] = useState(false);
  // The latest list, for code that runs after waiting for something.
  const latest = useRef([]);

  const update = useCallback((change) => {
    latest.current = change(latest.current);
    setMatters(latest.current);
  }, []);

  const changes = useRef(0);
  const load = useCallback(async () => {
    const before = changes.current;
    try {
      const loaded = await call("");
      // Something was saved while this was on its way: it may be out of date.
      if (before !== changes.current) return;
      update(() => loaded);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [update]);

  useEffect(() => {
    if (!userId) return undefined;
    load();
    // Another device may have changed something since this tab was last used.
    const refresh = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", refresh);
    return () => document.removeEventListener("visibilitychange", refresh);
  }, [userId, load]);

  const save = useCallback(
    async ({ id, ...matter }) => {
      changes.current++;
      try {
        const saved = await call(`/${id}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(matter),
        });
        changes.current++;
        update((list) => [...list.filter((m) => m.id !== id), saved]);
        return saved;
      } catch (err) {
        if (err.status === 409) load();
        throw err;
      }
    },
    [update, load]
  );

  const remove = useCallback(
    async (id) => {
      changes.current++;
      await call(`/${id}`, { method: "DELETE" });
      changes.current++;
      update((list) => list.filter((m) => m.id !== id));
    },
    [update]
  );

  return { matters, failed, latest, load, save, remove };
}
