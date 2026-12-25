import { useCallback, useEffect, useRef, useState } from "react";
import { authFetch } from "./client";

const DELAY_MS = 1500;

/**
 * Saves the open draft by itself, shortly after the user stops typing.
 *
 * Opening a template doesn't create a draft; the first change does. One save
 * runs at a time, and text typed during it goes out in the next one. The
 * server refuses a save if another tab has changed the draft since
 * ("conflict"), so an old tab can't overwrite newer text.
 *
 * status: "" | "unsaved" | "saving" | "saved" | "error" | "conflict"
 */
export default function useDraftAutosave(onSaved) {
  const current = useRef(null); // the open draft, changed in place
  const timer = useRef(null);
  const running = useRef(null);
  const mounted = useRef(true);
  const onSavedRef = useRef(onSaved);
  onSavedRef.current = onSaved;
  const [status, setStatus] = useState("");
  const [message, setMessage] = useState("");

  const isDirty = (d) =>
    Boolean(d) && (d.name !== d.savedName || d.content !== d.savedContent);

  const show = useCallback((d, next, text = "") => {
    if (!mounted.current || current.current !== d) return;
    setStatus(next);
    setMessage(text);
  }, []);

  const saveOnce = useCallback(
    async (d) => {
      const { name, content } = d;
      show(d, "saving");
      try {
        const res = await authFetch(`/api/drafts/mine/${d.id}`, {
          method: "PUT",
          // Lets a save started while leaving the page finish. Browsers
          // refuse this for bodies over 64KB.
          keepalive: content.length < 15000,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name,
            content,
            revision: d.revision,
            editor: d.editor,
          }),
        });
        if (!res.ok) {
          const body = await res.json().catch(() => null);
          const known = res.status === 409 || res.status === 413;
          d.conflict = res.status === 409;
          show(d, d.conflict ? "conflict" : "error", known ? body?.error : "");
          return false;
        }
        const saved = await res.json();
        d.revision = saved.revision;
        d.savedName = name;
        d.savedContent = content;
        if (mounted.current) onSavedRef.current(saved);
        return true;
      } catch {
        show(d, "error");
        return false;
      }
    },
    [show]
  );

  /** Save now. Resolves to false if there are still unsaved changes. */
  const flush = useCallback(
    async ({ force = false } = {}) => {
      clearTimeout(timer.current);
      while (running.current) await running.current;
      const d = current.current;
      if (force && d && !d.revision) d.savedContent = null;
      if (!isDirty(d)) return true;
      running.current = (async () => {
        while (isDirty(d)) {
          if (!(await saveOnce(d))) return false;
        }
        show(d, "saved");
        return true;
      })();
      try {
        return await running.current;
      } finally {
        running.current = null;
      }
    },
    [saveOnce, show]
  );

  /** Start editing something else. `draft` has a revision only if stored. */
  const open = useCallback((draft) => {
    clearTimeout(timer.current);
    current.current = draft && {
      id: draft.id || crypto.randomUUID(),
      revision: draft.revision || 0,
      editor: crypto.randomUUID(),
      name: draft.name,
      content: draft.content,
      savedName: draft.name,
      savedContent: draft.content,
    };
    setStatus(draft?.revision ? "saved" : "");
    setMessage("");
    return current.current?.id;
  }, []);

  const change = useCallback(
    (changes) => {
      const d = current.current;
      if (!d) return;
      Object.assign(d, changes);
      clearTimeout(timer.current);
      // After a conflict only "Save as a new draft" can save this text.
      setStatus((prev) =>
        d.conflict ? prev : isDirty(d) ? "unsaved" : d.revision ? "saved" : ""
      );
      timer.current = setTimeout(() => {
        if (!d.conflict) flush();
      }, DELAY_MS);
    },
    [flush]
  );

  /** Keep the text on screen as a separate draft, after a conflict. */
  const saveAsNew = useCallback(() => {
    const d = current.current;
    if (!d) return Promise.resolve(true);
    open({ name: `${d.name} (copy)`, content: d.content });
    return flush({ force: true });
  }, [open, flush]);

  const isUnsaved = useCallback(() => isDirty(current.current), []);

  useEffect(() => {
    mounted.current = true;
    const warn = (event) => {
      if (isDirty(current.current)) event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      mounted.current = false;
      flush(); // leaving for another page of the app
    };
  }, [flush]);

  return { status, message, open, change, flush, saveAsNew, isUnsaved };
}
