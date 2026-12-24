import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Calendar, momentLocalizer } from "react-big-calendar";
import moment from "moment";
import { AlertCircle, CalendarDays, Check, Loader2, Plus, Search, X } from "lucide-react";
import "react-big-calendar/lib/css/react-big-calendar.css";
import "../styles/calendar.css";
import { useAuth } from "../auth/AuthContext";
import * as gcal from "../api/googleCalendar";
import * as files from "../api/diaryFiles";
import useDiary from "../api/useDiary";
import {
  allHearings,
  formatHearing,
  fromOldEntry,
  googleContent,
  keepGoogleDetails,
  lastHearing,
  matterTitle,
  needsNextDate,
  newMatter,
  readOldEntries,
  recordOutcome,
  removeOldEntry,
  todayString,
  waitingForGoogle,
} from "../api/diary";
import { MatterDetails, MatterForm, OutcomeForm } from "./DiaryDialogs";

const localizer = momentLocalizer(moment);

const AdvDiary = () => {
  const userId = useAuth().user?.uid;
  const diary = useDiary(userId);
  const matters = useMemo(() => diary.matters || [], [diary.matters]);
  const today = todayString();

  // {type: "details"|"edit"|"outcome", matter}
  const [dialog, setDialog] = useState(null);
  const [withFile, setWithFile] = useState([]); // ids of matters with a PDF here
  const [searchTerm, setSearchTerm] = useState("");
  const [notice, setNotice] = useState("");
  const google = useGoogleSync(userId, diary, setNotice);

  useEffect(() => {
    if (!userId) return;
    files.listFiles(userId).then(setWithFile, () => {});
  }, [userId]);

  // --- saving -------------------------------------------------------------

  const saveMatter = async (base, edited, file) => {
    await google.settled();
    const current = diary.latest.current.find((m) => m.id === base.id);
    const saved = await diary.save(keepGoogleDetails(base, edited, current));
    setDialog(null);
    setNotice("");

    const kept = new Set(saved.hearings.map((h) => h.id));
    google.removeEvents(base.hearings.filter((h) => !kept.has(h.id)));
    google.sync();

    if (file === undefined) return;
    try {
      if (file) await files.saveFile(userId, saved.id, file.name, file);
      else await files.removeFile(userId, saved.id);
      setWithFile(await files.listFiles(userId));
    } catch {
      setNotice("The matter is saved, but its PDF could not be stored in this browser.");
    }
  };

  const deleteMatter = async (matter) => {
    await google.settled();
    const current = diary.latest.current.find((m) => m.id === matter.id) || matter;
    await diary.remove(matter.id);
    setDialog(null);
    google.removeEvents(current.hearings);
    files.removeFile(userId, matter.id).catch(() => {});
    setWithFile((prev) => prev.filter((id) => id !== matter.id));
  };

  // --- PDFs ---------------------------------------------------------------

  const openFile = async (matter, download) => {
    const stored = await files.readFile(userId, matter.id).catch(() => null);
    if (!stored) {
      setNotice("That PDF is no longer in this browser.");
      return;
    }
    const url = URL.createObjectURL(new Blob([stored.blob], { type: "application/pdf" }));
    const link = document.createElement("a");
    link.href = url;
    if (download) link.download = stored.name;
    else link.target = "_blank";
    link.rel = "noopener";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  };

  // --- what to show -------------------------------------------------------

  const hearings = useMemo(() => allHearings(matters), [matters]);
  const todays = hearings.filter(({ hearing }) => hearing.date === today);
  const upcoming = hearings.filter(({ hearing }) => hearing.date > today).slice(0, 5);
  const late = matters
    .filter((m) => needsNextDate(m, today))
    .sort((a, b) => lastHearing(a).date.localeCompare(lastHearing(b).date));

  const calendarEvents = useMemo(() => {
    const own = new Set();
    const events = hearings.map(({ matter, hearing }) => {
      own.add(hearing.id).add(hearing.google_event_id);
      const start = moment(`${hearing.date} ${hearing.time || "00:00"}`, "YYYY-MM-DD HH:mm");
      return {
        id: hearing.id,
        title: matterTitle(matter),
        start: start.toDate(),
        end: hearing.time ? start.clone().add(1, "hour").toDate() : start.toDate(),
        allDay: !hearing.time,
        when: formatHearing(hearing),
        matter,
        past: hearing.date < today,
      };
    });
    // Hearings we sent to Google come back with its events: show them once.
    return [...events, ...google.events.filter((event) => !own.has(event.id))];
  }, [hearings, google.events, today]);

  const listed = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    return matters
      .filter((m) => matterTitle(m).toLowerCase().includes(term))
      .sort(
        (a, b) => a.closed - b.closed || lastHearing(b).date.localeCompare(lastHearing(a).date)
      );
  }, [matters, searchTerm]);

  const show = (matter) => setDialog({ type: "details", matter });
  // The details stay current if the matter is refreshed behind them.
  const shown = dialog && (matters.find((m) => m.id === dialog.matter.id) || dialog.matter);

  return (
    <div className="relative min-h-[92vh] w-full overflow-hidden bg-white p-4 font-poppins sm:p-6 lg:min-h-[calc(100vh-72px)] lg:p-8">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-40 bottom-0 h-[472px] w-[547px] opacity-50"
        style={{
          background:
            "radial-gradient(closest-side, rgba(255,143,39,0.45), rgba(255,255,255,0) 100%)",
        }}
      />

      <div className="relative mx-auto max-w-[1360px]">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold text-black">Advocate&apos;s Diary</h1>
            <p className="text-[14px] text-ink-muted">
              {diary.matters === null
                ? "Loading…"
                : `${matters.length} matter${matters.length === 1 ? "" : "s"} · ${todays.length} today`}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <GooglePanel google={google} />
            <button
              onClick={() => setDialog({ type: "edit", matter: newMatter() })}
              disabled={diary.matters === null}
              className="flex h-[42px] items-center gap-2 rounded-pill bg-brand-gradient px-6 text-[15px] font-bold text-white transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <Plus size={17} />
              New matter
            </button>
          </div>
        </div>

        {diary.failed && (
          <p role="alert" className="mt-4 rounded-[14px] bg-red-50 px-4 py-3 text-[13px] text-red-700">
            {diary.matters === null
              ? "Could not load your diary. "
              : "Could not refresh your diary, so this may be out of date. "}
            <button onClick={diary.load} className="font-semibold underline">
              Try again
            </button>
          </p>
        )}

        {notice && (
          <div
            role="status"
            className="mt-4 flex items-start justify-between gap-4 rounded-[14px] bg-brand/5 px-4 py-3 text-[13px] text-ink"
          >
            <span>{notice}</span>
            <button
              onClick={() => setNotice("")}
              className="shrink-0 text-ink-muted hover:text-brand"
              aria-label="Dismiss"
            >
              <X size={15} />
            </button>
          </div>
        )}

        {diary.matters !== null && (
          <OldEntries
            userId={userId}
            diary={diary}
            onDone={async () => {
              setWithFile(await files.listFiles(userId).catch(() => []));
              google.sync();
            }}
          />
        )}

        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <div className="rounded-[19px] border border-ink-faint/25 bg-white p-3 shadow-brand-card sm:p-5 lg:col-span-2">
            <Calendar
              localizer={localizer}
              events={calendarEvents}
              startAccessor="start"
              endAccessor="end"
              style={{ height: 620 }}
              eventPropGetter={(event) => ({
                className:
                  event.source === "google"
                    ? "legaily-event-google"
                    : event.past
                      ? "legaily-event-past"
                      : "",
              })}
              views={["month", "week", "day", "agenda"]}
              popup
              selectable={diary.matters !== null}
              onSelectSlot={({ start }) =>
                setDialog({
                  type: "edit",
                  matter: newMatter(moment(start).format("YYYY-MM-DD")),
                })
              }
              onSelectEvent={(event) =>
                event.matter
                  ? show(event.matter)
                  : window.open(event.htmlLink, "_blank", "noopener")
              }
              tooltipAccessor={(event) =>
                `${event.title}\n${
                  event.when ||
                  moment(event.start).format(event.allDay ? "ddd D MMM" : "ddd D MMM, h:mm A")
                }`
              }
            />
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-ink-muted">
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-brand-gradient" />
                Your hearings
              </span>
              {google.events.length > 0 && (
                <span className="flex items-center gap-2">
                  <span className="h-3 w-3 rounded bg-gray-500" />
                  Google Calendar
                </span>
              )}
              <span>Click a day to add a matter.</span>
            </div>
          </div>

          <div className="flex min-w-0 flex-col gap-6">
            {late.length > 0 && (
              <SidePanel title="Needs a next date" count={late.length} icon={AlertCircle}>
                <div className="max-h-[300px] space-y-3 overflow-y-auto">
                  {late.map((matter) => (
                    <div key={matter.id} className="rounded-[14px] bg-red-50 px-3 py-2">
                      <button
                        onClick={() => show(matter)}
                        className="block w-full truncate text-left text-[14px] font-semibold text-ink hover:underline"
                      >
                        {matterTitle(matter)}
                      </button>
                      <p className="flex flex-wrap justify-between gap-x-3 text-[12px] text-ink-muted">
                        Last heard {formatHearing({ date: lastHearing(matter).date })}
                        <button
                          onClick={() => setDialog({ type: "outcome", matter })}
                          className="font-semibold text-brand hover:underline"
                        >
                          Record outcome
                        </button>
                      </p>
                    </div>
                  ))}
                </div>
              </SidePanel>
            )}

            <SidePanel title="Today" count={todays.length}>
              {todays.length === 0 && <Empty>Nothing listed for today.</Empty>}
              {todays.map((item) => (
                <HearingRow key={item.hearing.id} {...item} highlight onOpen={show} />
              ))}
            </SidePanel>

            <SidePanel title="Next up" count={upcoming.length}>
              {upcoming.length === 0 && <Empty>No upcoming hearings.</Empty>}
              {upcoming.map((item) => (
                <HearingRow key={item.hearing.id} {...item} onOpen={show} />
              ))}
            </SidePanel>

            <SidePanel title="All matters" count={matters.length}>
              <div className="relative">
                <Search
                  size={15}
                  className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-ink-faint"
                />
                <input
                  type="search"
                  aria-label="Search matter or party"
                  placeholder="Search matter or party"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="h-[39px] w-full rounded-[20px] border-2 border-brand pl-10 pr-4 text-[14px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand"
                />
              </div>
              {diary.matters !== null && listed.length === 0 && (
                <Empty>
                  {matters.length === 0
                    ? "No matters yet. Add your first with “New matter”."
                    : "No matters match that search."}
                </Empty>
              )}
              <div className="max-h-[420px] divide-y divide-ink-faint/20 overflow-y-auto">
                {listed.map((matter) => (
                  <button
                    key={matter.id}
                    onClick={() => show(matter)}
                    className="block w-full rounded-[8px] px-1 py-2.5 text-left hover:bg-ink-faint/5"
                  >
                    <span className="block truncate text-[14px] font-semibold text-ink">
                      {matterTitle(matter)}
                    </span>
                    <span className="block text-[12px] text-ink-muted">
                      {matter.closed ? "Closed · last " : ""}
                      {formatHearing(lastHearing(matter))}
                    </span>
                  </button>
                ))}
              </div>
            </SidePanel>
          </div>
        </div>
      </div>

      {dialog?.type === "details" && (
        <MatterDetails
          matter={shown}
          hasFile={withFile.includes(shown.id)}
          onRecord={() => setDialog({ type: "outcome", matter: shown })}
          onEdit={() => setDialog({ type: "edit", matter: shown })}
          onReopen={() => saveMatter(shown, { ...shown, closed: false })}
          onDelete={() => deleteMatter(shown)}
          onViewFile={() => openFile(shown, false)}
          onDownloadFile={() => openFile(shown, true)}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.type === "edit" && (
        <MatterForm
          matter={dialog.matter}
          hasFile={withFile.includes(dialog.matter.id)}
          onSave={(edited, file) => saveMatter(dialog.matter, edited, file)}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.type === "outcome" && (
        <OutcomeForm
          matter={dialog.matter}
          onSave={(answer) => saveMatter(dialog.matter, recordOutcome(dialog.matter, answer))}
          onClose={() => setDialog(null)}
        />
      )}
    </div>
  );
};

/* Google Calendar ---------------------------------------------------- */

/** Keeps Google Calendar in step: upcoming hearings are sent when connected,
 *  and whatever changed while it wasn't is sent on reconnecting. The diary
 *  itself never waits for Google. */
const useGoogleSync = (userId, diary, setNotice) => {
  const [state, setState] = useState("off"); // off|busy|connected|expired
  const [events, setEvents] = useState([]);
  const running = useRef(Promise.resolve());
  const { latest, save } = diary;
  const loaded = diary.matters !== null;

  const run = useCallback(
    (action) => {
      running.current = running.current.then(async () => {
        if (!gcal.isConnected()) return;
        try {
          await action();
        } catch (err) {
          setNotice(`Your diary is saved, but Google Calendar was not updated: ${err.message}`);
        }
        if (!gcal.isConnected()) setState("expired");
      });
      return running.current;
    },
    [setNotice]
  );

  const sync = useCallback(
    () =>
      run(async () => {
        const waiting = waitingForGoogle(latest.current, todayString());
        for (const id of new Set(waiting.map(({ matter }) => matter.id))) {
          const { matter } = waiting.find((item) => item.matter.id === id);
          const sent = new Map();
          for (const { hearing } of waiting.filter((item) => item.matter.id === id)) {
            const eventId = await gcal.saveEvent({
              hearingId: hearing.id,
              eventId: hearing.google_event_id,
              title: matterTitle(matter),
              description: [hearing.stage && `Stage: ${hearing.stage}`, "Added from Legaily."]
                .filter(Boolean)
                .join("\n"),
              date: hearing.date,
              time: hearing.time,
            });
            sent.set(hearing.id, {
              google_event_id: eventId,
              google_sent: googleContent(matter, hearing),
            });
          }
          await save({
            ...matter,
            hearings: matter.hearings.map((h) => ({ ...h, ...sent.get(h.id) })),
          });
        }
        setEvents(await gcal.listEvents({ days: 90 }));
      }),
    [run, latest, save]
  );

  const removeEvents = (hearings) => {
    const ids = hearings.map((h) => h.google_event_id).filter(Boolean);
    if (!ids.length) return;
    if (!gcal.isConnected()) {
      setNotice(
        "Google Calendar isn't connected, so the hearing is still there. Delete it in Google Calendar too."
      );
      return;
    }
    run(async () => {
      for (const id of ids) await gcal.deleteEvent(id);
      setEvents((prev) => prev.filter((event) => !ids.includes(event.id)));
    });
  };

  const connect = useCallback(
    async (silent) => {
      setState("busy");
      try {
        await gcal.connect({ silent });
        setState("connected");
        await sync();
      } catch (err) {
        setState(gcal.wasConnected() ? "expired" : "off");
        if (!silent) setNotice(`Could not connect Google Calendar: ${err.message}`);
      }
    },
    [sync, setNotice]
  );

  // Reconnect without asking, only if this account connected here before.
  const tried = useRef("");
  useEffect(() => {
    if (!userId || !loaded || !gcal.isConfigured() || tried.current === userId) return;
    tried.current = userId;
    gcal.setAccount(userId);
    if (gcal.isConnected()) {
      setState("connected");
      sync();
    } else if (gcal.wasConnected()) connect(true);
  }, [userId, loaded, connect, sync]);

  // Google's permission lasts about an hour. Say so when it ends.
  useEffect(() => {
    if (state !== "connected") return undefined;
    const timer = setTimeout(() => setState("expired"), gcal.timeLeft());
    return () => clearTimeout(timer);
  }, [state]);

  return {
    state,
    events,
    waiting: loaded ? waitingForGoogle(diary.matters, todayString()).length : 0,
    connect: () => connect(false),
    reconnect: () => connect(true),
    disconnect: () => {
      gcal.disconnect();
      setEvents([]);
      setState("off");
    },
    sync,
    removeEvents,
    /** Waits for a send in progress, but not for long: the diary comes first. */
    settled: () =>
      Promise.race([running.current, new Promise((resolve) => setTimeout(resolve, 3000))]),
  };
};

const GooglePanel = ({ google }) => {
  if (!gcal.isConfigured()) {
    return (
      <span
        title="Set REACT_APP_GOOGLE_CLIENT_ID in legaily-frontend/.env.local — see src/api/googleCalendar.js"
        className="flex h-[42px] items-center gap-2 rounded-pill border border-ink-faint/40 px-4 text-[13px] text-ink-muted"
      >
        <CalendarDays size={15} />
        Google Calendar not configured
      </span>
    );
  }

  if (google.state === "connected") {
    return (
      <div className="flex min-h-[42px] items-center gap-3 rounded-pill border border-green-600/40 bg-green-50 px-4 text-[13px] text-green-800">
        <Check size={15} />
        Google Calendar connected
        <button
          onClick={google.disconnect}
          className="font-semibold text-green-900 underline-offset-2 hover:underline"
        >
          Disconnect
        </button>
      </div>
    );
  }

  const busy = google.state === "busy";
  const expired = google.state === "expired";
  return (
    <button
      onClick={expired ? google.reconnect : google.connect}
      disabled={busy}
      title="Your upcoming hearings are copied to your Google Calendar, with reminders. Notes and outcomes are not."
      className="flex min-h-[42px] items-center gap-2 rounded-pill border-2 border-brand px-5 text-[14px] font-semibold text-brand transition-colors hover:bg-brand/5 disabled:cursor-wait disabled:opacity-60"
    >
      {busy ? <Loader2 size={15} className="animate-spin" /> : <CalendarDays size={15} />}
      {expired ? "Reconnect Google Calendar" : "Connect Google Calendar"}
      {expired && google.waiting > 0 && ` (${google.waiting} to send)`}
    </button>
  );
};

/* Entries from before the diary was saved to the account --------------- */

const OldEntries = ({ userId, diary, onDone }) => {
  const [entries, setEntries] = useState(readOldEntries);
  const [open, setOpen] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!entries.length || hidden) return null;

  const add = async () => {
    setBusy(true);
    setError("");
    let undated = 0;
    try {
      for (const entry of entries) {
        const matter = fromOldEntry(entry);
        if (!matter) {
          undated++;
          continue;
        }
        if (entry.document?.content) {
          await files.saveFile(
            userId,
            matter.id,
            entry.document.name || "document.pdf",
            files.fromDataUrl(entry.document.content)
          );
        }
        // Already added earlier, and perhaps edited since: leave that one.
        if (!diary.latest.current.some((m) => m.id === matter.id)) await diary.save(matter);
        // Only now that it is safe in the account.
        removeOldEntry(entry.id);
      }
      if (undated) setError(`${undated} could not be added, because they have no valid date.`);
    } catch (err) {
      setError(`Not everything was added: ${err.message}`);
    }
    setEntries(readOldEntries());
    setBusy(false);
    onDone();
  };

  const count = entries.length;
  return (
    <div className="mt-4 rounded-[14px] border border-brand/30 bg-brand/5 px-4 py-3 text-[13px] text-ink">
      <p>
        {count === 1 ? "1 diary entry is" : `${count} diary entries are`} saved only in this
        browser. If {count === 1 ? "it is" : "they are"} yours, add{" "}
        {count === 1 ? "it" : "them"} to your account to see{" "}
        {count === 1 ? "it" : "them"} on every device.
      </p>
      {open && (
        <ul className="mt-2 list-disc pl-5 text-ink-muted">
          {entries.map((entry) => (
            <li key={entry.id}>
              {[entry.matterNo, entry.partyName, entry.upcomingDate].filter(Boolean).join(" — ")}
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="mt-2 text-red-700">
          {error}
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 font-semibold">
        <button onClick={add} disabled={busy} className="flex items-center gap-1.5 text-brand hover:underline">
          {busy && <Loader2 size={13} className="animate-spin" />}
          Add to my account
        </button>
        <button onClick={() => setOpen(!open)} className="text-ink-muted hover:underline">
          {open ? "Hide" : "Show"} {count === 1 ? "it" : "them"}
        </button>
        <button onClick={() => setHidden(true)} className="text-ink-muted hover:underline">
          Not now
        </button>
      </div>
    </div>
  );
};

/* Small pieces --------------------------------------------------------- */

const SidePanel = ({ title, count, icon: Icon, children }) => (
  <div className="rounded-[19px] border border-ink-faint/25 bg-white p-5 shadow-brand-card">
    <h2 className="mb-3 flex items-center gap-2 text-[16px] font-semibold text-ink">
      {Icon && <Icon size={17} className="text-red-600" />}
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

const Empty = ({ children }) => <p className="text-[14px] text-ink-muted">{children}</p>;

const HearingRow = ({ matter, hearing, highlight, onOpen }) => (
  <button
    onClick={() => onOpen(matter)}
    className={`block w-full rounded-[14px] px-3 py-2 text-left transition-colors hover:bg-brand/10 ${
      highlight ? "bg-brand/5" : "bg-ink-faint/5"
    }`}
  >
    <span className="block truncate text-[14px] font-semibold text-ink">
      {matterTitle(matter)}
    </span>
    <span className="block text-[12px] text-ink-muted">
      {formatHearing(hearing, "ddd D MMM")}
      {hearing.stage && ` · ${hearing.stage}`}
    </span>
  </button>
);

export default AdvDiary;
