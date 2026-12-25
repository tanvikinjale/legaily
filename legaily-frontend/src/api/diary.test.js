import {
  allHearings,
  canRecordOutcome,
  formatHearing,
  fromOldEntry,
  googleContent,
  keepGoogleDetails,
  needsNextDate,
  recordOutcome,
  waitingForGoogle,
} from "./diary";

const TODAY = "2026-12-25";
let ids = 0;
beforeAll(() => {
  Object.defineProperty(window, "crypto", {
    configurable: true,
    value: { randomUUID: () => `0000-${++ids}` },
  });
});

const hearing = (date, fields = {}) => ({ id: `h${date}`, date, time: "", stage: "", outcome: "", google_event_id: "", google_sent: "", ...fields });
const matter = (hearings, fields = {}) => ({ id: "m", matter_no: "CS 1", party_name: "Sharma", notes: "", closed: false, revision: 1, hearings, ...fields });

test("a matter needs a next date once its last hearing has passed", () => {
  expect(needsNextDate(matter([hearing("2026-12-24")]), TODAY)).toBe(true);
  expect(needsNextDate(matter([hearing("2026-12-24")], { closed: true }), TODAY)).toBe(false);
  expect(needsNextDate(matter([hearing("2027-01-05"), hearing("2026-12-24")]), TODAY)).toBe(false);
  // Today's hearing can be recorded, but isn't late.
  expect(needsNextDate(matter([hearing(TODAY)]), TODAY)).toBe(false);
  expect(canRecordOutcome(matter([hearing(TODAY)]), TODAY)).toBe(true);
});

test("recording an outcome keeps the history and adds the next hearing", () => {
  const before = matter([hearing("2026-11-01", { outcome: "Notice issued" }), hearing("2026-12-24")]);
  const after = recordOutcome(before, {
    outcome: "Adjourned",
    then: "next",
    next: { date: "2027-01-10", time: "10:30", stage: "Arguments" },
  });

  expect(after.hearings.map((h) => [h.date, h.outcome])).toEqual([
    ["2026-11-01", "Notice issued"],
    ["2026-12-24", "Adjourned"],
    ["2027-01-10", ""],
  ]);
  expect(needsNextDate(after, TODAY)).toBe(false);
  expect(recordOutcome(before, { outcome: "Decreed", then: "closed" }).closed).toBe(true);
  expect(needsNextDate(recordOutcome(before, { outcome: "x", then: "waiting" }), TODAY)).toBe(true);
});

test("a hearing without a time doesn't claim to be at midnight", () => {
  expect(formatHearing(hearing("2026-12-28"))).toBe("Mon 28 Dec 2026");
  expect(formatHearing(hearing("2026-12-28", { time: "14:30" }))).toBe("Mon 28 Dec 2026 · 2:30 PM");
});

test("Google gets upcoming hearings that are new or changed, and no others", () => {
  const sent = matter([hearing("2027-01-10")]);
  sent.hearings[0].google_sent = googleContent(sent, sent.hearings[0]);
  expect(waitingForGoogle([sent], TODAY)).toHaveLength(0);

  const moved = { ...sent, hearings: [{ ...sent.hearings[0], time: "11:00" }] };
  const past = matter([hearing("2026-12-01")]);
  expect(waitingForGoogle([moved, past], TODAY).map((x) => x.matter)).toEqual([moved]);
});

test("an old entry becomes a matter, and its next date becomes a hearing", () => {
  const entry = { id: 17, matterNo: "CS 9", partyName: "Rao", upcomingDate: "2026-12-01", upcomingTime: "10:30", nextDate: "2027-01-05", stage: "Order", notes: "n", googleEventId: "g1" };
  const converted = fromOldEntry(entry);

  expect(converted).toMatchObject({ id: "old-17", matter_no: "CS 9", party_name: "Rao", notes: "n" });
  expect(converted.hearings.map((h) => [h.id, h.date, h.google_event_id])).toEqual([
    ["old17a", "2026-12-01", "g1"],
    ["old17b", "2027-01-05", ""],
  ]);
  expect(allHearings([converted])[1].hearing.date).toBe("2027-01-05");
  expect(fromOldEntry({ id: 1, matterNo: "x", upcomingDate: "Invalid date" })).toBeNull();
});

test("our own Google sync doesn't clash with an open form, but a real change does", () => {
  const base = matter([hearing("2027-01-10")]);
  const edited = { ...base, notes: "typed" };
  const synced = { ...base, revision: 2, hearings: [{ ...base.hearings[0], google_event_id: "g" }] };

  expect(keepGoogleDetails(base, edited, synced)).toMatchObject({
    notes: "typed",
    revision: 2,
    hearings: [{ google_event_id: "g" }],
  });
  expect(keepGoogleDetails(base, edited, { ...synced, notes: "other tab" }).revision).toBe(1);
});
