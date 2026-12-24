import React, { useEffect, useRef, useState } from "react";
import { Download, Eye, Loader2, Plus, Trash2, X } from "lucide-react";
import {
  STAGES,
  canRecordOutcome,
  formatHearing,
  lastHearing,
  matterTitle,
  newHearing,
  todayString,
} from "../api/diary";

const FIELD =
  "mt-1.5 h-[42px] w-full rounded-[12px] border border-ink-faint/50 bg-white px-4 text-[14px] font-normal text-ink placeholder:text-ink-faint focus:border-brand focus:outline-none focus:ring-1 focus:ring-brand";
const AREA = `${FIELD} h-auto min-h-[90px] py-3`;
const LABEL = "block text-[13px] font-semibold text-ink";
const PRIMARY =
  "flex h-[42px] items-center gap-2 rounded-pill bg-brand-gradient px-6 text-[15px] font-bold text-white transition-opacity hover:opacity-90 disabled:opacity-50";
const SECONDARY =
  "flex h-[42px] items-center gap-2 rounded-pill border border-ink-muted px-5 text-[15px] font-semibold text-ink transition-colors hover:bg-black/5";

/** A native <dialog>, so focus stays inside and Esc closes it. Clicking
 *  outside does nothing: that would lose what was typed. */
const Dialog = ({ title, onClose, children }) => {
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog.open) dialog.showModal();
    // Start in the first field, not on the close button.
    (dialog.querySelector("form input, form textarea") || dialog).focus();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-label={title}
      tabIndex={-1}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="m-auto max-h-[92vh] w-[calc(100%-2rem)] max-w-[600px] overflow-y-auto outline-none rounded-[24px] bg-white p-6 font-poppins shadow-brand-glow backdrop:bg-black/40"
    >
      <div className="flex items-start justify-between gap-4">
        <h2 className="min-w-0 break-words text-[20px] font-bold text-black">{title}</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="mt-1 shrink-0 text-ink-faint hover:text-brand"
        >
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
};

const HearingFields = ({ hearing, onChange, required, min }) => {
  const set = (name) => (e) => onChange({ ...hearing, [name]: e.target.value });
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <label className={LABEL}>
        Date
        <input
          type="date"
          required={required}
          min={min}
          max="2099-12-31"
          value={hearing.date}
          onChange={set("date")}
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Time (if known)
        <input type="time" value={hearing.time} onChange={set("time")} className={FIELD} />
      </label>
      <label className={LABEL}>
        Stage
        <select value={hearing.stage} onChange={set("stage")} className={FIELD}>
          <option value="">Not set</option>
          {[...new Set([...STAGES, hearing.stage])].filter(Boolean).map((stage) => (
            <option key={stage}>{stage}</option>
          ))}
        </select>
      </label>
    </div>
  );
};

