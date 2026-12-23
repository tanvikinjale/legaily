import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, Lightbulb, Loader2, Star } from "lucide-react";
import { api } from "../api/client";
import { describeError } from "../api/errors";
import { useAuth } from "../auth/AuthContext";

// Indian Kanoon's `doctypes` filter values, from
// https://api.indiankanoon.org/documentation/. Only the courts a legal-aid
// user is realistically searching — their full list also covers a long tail
// of individual tribunals, which `tribunals` covers as a group.
const COURT_GROUPS = [
  [
    "Supreme Court",
    [
      ["supremecourt", "Supreme Court of India"],
      ["judgments", "All courts (SC, HC, District)"],
    ],
  ],
  [
    "High Courts",
    [
      ["allahabad", "Allahabad"],
      ["andhra", "Andhra Pradesh"],
      ["bombay", "Bombay"],
      ["kolkata", "Calcutta"],
      ["chattisgarh", "Chhattisgarh"],
      ["delhi", "Delhi"],
      ["gauhati", "Gauhati"],
      ["gujarat", "Gujarat"],
      ["himachal_pradesh", "Himachal Pradesh"],
      ["jammu", "Jammu & Kashmir"],
      ["jharkhand", "Jharkhand"],
      ["karnataka", "Karnataka"],
      ["kerala", "Kerala"],
      ["madhyapradesh", "Madhya Pradesh"],
      ["chennai", "Madras"],
      ["orissa", "Orissa"],
      ["patna", "Patna"],
      ["punjab", "Punjab & Haryana"],
      ["rajasthan", "Rajasthan"],
      ["sikkim", "Sikkim"],
      ["uttaranchal", "Uttarakhand"],
    ],
  ],
  ["Tribunals", [["tribunals", "All tribunals"]]],
];

// Shown on the blank page. This app serves people who may never have used a
// case-law search, and "Enter your Query" on its own is not much of a hint.
const EXAMPLE_QUERIES = [
  "compensation for death in police custody",
  "maintenance under Section 125 CrPC",
  "wrongful termination of employment",
  "landlord eviction notice period",
  "cheque bounce Section 138",
];

const RECENT_KEY = "legaily.recentCaseSearches";
const MAX_RECENT = 8;

const readRecent = () => {
  try {
    const stored = JSON.parse(localStorage.getItem(RECENT_KEY));
    return Array.isArray(stored) ? stored : [];
  } catch {
    // A corrupt entry shouldn't take the page down.
    return [];
  }
};

// The last search, kept so that "Back to search" from a judgment shows it
// again. In memory only: it's gone on refresh, and never shown to another
// user, because what someone searches for here can be sensitive.
let lastSearch = null;

// <input type="date"> gives YYYY-MM-DD; Indian Kanoon wants DD-MM-YYYY.
const toKanoonDate = (value) => {
  if (!value) return undefined;
  const [year, month, day] = value.split("-");
  return `${day}-${month}-${year}`;
};

// The date field's format isn't guaranteed across sources, so fall back to
// showing whatever we were given rather than rendering "Invalid Date".
const formatDate = (value) => {
  if (!value) return "";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString();
};

