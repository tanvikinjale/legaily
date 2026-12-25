import React, { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  BookmarkPlus,
  CloudUpload,
  Download,
  FileText,
  Loader2,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { authFetch } from "../api/client";
import useDraftAutosave from "../api/useDraftAutosave";
import { useAuth } from "../auth/AuthContext";

// Loaded when a draft is opened: the editor library is large.
const DraftText = lazy(() => import("./DraftText"));

const formatWhen = (iso) => {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const today = date.toDateString() === new Date().toDateString();
  return today
    ? `Today, ${date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`
    : date.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" });
};

const Drafts = () => {
  // The open draft is in the URL, so a refresh comes back to it.
  const [params, setParams] = useSearchParams();
  const [drafts, setDrafts] = useState([]);
  const [common, setCommon] = useState([]);
  const [mine, setMine] = useState([]);
  const [library, setLibrary] = useState([]); // Firebase Storage, {name,file}

  const [activeId, setActiveId] = useState("");
  const [activeName, setActiveName] = useState("");
  const [content, setContent] = useState("");
  // Changes when another text is opened, so the editor starts afresh.
  const [editorKey, setEditorKey] = useState(0);

  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saveAsOpen, setSaveAsOpen] = useState(false);
  // What the user tried to open while the current draft couldn't be saved.
  const [blocked, setBlocked] = useState(null);
  // Goes up whenever something else is opened, so a slow load is ignored.
  const view = useRef(0);

  const showInUrl = useCallback(
    (id) => setParams(id ? { draft: id } : {}, { replace: true }),
    [setParams]
  );

  const autosave = useDraftAutosave((saved) => {
    setDrafts((prev) => [saved, ...prev.filter((d) => d.id !== saved.id)]);
    setActiveId(saved.id);
    showInUrl(saved.id);
  });

  const userId = useAuth().user?.uid;

  const loadMine = useCallback(async () => {
    if (!userId) return;
    try {
      const res = await authFetch("/api/drafts/userTemplates");
      if (res.ok) setMine(await res.json());
    } catch {
      // Non-fatal: the common templates still work without this.
    }
  }, [userId]);

  useEffect(() => {
    (async () => {
      setBusy("templates");
      try {
        const res = await authFetch("/api/drafts/commonTemplates");
        if (res.ok) setCommon(await res.json());
      } catch {
        setError("Could not load the built-in templates.");
      }

      // The Firebase Storage library is optional — it needs Admin SDK
      // credentials and is empty unless files were uploaded there, so a
      // failure here is not worth an error banner.
      try {
        const res = await authFetch("/api/drafts/getAllTemplateNames");
        if (res.ok) setLibrary(await res.json());
      } catch {
        /* ignore */
      }

      setBusy("");
    })();
    loadMine();
  }, [loadMine]);

  const loadDrafts = useCallback(async () => {
    if (!userId) return;
    try {
      const res = await authFetch("/api/drafts/mine");
      if (!res.ok) throw new Error();
      setDrafts(await res.json());
    } catch {
      setError("Could not load your drafts.");
    }
  }, [userId]);

  useEffect(() => {
    loadDrafts();
  }, [loadDrafts]);

  /** Put something in the editor. */
  const show = ({ activeId: id, name, content: text, draft }) => {
    autosave.open({ ...draft, name, content: text });
    setActiveId(id);
    setActiveName(name);
    setContent(text);
    setEditorKey((key) => key + 1);
    showInUrl(draft?.id);
  };

  /** Save the open draft, then run `next`. If it can't be saved, stay on it
   *  and let the user decide, so switching never loses text. */
  const leaveThen = async (next) => {
    const current = ++view.current;
    setError("");
    setNotice("");
    setBlocked(null);
    const saved = await autosave.flush();
    if (current !== view.current) return;
    if (saved) next();
    else setBlocked(() => next);
  };

  const openTemplate = (template) =>
    leaveThen(() =>
      show({ activeId: template.id, name: template.name, content: template.content })
    );

  /** Fetch something, then show it unless the user has moved on. */
  const load = async (path, read) => {
    const current = ++view.current;
    setBusy("template");
    setError("");
    try {
      const res = await authFetch(path);
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.error || "Something went wrong.");
      }
      const item = await read(res);
      if (current === view.current) show(item);
      return true;
    } catch (err) {
      if (current === view.current) setError(`Could not open that: ${err.message}`);
      return false;
    } finally {
      setBusy("");
    }
  };

  const loadDraft = (id) =>
    load(`/api/drafts/mine/${encodeURIComponent(id)}`, async (res) => {
      const draft = await res.json();
      return { activeId: id, name: draft.name, content: draft.content, draft };
    });

  const openDraft = (id) => {
    if (id !== activeId) leaveThen(() => loadDraft(id));
  };

  /** Storage-backed templates carry a file name and need a second fetch. */
  const openLibraryTemplate = (item) =>
    leaveThen(() =>
      load(`/api/drafts/getTemplate?file=${encodeURIComponent(item.file)}`, async (res) => ({
        activeId: item.file,
        name: item.name,
        content: await res.text(),
      }))
    );

  const startBlank = () =>
    leaveThen(() => show({ activeId: "blank", name: "Untitled draft", content: "" }));

  // Reopen the draft in the URL, once.
  useEffect(() => {
    const id = params.get("draft");
    if (id) {
      loadDraft(id).then((opened) => {
        if (!opened) showInUrl(null);
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const deleteDraft = async (draft) => {
    setError("");
    const current = ++view.current;
    if (draft.id === activeId) {
      // Finish any save first, or it would bring the draft back.
      await autosave.flush();
      if (current !== view.current) return;
      autosave.open(null);
      setActiveId("");
      setContent("");
      setBlocked(null);
      showInUrl(null);
    }
    setDrafts((prev) => prev.filter((d) => d.id !== draft.id));
    try {
      const res = await authFetch(`/api/drafts/mine/${draft.id}`, { method: "DELETE" });
      if (!res.ok) throw new Error();
    } catch {
      await loadDrafts();
      setError(`Could not delete “${draft.name}”.`);
    }
  };

  const downloadEditedFile = async (fileType) => {
    setBusy(fileType);
    setError("");
    try {
      // Keep names in any script; drop only what file systems refuse.
      const fileName = activeName.replace(/[\\/:*?"<>|]+/g, "").trim() || "draft";
      const res = await authFetch("/api/drafts/convertFile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, fileType, fileName: "draft" }),
      });
      if (!res.ok) throw new Error(await res.text());

      const url = window.URL.createObjectURL(await res.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `${fileName}.${fileType}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(`Could not export as ${fileType.toUpperCase()}: ${err.message}`);
    } finally {
      setBusy("");
    }
  };

  const saveDraft = async () => {
    setError("");
    if (await autosave.flush()) setBlocked(null);
  };

  const keepAsNewDraft = async () => {
    setActiveName(`${activeName} (copy)`);
    if (await autosave.saveAsNew()) setBlocked(null);
  };

  const saveAsTemplate = async (name) => {
    setBusy("template-save");
    setError("");
    try {
      const res = await authFetch("/api/drafts/userTemplates", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, content }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.error || `Server responded with ${res.status}`);
      }
      const saved = await res.json();
      setMine((prev) => [...prev, saved]);
      setSaveAsOpen(false);
      setNotice(`Saved “${saved.name}” to your templates.`);
    } catch (err) {
      setError(`Could not save the template: ${err.message}`);
    } finally {
      setBusy("");
    }
  };

  /** Import a .docx/.txt straight into "My templates". Word formatting
   *  (bold, underline, centred paragraphs) is converted to the editor's
   *  markup server-side. */
  const uploadTemplate = async (file) => {
    if (!file) return;
    setBusy("upload");
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);

      const res = await authFetch("/api/drafts/userTemplates/upload", {
        method: "POST",
        body: form,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.error || `Server responded with ${res.status}`);
      }

      const saved = await res.json();
      setMine((prev) => [...prev, saved]);
      await openTemplate(saved);
      setNotice(`Imported “${saved.name}”. Check the formatting before using it.`);
    } catch (err) {
      setError(`Could not import that file: ${err.message}`);
    } finally {
      setBusy("");
    }
  };

  const deleteTemplate = async (template) => {
    setError("");
    // Optimistic; re-synced from the server if the delete fails.
    setMine((prev) => prev.filter((t) => t.id !== template.id));
    try {
      const res = await authFetch(`/api/drafts/userTemplates/${template.id}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error();
    } catch {
      setError("Could not delete that template.");
      loadMine();
    }
  };

  const matches = useCallback(
    (name, category = "") => {
      const term = search.trim().toLowerCase();
      if (!term) return true;
      return (
        name.toLowerCase().includes(term) ||
        category.toLowerCase().includes(term)
      );
    },
    [search]
  );

  // Common templates carry a category; group so a long list stays scannable.
  const commonByCategory = useMemo(() => {
    const groups = new Map();
    common
      .filter((t) => matches(t.name, t.category))
      .forEach((t) => {
        const key = t.category || "Other";
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(t);
      });
    return [...groups.entries()];
  }, [common, matches]);

  const filteredDrafts = drafts.filter((d) => matches(d.name));
  const filteredMine = mine.filter((t) => matches(t.name));
  const filteredLibrary = library.filter((t) => matches(t.name));

  return (
    <div className="page">
      <div className="page-body flex flex-col">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="page-title">Drafts</h1>
            <p className="page-intro">
              Start from a common template, your own, or a blank page.
            </p>
          </div>
          <button onClick={startBlank} className="btn-outline">
            <FileText size={16} />
            Blank draft
          </button>
        </div>

        {(error || notice) && (
          <div
            className={`mt-4 flex items-start justify-between gap-4 rounded-[8px] px-4 py-3 text-[14px] ${
              error ? "bg-red-50 text-red-700" : "bg-brand/5 text-ink-muted"
            }`}
            role={error ? "alert" : undefined}
          >
            <span>{error || notice}</span>
            <button
              onClick={() => {
                setError("");
                setNotice("");
              }}
              className="shrink-0 opacity-60 hover:opacity-100"
              aria-label="Dismiss"
            >
              <X size={15} />
            </button>
          </div>
        )}

        <div className="mt-5 grid flex-1 gap-6 lg:min-h-0 lg:grid-cols-[320px_1fr]">
          {/* Template picker ------------------------------------------- */}
          <div className="flex min-w-0 flex-col lg:min-h-0">
            <div className="relative shrink-0">
              <Search
                size={15}
                className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-ink-faint"
              />
              <input
                type="text"
                placeholder="Search drafts and templates"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="field pl-10"
              />
            </div>

            {userId && (
                  <label className="mt-4 flex min-h-[84px] shrink-0 cursor-pointer items-center justify-center gap-3 rounded-[24px] border-2 border-dashed border-brand bg-white px-4 text-[14px] font-medium text-ink transition-colors focus-within:bg-brand/5 hover:bg-brand/5">
                    {busy === "upload" ? (
                      <Loader2 size={24} className="animate-spin" />
                    ) : (
                      <CloudUpload size={26} strokeWidth={1.5} className="text-brand" />
                    )}
                    {busy === "upload" ? "Importing…" : "Upload a Word file"}
                    <input
                      type="file"
                      accept=".docx,.txt"
                      className="sr-only"
                      onChange={(e) => {
                        uploadTemplate(e.target.files[0]);
                        // Reset so re-picking the same file fires onChange.
                        e.target.value = "";
                      }}
                    />
                  </label>
            )}

            <div className="mt-4 min-h-0 flex-1 space-y-5 overflow-y-auto pr-1 max-lg:max-h-[360px]">
              {busy === "templates" && (
                <p className="flex items-center gap-2 text-[14px] text-ink-muted">
                  <Loader2 size={15} className="animate-spin text-brand" />
                  Loading templates…
                </p>
              )}

              {drafts.length > 0 && (
                <Group title="My drafts">
                  {filteredDrafts.map((d) => (
                    <TemplateButton
                      key={d.id}
                      template={{ name: d.name, description: formatWhen(d.updated_at) }}
                      active={activeId === d.id}
                      onOpen={() => openDraft(d.id)}
                      onDelete={() => deleteDraft(d)}
                      confirmDelete
                    />
                  ))}
                </Group>
              )}

              {userId && (
                <Group title="My templates">
                  {filteredMine.length === 0 ? (
                    <p className="px-3 text-[14px] text-ink-muted">
                      Nothing saved yet. Upload a Word file, or open a draft
                      and use “Save as template”.
                    </p>
                  ) : (
                    filteredMine.map((t) => (
                      <TemplateButton
                        key={t.id}
                        template={t}
                        active={activeId === t.id}
                        onOpen={() => openTemplate(t)}
                        onDelete={() => deleteTemplate(t)}
                      />
                    ))
                  )}
                </Group>
              )}

              {commonByCategory.map(([category, items]) => (
                <Group key={category} title={category}>
                  {items.map((t) => (
                    <TemplateButton
                      key={t.id}
                      template={t}
                      active={activeId === t.id}
                      onOpen={() => openTemplate(t)}
                    />
                  ))}
                </Group>
              ))}

              {filteredLibrary.length > 0 && (
                <Group title="Uploaded library">
                  {filteredLibrary.map((t) => (
                    <TemplateButton
                      key={t.file}
                      template={{ name: t.name, description: "" }}
                      active={activeId === t.file}
                      onOpen={() => openLibraryTemplate(t)}
                    />
                  ))}
                </Group>
              )}
            </div>
          </div>

          {/* Editor ---------------------------------------------------- */}
          <div className="panel flex min-w-0 flex-col self-start overflow-hidden lg:min-h-[640px]">
            {!activeId ? (
              <div className="flex flex-1 flex-col items-center justify-center gap-3 py-16 text-center">
                <FileText size={40} className="text-ink-faint" />
                <p className="text-[15px] text-ink-muted">
                  Pick a template on the left, or start a blank draft.
                </p>
              </div>
            ) : (
              <>
                <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
                  <input
                    value={activeName}
                    maxLength={200}
                    onChange={(e) => {
                      setActiveName(e.target.value);
                      autosave.change({ name: e.target.value });
                    }}
                    aria-label="Draft name"
                    disabled={busy === "template"}
                    className="min-h-[36px] min-w-0 flex-1 basis-[200px] border-b border-transparent bg-transparent text-[17px] font-semibold text-black hover:border-line focus:border-brand focus:outline-none"
                  />
                  <SaveStatus status={autosave.status} />
                </div>

                {(autosave.status === "conflict" || autosave.status === "error" || blocked) && (
                  <div
                    role="alert"
                    className="flex flex-wrap items-center gap-x-4 gap-y-2 bg-red-50 px-4 py-3 text-[14px] text-red-700"
                  >
                    <span>
                      {autosave.message ||
                        "Your latest changes aren't saved. Check your connection."}
                    </span>
                    {autosave.status === "conflict" ? (
                      <button onClick={keepAsNewDraft} className="font-semibold underline">
                        Save this text as a new draft
                      </button>
                    ) : (
                      <button onClick={saveDraft} className="font-semibold underline">
                        Try again
                      </button>
                    )}
                    {blocked && (
                      <button
                        onClick={() => {
                          const next = blocked;
                          setBlocked(null);
                          autosave.open(null);
                          setActiveId("");
                          next();
                        }}
                        className="font-semibold underline"
                      >
                        Discard changes and continue
                      </button>
                    )}
                  </div>
                )}

                <Suspense
                  fallback={
                    <div className="flex flex-1 items-center justify-center py-16">
                      <Loader2 className="animate-spin text-brand" />
                    </div>
                  }
                >
                  <DraftText
                    key={editorKey}
                    value={content}
                    disabled={busy === "template"}
                    onChange={(text) => {
                      setContent(text);
                      autosave.change({ content: text });
                    }}
                  />
                </Suspense>

                <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-4">
                  <p className="text-[13px] text-ink-muted">
                    A starting point, not legal advice. Review every clause
                    before use.
                  </p>
                  <div className="flex flex-wrap gap-3">
                    {userId && (
                      <button
                        onClick={() => setSaveAsOpen(true)}
                        disabled={!content.trim()}
                        className="btn-outline"
                      >
                        <BookmarkPlus size={17} />
                        Save as template
                      </button>
                    )}
                    {["pdf", "docx"].map((type) => (
                      <button
                        key={type}
                        onClick={() => downloadEditedFile(type)}
                        disabled={Boolean(busy)}
                        className="btn"
                      >
                        {busy === type ? (
                          <Loader2 size={17} className="animate-spin" />
                        ) : (
                          <Download size={17} />
                        )}
                        {type.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      {saveAsOpen && (
        <SaveAsDialog
          defaultName={activeName}
          busy={busy === "template-save"}
          onCancel={() => setSaveAsOpen(false)}
          onSave={saveAsTemplate}
        />
      )}
    </div>
  );
};

/* ------------------------------------------------------------------ */

const Group = ({ title, children }) => (
  <div>
    <h2 className="mb-1.5 px-3 text-[13px] font-semibold text-ink-muted">
      {title}
    </h2>
    <div className="space-y-1">{children}</div>
  </div>
);

const SAVE_STATUS = {
  unsaved: "Unsaved changes",
  saving: "Saving…",
  saved: "Saved to My drafts",
  error: "Not saved",
  conflict: "Not saved",
};

const SaveStatus = ({ status }) => (
  <p
    role="status"
    className={`text-[13px] font-semibold ${
      status === "saved"
        ? "text-emerald-700"
        : status === "error" || status === "conflict"
          ? "text-red-600"
          : "text-ink-muted"
    }`}
  >
    {SAVE_STATUS[status] || "Saves by itself once you make a change"}
  </p>
);

const TemplateButton = ({ template, active, onOpen, onDelete, confirmDelete }) => {
  const [asking, setAsking] = useState(false);

  return (
    <div
      className={`group flex items-start gap-2 rounded-[8px] px-3 py-2 transition-colors ${
        active ? "bg-brand/10" : "hover:bg-ink-faint/5"
      }`}
    >
      <button onClick={onOpen} className="min-w-0 flex-1 text-left">
        <span
          className={`block truncate text-[14px] ${
            active ? "font-semibold text-brand-dark" : "text-ink"
          }`}
        >
          {template.name}
        </span>
        {template.description && (
          <span className="block truncate text-[13px] text-ink-muted">
            {template.description}
          </span>
        )}
      </button>
      {asking ? (
        <span className="flex shrink-0 gap-3 text-[14px] font-semibold">
          <button onClick={onDelete} className="text-red-600">
            Delete
          </button>
          <button autoFocus onClick={() => setAsking(false)} className="text-ink-muted">
            Keep
          </button>
        </span>
      ) : (
        onDelete && (
          <button
            onClick={confirmDelete ? () => setAsking(true) : onDelete}
            aria-label={`Delete ${template.name}`}
            className="mt-0.5 shrink-0 text-ink-faint transition-opacity hover:text-red-500 focus:opacity-100 group-hover:opacity-100 lg:opacity-0"
          >
            <Trash2 size={14} />
          </button>
        )
      )}
    </div>
  );
};

const SaveAsDialog = ({ defaultName, busy, onCancel, onSave }) => {
  const [name, setName] = useState(defaultName === "Untitled draft" ? "" : defaultName);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onClick={onCancel}
    >
      <div
        className="w-full max-w-[440px] rounded-[12px] bg-white p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="text-[19px] font-bold text-black">Save as template</h2>
        <p className="mt-1 text-[14px] text-ink-muted">
          Keeps the current text so you can reuse it later.
        </p>
        <input
          autoFocus
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && name.trim() && onSave(name)}
          placeholder="Template name"
          className="field mt-4"
        />
        <div className="mt-5 flex justify-end gap-3">
          <button
            onClick={onCancel}
            className="btn-outline"
          >
            Cancel
          </button>
          <button
            onClick={() => onSave(name)}
            disabled={!name.trim() || busy}
            className="btn"
          >
            {busy && <Loader2 size={16} className="animate-spin" />}
            Save
          </button>
        </div>
      </div>
    </div>
  );
};

export default Drafts;
