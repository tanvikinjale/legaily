import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, Lightbulb, Loader2, Search, Star } from "lucide-react";
import { api } from "../api/client";
import { describeError } from "../api/errors";
import { formatDate } from "../api/formatDate";
import { useSavedCases } from "../api/useSavedCases";
import { useAuth } from "../auth/AuthContext";
import { CaseNote, SaveButton } from "./SavedCaseControls";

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

// Renamed from `QueryPage` — this file exported a component with that name
// while QueryPage.jsx exported another one, which made it easy to edit the
// wrong file. Internal identifier only; the default export is unchanged.
const AvailableDocuments = () => {
  const userId = useAuth().user?.uid;
  const [restored] = useState(() =>
    lastSearch?.userId === userId ? lastSearch : null,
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
  const {
    saved,
    find,
    save,
    remove,
    saveNote,
    error: savedError,
  } = useSavedCases();
  const [wantSaved, setShowSaved] = useState(false);
  // Removing the last saved case goes back to the search results.
  const showSaved = wantSaved && saved.length > 0;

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

  const rememberSearch = (entry) => {
    const next = [
      entry,
      ...readRecent().filter(
        (r) =>
          r.query !== entry.query ||
          r.court !== entry.court ||
          r.fromDate !== entry.fromDate ||
          r.toDate !== entry.toDate,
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
      setError(
        describeError(
          err,
          "Something went wrong with the search. Please try again.",
        ),
      );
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
      setError(
        describeError(err, "Couldn't get suggestions. You can still search."),
      );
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

  // The backend tags every result with where it came from, so the page can
  // credit Indian Kanoon (required by their terms) or say plainly that it
  // fell back to the bundled offline dataset.
  const isLive = results.some((r) => r.source === "indiankanoon");
  const isFallback = results.length > 0 && !isLive;
  const shown = showSaved ? saved : results;
  const hasMore = !showSaved && results.length > 0 && results.length < found;

  // Laid out like Doc.AI: what you ask on the left, what comes back on the
  // right.
  return (
    <div className="page">
      <div className="page-body">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="page-title">Case Search</h1>
            <p className="page-intro">
              Search Indian court judgments by keyword, court and date.
            </p>
          </div>
          {userId && saved.length > 0 && (
            <button
              onClick={() => setShowSaved((v) => !v)}
              aria-pressed={showSaved}
              className={`btn-outline ${showSaved ? "bg-brand/10" : ""}`}
            >
              <Star size={15} className={showSaved ? "fill-brand" : ""} />
              Saved cases ({saved.length})
            </button>
          )}
        </div>

        <div className="mt-5 flex flex-col gap-8 lg:flex-row lg:items-start">
          <div className="flex w-full flex-col gap-5 lg:w-[380px] lg:shrink-0">
            <div className="panel flex flex-col gap-4 p-5">
              <label className="field-label">
                Search terms, or describe your problem
                <textarea
                  dir="auto"
                  rows={3}
                  className="field mt-1.5 resize-y py-2.5"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => {
                    // isComposing: Enter is also how Indian-language
                    // keyboards accept a suggested word.
                    if (
                      e.key === "Enter" &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault();
                      if (!loading) runSearch();
                    }
                  }}
                />
              </label>

              <button
                onClick={suggestTerms}
                disabled={suggesting || loading}
                className="flex items-center gap-1.5 text-left text-[14px] font-semibold text-brand-dark hover:underline disabled:cursor-wait disabled:opacity-60"
              >
                {suggesting ? (
                  <Loader2 className="shrink-0 animate-spin" size={14} />
                ) : (
                  <Lightbulb className="shrink-0" size={14} />
                )}
                {suggesting
                  ? "Finding legal terms…"
                  : "Not sure of the legal words? Get suggestions"}
              </button>

              {suggestions && (
                <div className="rounded-[8px] bg-brand/5 p-3">
                  {suggestions.length === 0 ? (
                    <p className="text-[14px] text-ink-muted">
                      No suggestions for that. Try describing the legal problem
                      in a sentence.
                    </p>
                  ) : (
                    <>
                      <p className="text-[14px] text-ink-muted">
                        Suggested by AI. Choose one to search for it:
                      </p>
                      <ul className="mt-2 flex flex-col gap-2">
                        {suggestions.map(({ terms, meaning }) => (
                          <li key={terms}>
                            <button
                              onClick={() =>
                                applyAndSearch({
                                  query: terms,
                                  court,
                                  fromDate,
                                  toDate,
                                })
                              }
                              className="w-full rounded-[8px] bg-white px-3 py-2 text-left hover:ring-1 hover:ring-brand"
                            >
                              <span className="block text-[14px] font-semibold text-ink">
                                {terms}
                              </span>
                              <span
                                dir="auto"
                                className="block text-[14px] text-ink-muted"
                              >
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

              <label className="field-label">
                Court
                <select
                  value={court}
                  onChange={(e) => setCourt(e.target.value)}
                  className="field mt-1.5"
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
              </label>

              <div className="grid grid-cols-2 gap-3">
                <label className="field-label min-w-0">
                  From
                  <input
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                    className="field mt-1.5 px-2.5 text-[14px]"
                  />
                </label>
                <label className="field-label min-w-0">
                  To
                  <input
                    type="date"
                    value={toDate}
                    onChange={(e) => setToDate(e.target.value)}
                    className="field mt-1.5 px-2.5 text-[14px]"
                  />
                </label>
              </div>

              <button
                className="btn"
                onClick={() => runSearch()}
                disabled={loading}
              >
                {loading ? (
                  <Loader2 className="animate-spin" size={16} />
                ) : (
                  <Search size={16} />
                )}
                {loading ? "Searching..." : "Search"}
              </button>
            </div>

            {recent.length > 0 && (
              // On a phone this would sit between the search and its results.
              <div
                className={`px-1 ${shown.length > 0 ? "max-lg:hidden" : ""}`}
              >
                <h2 className="mb-1 text-[14px] font-semibold text-ink">
                  Recent searches
                </h2>
                <ul className="divide-y divide-line">
                  {recent.map((entry, i) => (
                    <li key={`${entry.query}-${i}`}>
                      <button
                        dir="auto"
                        onClick={() => applyAndSearch(entry)}
                        className="w-full break-words py-2.5 text-left text-[14px] text-ink hover:text-brand-dark"
                      >
                        {entry.query}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="flex min-w-0 flex-1 flex-col gap-4">
            {savedError && (
              <p role="alert" className="text-[14px] text-red-600">
                {savedError}
              </p>
            )}
            {error && (
              <p role="alert" className="text-[14px] text-red-600">
                {error}
              </p>
            )}

            {shown.length > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="panel-title">
                  {showSaved ? "Saved cases" : "Results"}
                </h2>
                <p className="text-[14px] text-ink-muted">
                  {showSaved
                    ? `${saved.length} saved case${saved.length === 1 ? "" : "s"}`
                    : `Showing ${results.length} of ${found.toLocaleString()}`}
                </p>
              </div>
            )}

            {isFallback && !showSaved && (
              <p className="rounded-[8px] bg-brand/5 px-4 py-3 text-[14px] text-ink-muted">
                Live search is unavailable, so these results come from the
                bundled offline dataset — Supreme Court judgments from 2024
                onward only. Court and date filters don't apply to it.
              </p>
            )}

            {shown.length === 0 && (
              <div className="panel flex min-h-[320px] flex-col items-center justify-center gap-4 p-6 text-center">
                {loading ? (
                  <>
                    <Loader2 className="animate-spin text-brand" size={30} />
                    <p className="text-[14px] text-ink-muted">
                      Searching judgments…
                    </p>
                  </>
                ) : searched ? (
                  <p className="max-w-[420px] text-[14px] text-ink-muted">
                    No cases matched that query. Try broader wording or removing
                    the court and date filters.
                  </p>
                ) : (
                  <>
                    <p className="text-[14px] text-ink-muted">
                      Not sure where to start? Try one of these:
                    </p>
                    <div className="flex flex-wrap justify-center gap-2">
                      {EXAMPLE_QUERIES.map((example) => (
                        <button
                          key={example}
                          onClick={() => applyAndSearch({ query: example })}
                          className="rounded-pill bg-brand/5 px-4 py-2 text-[14px] text-ink transition-colors hover:bg-brand/10"
                        >
                          {example}
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </div>
            )}

            {shown.map((result) => (
              <ResultCard
                key={result.case_id}
                result={result}
                entry={find(result.case_id)}
                onSave={() => save(result)}
                onRemove={() => remove(result.case_id)}
                onSaveNote={(note) => saveNote(result.case_id, note)}
              />
            ))}

            {hasMore && (
              <button
                onClick={() => runSearch({}, pagenum + 1)}
                disabled={loadingMore}
                className="btn-outline self-center"
              >
                {loadingMore && <Loader2 className="animate-spin" size={15} />}
                {loadingMore ? "Loading..." : "Load more results"}
              </button>
            )}

            {(isLive || showSaved) && (
              // Attribution is mandatory under Indian Kanoon's API terms.
              <p className="mt-2 text-center text-[13px] text-ink-muted">
                Case data powered by{" "}
                <a
                  href="https://indiankanoon.org/"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-brand-dark hover:underline"
                >
                  IKanoon
                </a>
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

// Live results open in the in-app reader; offline fallback results have no
// Indian Kanoon id behind them, so they stay as plain cards.
const ResultCard = ({ result, entry, onSave, onRemove, onSaveNote }) => {
  const readable = result.source !== "local" && result.case_id;

  return (
    <div
      id={`case-${result.case_id}`}
      onClick={(e) => {
        if (lastSearch && e.target.closest('a[href^="/case/"]')) {
          lastSearch.opened = result.case_id;
        }
      }}
      className="panel p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="mb-1 text-[13px] font-medium text-ink-muted">
            {[result.court, formatDate(result.date)]
              .filter(Boolean)
              .join(" | ")}
          </p>
          {result.case_title &&
            (readable ? (
              <Link
                to={`/case/${result.case_id}`}
                className="text-[16px] font-semibold text-black hover:text-brand-dark hover:underline"
              >
                {result.case_title}
              </Link>
            ) : (
              <h2 className="text-[16px] font-semibold text-black">
                {result.case_title}
              </h2>
            ))}
        </div>

        <SaveButton entry={entry} onSave={onSave} onRemove={onRemove} />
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
            className="text-[14px] font-semibold text-brand-dark hover:underline"
          >
            Read and explain
          </Link>
        )}
        {result.url && (
          <a
            href={result.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-[14px] text-ink-muted hover:text-brand"
          >
            Read on Indian Kanoon
            <ExternalLink size={13} />
          </a>
        )}
      </div>

      {entry && <CaseNote note={entry.note} onSave={onSaveNote} />}
    </div>
  );
};

export default AvailableDocuments;
