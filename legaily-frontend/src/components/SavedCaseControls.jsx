import React, { useState } from "react";
import { Loader2, Star } from "lucide-react";
import { describeError } from "../api/errors";

// Same limit as MAX_NOTE_LENGTH in app/cases/schemas.py.
const MAX_NOTE = 1000;

/** Star toggle. Removing a case also deletes its note, so that asks first. */
export const SaveButton = ({ entry, onSave, onRemove, showLabel = false }) => {
  const [confirming, setConfirming] = useState(false);
  const isSaved = Boolean(entry);

  if (confirming && isSaved) {
    return (
      <span className="flex shrink-0 flex-wrap items-center gap-2 text-[14px] text-ink">
        Remove this case and its note?
        <button
          onClick={() => {
            setConfirming(false);
            onRemove();
          }}
          className="font-semibold text-red-600 hover:underline"
        >
          Remove
        </button>
        <button
          onClick={() => setConfirming(false)}
          className="font-semibold text-ink-muted hover:underline"
        >
          Keep
        </button>
      </span>
    );
  }

  const label = isSaved ? "Remove from saved cases" : "Save this case";
  return (
    <button
      onClick={() => {
        if (!isSaved) onSave();
        else if (entry.note) setConfirming(true);
        else onRemove();
      }}
      aria-label={label}
      title={label}
      className="flex shrink-0 items-center gap-1.5 rounded-full p-1.5 text-[14px] font-semibold text-ink-muted transition-colors hover:text-brand"
    >
      <Star size={18} className={isSaved ? "fill-brand text-brand" : ""} />
      {showLabel && (isSaved ? "Saved" : "Save")}
    </button>
  );
};

/** The user's private note on a saved case: text, or an editor for it. */
export const CaseNote = ({ note, onSave }) => {
  // null while not editing.
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const submit = async () => {
    setSaving(true);
    setError("");
    try {
      await onSave(draft.trim());
      setDraft(null);
    } catch (err) {
      setError(describeError(err, "Your note could not be saved. Please try again."));
    }
    setSaving(false);
  };

  if (draft === null) {
    return (
      <div className="mt-3 text-[14px]">
        {note && (
          <p
            dir="auto"
            className="mb-1 whitespace-pre-wrap break-words rounded-[8px] bg-brand/5 px-3 py-2 text-ink"
          >
            {note}
          </p>
        )}
        <button
          onClick={() => setDraft(note || "")}
          className="font-semibold text-brand-dark hover:underline"
        >
          {note ? "Edit note" : "Add a note"}
        </button>
      </div>
    );
  }

  return (
    <div className="mt-3">
      <textarea
        dir="auto"
        autoFocus
        rows={3}
        maxLength={MAX_NOTE}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        aria-label="Note on this case"
        placeholder="Why this case matters to you. Only you can see this."
        className="w-full rounded-[8px] border border-line px-3 py-2 text-[14px] text-ink focus:border-brand focus:outline-none"
      />
      {error && <p className="text-[14px] text-red-600">{error}</p>}
      <div className="mt-1 flex items-center gap-4 text-[14px]">
        <button
          onClick={submit}
          disabled={saving}
          className="flex items-center gap-1.5 font-semibold text-brand-dark hover:underline disabled:opacity-60"
        >
          {saving && <Loader2 size={13} className="animate-spin" />}
          Save note
        </button>
        <button
          onClick={() => {
            setDraft(null);
            setError("");
          }}
          disabled={saving}
          className="text-ink-muted hover:underline"
        >
          Cancel
        </button>
      </div>
    </div>
  );
};
