import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Calendar, momentLocalizer } from "react-big-calendar";
import moment from "moment";
import {
  CalendarDays,
  Check,
  Download,
  ExternalLink,
  Eye,
  Loader2,
  Plus,
  Search,
  X,
} from "lucide-react";
import "react-big-calendar/lib/css/react-big-calendar.css";
import "../styles/calendar.css";
import * as gcal from "../api/googleCalendar";

const localizer = momentLocalizer(moment);

const STAGES = ["Hearing", "Affidavit", "Arguments", "Judgment", "Order", "Mention"];

const ENTRIES_KEY = "legaily.diaryEntries";

const BLANK_ENTRY = {
  matterNo: "",
  partyName: "",
  upcomingDate: "",
  upcomingTime: "",
  nextDate: "",
  stage: "",
  notes: "",
  document: null,
};

const readEntries = () => {
  try {
    const stored = JSON.parse(localStorage.getItem(ENTRIES_KEY));
    return Array.isArray(stored) ? stored : [];
  } catch {
    return [];
  }
};

const hearingStart = (entry) =>
  moment(
    `${entry.upcomingDate} ${entry.upcomingTime || "00:00"}`,
    "YYYY-MM-DD HH:mm"
  );

const AdvDiary = () => {
  // Entries used to live in useState alone and vanished on refresh — a diary
  // that forgets is worse than no diary. They persist to localStorage now;
  // Google Calendar (below) is the durable copy for anything pushed there.
  const [entries, setEntries] = useState(readEntries);
  const [newEntry, setNewEntry] = useState(BLANK_ENTRY);
  const [showForm, setShowForm] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [expandedEntries, setExpandedEntries] = useState([]);
  const [notice, setNotice] = useState("");

  const [googleEvents, setGoogleEvents] = useState([]);
  const [googleState, setGoogleState] = useState("idle"); // idle|busy|connected
  const [googleError, setGoogleError] = useState("");

  // --- persistence --------------------------------------------------------

  useEffect(() => {
    try {
      localStorage.setItem(ENTRIES_KEY, JSON.stringify(entries));
    } catch {
      // Attachments are stored as base64 data URLs and localStorage caps out
      // around 5MB, so a couple of PDFs can fill it. Save the entries
      // without their attachments rather than losing the entries entirely —
      // and say so, instead of failing silently.
      try {
        localStorage.setItem(
          ENTRIES_KEY,
          JSON.stringify(entries.map((e) => ({ ...e, document: null })))
        );
        setNotice(
          "Storage is full, so attachments were not saved. Entry details are safe; re-attach documents if you need them after a refresh."
        );
      } catch {
        setNotice("Could not save entries — browser storage is full.");
      }
    }
  }, [entries]);

  // --- google calendar ----------------------------------------------------

  const refreshGoogleEvents = useCallback(async () => {
    try {
      setGoogleEvents(await gcal.listEvents({ days: 90 }));
    } catch (err) {
      setGoogleError(err.message);
    }
  }, []);

  useEffect(() => {
    // Only attempt a silent reconnect if this browser connected before —
    // otherwise a first-time visitor gets an unexplained Google prompt.
    if (!gcal.isConfigured() || !gcal.wasConnected()) return;
    (async () => {
      try {
        await gcal.connect({ silent: true });
        setGoogleState("connected");
        await refreshGoogleEvents();
      } catch {
        // Consent lapsed; the user can reconnect from the panel.
        setGoogleState("idle");
      }
    })();
  }, [refreshGoogleEvents]);

  const handleConnect = async () => {
    setGoogleError("");
    setGoogleState("busy");
    try {
      await gcal.connect();
      setGoogleState("connected");
      await refreshGoogleEvents();
    } catch (err) {
      setGoogleError(err.message);
      setGoogleState("idle");
    }
  };

  const handleDisconnect = () => {
    gcal.disconnect();
    setGoogleEvents([]);
    setGoogleState("idle");
  };

  /** Push one entry to Google Calendar and remember its event id, so the
   *  same hearing is never created twice. */
  const pushToGoogle = async (entry) => {
    const start = hearingStart(entry);
    if (!start.isValid()) return entry;

    const created = await gcal.createEvent({
      title: `${entry.matterNo} — ${entry.partyName}`.trim(),
      description: [
        entry.stage && `Stage: ${entry.stage}`,
        entry.nextDate && `Next date: ${entry.nextDate}`,
        entry.notes,
        "Added from Legaily diary.",
      ]
        .filter(Boolean)
        .join("\n"),
      start: start.toDate(),
      end: start.clone().add(1, "hour").toDate(),
    });
    return { ...entry, googleEventId: created.id, googleLink: created.htmlLink };
  };

  // --- entries ------------------------------------------------------------

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setNewEntry((prev) => ({ ...prev, [name]: value }));
  };

  const handleFileUpload = (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (event) =>
      setNewEntry((prev) => ({
        ...prev,
        document: { name: file.name, content: event.target.result },
      }));
    reader.readAsDataURL(file);
  };

  const addEntry = async () => {
    if (!newEntry.matterNo.trim() || !newEntry.upcomingDate) {
      setNotice("A matter number and an upcoming date are required.");
      return;
    }

    setNotice("");
    let entry = { ...newEntry, id: Date.now() };

    if (googleState === "connected") {
      try {
        entry = await pushToGoogle(entry);
      } catch (err) {
        // The diary entry is the point; the calendar copy is a bonus.
        setGoogleError(`Saved locally, but not added to Google: ${err.message}`);
      }
    }

    setEntries((prev) => [...prev, entry]);
    setNewEntry(BLANK_ENTRY);
    setShowForm(false);
    if (googleState === "connected") refreshGoogleEvents();
  };

  const deleteEntry = (id) =>
    setEntries((prev) => prev.filter((e) => e.id !== id));

  const toggleEntryDetails = (id) =>
    setExpandedEntries((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );

  // --- documents ----------------------------------------------------------

  const documentBlob = (doc) => {
    if (!doc?.content) return null;
    const bytes = atob(doc.content.split(",")[1]);
    const buffer = new Uint8Array(bytes.length);
    for (let i = 0; i < bytes.length; i++) buffer[i] = bytes.charCodeAt(i);
    return new Blob([buffer], { type: "application/pdf" });
  };

  const viewDocument = (doc) => {
    const blob = documentBlob(doc);
    if (!blob) return setNotice("No document attached to this entry.");
    window.open(URL.createObjectURL(blob), "_blank", "noopener");
  };

  const downloadDocument = (doc) => {
    const blob = documentBlob(doc);
    if (!blob) return setNotice("No document attached to this entry.");
    const url = URL.createObjectURL(blob);
    const link = window.document.createElement("a");
    link.href = url;
    link.download = doc.name || "document.pdf";
    window.document.body.appendChild(link);
    link.click();
    window.document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  // --- derived ------------------------------------------------------------

  const calendarEvents = useMemo(() => {
    const diary = entries
      .map((entry) => {
        const start = hearingStart(entry);
        if (!start.isValid()) return null;
        return {
          id: entry.id,
          title: `${entry.matterNo} — ${entry.partyName}`.trim(),
          start: start.toDate(),
          end: start.clone().add(1, "hour").toDate(),
          source: "diary",
        };
      })
      .filter(Boolean);
    return [...diary, ...googleEvents];
  }, [entries, googleEvents]);

  const todayMatters = useMemo(
    () => entries.filter((e) => hearingStart(e).isSame(moment(), "day")),
    [entries]
  );

  const upcoming = useMemo(
    () =>
      entries
        .filter((e) => hearingStart(e).isAfter(moment(), "day"))
        .sort((a, b) => hearingStart(a) - hearingStart(b))
        .slice(0, 5),
    [entries]
  );

  const filteredEntries = useMemo(() => {
    const term = searchTerm.toLowerCase();
    return entries
      .filter(
        (e) =>
          e.matterNo.toLowerCase().includes(term) ||
          (e.partyName || "").toLowerCase().includes(term)
      )
      .sort((a, b) => hearingStart(b) - hearingStart(a));
  }, [entries, searchTerm]);

  const eventPropGetter = (event) => ({
    className: event.source === "google" ? "legaily-event-google" : "",
  });

  return (
    <div className="relative min-h-[92vh] w-full overflow-hidden bg-white p-6 font-poppins lg:min-h-[calc(100vh-72px)] lg:p-8">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-40 bottom-0 h-[472px] w-[547px] opacity-50"
        style={{
          background:
            "radial-gradient(closest-side, rgba(255,143,39,0.45), rgba(255,255,255,0) 100%)",
        }}
      />

      <div className="relative mx-auto max-w-[1360px]">
        {/* Header ---------------------------------------------------- */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold text-black">
              Advocate&apos;s Diary
            </h1>
            <p className="text-[14px] text-ink-muted">
              {entries.length} matter{entries.length === 1 ? "" : "s"} ·{" "}
              {todayMatters.length} today
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <GooglePanel
              state={googleState}
              onConnect={handleConnect}
              onDisconnect={handleDisconnect}
              eventCount={googleEvents.length}
            />
            <button
              onClick={() => setShowForm(true)}
              className="flex h-[42px] items-center gap-2 rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-6 text-[15px] font-bold text-white transition-opacity hover:opacity-90"
            >
              <Plus size={17} />
              New entry
            </button>
          </div>
        </div>

        {(notice || googleError) && (
          <div className="mt-4 flex items-start justify-between gap-4 rounded-[14px] bg-brand/5 px-4 py-3 text-[13px] text-ink-muted">
            <span>{notice || googleError}</span>
            <button
              onClick={() => {
                setNotice("");
                setGoogleError("");
              }}
              className="shrink-0 text-ink-faint hover:text-brand"
              aria-label="Dismiss"
            >
              <X size={15} />
            </button>
          </div>
        )}

        {/* Calendar + side panel ------------------------------------- */}
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <div className="rounded-[19px] border border-ink-faint/25 bg-white p-5 shadow-brand-card lg:col-span-2">
            <Calendar
              localizer={localizer}
              events={calendarEvents}
              startAccessor="start"
              endAccessor="end"
              style={{ height: 560 }}
              eventPropGetter={eventPropGetter}
              views={["month", "week", "day", "agenda"]}
              popup
              tooltipAccessor={(event) =>
                `${event.title}\n${moment(event.start).format("ddd D MMM, h:mm A")}`
              }
            />
            <div className="mt-3 flex flex-wrap items-center gap-4 text-[12px] text-ink-muted">
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-gradient-to-r from-brand-from to-brand-to" />
                Diary hearings
              </span>
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-gray-500" />
                Google Calendar
              </span>
            </div>
          </div>

          <div className="flex flex-col gap-6">
            <SidePanel title="Today" count={todayMatters.length}>
              {todayMatters.length === 0 ? (
                <p className="text-[14px] text-ink-muted">
                  Nothing listed for today.
                </p>
              ) : (
                todayMatters.map((m) => (
                  <MatterRow key={m.id} entry={m} highlight />
                ))
              )}
            </SidePanel>

            <SidePanel title="Next up" count={upcoming.length}>
              {upcoming.length === 0 ? (
                <p className="text-[14px] text-ink-muted">
                  No upcoming hearings scheduled.
                </p>
              ) : (
                upcoming.map((m) => <MatterRow key={m.id} entry={m} />)
              )}
            </SidePanel>

            {/* Sits under Next up in the same column rather than spanning the
                page below the calendar. Narrow, so the search goes on its own
                row and the list scrolls internally instead of running the
                column far past the calendar's height. */}
            <SidePanel title="All entries" count={entries.length}>
              <div className="relative">
                <Search
                  size={15}
                  className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-ink-faint"
                />
                <input
                  type="text"
                  placeholder="Search matter or party"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="h-[39px] w-full rounded-[20px] border-2 border-brand pl-10 pr-4 text-[14px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand"
                />
              </div>

              {filteredEntries.length === 0 ? (
                <p className="py-2 text-[14px] text-ink-muted">
                  {entries.length === 0
                    ? "No entries yet. Add your first matter with “New entry”."
                    : "No matters match that search."}
                </p>
              ) : (
                <div className="max-h-[420px] divide-y divide-ink-faint/20 overflow-y-auto">
                  {filteredEntries.map((entry) => (
                    <EntryRow
                      key={entry.id}
                      entry={entry}
                      expanded={expandedEntries.includes(entry.id)}
                      onToggle={() => toggleEntryDetails(entry.id)}
                      onView={() => viewDocument(entry.document)}
                      onDownload={() => downloadDocument(entry.document)}
                      onDelete={() => deleteEntry(entry.id)}
                    />
                  ))}
                </div>
              )}
            </SidePanel>
          </div>
        </div>

        {/* All entries ------------------------------------------------ */}
      </div>

      {showForm && (
        <EntryForm
          entry={newEntry}
          onChange={handleInputChange}
          onFile={handleFileUpload}
          onCancel={() => setShowForm(false)}
          onSave={addEntry}
          willSyncToGoogle={googleState === "connected"}
        />
      )}
    </div>
  );
};

/* ------------------------------------------------------------------ */

const GooglePanel = ({ state, onConnect, onDisconnect, eventCount }) => {
  if (!gcal.isConfigured()) {
    return (
      <span
        title="Set REACT_APP_GOOGLE_CLIENT_ID in legaily-frontend/.env.local — see src/api/googleCalendar.js"
        className="flex h-[42px] items-center gap-2 rounded-pill border border-ink-faint/40 px-4 text-[13px] text-ink-faint"
      >
        <CalendarDays size={15} />
        Google Calendar not configured
      </span>
    );
  }

  if (state === "connected") {
    return (
      <div className="flex h-[42px] items-center gap-3 rounded-pill border border-green-600/40 bg-green-50 px-4 text-[13px] text-green-800">
        <Check size={15} />
        <span>
          Google Calendar connected
          {eventCount > 0 && ` · ${eventCount} events`}
        </span>
        <button
          onClick={onDisconnect}
          className="font-semibold text-green-900 underline-offset-2 hover:underline"
        >
          Disconnect
        </button>
      </div>
    );
  }

  return (
    <button
      onClick={onConnect}
      disabled={state === "busy"}
      className="flex h-[42px] items-center gap-2 rounded-pill border-2 border-brand px-5 text-[14px] font-semibold text-brand transition-colors hover:bg-brand/5 disabled:cursor-wait disabled:opacity-60"
    >
      {state === "busy" ? (
        <Loader2 size={15} className="animate-spin" />
      ) : (
        <CalendarDays size={15} />
      )}
      Connect Google Calendar
    </button>
  );
};

const SidePanel = ({ title, count, children }) => (
  <div className="rounded-[19px] border border-ink-faint/25 bg-white p-5 shadow-brand-card">
    <h2 className="mb-3 flex items-center gap-2 text-[16px] font-semibold text-ink">
      {title}
      {count > 0 && (
        <span className="rounded-full bg-brand/10 px-2 py-0.5 text-[12px] font-bold text-brand">
          {count}
        </span>
      )}
    </h2>
    <div className="space-y-3">{children}</div>
  </div>
);

const MatterRow = ({ entry, highlight }) => (
  <div
    className={`rounded-[14px] px-3 py-2 ${
      highlight ? "bg-brand/5" : "bg-ink-faint/5"
    }`}
  >
    <p className="text-[14px] font-semibold text-ink">
      {entry.matterNo}
      {entry.partyName && ` — ${entry.partyName}`}
    </p>
    <p className="text-[12px] text-ink-muted">
      {hearingStart(entry).isValid()
        ? hearingStart(entry).format("ddd D MMM · h:mm A")
        : entry.upcomingDate}
      {entry.stage && ` · ${entry.stage}`}
    </p>
  </div>
);

const EntryRow = ({ entry, expanded, onToggle, onView, onDownload, onDelete }) => (
  <div className="py-3">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0">
        <h3 className="truncate text-[15px] font-semibold text-ink">
          {entry.matterNo}
          {entry.partyName && ` — ${entry.partyName}`}
        </h3>
        <p className="text-[12px] text-ink-muted">
          {hearingStart(entry).isValid()
            ? hearingStart(entry).format("ddd D MMM YYYY · h:mm A")
            : "No date set"}
          {entry.stage && ` · ${entry.stage}`}
          {entry.googleEventId && " · in Google Calendar"}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-3 text-[13px]">
        <button
          onClick={onToggle}
          className="font-semibold text-brand hover:underline"
        >
          {expanded ? "Hide" : "Details"}
        </button>
        <button onClick={onDelete} className="text-ink-faint hover:text-red-500">
          Delete
        </button>
      </div>
    </div>

    {expanded && (
      // Single column on purpose: this panel is roughly a third of the page
      // wide, and Tailwind's breakpoints watch the viewport, not the
      // container — a `sm:grid-cols-2` here would split ~420px in half.
      <div className="mt-3 grid gap-2 rounded-[14px] bg-ink-faint/5 p-4 text-[13px] text-ink">
        <Detail label="Next date" value={entry.nextDate || "—"} />
        <Detail label="Stage" value={entry.stage || "—"} />
        <Detail label="Notes" value={entry.notes || "—"} />
        <div className="flex flex-wrap items-center gap-3">
          {entry.document ? (
            <>
              <button
                onClick={onView}
                className="inline-flex items-center gap-1 font-semibold text-brand hover:underline"
              >
                <Eye size={14} /> View {entry.document.name}
              </button>
              <button
                onClick={onDownload}
                className="inline-flex items-center gap-1 font-semibold text-brand hover:underline"
              >
                <Download size={14} /> Download
              </button>
            </>
          ) : (
            <span className="text-ink-muted">No document attached.</span>
          )}
          {entry.googleLink && (
            <a
              href={entry.googleLink}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-ink-muted hover:text-brand"
            >
              Open in Google Calendar <ExternalLink size={13} />
            </a>
          )}
        </div>
      </div>
    )}
  </div>
);

const Detail = ({ label, value }) => (
  <p>
    <span className="font-semibold text-ink-muted">{label}: </span>
    <span className="whitespace-pre-wrap">{value}</span>
  </p>
);

const field =
  "h-[41px] w-full rounded-[20px] border-2 border-brand px-4 text-[14px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand";

const EntryForm = ({ entry, onChange, onFile, onCancel, onSave, willSyncToGoogle }) => (
  <div
    className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
    onClick={onCancel}
  >
    <div
      className="max-h-full w-full max-w-[560px] overflow-y-auto rounded-[24px] bg-white p-6 shadow-brand-glow"
      onClick={(e) => e.stopPropagation()}
    >
      <div className="flex items-center justify-between">
        <h2 className="text-[20px] font-bold text-black">New diary entry</h2>
        <button
          onClick={onCancel}
          aria-label="Close"
          className="text-ink-faint hover:text-brand"
        >
          <X size={20} />
        </button>
      </div>

      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        <input
          className={field}
          name="matterNo"
          placeholder="Matter number *"
          value={entry.matterNo}
          onChange={onChange}
        />
        <input
          className={field}
          name="partyName"
          placeholder="Party name"
          value={entry.partyName}
          onChange={onChange}
        />

        <label className="text-[12px] text-ink-muted">
          Hearing date *
          <input
            className={`${field} mt-1`}
            type="date"
            name="upcomingDate"
            value={entry.upcomingDate}
            onChange={onChange}
          />
        </label>
        <label className="text-[12px] text-ink-muted">
          {/* The old form paired this with a separate AM/PM select. That was
              actively harmful: <input type="time"> already returns 24-hour
              "HH:mm", so picking 14:30 and "PM" parsed as "14:30 PM" against
              a 12-hour format and stored "Invalid date". */}
          Hearing time
          <input
            className={`${field} mt-1`}
            type="time"
            name="upcomingTime"
            value={entry.upcomingTime}
            onChange={onChange}
          />
        </label>

        <label className="text-[12px] text-ink-muted">
          Next date
          <input
            className={`${field} mt-1`}
            type="date"
            name="nextDate"
            value={entry.nextDate}
            onChange={onChange}
          />
        </label>
        <label className="text-[12px] text-ink-muted">
          Stage
          <select
            className={`${field} mt-1`}
            name="stage"
            value={entry.stage}
            onChange={onChange}
          >
            <option value="">Select stage</option>
            {STAGES.map((stage) => (
              <option key={stage} value={stage}>
                {stage}
              </option>
            ))}
          </select>
        </label>

        <textarea
          className="min-h-[90px] w-full rounded-[20px] border-2 border-brand px-4 py-3 text-[14px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand sm:col-span-2"
          name="notes"
          placeholder="Additional notes"
          value={entry.notes}
          onChange={onChange}
        />

        <div className="sm:col-span-2">
          <input
            type="file"
            accept="application/pdf"
            onChange={onFile}
            className="w-full text-[13px] text-ink-muted file:mr-3 file:rounded-pill file:border-0 file:bg-brand/10 file:px-4 file:py-2 file:text-[13px] file:font-semibold file:text-brand hover:file:bg-brand/20"
          />
          {entry.document && (
            <p className="mt-2 text-[13px] text-ink-muted">
              Attached: {entry.document.name}
            </p>
          )}
        </div>
      </div>

      <div className="mt-6 flex items-center justify-between gap-3">
        <p className="text-[12px] text-ink-muted">
          {willSyncToGoogle
            ? "Will also be added to your Google Calendar."
            : "Saved on this device only."}
        </p>
        <div className="flex gap-3">
          <button
            onClick={onCancel}
            className="h-[42px] rounded-pill border border-ink-muted px-5 text-[15px] font-semibold text-ink transition-colors hover:bg-black/5"
          >
            Cancel
          </button>
          <button
            onClick={onSave}
            className="h-[42px] rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-6 text-[15px] font-bold text-white transition-opacity hover:opacity-90"
          >
            Save entry
          </button>
        </div>
      </div>
    </div>
  </div>
);

export default AdvDiary;
