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
const CONNECTED_KEY = "legaily.googleCalendarConnected";

let accessToken = null;
let expiresAt = 0;
let tokenClient = null;
let gisPromise = null;

export const isConfigured = () => Boolean(CLIENT_ID);

export const wasConnected = () =>
  localStorage.getItem(CONNECTED_KEY) === "1";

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

  return new Promise((resolve, reject) => {
    client.callback = (response) => {
      if (response.error) {
        reject(new Error(response.error_description || response.error));
        return;
      }
      accessToken = response.access_token;
      // expires_in is seconds; refresh a minute early so a request never
      // starts with a token that dies mid-flight.
      expiresAt = Date.now() + (response.expires_in - 60) * 1000;
      localStorage.setItem(CONNECTED_KEY, "1");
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
  localStorage.removeItem(CONNECTED_KEY);
}

async function request(path, options = {}) {
  if (!isConnected()) {
    throw new Error("Not connected to Google Calendar.");
  }

  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });

  if (response.status === 401) {
    // Token rejected — drop it so the UI shows "connect" again rather than
    // silently failing every subsequent call.
    accessToken = null;
    expiresAt = 0;
    throw new Error("Google session expired. Please reconnect.");
  }

  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(
      detail?.error?.message || `Google Calendar error (${response.status}).`
    );
  }

  return response.json();
}

/** Upcoming events from the user's primary calendar. */
export async function listEvents({ days = 60, maxResults = 100 } = {}) {
  const timeMin = new Date();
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
    start: new Date(item.start?.dateTime || item.start?.date),
    end: new Date(item.end?.dateTime || item.end?.date),
    allDay: Boolean(item.start?.date && !item.start?.dateTime),
    htmlLink: item.htmlLink,
    source: "google",
  }));
}

/** Create an event. Returns the Google event id so the caller can avoid
 *  creating it twice. */
export async function createEvent({ title, description, start, end }) {
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;

  const data = await request("/calendars/primary/events", {
    method: "POST",
    body: JSON.stringify({
      summary: title,
      description,
      start: { dateTime: start.toISOString(), timeZone },
      end: { dateTime: end.toISOString(), timeZone },
      reminders: {
        useDefault: false,
        overrides: [
          { method: "popup", minutes: 24 * 60 },
          { method: "popup", minutes: 60 },
        ],
      },
    }),
  });

  return { id: data.id, htmlLink: data.htmlLink };
}
