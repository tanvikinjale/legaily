import React, { useState } from "react";
import { Pencil, Trash2 } from "lucide-react";
import { describeError } from "../api/errors";

// Same limit as MAX_FACT_CHARS in app/genai/schemas.py.
const MAX_FACT = 200;

const LABELS = {
  date: "Date",
  place: "Place",
  person: "Person",
  event: "What happened",
  document: "Document",
  money: "Amount",
  stage: "Stage of the case",
  other: "Other",
};

const FactRow = ({ fact, busy, onEdit, onDelete, onShowSource }) => {
  // null while not editing.
  const [draft, setDraft] = useState(null);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");

  const run = async (action) => {
    setWorking(true);
    setError("");
    try {
      await action();
      setDraft(null);
    } catch (err) {
      setError(describeError(err, "That change could not be saved. Please try again."));
    }
    setWorking(false);
  };

  return (
    <li className="rounded-[10px] border border-line bg-white px-3 py-2">
      <div className="flex items-center justify-between text-[12px] text-ink-muted">
        {LABELS[fact.kind]}
        {draft === null && (
          <span className="flex">
            <button
              onClick={() => setDraft(fact.text)}
              disabled={busy || working}
              aria-label={`Edit: ${fact.text}`}
              className="p-1 text-ink-faint hover:text-brand disabled:opacity-40"
            >
              <Pencil size={14} />
            </button>
            <button
              onClick={() => run(() => onDelete(fact.id))}
              disabled={busy || working}
              aria-label={`Delete: ${fact.text}`}
              className="p-1 text-ink-faint hover:text-red-600 disabled:opacity-40"
            >
              <Trash2 size={14} />
            </button>
          </span>
        )}
      </div>

      {draft === null ? (
        <button
          onClick={() => onShowSource(fact.message_id)}
          title="Show the message this came from"
          dir="auto"
          className="w-full break-words text-left text-[14px] text-ink hover:text-brand"
        >
          {fact.text}
        </button>
      ) : (
        <>
          <textarea
            dir="auto"
            autoFocus
            rows={3}
            maxLength={MAX_FACT}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            aria-label="Correct this detail"
            className="mt-1 w-full rounded-[8px] border border-line px-2 py-1.5 text-[14px] text-ink focus:border-brand focus:outline-none"
          />
          <div className="flex gap-4 text-[13px]">
            <button
              // Same spacing the server stores.
              onClick={() => run(() => onEdit(fact.id, draft.trim().split(/\s+/).join(" ")))}
              disabled={busy || working || !draft.trim()}
              className="font-semibold text-brand hover:underline disabled:opacity-50"
            >
              Save
            </button>
            <button
              onClick={() => {
                setDraft(null);
                setError("");
              }}
              disabled={working}
              className="text-ink-muted hover:underline"
            >
              Cancel
            </button>
          </div>
        </>
      )}
      {error && (
        <p role="alert" className="mt-1 text-[13px] text-red-600">
          {error}
        </p>
      )}
    </li>
  );
};

/** What the bot has noted from the user's messages in this chat. `busy` blocks
 * changes while an answer that may change the same facts is on its way. */
const CaseFile = ({ facts, ...actions }) => (
  <section aria-label="Your case file" className="flex h-full flex-col p-4">
    <h2 className="text-[16px] font-bold text-ink">Your case file</h2>
    <p className="mt-1 text-[12px] text-ink-muted">
      {facts.length > 0
        ? "The bot relies on these details from your messages. Correct anything that's wrong."
        : "Details like dates and places will appear here as you describe your situation."}
    </p>
    <ul className="mt-3 flex-1 space-y-2 overflow-y-auto">
      {facts.map((fact) => (
        <FactRow key={fact.id} fact={fact} {...actions} />
      ))}
    </ul>
    <p className="border-t border-line pt-2 text-[12px] text-ink-muted">
      Used only in this chat, never in your other chats.
    </p>
  </section>
);

export default CaseFile;