/** Runs a save, keeping the form open and showing why if it fails. */
const useSaving = () => {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const run = async (action) => {
    setSaving(true);
    setError("");
    try {
      await action(); // closes the form when it works
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };
  return { saving, error, run };
};

const FormButtons = ({ saving, error, onCancel, label }) => (
  <>
    {error && (
      <p role="alert" className="mt-4 rounded-[12px] bg-red-50 px-4 py-3 text-[13px] text-red-700">
        {error}
      </p>
    )}
    <div className="mt-6 flex justify-end gap-3">
      <button type="button" onClick={onCancel} className={SECONDARY}>
        Cancel
      </button>
      <button type="submit" disabled={saving} className={PRIMARY}>
        {saving && <Loader2 size={16} className="animate-spin" />}
        {label}
      </button>
    </div>
  </>
);

/** Add a matter, or edit one and any of its hearings. `onSave` gets the matter
 *  and the PDF: a File, null to remove it, or undefined to leave it. */
export const MatterForm = ({ matter, hasFile, onSave, onClose }) => {
  const isNew = !matter.revision;
  const [draft, setDraft] = useState(matter);
  const [file, setFile] = useState(undefined);
  const { saving, error, run } = useSaving();
  const today = todayString();

  const set = (name) => (e) => setDraft({ ...draft, [name]: e.target.value });
  const setHearing = (changed) =>
    setDraft({
      ...draft,
      hearings: draft.hearings.map((h) => (h.id === changed.id ? changed : h)),
    });
  const submit = (e) => {
    e.preventDefault();
    run(() => onSave({ ...draft, matter_no: draft.matter_no.trim() }, file));
  };

  return (
    <Dialog title={isNew ? "New matter" : "Edit matter"} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          <label className={LABEL}>
            Matter number
            <input
              required
              pattern=".*\S.*"
              title="Enter the matter number"
              maxLength={120}
              value={draft.matter_no}
              onChange={set("matter_no")}
              placeholder="e.g. CS 123/2026"
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Party name
            <input
              maxLength={200}
              value={draft.party_name}
              onChange={set("party_name")}
              className={FIELD}
            />
          </label>
        </div>

        <h3 className="mt-5 text-[15px] font-bold text-ink">
          {isNew ? "Hearing" : "Hearings"}
        </h3>
        <div className="mt-2 space-y-3">
          {draft.hearings.map((hearing) => (
            <div key={hearing.id} className={isNew ? "" : "rounded-[14px] bg-ink-faint/5 p-3"}>
              <HearingFields hearing={hearing} onChange={setHearing} required />
              {!isNew && (
                <div className="mt-3 flex items-end gap-3">
                  <label className={`${LABEL} flex-1`}>
                    {hearing.date && hearing.date > today ? "Note for this hearing" : "What happened"}
                    <input
                      maxLength={1000}
                      value={hearing.outcome}
                      onChange={(e) => setHearing({ ...hearing, outcome: e.target.value })}
                      className={FIELD}
                    />
                  </label>
                  {draft.hearings.length > 1 && (
                    <button
                      type="button"
                      aria-label="Remove this hearing"
                      title="Remove this hearing"
                      onClick={() =>
                        setDraft({
                          ...draft,
                          hearings: draft.hearings.filter((h) => h.id !== hearing.id),
                        })
                      }
                      className="mb-2 p-1.5 text-ink-faint hover:text-red-500"
                    >
                      <Trash2 size={17} />
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
          {!isNew && (
            <button
              type="button"
              onClick={() => setDraft({ ...draft, hearings: [...draft.hearings, newHearing()] })}
              className="flex items-center gap-1.5 text-[14px] font-semibold text-brand hover:underline"
            >
              <Plus size={16} /> Add a hearing
            </button>
          )}
        </div>

        <label className={`${LABEL} mt-5`}>
          Notes
          <textarea
            maxLength={5000}
            value={draft.notes}
            onChange={set("notes")}
            className={AREA}
          />
        </label>

        <div className="mt-4">
          <span className={LABEL}>PDF</span>
          {hasFile && file === undefined ? (
            <p className="mt-1.5 text-[13px] text-ink-muted">
              A PDF is attached.{" "}
              <button
                type="button"
                onClick={() => setFile(null)}
                className="font-semibold text-brand hover:underline"
              >
                Remove or replace
              </button>
            </p>
          ) : (
            <input
              type="file"
              accept="application/pdf"
              aria-label="Attach a PDF"
              onChange={(e) => setFile(e.target.files[0] || (hasFile ? null : undefined))}
              className="mt-1.5 w-full text-[13px] text-ink-muted file:mr-3 file:rounded-pill file:border-0 file:bg-brand/10 file:px-4 file:py-2 file:text-[13px] file:font-semibold file:text-brand hover:file:bg-brand/20"
            />
          )}
          <p className="mt-1.5 text-[12px] text-ink-muted">
            The PDF stays in this browser only. Everything else is saved to your account.
          </p>
        </div>

        <FormButtons saving={saving} error={error} onCancel={onClose} label="Save" />
      </form>
    </Dialog>
  );
};

/** After a hearing: what happened, and what comes next. */
export const OutcomeForm = ({ matter, onSave, onClose }) => {
  const last = lastHearing(matter);
  const [outcome, setOutcome] = useState(last.outcome);
  const [then, setThen] = useState("next");
  const [next, setNext] = useState({ date: "", time: last.time, stage: last.stage });
  const { saving, error, run } = useSaving();

  const choice = (value, label) => (
    <label className="flex items-center gap-2.5 text-[14px] text-ink">
      <input
        type="radio"
        name="then"
        checked={then === value}
        onChange={() => setThen(value)}
        className="h-4 w-4 accent-[#ff512f]"
      />
      {label}
    </label>
  );

  return (
    <Dialog title={matterTitle(matter)} onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          run(() => onSave({ outcome: outcome.trim(), then, next }));
        }}
      >
        <label className={`${LABEL} mt-5`}>
          What happened on {formatHearing({ date: last.date })}?
          <textarea
            maxLength={1000}
            value={outcome}
            onChange={(e) => setOutcome(e.target.value)}
            placeholder="e.g. Adjourned at the respondent's request"
            className={AREA}
          />
        </label>

        <fieldset className="mt-4 space-y-3">
          <legend className="mb-2 text-[13px] font-semibold text-ink">What&apos;s next?</legend>
          {choice("next", "There is a next date")}
          {then === "next" && (
            <div className="pl-6">
              <HearingFields hearing={next} onChange={setNext} required min={last.date} />
            </div>
          )}
          {choice("waiting", "No next date given yet")}
          {choice("closed", "The case is closed")}
        </fieldset>

        <FormButtons saving={saving} error={error} onCancel={onClose} label="Save" />
      </form>
    </Dialog>
  );
};

/** One matter with its whole history. */
export const MatterDetails = ({
  matter,
  hasFile,
  onRecord,
  onEdit,
  onReopen,
  onDelete,
  onViewFile,
  onDownloadFile,
  onClose,
}) => {
  const [asking, setAsking] = useState(false);
  const { saving, error, run } = useSaving();
  const today = todayString();

  return (
    <Dialog title={matterTitle(matter)} onClose={onClose}>
      {matter.closed && (
        <p className="mt-2 text-[13px] text-ink-muted">
          This case is closed.{" "}
          <button
            type="button"
            disabled={saving}
            onClick={() => run(onReopen)}
            className="font-semibold text-brand hover:underline"
          >
            Reopen it
          </button>
        </p>
      )}

      <h3 className="mt-5 text-[15px] font-bold text-ink">Hearings</h3>
      <ol className="mt-2 space-y-3 border-l-2 border-brand/25 pl-4">
        {[...matter.hearings].reverse().map((hearing) => (
          <li key={hearing.id}>
            <p className="text-[14px] font-semibold text-ink">
              {formatHearing(hearing)}
              {hearing.stage && (
                <span className="font-normal text-ink-muted"> · {hearing.stage}</span>
              )}
              {hearing.date > today && (
                <span className="ml-2 rounded-full bg-brand/10 px-2 py-0.5 text-[11px] font-bold text-brand">
                  Upcoming
                </span>
              )}
            </p>
            {(hearing.outcome || hearing.date < today) && (
              <p className="whitespace-pre-wrap break-words text-[13px] text-ink-muted">
                {hearing.outcome || "Nothing recorded"}
              </p>
            )}
          </li>
        ))}
      </ol>

      {matter.notes && (
        <>
          <h3 className="mt-5 text-[15px] font-bold text-ink">Notes</h3>
          <p className="mt-1 whitespace-pre-wrap break-words text-[13px] text-ink">
            {matter.notes}
          </p>
        </>
      )}

      {hasFile && (
        <div className="mt-5 flex flex-wrap items-center gap-4 text-[13px] font-semibold text-brand">
          <button type="button" onClick={onViewFile} className="flex items-center gap-1.5 hover:underline">
            <Eye size={15} /> View PDF
          </button>
          <button type="button" onClick={onDownloadFile} className="flex items-center gap-1.5 hover:underline">
            <Download size={15} /> Download PDF
          </button>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-4 rounded-[12px] bg-red-50 px-4 py-3 text-[13px] text-red-700">
          {error}
        </p>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        {asking ? (
          <div className="flex flex-wrap items-center gap-4 text-[14px]">
            <span className="text-ink">Delete this matter and its history?</span>
            <button
              type="button"
              disabled={saving}
              onClick={() => run(onDelete)}
              className="font-semibold text-red-600 hover:underline"
            >
              Delete
            </button>
            <button
              type="button"
              autoFocus
              onClick={() => setAsking(false)}
              className="font-semibold text-ink-muted hover:underline"
            >
              Keep
            </button>
          </div>
        ) : (
          <>
            <button
              type="button"
              onClick={() => setAsking(true)}
              className="flex items-center gap-1.5 text-[14px] font-semibold text-ink-muted hover:text-red-600"
            >
              <Trash2 size={15} /> Delete
            </button>
            <div className="flex flex-wrap gap-3">
              <button type="button" onClick={onEdit} className={SECONDARY}>
                Edit
              </button>
              {canRecordOutcome(matter, today) && (
                <button type="button" onClick={onRecord} className={PRIMARY}>
                  Record outcome
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </Dialog>
  );
};