// Renamed from `QueryPage` — this file exported a component with that name
// while QueryPage.jsx exported another one, which made it easy to edit the
// wrong file. Internal identifier only; the default export is unchanged.
const AvailableDocuments = () => {
  const userId = useAuth().user?.uid;
  const [restored] = useState(() =>
    lastSearch?.userId === userId ? lastSearch : null
  );

  const [query, setQuery] = useState(restored?.active.query ?? "");
  const [court, setCourt] = useState(restored?.active.court ?? "");
  const [fromDate, setFromDate] = useState(restored?.active.fromDate ?? "");
  const [toDate, setToDate] = useState(restored?.active.toDate ?? "");

  // What the results on screen were searched with. The fields above may have
  // been edited since, so "Load more" must use this, not them.
  const [active, setActive] = useState(restored?.active ?? null);
  const [results, setResults] = useState(restored?.results ?? []);
  const [found, setFound] = useState(restored?.found ?? 0);
  const [pagenum, setPagenum] = useState(restored?.pagenum ?? 0);
  const [searched, setSearched] = useState(Boolean(restored));
  // Only the newest request may write results.
  const requestId = useRef(0);

  const [suggestions, setSuggestions] = useState(null);
  const [suggesting, setSuggesting] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  const [recent, setRecent] = useState(readRecent);
  const [saved, setSaved] = useState([]);
  const [showSaved, setShowSaved] = useState(false);

  useEffect(() => {
    if (searched && active) {
      lastSearch = { userId, active, results, found, pagenum };
    }
  }, [userId, active, results, found, pagenum, searched]);

  // Coming back from a judgment, return to the result it was opened from.
  useEffect(() => {
    if (restored?.opened) {
      document
        .getElementById(`case-${restored.opened}`)
        ?.scrollIntoView({ block: "center" });
    }
  }, [restored]);

  const loadSaved = useCallback(async () => {
    if (!userId) {
      setSaved([]);
      return;
    }
    try {
      const response = await api.get("/api/cases/saved");
      setSaved(response.data || []);
    } catch {
      // Non-fatal: search still works without the saved list.
      setSaved([]);
    }
  }, [userId]);

  useEffect(() => {
    loadSaved();
  }, [loadSaved]);

  const rememberSearch = (entry) => {
    const next = [
      entry,
      ...readRecent().filter(
        (r) =>
          r.query !== entry.query ||
          r.court !== entry.court ||
          r.fromDate !== entry.fromDate ||
          r.toDate !== entry.toDate
      ),
    ].slice(0, MAX_RECENT);
    setRecent(next);
    localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  };

  // `overrides` lets a recent-search chip or an example query run without
  // waiting for the state it just set to land.
  const runSearch = async (overrides = {}, page = 0) => {
    const search =
      page > 0 ? active : { query, court, fromDate, toDate, ...overrides };

    if (!search.query.trim()) {
      setError("Please type something to search for.");
      return;
    }
    const id = ++requestId.current;

    if (page === 0) {
      setLoading(true);
      setLoadingMore(false);
      setSuggestions(null);
    } else {
      setLoadingMore(true);
    }
    setError("");
    setShowSaved(false);

    try {
      const response = await api.post("/ask", {
        query: search.query,
        doctypes: search.court || undefined,
        fromdate: toKanoonDate(search.fromDate),
        todate: toKanoonDate(search.toDate),
        pagenum: page,
      });
      if (id !== requestId.current) return;
      const cases = response.data.cases || [];
      if (page > 0 && cases.length === 0) {
        setError("No more results could be loaded right now.");
        setLoadingMore(false);
        return;
      }
      setActive(search);
      // Append on "Load more", replace on a fresh search.
      setResults((prev) => (page === 0 ? cases : [...prev, ...cases]));
      setFound(response.data.found || 0);
      setPagenum(page);
      setSearched(true);
      if (page === 0) rememberSearch(search);
    } catch (err) {
      if (id !== requestId.current) return;
      setError(describeError(err, "Something went wrong with the search. Please try again."));
    }
    setLoading(false);
    setLoadingMore(false);
  };

  const suggestTerms = async () => {
    if (!query.trim()) {
      setError("Describe your problem in the search box first.");
      return;
    }
    setSuggesting(true);
    setSuggestions(null);
    setError("");
    try {
      const { data } = await api.post("/ask/suggest", { query });
      setSuggestions(data.suggestions);
    } catch (err) {
      setError(describeError(err, "Couldn't get suggestions. You can still search."));
    }
    setSuggesting(false);
  };

  const applyAndSearch = (entry) => {
    setQuery(entry.query);
    setCourt(entry.court || "");
    setFromDate(entry.fromDate || "");
    setToDate(entry.toDate || "");
    runSearch(entry, 0);
  };

  const savedIds = new Set(saved.map((c) => c.case_id));

  const toggleSave = async (result) => {
    if (!userId) return;
    const isSaved = savedIds.has(result.case_id);
    // Optimistic: the list is cosmetic and a failed write is re-synced by
    // loadSaved() below.
    setSaved((prev) =>
      isSaved
        ? prev.filter((c) => c.case_id !== result.case_id)
        : [...prev, result]
    );
    try {
      if (isSaved) {
        await api.delete(`/api/cases/saved/${result.case_id}`);
      } else {
        await api.post("/api/cases/saved", {
          case_id: result.case_id,
          case_title: result.case_title || "",
          court: result.court || "",
          date: result.date || "",
          url: result.url || "",
        });
      }
    } catch {
      loadSaved();
    }
  };

  // The backend tags every result with where it came from, so the page can
  // credit Indian Kanoon (required by their terms) or say plainly that it
  // fell back to the bundled offline dataset.
  const isLive = results.some((r) => r.source === "indiankanoon");
  const isFallback = results.length > 0 && !isLive;
  const shown = showSaved ? saved : results;
  const hasMore = !showSaved && results.length > 0 && results.length < found;

  // Visual layer follows the Figma "Query Page" frame (node 16:68): centred
  // title, pill search row, soft radial glows in opposite corners.
  return (
    <div className="relative min-h-[92vh] w-full overflow-hidden bg-white font-poppins">
      <Glow className="-left-40 top-10" />
      <Glow className="-right-40 bottom-0" />

      <div className="relative mx-auto max-w-3xl px-6 ">
        <h1 className="text-center text-[30px] font-bold text-black">
          Case <span className="text-brand">Search</span>
        </h1>
        <p className="mt-1 text-center text-[15px] text-ink-muted">
          Search Indian court judgments by keyword, court and date.
        </p>

        <div className="mt-6 flex flex-col items-center gap-3 sm:flex-row sm:justify-center">
          <input
            type="text"
            className="h-[48px] w-full rounded-[20px] border-2 border-brand px-5 text-[15px] text-ink placeholder:text-ink-muted focus:outline-none focus:ring-1 focus:ring-brand sm:max-w-[477px]"
            placeholder="Search terms, or describe your problem"
            aria-label="Search terms, or describe your problem"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && runSearch()}
          />
          <button
            className="flex h-[39px] shrink-0 items-center gap-2 rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-8 text-[16px] font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-wait disabled:opacity-60"
            onClick={() => runSearch()}
            disabled={loading}
          >
            {loading && <Loader2 className="animate-spin" size={16} />}
            {loading ? "Searching..." : "Search"}
          </button>
        </div>

        <div className="mt-3 flex justify-center">
          <button
            onClick={suggestTerms}
            disabled={suggesting || loading}
            className="flex items-center gap-1.5 text-[13px] font-semibold text-brand hover:underline disabled:cursor-wait disabled:opacity-60"
          >
            {suggesting ? (
              <Loader2 className="animate-spin" size={14} />
            ) : (
              <Lightbulb size={14} />
            )}
            {suggesting
              ? "Finding legal terms…"
              : "Not sure of the legal words? Get suggestions"}
          </button>
        </div>

        {suggestions && (
          <div className="mt-4 rounded-[14px] bg-brand/5 p-4">
            {suggestions.length === 0 ? (
              <p className="text-center text-[13px] text-ink-muted">
                No suggestions for that. Try describing the legal problem in a
                sentence.
              </p>
            ) : (
              <>
                <p className="text-[13px] text-ink-muted">
                  Suggested by AI. Choose one to search for it:
                </p>
                <ul className="mt-2 flex flex-col gap-2">
                  {suggestions.map(({ terms, meaning }) => (
                    <li key={terms}>
                      <button
                        onClick={() =>
                          applyAndSearch({ query: terms, court, fromDate, toDate })
                        }
                        className="w-full rounded-[10px] bg-white px-3 py-2 text-left hover:ring-1 hover:ring-brand"
                      >
                        <span className="block text-[14px] font-semibold text-ink">
                          {terms}
                        </span>
                        <span dir="auto" className="block text-[13px] text-ink-muted">
                          {meaning}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}

        <div className="mt-4 flex flex-col items-center gap-3 sm:flex-row sm:justify-center">
          <select
            value={court}
            onChange={(e) => setCourt(e.target.value)}
            className="h-[41px] w-full rounded-[20px] border-2 border-brand bg-white px-4 text-[15px] text-ink-muted focus:outline-none focus:ring-1 focus:ring-brand sm:max-w-[230px]"
          >
            <option value="">All courts</option>
            {COURT_GROUPS.map(([groupLabel, courts]) => (
              <optgroup key={groupLabel} label={groupLabel}>
                {courts.map(([code, name]) => (
                  <option key={code} value={code}>
                    {name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>

          <label className="flex items-center gap-2 text-[13px] text-ink-muted">
            From
            <input
              type="date"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
              className="h-[41px] rounded-[20px] border-2 border-brand px-3 text-[14px] text-ink focus:outline-none focus:ring-1 focus:ring-brand"
            />
          </label>
          <label className="flex items-center gap-2 text-[13px] text-ink-muted">
            To
            <input
              type="date"
              value={toDate}
              onChange={(e) => setToDate(e.target.value)}
              className="h-[41px] rounded-[20px] border-2 border-brand px-3 text-[14px] text-ink focus:outline-none focus:ring-1 focus:ring-brand"
            />
          </label>
        </div>

        {userId && saved.length > 0 && (
          <div className="mt-5 flex justify-center">
            <button
              onClick={() => setShowSaved((v) => !v)}
              className={`flex items-center gap-2 rounded-pill border px-4 py-1.5 text-[13px] font-semibold transition-colors ${
                showSaved
                  ? "border-brand bg-brand/10 text-brand"
                  : "border-ink-faint/40 text-ink-muted hover:border-brand hover:text-brand"
              }`}
            >
              <Star size={14} className={showSaved ? "fill-brand" : ""} />
              Saved cases ({saved.length})
            </button>
          </div>
        )}

        {recent.length > 0 && !showSaved && (
          <div className="mt-5">
            <p className="mb-2 text-center text-[13px] text-ink-faint">
              Recent searches
            </p>
            <div className="flex flex-wrap justify-center gap-2">
              {recent.map((entry, i) => (
                <button
                  key={`${entry.query}-${i}`}
                  onClick={() => applyAndSearch(entry)}
                  className="rounded-pill border border-ink-faint/40 px-3 py-1 text-[13px] text-ink-muted transition-colors hover:border-brand hover:text-brand"
                >
                  {entry.query}
                </button>
              ))}
            </div>
          </div>
        )}

        {error && (
          <p className="mt-5 text-center text-[14px] text-red-500">{error}</p>
        )}

        {!searched && !showSaved && !loading && (
          <div className="mt-10">
            <p className="mb-3 text-center text-[14px] text-ink-muted">
              Not sure where to start? Try one of these:
            </p>
            <div className="flex flex-wrap justify-center gap-2">
              {EXAMPLE_QUERIES.map((example) => (
                <button
                  key={example}
                  onClick={() => applyAndSearch({ query: example })}
                  className="rounded-pill bg-brand/5 px-4 py-2 text-[13px] text-ink transition-colors hover:bg-brand/10"
                >
                  {example}
                </button>
              ))}
            </div>
          </div>
        )}

        {isFallback && !showSaved && (
          <p className="mt-6 rounded-[14px] bg-brand/5 px-4 py-3 text-center text-[13px] text-ink-muted">
            Live search is unavailable, so these results come from the bundled
            offline dataset — Supreme Court judgments from 2024 onward only.
            Court and date filters don't apply to it.
          </p>
        )}

        {searched && !showSaved && !loading && results.length === 0 && !error && (
          <p className="mt-10 text-center text-[15px] text-ink-muted">
            No cases matched that query. Try broader wording or removing the
            court and date filters.
          </p>
        )}

        {shown.length > 0 && (
          <>
            <p className="mt-10 text-[13px] text-ink-faint">
              {showSaved
                ? `${saved.length} saved case${saved.length === 1 ? "" : "s"}`
                : `Showing ${results.length} of ${found.toLocaleString()}`}
            </p>
            <div className="mt-3 space-y-4">
              {shown.map((result) => (
                <ResultCard
                  key={result.case_id}
                  result={result}
                  canSave={Boolean(userId)}
                  isSaved={savedIds.has(result.case_id)}
                  onToggleSave={() => toggleSave(result)}
                />
              ))}
            </div>
          </>
        )}

        {hasMore && (
          <div className="mt-6 flex justify-center">
            <button
              onClick={() => runSearch({}, pagenum + 1)}
              disabled={loadingMore}
              className="flex items-center gap-2 rounded-pill border-2 border-brand px-6 py-2 text-[14px] font-semibold text-brand transition-colors hover:bg-brand/5 disabled:cursor-wait disabled:opacity-60"
            >
              {loadingMore && <Loader2 className="animate-spin" size={15} />}
              {loadingMore ? "Loading..." : "Load more results"}
            </button>
          </div>
        )}

        {(isLive || showSaved) && (
          // Attribution is mandatory under Indian Kanoon's API terms.
          <p className="mt-8 text-center text-[13px] text-ink-muted">
            Case data powered by{" "}
            <a
              href="https://indiankanoon.org/"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-brand hover:underline"
            >
              IKanoon
            </a>
          </p>
        )}
      </div>
    </div>
  );
};

// Live results open in the in-app reader; offline fallback results have no
// Indian Kanoon id behind them, so they stay as plain cards.
const ResultCard = ({ result, canSave, isSaved, onToggleSave }) => {
  const readable = result.source !== "local" && result.case_id;

  return (
    <div
      id={`case-${result.case_id}`}
      onClick={(e) => {
        if (lastSearch && e.target.closest('a[href^="/case/"]')) {
          lastSearch.opened = result.case_id;
        }
      }}
      className="rounded-[20px] border border-ink-faint/25 bg-white p-5 shadow-brand-card"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="mb-1 text-[13px] font-semibold text-ink-muted">
            {[result.court, formatDate(result.date)].filter(Boolean).join(" | ")}
          </p>
          {result.case_title &&
            (readable ? (
              <Link
                to={`/case/${result.case_id}`}
                className="text-[16px] font-bold text-ink hover:text-brand hover:underline"
              >
                {result.case_title}
              </Link>
            ) : (
              <h2 className="text-[16px] font-bold text-ink">
                {result.case_title}
              </h2>
            ))}
        </div>

        {canSave && (
          <button
            onClick={onToggleSave}
            aria-label={isSaved ? "Remove from saved cases" : "Save this case"}
            title={isSaved ? "Remove from saved cases" : "Save this case"}
            className="shrink-0 rounded-full p-1.5 text-ink-faint transition-colors hover:text-brand"
          >
            <Star size={18} className={isSaved ? "fill-brand text-brand" : ""} />
          </button>
        )}
      </div>

      {result.description && (
        <p className="mt-2 text-[14px] leading-relaxed text-ink">
          {result.description}
        </p>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-4">
        {readable && (
          <Link
            to={`/case/${result.case_id}`}
            className="text-[13px] font-semibold text-brand hover:underline"
          >
            Read and explain
          </Link>
        )}
        {result.url && (
          <a
            href={result.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-[13px] text-ink-muted hover:text-brand"
          >
            Read on Indian Kanoon
            <ExternalLink size={13} />
          </a>
        )}
      </div>
    </div>
  );
};

// Soft radial wash used in the corners of several Figma frames.
const Glow = ({ className = "" }) => (
  <div
    aria-hidden="true"
    className={`pointer-events-none absolute h-[472px] w-[547px] opacity-50 ${className}`}
    style={{
      background:
        "radial-gradient(closest-side, rgba(255,143,39,0.45), rgba(255,255,255,0) 100%)",
    }}
  />
);

export default AvailableDocuments;
