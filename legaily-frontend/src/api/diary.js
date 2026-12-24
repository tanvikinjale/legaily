// What the diary page works out from the matters: which hearings are today,
// which matters still need a next date, and what Google Calendar should say.
import moment from "moment";

export const STAGES = ["Hearing", "Affidavit", "Arguments", "Judgment", "Order", "Mention"];

export const todayString = () => moment().format("YYYY-MM-DD");

export const newHearing = (fields = {}) => ({
  id: crypto.randomUUID().replace(/-/g, ""),
  date: "",
  time: "",
  stage: "",
  outcome: "",
  google_event_id: "",
  google_sent: "",
  ...fields,
});

export const newMatter = (date = "") => ({
  id: crypto.randomUUID(),
  matter_no: "",
  party_name: "",
  notes: "",
  closed: false,
  hearings: [newHearing({ date })],
  revision: 0,
});

export const matterTitle = (matter) =>
  [matter.matter_no, matter.party_name].filter(Boolean).join(" — ");

export const formatHearing = ({ date, time }, dateFormat = "ddd D MMM YYYY") =>
  time
    ? moment(`${date} ${time}`, "YYYY-MM-DD HH:mm").format(`${dateFormat} · h:mm A`)
    : moment(date, "YYYY-MM-DD").format(dateFormat);

const inOrder = (a, b) => `${a.date} ${a.time}`.localeCompare(`${b.date} ${b.time}`);

export const lastHearing = (matter) => [...matter.hearings].sort(inOrder).pop();

/** Every hearing with its matter, earliest first. */
export const allHearings = (matters) =>
  matters
    .flatMap((matter) => matter.hearings.map((hearing) => ({ matter, hearing })))
    .sort((a, b) => inOrder(a.hearing, b.hearing));

/** The last date has passed and there is no later one: easy to lose track of. */
export const needsNextDate = (matter, today) =>
  !matter.closed && lastHearing(matter).date < today;

/** A hearing has been reached and nothing follows it yet. */
export const canRecordOutcome = (matter, today) =>
  !matter.closed && lastHearing(matter).date <= today;

/** After a hearing: what happened, then a next hearing, "waiting" or "closed". */
export const recordOutcome = (matter, { outcome, then, next }) => {
  const last = lastHearing(matter);
  const hearings = matter.hearings.map((h) => (h.id === last.id ? { ...h, outcome } : h));
  if (then === "next") hearings.push(newHearing(next));
  return { ...matter, hearings, closed: then === "closed" };
};

// --- Google Calendar --------------------------------------------------------

/** What the Google event should contain. Stored after sending, so a later
 *  change shows up as a difference and is sent again. */
export const googleContent = (matter, hearing) =>
  JSON.stringify([
    matterTitle(matter),
    hearing.date,
    hearing.time,
    hearing.stage,
  ]);

/** Hearings from today on that Google doesn't have, or has an old copy of. */
export const waitingForGoogle = (matters, today) =>
  allHearings(matters).filter(
    ({ matter, hearing }) =>
      hearing.date >= today && hearing.google_sent !== googleContent(matter, hearing)
  );

const withoutGoogle = (matter) =>
  JSON.stringify({
    ...matter,
    revision: 0,
    hearings: matter.hearings.map((h) => ({ ...h, google_event_id: "", google_sent: "" })),
  });

/** A form was opened on `base` and changed into `edited`. If, meanwhile, only
 *  the Google details of the matter were saved, carry those over, so our own
 *  background sync doesn't count as someone else's change. */
export const keepGoogleDetails = (base, edited, current) => {
  if (!current || current.revision === edited.revision) return edited;
  if (withoutGoogle(current) !== withoutGoogle(base)) return edited;
  const byId = new Map(current.hearings.map((h) => [h.id, h]));
  return {
    ...edited,
    revision: current.revision,
    hearings: edited.hearings.map((h) => {
      const { google_event_id, google_sent } = byId.get(h.id) || h;
      return { ...h, google_event_id, google_sent };
    }),
  };
};

// --- entries from before the diary was saved to the account -------------------

const OLD_KEY = "legaily.diaryEntries";

export const readOldEntries = () => {
  try {
    const stored = JSON.parse(localStorage.getItem(OLD_KEY));
    return Array.isArray(stored) ? stored : [];
  } catch {
    return [];
  }
};

export const removeOldEntry = (id) => {
  const rest = readOldEntries().filter((entry) => entry.id !== id);
  if (rest.length) localStorage.setItem(OLD_KEY, JSON.stringify(rest));
  else localStorage.removeItem(OLD_KEY);
};

const isDate = (value) => moment(value, "YYYY-MM-DD", true).isValid();

/** An old entry as a matter, or null if it has no usable date. Ids come from
 *  the entry, so adding it a second time can't make a copy. */
export const fromOldEntry = (entry) => {
  const stage = entry.stage || "";
  const hearings = [];
  if (isDate(entry.upcomingDate)) {
    hearings.push(
      newHearing({
        id: `old${entry.id}a`,
        date: entry.upcomingDate,
        time: /^([01]\d|2[0-3]):[0-5]\d$/.test(entry.upcomingTime) ? entry.upcomingTime : "",
        stage,
        google_event_id: entry.googleEventId || "",
      })
    );
  }
  if (isDate(entry.nextDate) && entry.nextDate !== entry.upcomingDate) {
    hearings.push(newHearing({ id: `old${entry.id}b`, date: entry.nextDate }));
  }
  if (!hearings.length) return null;
  return {
    id: `old-${entry.id}`,
    matter_no: (entry.matterNo || "").trim().slice(0, 120) || "No number",
    party_name: (entry.partyName || "").slice(0, 200),
    notes: (entry.notes || "").slice(0, 5000),
    closed: false,
    hearings,
    revision: 0,
  };
};
