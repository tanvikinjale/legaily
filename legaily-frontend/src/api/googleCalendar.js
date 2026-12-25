// Google Calendar integration for the advocate's diary.
//
// WHY NOT `gapi-script` (which is in package.json): it wraps `gapi.auth2`,
// which Google shut down on 31 March 2023. It has never been imported
// anywhere in src/ — it was staged for an integration that was never built.
// This module uses Google Identity Services for the token and plain fetch
// against the Calendar REST API, which is the supported path and needs no
// new dependency.
//
// SETUP (the user provides this, the app degrades without it):
//   1. Google Cloud console → enable the Google Calendar API.
//   2. Create an OAuth 2.0 Client ID of type "Web application".
//   3. Add http://localhost:3000 to Authorised JavaScript origins.
//   4. Put the client id in legaily-frontend/.env.local as
//      REACT_APP_GOOGLE_CLIENT_ID=...
// With no client id the diary still works; the Google panel just explains
// that it isn't configured. Same posture as the Indian Kanoon token.

const CLIENT_ID = process.env.REACT_APP_GOOGLE_CLIENT_ID || "";

// Least privilege: this lets us read and write events, and nothing else.
// The broader ".../auth/calendar" scope would also allow deleting whole
// calendars, which this feature never needs.
const SCOPE = "https://www.googleapis.com/auth/calendar.events";

const GIS_SRC = "https://accounts.google.com/gsi/client";
const API = "https://www.googleapis.com/calendar/v3";

// Remembers that the user connected before, so a silent token refresh can be
// attempted on load. The TOKEN itself is deliberately NOT persisted — a
// bearer token in localStorage is readable by any injected script.
// Kept per Legaily account: two people sharing a browser must not end up in
// each other's Google Calendar.
const connectedKey = () => `legaily.googleCalendarConnected.${owner}`;

let owner = ""; // the Legaily user id the connection belongs to
let accessToken = null;
let expiresAt = 0;
let tokenClient = null;
let gisPromise = null;

export const isConfigured = () => Boolean(CLIENT_ID);

/** Say who is signed in to Legaily. Drops someone else's connection. */
export const setAccount = (userId) => {
  if (userId === owner) return;
  owner = userId;
  accessToken = null;
  expiresAt = 0;
};

export const wasConnected = () => localStorage.getItem(connectedKey()) === "1";

/** How long the connection still lasts, in milliseconds. */
export const timeLeft = () => Math.max(0, expiresAt - Date.now());

export const isConnected = () => Boolean(accessToken) && Date.now() < expiresAt;

function loadGis() {
  if (gisPromise) return gisPromise;

  gisPromise = new Promise((resolve, reject) => {
    if (window.google?.accounts?.oauth2) {
      resolve();
      return;
    }
    const script = document.createElement("script");
    script.src = GIS_SRC;
    script.async = true;
    script.defer = true;
    script.onload = resolve;
    script.onerror = () =>
      reject(new Error("Could not load Google sign-in. Check your connection."));
    document.head.appendChild(script);
  });

  return gisPromise;
}

async function getTokenClient() {
  await loadGis();
  if (!tokenClient) {
    tokenClient = window.google.accounts.oauth2.initTokenClient({
      client_id: CLIENT_ID,
      scope: SCOPE,
      // Set per-request in connect(); the SDK requires the key to exist here.
      callback: () => {},
    });
  }
  return tokenClient;
}

/**
 * Ask Google for an access token.
 * `silent` uses prompt:"" — no dialog if the user already granted access,
 * which is how the connection survives a page reload without nagging.
 */
export async function connect({ silent = false } = {}) {
  if (!isConfigured()) {
    throw new Error("Google Calendar is not configured.");
  }

  const client = await getTokenClient();
  const askedFor = owner;

  return new Promise((resolve, reject) => {
    client.callback = (response) => {
      if (response.error) {
        reject(new Error(response.error_description || response.error));
        return;
      }
      if (askedFor !== owner) {
        reject(new Error("You signed in to another account."));
        return;
      }
      accessToken = response.access_token;
      // expires_in is seconds; refresh a minute early so a request never
      // starts with a token that dies mid-flight.
      expiresAt = Date.now() + (response.expires_in - 60) * 1000;
      localStorage.setItem(connectedKey(), "1");
      resolve(true);
    };
    client.error_callback = (err) => reject(new Error(err?.type || "Sign-in cancelled."));

    client.requestAccessToken({ prompt: silent ? "" : "consent" });
  });
}

export function disconnect() {
  if (accessToken && window.google?.accounts?.oauth2) {
    window.google.accounts.oauth2.revoke(accessToken, () => {});
  }
  accessToken = null;
  expiresAt = 0;
  localStorage.removeItem(connectedKey());
}

