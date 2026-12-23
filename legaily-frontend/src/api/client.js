import axios from "axios";
import { API_BASE_URL } from "./config";
import { auth } from "./firebase";

// The backend derives who you are from this token and nothing else, so no
// request needs to send a user id. getIdToken() refreshes an expired token
// by itself (they last an hour).
const authHeaders = async () => {
  if (!auth) return {};
  await auth.authStateReady();
  const token = await auth.currentUser?.getIdToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
};

// Both helpers take a path, never a full URL, so the token can only ever be
// sent to our own backend.

/** axios instance; every backend route the app calls needs this. */
export const api = axios.create({ baseURL: API_BASE_URL });
api.interceptors.request.use(async (config) => {
  Object.entries(await authHeaders()).forEach(([k, v]) =>
    config.headers.set(k, v)
  );
  return config;
});

/** fetch() equivalent. */
export const authFetch = async (path, options = {}) =>
  fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: { ...options.headers, ...(await authHeaders()) },
  });
