import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ExternalLink, Loader2, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { useSavedCases } from "../api/useSavedCases";
import { CaseNote, SaveButton } from "./SavedCaseControls";

// Same language set Docai.jsx offers for /process_pdf/ translation.
const LANGUAGES = [
  ["as", "Assamese"],
  ["bn", "Bengali"],
  ["gu", "Gujarati"],
  ["hi", "Hindi"],
  ["kn", "Kannada"],
  ["ml", "Malayalam"],
  ["mr", "Marathi"],
  ["ne", "Nepali"],
  ["or", "Odia"],
  ["pa", "Punjabi"],
  ["ta", "Tamil"],
  ["te", "Telugu"],
  ["ur", "Urdu"],
];

const formatDate = (value) => {
  if (!value) return "";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString();
};

const CaseDetail = () => {
  const { tid } = useParams();
  const { find, save, remove, saveNote, error: savedError } = useSavedCases();
  const savedEntry = find(tid);

  const [caseData, setCaseData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [language, setLanguage] = useState("");
  const [explanation, setExplanation] = useState(null);
  const [explaining, setExplaining] = useState(false);
  const [explainError, setExplainError] = useState("");
  // Paragraph of the judgment a quoted passage was found in.
  const [highlighted, setHighlighted] = useState(null);

  // The server's paragraph numbers count this same split.
  const paragraphs = useMemo(
    () => (caseData?.text ? caseData.text.split("\n\n") : []),
    [caseData]
  );

  const showInJudgment = (paragraph) => {
    setHighlighted(paragraph);
    document
      .getElementById(`para-${paragraph}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const loadCase = useCallback(async () => {
    setLoading(true);
    setError("");
    // Reset the explanation too — otherwise following a "cited by" link
    // leaves the previous judgment's summary sitting under a new title.
    setExplanation(null);
    setExplainError("");
    setHighlighted(null);
    try {
      const response = await api.get(`/api/cases/${tid}`);
      setCaseData(response.data);
    } catch (err) {
      setError(
        err.response?.data?.error ||
          "Could not load this judgment. Please try again."
      );
      setCaseData(null);
    }
    setLoading(false);
  }, [tid]);

  useEffect(() => {
    loadCase();
  }, [loadCase]);

  const handleExplain = async () => {
    setExplaining(true);
    setExplainError("");
    try {
      const response = await api.post(
        `/api/cases/${tid}/explain`,
        { translation_language: language || undefined }
      );
      setExplanation(response.data);
    } catch (err) {
      setExplainError(
        err.response?.data?.error ||
          "Could not generate an explanation. Please try again."
      );
    }
    setExplaining(false);
  };

  return (
    <div className="relative min-h-[92vh] w-full overflow-hidden bg-white font-poppins">
      <Glow className="-left-40 top-10" />

      {/* Wider than the 3xl reading column it used to be — two side-by-side
          panels need the room, and the judgment text now has its own
          scroll container rather than setting the page width. */}
      <div className="relative mx-auto max-w-[1360px] px-6 py-8">
        <Link
          to="/available-documents"
          className="inline-flex items-center gap-1 text-[14px] font-semibold text-brand hover:underline"
        >
          <ArrowLeft size={15} />
          Back to search
        </Link>

        {loading && (
          <div className="mt-16 flex flex-col items-center gap-3">
            <Loader2 className="animate-spin text-brand" size={32} />
            <p className="text-[14px] text-ink-muted">Loading judgment…</p>
          </div>
        )}

        {error && !loading && (
          <p className="mt-16 text-center text-[15px] text-red-500">{error}</p>
        )}

        {caseData && !loading && (
          <>
            <p className="mt-6 text-[13px] font-semibold text-ink-muted">
              {[caseData.court, formatDate(caseData.date)]
                .filter(Boolean)
                .join(" | ")}
            </p>
            <h1 className="mt-1 text-[24px] font-bold leading-snug text-black">
              {caseData.case_title}
            </h1>

            {/* One action row: the source link, the explain action and its
                language sit together instead of stacking into three bands of
                chrome above the content. */}
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button
                onClick={handleExplain}
                disabled={explaining}
                className="flex h-[39px] items-center gap-2 rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-6 text-[15px] font-bold text-white transition-opacity hover:opacity-90 disabled:cursor-wait disabled:opacity-60"
              >
                {explaining ? (
                  <Loader2 className="animate-spin" size={16} />
                ) : (
                  <Sparkles size={16} />
                )}
                {explaining ? "Explaining…" : "Explain this judgment"}
              </button>

              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="h-[39px] rounded-[20px] border-2 border-brand bg-white px-3 text-[14px] text-ink-muted focus:outline-none focus:ring-1 focus:ring-brand"
              >
                <option value="">In English</option>
                {LANGUAGES.map(([code, name]) => (
                  <option key={code} value={code}>
                    In {name}
                  </option>
                ))}
              </select>

              <SaveButton
                key={tid}
                entry={savedEntry}
                onSave={() => save(caseData)}
                onRemove={() => remove(tid)}
                showLabel
              />

              {caseData.url && (
                <a
                  href={caseData.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-[13px] text-ink-muted hover:text-brand"
                >
                  Read on Indian Kanoon
                  <ExternalLink size={13} />
                </a>
              )}
            </div>

            {savedError && (
              <p className="mt-3 text-[14px] text-red-500">{savedError}</p>
            )}
            {savedEntry && (
              <CaseNote
                key={`note-${tid}`}
                note={savedEntry.note}
                onSave={(note) => saveNote(tid, note)}
              />
            )}

            {explainError && (
              <p className="mt-3 text-[14px] text-red-500">{explainError}</p>
            )}

            {/* Judgment and explanation side by side, so the plain-language
                version can be read against the text it came from rather than
                scrolled past it. Equal-height grid cells, each scrolling
                internally; they stack below lg. */}
            <div className="mt-5 grid gap-5 lg:h-[62vh] lg:min-h-[420px] lg:grid-cols-2">
              <Panel title="Full judgment">
                <div className="flex flex-col gap-4 text-[14px] leading-relaxed text-ink">
                  {paragraphs.length === 0 &&
                    "No judgment text was returned for this case."}
                  {paragraphs.map((text, i) => (
                    <p
                      key={i}
                      id={`para-${i}`}
                      className={`whitespace-pre-wrap ${
                        i === highlighted ? "rounded-[6px] bg-brand/10 ring-4 ring-brand/10" : ""
                      }`}
                    >
                      {text}
                    </p>
                  ))}
                </div>
              </Panel>

              <Panel
                title="Explanation"
                footer={
                  explanation && (
                    // Not optional. A confidently wrong summary of a real
                    // judgment is worse than no summary at all.
                    <p className="text-[12px] text-ink-muted">
                      AI-generated summary — it can be wrong or incomplete.
                      This is not legal advice; read the judgment itself
                      before relying on anything here.
                    </p>
                  )
                }
              >
                {explaining ? (
                  <div className="flex h-full flex-col items-center justify-center gap-3">
                    <Loader2 className="animate-spin text-brand" size={30} />
                    <p className="text-[14px] text-ink-muted">
                      Reading the judgment…
                    </p>
                  </div>
                ) : explanation ? (
                  <>
                    <p
                      dir="auto"
                      className="whitespace-pre-wrap text-[15px] leading-relaxed text-ink"
                    >
                      {explanation.explanation}
                    </p>
                    {explanation.truncated && (
                      <p className="mt-3 text-[13px] text-ink-muted">
                        This judgment is extremely long, so part of its middle
                        was left out. The beginning and the decision at the end
                        are covered.
                      </p>
                    )}
                    <SourceList
                      sources={explanation.sources}
                      onShow={showInJudgment}
                    />
                    {explanation.written_for && (
                      <p className="mt-4 text-[12px] text-ink-muted">
                        Written for: {explanation.written_for}, from{" "}
                        <Link
                          to="/profile"
                          className="font-semibold text-brand hover:underline"
                        >
                          your profile
                        </Link>
                        .
                      </p>
                    )}
                  </>
                ) : (
                  <p className="mt-6 text-center text-[14px] text-ink-muted">
                    Choose a language if you want one, then select
                    <span className="font-semibold text-ink">
                      {" "}
                      Explain this judgment
                    </span>
                    .
                  </p>
                )}
              </Panel>
            </div>

            <CitationList title="Cases cited" cases={caseData.cites} />
            <CitationList title="Cited by" cases={caseData.cited_by} />

            {/* Attribution is mandatory under Indian Kanoon's API terms. */}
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
          </>
        )}
      </div>
    </div>
  );
};

// Equal-height column with a fixed header, a scrolling body and an optional
// pinned footer — the footer is how the AI disclaimer stays visible instead
// of scrolling away below a long explanation.
const Panel = ({ title, children, footer }) => (
  <div className="flex min-h-0 flex-col rounded-[19px] border border-ink-faint/25 bg-white p-5 shadow-brand-card">
    <h2 className="shrink-0 text-[15px] font-semibold text-ink-muted">
      {title}
    </h2>
    <div className="mt-3 min-h-0 flex-1 overflow-y-auto max-lg:max-h-[420px]">
      {children}
    </div>
    {footer && (
      <div className="mt-3 shrink-0 border-t border-ink-faint/25 pt-3">
        {footer}
      </div>
    )}
  </div>
);

const SourceList = ({ sources, onShow }) => {
  if (!sources || sources.length === 0) return null;
  return (
    <section className="mt-5 border-t border-ink-faint/25 pt-4">
      <h3 className="text-[13px] font-semibold text-ink">From the judgment</h3>
      <ul className="mt-3 flex flex-col gap-3">
        {sources.map(({ quote, status, paragraph }, i) => (
          <li key={i} className="rounded-[8px] border border-line p-3">
            <blockquote dir="auto" className="text-[13px] text-ink">
              “{quote}”
            </blockquote>
            <div className="mt-1.5 text-[12px]">
              {status === "verified" ? (
                <button
                  onClick={() => onShow(paragraph)}
                  className="font-semibold text-brand hover:underline"
                >
                  Show in the judgment
                </button>
              ) : (
                <span className="text-red-600">
                  Exact wording not found in the judgment. Don't rely on this
                  quote.
                </span>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
};

const CitationList = ({ title, cases }) => {
  if (!cases || cases.length === 0) return null;
  return (
    <div className="mt-6">
      <h2 className="text-[15px] font-semibold text-ink-muted">{title}</h2>
      <ul className="mt-2 space-y-1">
        {cases.map((c) => (
          <li key={c.case_id}>
            <Link
              to={`/case/${c.case_id}`}
              className="text-[14px] text-brand hover:underline"
            >
              {c.case_title || c.case_id}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
};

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

export default CaseDetail;