async function request(path, options = {}) {
  if (!isConnected()) {
    throw new Error("Not connected to Google Calendar.");
  }

  // Don't wait for ever on a bad connection.
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 15000);
  const response = await fetch(`${API}${path}`, {
    ...options,
    signal: stop.signal,
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  })
    .catch(() => {
      throw new Error("Could not reach Google.");
    })
    .finally(() => clearTimeout(timer));

  if (response.status === 401) {
    // Token rejected — drop it so the UI shows "connect" again rather than
    // silently failing every subsequent call.
    accessToken = null;
    expiresAt = 0;
    throw new Error("Google session expired. Please reconnect.");
  }

  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    const error = new Error(
      detail?.error?.message || `Google Calendar error (${response.status}).`
    );
    error.status = response.status;
    throw error;
  }

  return response.status === 204 ? null : response.json();
}

// "2026-12-28" alone would be read as midnight in London, not here.
const toDate = (value) =>
  new Date(value?.dateTime || `${value?.date}T00:00:00`);

/** Events from the user's primary calendar, from the start of today. */
export async function listEvents({ days = 60, maxResults = 250 } = {}) {
  const timeMin = new Date();
  timeMin.setHours(0, 0, 0, 0);
  const timeMax = new Date(Date.now() + days * 24 * 60 * 60 * 1000);

  const params = new URLSearchParams({
    timeMin: timeMin.toISOString(),
    timeMax: timeMax.toISOString(),
    singleEvents: "true", // expand recurring events into instances
    orderBy: "startTime",
    maxResults: String(maxResults),
  });

  const data = await request(`/calendars/primary/events?${params}`);
  return (data.items || []).map((item) => ({
    id: item.id,
    title: item.summary || "(no title)",
    // All-day events carry `date` instead of `dateTime`.
    start: toDate(item.start),
    end: toDate(item.end),
    allDay: Boolean(item.start?.date && !item.start?.dateTime),
    htmlLink: item.htmlLink,
    source: "google",
  }));
}

const dayAfter = (date) => {
  const next = new Date(`${date}T12:00:00Z`);
  next.setUTCDate(next.getUTCDate() + 1);
  return next.toISOString().slice(0, 10);
};

const hourAfter = (date, time) => {
  const [hour, minute] = time.split(":").map(Number);
  return hour === 23
    ? { date: dayAfter(date), time: `00:${String(minute).padStart(2, "0")}` }
    : { date, time: `${String(hour + 1).padStart(2, "0")}:${String(minute).padStart(2, "0")}` };
};

/**
 * Create or update the event for a hearing. Returns its Google id.
 *
 * A new event gets the hearing's own id, so sending the same hearing twice
 * can't create it twice. A hearing with no time becomes an all-day event.
 */
export async function saveEvent({ hearingId, eventId, title, description, date, time }) {
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  // The unused kind of date is null, so an update can switch between them.
  const at = (day, clock) =>
    time
      ? { dateTime: `${day}T${clock}:00`, timeZone, date: null }
      : { date: day, dateTime: null, timeZone: null };
  const end = time ? hourAfter(date, time) : { date: dayAfter(date) };

  const event = {
    summary: title,
    description,
    status: "confirmed", // brings back one that was deleted in Google
    start: at(date, time),
    end: at(end.date, end.time),
    reminders: {
      useDefault: false,
      overrides: time
        ? [
            { method: "popup", minutes: 24 * 60 },
            { method: "popup", minutes: 60 },
          ]
        : [{ method: "popup", minutes: 6 * 60 }], // 6 pm the day before
    },
  };
  const update = (id) =>
    request(`/calendars/primary/events/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(event),
    });

  if (eventId) {
    try {
      return (await update(eventId)).id;
    } catch (err) {
      // Gone, or in a different Google account: make a new one.
      if (err.status !== 404 && err.status !== 410) throw err;
    }
  }
  try {
    const created = await request("/calendars/primary/events", {
      method: "POST",
      // A new event has nothing to clear.
      body: JSON.stringify({ ...event, id: hearingId }, (_, value) =>
        value === null ? undefined : value
      ),
    });
    return created.id;
  } catch (err) {
    if (err.status !== 409) throw err;
    return (await update(hearingId)).id;
  }
}

export async function deleteEvent(eventId) {
  try {
    await request(`/calendars/primary/events/${encodeURIComponent(eventId)}`, {
      method: "DELETE",
    });
  } catch (err) {
    if (err.status !== 404 && err.status !== 410) throw err; // already gone
  }
}
