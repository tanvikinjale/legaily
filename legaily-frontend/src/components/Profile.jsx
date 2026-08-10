import React, { useEffect, useState } from "react";
import axios from "axios";
import { Link, useNavigate } from "react-router-dom";
import {
  BookMarked,
  CalendarDays,
  Check,
  FileText,
  Loader2,
  LogOut,
  Mail,
  User,
} from "lucide-react";
import { API_BASE_URL } from "../api/config";

// Email and uid come from localStorage (SignIn.jsx) and are not editable —
// they're managed by Firebase and `GET /api/auth/getuser` needs a Bearer
// token the frontend never receives. Display name and role ARE editable and
// live in Firestore at profiles/{userId} via /api/profile.
const Profile = () => {
  const navigate = useNavigate();
  const userId = localStorage.getItem("userId");
  const email = localStorage.getItem("email");

  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState("");
  const [roles, setRoles] = useState([]);
  const [saved, setSaved] = useState(null); // last-saved values, for dirty check
  const [saving, setSaving] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [justSaved, setJustSaved] = useState(false);

  const [savedCases, setSavedCases] = useState(null);
  const [templates, setTemplates] = useState(null);

  // These two live on the device, not the server.
  const diaryEntries = readLocalCount("legaily.diaryEntries");
  const recentSearches = readLocalCount("legaily.recentCaseSearches");

  useEffect(() => {
    if (!userId) return;
    const params = { params: { userId } };

    axios
      .get(`${API_BASE_URL}/api/profile`, params)
      .then((r) => {
        setDisplayName(r.data.displayName || "");
        setRole(r.data.role || "");
        setSaved({ displayName: r.data.displayName || "", role: r.data.role || "" });
      })
      .catch(() => setProfileError("Could not load your profile."));

    // The role list comes from the server so the dropdown and the
    // validation cannot drift apart.
    axios
      .get(`${API_BASE_URL}/api/profile/roles`)
      .then((r) => setRoles(r.data || []))
      .catch(() => setRoles([]));

    axios
      .get(`${API_BASE_URL}/api/cases/saved`, params)
      .then((r) => setSavedCases(r.data?.length ?? 0))
      .catch(() => setSavedCases("—"));

    axios
      .get(`${API_BASE_URL}/api/drafts/userTemplates`, params)
      .then((r) => setTemplates(r.data?.length ?? 0))
      .catch(() => setTemplates("—"));
  }, [userId]);

  const dirty =
    saved !== null && (displayName !== saved.displayName || role !== saved.role);

  const saveProfile = async () => {
    setSaving(true);
    setProfileError("");
    try {
      const { data } = await axios.put(`${API_BASE_URL}/api/profile`, {
        userId,
        displayName,
        role,
      });
      setDisplayName(data.displayName);
      setRole(data.role);
      setSaved({ displayName: data.displayName, role: data.role });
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

  const signOut = () => {
    localStorage.removeItem("userId");
    localStorage.removeItem("email");
    navigate("/sign-in");
  };

  const initial = (displayName || email || "?").trim().charAt(0).toUpperCase();

  return (
    <div className="min-h-[92vh] w-full bg-white p-6 font-poppins lg:min-h-[calc(100vh-72px)] lg:p-8">
      <div className="mx-auto max-w-[720px]">
        <h1 className="text-[28px] font-bold text-black">Your profile</h1>

        {/* Identity */}
        <div className="mt-6 flex flex-wrap items-center gap-5 rounded-[19px] border border-ink-faint/25 bg-white p-6 shadow-brand-card">
          <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-gradient-to-r from-brand-from/80 to-brand-to text-[26px] font-bold text-white">
            {initial}
          </span>
          <div className="min-w-0 flex-1">
            {displayName && (
              <p className="truncate text-[19px] font-bold text-ink">
                {displayName}
                {role && (
                  <span className="ml-2 rounded-full bg-brand/10 px-2 py-0.5 align-middle text-[11px] font-semibold text-brand">
                    {role}
                  </span>
                )}
              </p>
            )}
            <p className="flex items-center gap-2 text-[16px] font-semibold text-ink">
              <Mail size={15} className="shrink-0 text-ink-faint" />
              <span className="truncate">{email || "No email on record"}</span>
            </p>
            <p className="mt-1 flex items-center gap-2 text-[12px] text-ink-faint">
              <User size={13} className="shrink-0" />
              <span className="truncate" title={userId || ""}>
                {userId || "—"}
              </span>
            </p>
          </div>
          <button
            onClick={signOut}
            className="flex h-[39px] items-center gap-2 rounded-pill border-2 border-brand px-5 text-[15px] font-semibold text-brand transition-colors hover:bg-brand/5"
          >
            <LogOut size={16} />
            Sign out
          </button>
        </div>

        {/* Editable fields */}
        <h2 className="mt-8 text-[13px] font-bold uppercase tracking-wide text-ink-faint">
          Your details
        </h2>
        <div className="mt-3 rounded-[19px] border border-ink-faint/25 bg-white p-6 shadow-brand-card">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="text-[13px] font-semibold text-ink">
              Display name
              <input
                type="text"
                value={displayName}
                maxLength={80}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="How you want to be addressed"
                className="mt-1.5 h-[42px] w-full rounded-[20px] border-2 border-brand px-4 text-[14px] font-normal text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand"
              />
            </label>

            <label className="text-[13px] font-semibold text-ink">
              Role
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="mt-1.5 h-[42px] w-full rounded-[20px] border-2 border-brand bg-white px-4 text-[14px] font-normal text-ink focus:outline-none focus:ring-1 focus:ring-brand"
              >
                <option value="">Not set</option>
                {roles.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-4">
            <button
              onClick={saveProfile}
              disabled={!dirty || saving}
              className="flex h-[39px] items-center gap-2 rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-6 text-[15px] font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {saving && <Loader2 size={15} className="animate-spin" />}
              {saving ? "Saving…" : "Save changes"}
            </button>

            {justSaved && (
              <span className="flex items-center gap-1.5 text-[13px] font-semibold text-ok">
                <Check size={15} />
                Saved
              </span>
            )}
            {profileError && (
              <span className="text-[13px] text-red-600">{profileError}</span>
            )}
          </div>

          {/* "Role" in a legal app reads like a permission. It is not one
              here, and saying so is cheaper than someone assuming it is. */}
          {/* <p className="mt-4 text-[12px] leading-relaxed text-ink-muted">
            Your role is for personalisation only — it does not grant access to
            anything, and every feature is available whichever you pick.
          </p> */}
        </div>

        {/* Where the user's work lives */}
        <h2 className="mt-8 text-[13px] font-bold uppercase tracking-wide text-ink-faint">
          Your saved work
        </h2>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <StatCard
            icon={BookMarked}
            label="Saved cases"
            value={savedCases}
            to="/available-documents"
            hint="Stored on your account"
          />
          <StatCard
            icon={FileText}
            label="Your templates"
            value={templates}
            to="/drafts"
            hint="Stored on your account"
          />
          <StatCard
            icon={CalendarDays}
            label="Diary entries"
            value={diaryEntries}
            to="/adv.diary"
            hint="Stored on this device only"
          />
          <StatCard
            icon={BookMarked}
            label="Recent searches"
            value={recentSearches}
            to="/available-documents"
            hint="Stored on this device only"
          />
        </div>

        {/* Being straight about what "profile" means here. */}
        {/* <p className="mt-6 rounded-[14px] bg-brand/5 px-4 py-3 text-[12px] leading-relaxed text-ink-muted">
          Your email and password are managed by Firebase, and there is no
          screen in Legaily to change them yet. Your display name and role are
          saved to your account. Diary entries and recent searches are kept in
          this browser — clearing site data removes them, and they will not
          follow you to another device.
        </p> */}
      </div>
    </div>
  );
};

function readLocalCount(key) {
  try {
    const stored = JSON.parse(localStorage.getItem(key));
    return Array.isArray(stored) ? stored.length : 0;
  } catch {
    return 0;
  }
}

const StatCard = ({ icon: Icon, label, value, to, hint }) => (
  <Link
    to={to}
    className="group flex items-center gap-4 rounded-[16px] border border-ink-faint/25 bg-white p-5 shadow-brand-card transition-shadow hover:shadow-brand-glow"
  >
    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brand/10">
      <Icon size={18} className="text-brand" />
    </span>
    <div className="min-w-0">
      <p className="text-[20px] font-bold leading-none text-ink">
        {value === null ? "…" : value}
      </p>
      <p className="mt-1 truncate text-[13px] font-semibold text-ink">{label}</p>
      <p className="truncate text-[11px] text-ink-faint">{hint}</p>
    </div>
  </Link>
);

export default Profile;
