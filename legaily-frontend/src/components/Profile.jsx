import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BookMarked,
  CalendarDays,
  Check,
  FileText,
  Loader2,
  Search,
} from "lucide-react";
import { api } from "../api/client";
import {
  describeResetError,
  resetPassword,
  useAuth,
} from "../auth/AuthContext";

const CARD =
  "rounded-[19px] border border-ink-faint/25 bg-white shadow-brand-card";
const FIELD =
  "mt-1.5 h-[42px] w-full rounded-[12px] border border-ink-faint/50 bg-white px-4 text-[14px] font-normal text-ink placeholder:text-ink-faint focus:border-brand focus:outline-none focus:ring-1 focus:ring-brand disabled:opacity-60";

// Email, photo, join date and sign-in methods come from the Firebase session.
// Display name and role live in Firestore at profiles/{userId}, via
// /api/profile. The role is descriptive only and grants nothing.
const Profile = () => {
  const { user } = useAuth();
  const userId = user?.uid;
  const email = user?.email;

  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState("");
  const [roles, setRoles] = useState([]);
  const [saved, setSaved] = useState(null); // last-saved values; null = not loaded
  const [loadFailed, setLoadFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [justSaved, setJustSaved] = useState(false);

  const [savedCases, setSavedCases] = useState(null);
  const [templates, setTemplates] = useState(null);

  const [matters, setMatters] = useState(null);

  // Lives on the device, not the server.
  const recentSearches = readLocalCount("legaily.recentCaseSearches");

  const showProfile = (data) => {
    const next = { displayName: data.displayName || "", role: data.role || "" };
    setDisplayName(next.displayName);
    setRole(next.role);
    setSaved(next);
  };

  const loadProfile = useCallback(() => {
    setLoadFailed(false);
    api
      .get("/api/profile")
      .then((r) => showProfile(r.data))
      .catch(() => setLoadFailed(true));
  }, []);

  useEffect(() => {
    if (!userId) return;
    loadProfile();

    // The role list comes from the server so the dropdown and the
    // validation cannot drift apart.
    api
      .get("/api/profile/roles")
      .then((r) => setRoles(r.data || []))
      .catch(() => setRoles([]));

    api
      .get("/api/cases/saved")
      .then((r) => setSavedCases(r.data?.length ?? 0))
      .catch(() => setSavedCases("—"));

    api
      .get("/api/drafts/userTemplates")
      .then((r) => setTemplates(r.data?.length ?? 0))
      .catch(() => setTemplates("—"));

    api
      .get("/api/diary")
      .then((r) => setMatters(r.data?.length ?? 0))
      .catch(() => setMatters("—"));
  }, [userId, loadProfile]);

  const dirty =
    saved !== null && (displayName !== saved.displayName || role !== saved.role);

  const saveProfile = async (e) => {
    e.preventDefault();
    if (!dirty || saving) return;
    setSaving(true);
    setProfileError("");
    try {
      const { data } = await api.put("/api/profile", { displayName, role });
      showProfile(data);
      setJustSaved(true);
      setTimeout(() => setJustSaved(false), 2500);
    } catch (err) {
      setProfileError(
        err.response?.data?.error || "Could not save your profile."
      );
    } finally {
      setSaving(false);
    }
  };

  const discard = () => {
    setDisplayName(saved.displayName);
    setRole(saved.role);
    setProfileError("");
  };

  // The saved name, not the one being typed, so the heading changes on save.
  const shownName =
    saved?.displayName || user?.displayName || email?.split("@")[0] || "";
  const joined = formatMonth(user?.metadata?.creationTime);

  return (
    <div className="min-h-[92vh] w-full bg-surface p-4 font-poppins sm:p-6 lg:min-h-[calc(100vh-72px)] lg:p-8">
      <div className="mx-auto max-w-[1040px]">
        {/* Identity */}
        <section className={`overflow-hidden ${CARD}`}>
          <div aria-hidden="true" className="h-24 bg-brand-gradient sm:h-28" />
          <div className="flex flex-col gap-4 px-6 pb-6 sm:flex-row sm:px-8">
            <Avatar photo={user?.photoURL} name={shownName} />
            <div className="min-w-0 flex-1 sm:pt-4">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <h1 className="min-w-0 break-words text-[24px] font-bold leading-tight text-black">
                  {shownName}
                </h1>
                {saved?.role && (
                  <span className="rounded-full bg-brand/10 px-3 py-1 text-[12px] font-semibold text-brand">
                    {saved.role}
                  </span>
                )}
              </div>
              <p className="mt-1 break-all text-[14px] text-ink-muted">{email}</p>
              {joined && (
                <p className="mt-0.5 text-[13px] text-ink-muted">
                  Member since {joined}
                </p>
              )}
            </div>
          </div>
        </section>

        {/* Where the user's work lives */}
        <h2 className="mt-8 text-[18px] font-bold text-ink">Your work</h2>
        <div className="mt-3 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatCard
            icon={BookMarked}
            label="Saved cases"
            value={savedCases}
            empty="Find a case to save"
            to="/available-documents"
          />
          <StatCard
            icon={FileText}
            label="Your templates"
            value={templates}
            empty="Create a template"
            to="/drafts"
          />
          <StatCard
            icon={CalendarDays}
            label="Diary matters"
            value={matters}
            empty="Add a hearing"
            to="/adv.diary"
          />
          <StatCard
            icon={Search}
            label="Recent searches"
            value={recentSearches}
            empty="Search case law"
            to="/available-documents"
            deviceOnly
          />
        </div>

        <div className="mt-8 grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
          {/* Editable fields */}
          <section className={`p-6 sm:p-8 ${CARD}`}>
            <h2 className="text-[18px] font-bold text-ink">Your details</h2>

            {loadFailed ? (
              <div role="alert" className="mt-4 text-[14px] text-ink-muted">
                Could not load your details.{" "}
                <button
                  type="button"
                  onClick={loadProfile}
                  className="font-semibold text-brand hover:underline"
                >
                  Try again
                </button>
              </div>
            ) : (
              <form onSubmit={saveProfile}>
                <fieldset
                  disabled={saved === null || saving}
                  className="mt-4 grid gap-4 sm:grid-cols-2"
                >
                  <label className="text-[13px] font-semibold text-ink">
                    Display name
                    <input
                      type="text"
                      value={displayName}
                      maxLength={80}
                      onChange={(e) => setDisplayName(e.target.value)}
                      placeholder={
                        user?.displayName || "How you want to be addressed"
                      }
                      className={FIELD}
                    />
                  </label>

                  <label className="text-[13px] font-semibold text-ink">
                    Role
                    <select
                      value={role}
                      onChange={(e) => setRole(e.target.value)}
                      className={FIELD}
                    >
                      <option value="">Not set</option>
                      {/* Keeps the saved role showing if the list fails to load. */}
                      {(roles.includes(role) || !role ? roles : [role, ...roles]).map(
                        (r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        )
                      )}
                    </select>
                  </label>
                </fieldset>

                <div className="mt-6 flex flex-wrap items-center gap-4">
                  <button
                    type="submit"
                    disabled={!dirty || saving}
                    className="flex h-[39px] items-center gap-2 rounded-pill bg-brand-gradient px-6 text-[14px] font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {saving && <Loader2 size={15} className="animate-spin" />}
                    {saving ? "Saving…" : "Save changes"}
                  </button>
                  {dirty && !saving && (
                    <button
                      type="button"
                      onClick={discard}
                      className="text-[14px] font-semibold text-ink-muted hover:text-ink hover:underline"
                    >
                      Discard
                    </button>
                  )}
                  <span role="status" className="text-[13px] font-semibold">
                    {justSaved && !dirty && (
                      <span className="flex items-center gap-1.5 text-emerald-700">
                        <Check size={15} />
                        Saved
                      </span>
                    )}
                  </span>
                  {profileError && (
                    <span role="alert" className="text-[13px] text-red-600">
                      {profileError}
                    </span>
                  )}
                </div>
              </form>
            )}
          </section>

          <SignInMethods user={user} />
        </div>
      </div>
    </div>
  );
};

const Avatar = ({ photo, name }) => {
  const [broken, setBroken] = useState(false);
  const shape =
    "-mt-12 h-24 w-24 shrink-0 rounded-full border-4 border-white bg-white shadow-md";

  if (photo && !broken) {
    // Google refuses some avatar requests that carry a referrer.
    return (
      <img
        src={photo}
        alt=""
        referrerPolicy="no-referrer"
        onError={() => setBroken(true)}
        className={`${shape} object-cover`}
      />
    );
  }
  return (
    <span aria-hidden="true" className={shape}>
      <span className="flex h-full w-full items-center justify-center rounded-full bg-brand/10 text-[36px] font-bold text-brand">
        {(name || "?").charAt(0).toUpperCase()}
      </span>
    </span>
  );
};

const SignInMethods = ({ user }) => {
  const [state, setState] = useState("idle"); // idle | sending | sent
  const [error, setError] = useState("");
  const methods = (user?.providerData || []).map((p) => p.providerId);

  const sendLink = async () => {
    setError("");
    setState("sending");
    try {
      await resetPassword(user.email);
      setState("sent");
    } catch (err) {
      setError(describeResetError(err));
      setState("idle");
    }
  };

  return (
    <section className={`p-6 sm:p-8 ${CARD}`}>
      <h2 className="text-[18px] font-bold text-ink">Sign-in</h2>
      <ul className="mt-2 divide-y divide-line text-[14px]">
        {methods.includes("google.com") && (
          <li className="py-3">
            <p className="font-semibold text-ink">Google</p>
            <p className="text-[13px] text-ink-muted">
              You sign in with your Google account.
            </p>
          </li>
        )}
        {methods.includes("password") && (
          <li className="py-3">
            <div className="flex items-center justify-between gap-4">
              <p className="font-semibold text-ink">Email and password</p>
              {state !== "sent" && (
                <button
                  type="button"
                  onClick={sendLink}
                  disabled={state === "sending"}
                  className="shrink-0 text-[13px] font-semibold text-brand hover:underline disabled:opacity-60"
                >
                  {state === "sending" ? "Sending…" : "Change password"}
                </button>
              )}
            </div>
            <p role="status" className="text-[13px] text-ink-muted">
              {state === "sent"
                ? "Check your email for a link to set a new password."
                : "We'll email you a link to change it."}
            </p>
            {error && (
              <p role="alert" className="mt-1 text-[13px] text-red-600">
                {error}
              </p>
            )}
          </li>
        )}
      </ul>
    </section>
  );
};

const StatCard = ({ icon: Icon, label, value, empty, to, deviceOnly }) => (
  <Link
    to={to}
    className={`group flex flex-col p-5 transition-shadow hover:shadow-brand-glow ${CARD}`}
  >
    <span className="flex items-center justify-between">
      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-brand/10">
        <Icon size={18} className="text-brand" />
      </span>
      <ArrowRight
        size={16}
        className="text-ink-faint transition-transform group-hover:translate-x-1 group-hover:text-brand"
      />
    </span>
    <span className="mt-4 text-[28px] font-bold leading-none text-ink">
      {value === null ? "…" : value}
    </span>
    <span className="mt-1.5 text-[14px] font-semibold text-ink">{label}</span>
    <span className="mt-0.5 text-[12px] text-ink-muted">
      {value === 0 ? empty : deviceOnly ? "On this device only" : "On your account"}
    </span>
  </Link>
);

function formatMonth(value) {
  const date = new Date(value ?? NaN);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString("en-IN", { month: "long", year: "numeric" });
}

function readLocalCount(key) {
  try {
    const stored = JSON.parse(localStorage.getItem(key));
    return Array.isArray(stored) ? stored.length : 0;
  } catch {
    return 0;
  }
}

export default Profile;
