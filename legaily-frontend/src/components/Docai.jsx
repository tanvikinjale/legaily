import React, { useState, useCallback, useRef } from "react";
import { Link } from "react-router-dom";
import {
  Briefcase,
  ChevronDown,
  CircleCheck,
  CloudUpload,
  Globe,
  Loader2,
  PenLine,
  Search,
  Sparkles,
} from "lucide-react";
import { useDropzone } from "react-dropzone";
import { api } from "../api/client";
import { describeError } from "../api/errors";

const LANGUAGES = [
  ["en", "English"],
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

// Each button: what the Output panel calls its result, and what it sends.
// "Translate" is a server-side task (a faithful translation, with its own
// instructions); the rest are questions answered in plain language.
const ACTIONS = {
  Summarize: { output: "Summary", query: "Summarize the document" },
  "Simplify Language": {
    output: "Simplified language",
    query: "Simplify the language of the document",
  },
  Translate: { output: "Translation", task: "translate" },
  "Ask Question": { output: "Answer" },
};

// How each quoted passage fared when the server looked for it in the PDF.
// "unchecked" is not a failure: scans have no text to search.
const SOURCE_STATUS = {
  verified: { text: "Found in the document", tone: "text-ok" },
  not_found: {
    text: "Exact wording not found. Check this page yourself.",
    tone: "text-red-600",
  },
  unchecked: {
    text: "Couldn't be checked automatically (scanned or unsearchable text).",
    tone: "text-ink-muted",
  },
};

// The design's upload zone advertises a 40MB ceiling. Enforced here so the
// copy is true rather than decorative.
const MAX_BYTES = 40 * 1024 * 1024;

const formatSize = (bytes) => {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
};

// Renamed from `Translate` — this file exported a component with the same
// name as the one in Translate.jsx, which made the two near-duplicates easy
// to confuse. Internal identifier only; the default export is unchanged.
const Docai = () => {
  const [file, setFile] = useState(null);
  const [language, setLanguage] = useState("en");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState("");
  const [sources, setSources] = useState([]);
  // The profile role that set the answer's style, or null.
  const [writtenFor, setWrittenFor] = useState(null);
  const [error, setError] = useState("");
  const [pdfUrl, setPdfUrl] = useState(null);
  // Label of the action currently running (null when idle) — drives both the
  // per-button spinner and the dimming of every *other* button.
  const [activeAction, setActiveAction] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  // What the Output panel is currently showing (or running), e.g.
  // "Summary · Hindi", and which action produced it.
  const [resultLabel, setResultLabel] = useState("");
  const [resultAction, setResultAction] = useState(null);
  const [uploadedAt, setUploadedAt] = useState(null);
  const [showPreview, setShowPreview] = useState(false);
  const [previewPage, setPreviewPage] = useState(1);
  const fileCardRef = useRef(null);

  const openPage = (page) => {
    if (!showPreview || page !== previewPage) setIsUploading(true);
    setPreviewPage(page);
    setShowPreview(true);
    fileCardRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "nearest",
    });
  };

  const busy = activeAction !== null;

  // An answer belongs to the document it came from, so it goes when the
  // document does.
  const clearOutput = () => {
    setResult("");
    setSources([]);
    setWrittenFor(null);
    setResultLabel("");
    setResultAction(null);
    setError("");
  };

  const onDrop = useCallback((acceptedFiles, rejected) => {
    if (rejected.length > 0) {
      setError("Please upload one PDF file.");
      return;
    }
    const dropped = acceptedFiles[0];
    if (!dropped) return;
    if (dropped.size > MAX_BYTES) {
      setError("That file is larger than 40 MB. Please upload a smaller PDF.");
      return;
    }
    clearOutput();
    // NOT set here. Selecting a local file is instantaneous — the only slow
    // part is rendering the PDF, and the preview is collapsed by default in
    // this layout. Setting it on drop left the card spinning forever, since
    // the iframe that clears it was never mounted.
    setIsUploading(false);
    setShowPreview(false);
    setFile(dropped);
    setPreviewPage(1);
    setPdfUrl(URL.createObjectURL(dropped));
    setUploadedAt(new Date());
  }, []);

  // Disabled while an action runs, or its answer would land beside a
  // different document.
  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { "application/pdf": [".pdf"] },
    multiple: false,
    disabled: busy,
  });

  // The design puts three tools in a row and moves the fourth ("Ask") into
  // the query bar beside the question field, where it belongs.
  const TOOL_ACTIONS = [
    { label: "Summarize", icon: Sparkles },
    { label: "Simplify Language", icon: PenLine },
    { label: "Translate", icon: Globe },
  ];

  // One action at a time: they all write to the same `result`, so
  // overlapping runs would race.
  const runAction = async (label) => {
    if (busy) return;
    if (!file) {
      setError("Please upload a PDF first.");
      return;
    }
    const { output, query = question.trim(), task = "ask" } = ACTIONS[label];
    if (task === "ask" && !query) {
      setError("Please type a question first.");
      return;
    }

    // The panel belongs to this action from now on, so drop the previous
    // one's output rather than leaving it sitting under a new heading.
    clearOutput();
    setActiveAction(label);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("task", task);
      form.append("query", query);
      form.append("translation_language", language);
      const { data } = await api.post("/process_pdf/", form);
      const languageName = LANGUAGES.find(([code]) => code === language)[1];
      setResultLabel(`${output} · ${languageName}`);
      setResultAction(label);
      setSources(data.sources ?? []);
      setWrittenFor(data.written_for);
      if (data.answer) setResult(data.answer);
      else setError("Nothing came back for this document. Please try again.");
    } catch (err) {
      console.error(`${label} failed:`, err);
      setError(describeError(err, "Something went wrong. Please try again."));
    } finally {
      setActiveAction(null);
    }
  };

  return (
    <div className="page">
      <div className="page-body">
        {/* Hero banner */}
        <div className="pb-5">
          <h1 className="page-title">Understand a document</h1>
          <p className="page-intro">
            Upload a PDF to summarise, simplify, translate or ask questions
            about it.
          </p>
        </div>

        {/* Workspace */}
        <div className="flex flex-col gap-8 lg:flex-row">
          {/* Ingress panel */}
          <div className="flex w-full flex-col gap-6 lg:w-[480px] lg:shrink-0">
            <div
              {...getRootProps()}
              className={`flex h-[280px] cursor-pointer flex-col items-center justify-center gap-4 rounded-pill border-2 border-dashed border-brand bg-white p-8 text-center transition-colors ${
                isDragActive ? "bg-brand/5" : ""
              }`}
            >
              <input {...getInputProps()} />
              <CloudUpload className="text-brand" size={40} strokeWidth={1.5} />
              <div className="flex flex-col gap-1.5">
                <p className="text-[15px] font-medium text-ink">
                  {isDragActive
                    ? "Drop the file here"
                    : "Drag and drop a PDF here"}
                </p>
                {/* The design says "PDF, DOCX, TXT", but the backend takes
                    PDFs only. */}
                <p className="text-[13px] text-ink-muted">Up to 40 MB</p>
              </div>
              <span className={file ? "btn-outline" : "btn"}>
                {file ? "Choose another file" : "Choose a file"}
              </span>
            </div>

            {file && (
              <div
                ref={fileCardRef}
                className="rounded-[8px] border border-line bg-white p-4"
              >
                <div className="flex items-center gap-3">
                  <Briefcase
                    className="shrink-0 text-brand"
                    size={24}
                    strokeWidth={1.5}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[14px] font-semibold text-ink">
                      {file.name}
                    </p>
                    <p className="text-[12px] text-ink-muted">
                      {formatSize(file.size)}
                      {uploadedAt &&
                        ` · Uploaded ${uploadedAt.toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}`}
                    </p>
                  </div>
                  <CircleCheck className="shrink-0 text-ok" size={16} />
                </div>

                {/* The design replaces the old inline PDF viewer with this
                    compact card. The viewer is kept one click away rather
                    than dropped — reading the document while querying it is
                    the point of the page. */}
                <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-[13px]">
                  <button
                    onClick={() => {
                      // Spinner belongs to the iframe, so it starts when the
                      // iframe is about to mount and ends on its onLoad.
                      if (!showPreview) setIsUploading(true);
                      setShowPreview((v) => !v);
                    }}
                    className="flex items-center gap-1.5 font-semibold text-brand-dark hover:underline"
                  >
                    {showPreview && isUploading && (
                      <Loader2 size={12} className="animate-spin" />
                    )}
                    {showPreview ? "Hide preview" : "Preview document"}
                  </button>
                  <button
                    onClick={() => {
                      setFile(null);
                      clearOutput();
                      setPdfUrl(null);
                      setIsUploading(false);
                      setShowPreview(false);
                    }}
                    disabled={busy}
                    className="text-ink-muted hover:text-brand disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Remove
                  </button>
                </div>

                {showPreview && pdfUrl && (
                  <iframe
                    // Remounted per page: the viewer ignores a changed #page.
                    key={previewPage}
                    src={`${pdfUrl}#page=${previewPage}`}
                    title="PDF Viewer"
                    onLoad={() => setIsUploading(false)}
                    className="mt-3 h-[420px] w-full rounded-[8px] border border-line"
                  />
                )}
              </div>
            )}
          </div>

          {/* Operations panel */}
          <div className="flex min-w-0 flex-1 flex-col gap-5">
            {/* Actions bar */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-2">
                {TOOL_ACTIONS.map(({ label, icon: Icon }) => {
                  const isRunning = activeAction === label;
                  return (
                    <button
                      key={label}
                      onClick={() => runAction(label)}
                      disabled={busy || !file}
                      // The running one stays fully visible, so it's clear
                      // which one you're waiting on.
                      className={`btn-outline ${
                        isRunning
                          ? "disabled:cursor-wait disabled:opacity-100"
                          : ""
                      }`}
                    >
                      {isRunning ? (
                        <Loader2 size={15} className="animate-spin" />
                      ) : (
                        <Icon size={15} />
                      )}
                      {label}
                    </button>
                  );
                })}
              </div>

              <label className="flex items-center gap-2 rounded-[6px] border border-line bg-white px-3 py-2 text-[13px]">
                <span className="font-medium text-ink-muted">Answer in:</span>
                <span className="relative flex items-center">
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                    disabled={busy}
                    className="appearance-none bg-transparent pr-5 font-semibold text-ink focus:outline-none"
                  >
                    {LANGUAGES.map(([code, name]) => (
                      <option key={code} value={code}>
                        {name}
                      </option>
                    ))}
                  </select>
                  <ChevronDown
                    size={12}
                    className="pointer-events-none absolute right-0 text-ink-muted"
                  />
                </span>
              </label>
            </div>

            {/* Query bar */}
            <div className="flex items-center gap-3 rounded-[8px] border border-line bg-white p-3">
              <Search size={16} className="shrink-0 text-ink-muted" />
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) =>
                  e.key === "Enter" && runAction("Ask Question")
                }
                aria-label="Your question about this document"
                placeholder={`Ask a question, e.g. "How do I end this agreement?"`}
                className="min-w-0 flex-1 bg-transparent text-[14px] text-ink placeholder:text-ink-muted focus:outline-none"
              />
              <button
                onClick={() => runAction("Ask Question")}
                disabled={busy || !file}
                className={`btn shrink-0 ${
                  activeAction === "Ask Question"
                    ? "disabled:cursor-wait disabled:opacity-100"
                    : ""
                }`}
              >
                {activeAction === "Ask Question" && (
                  <Loader2 size={13} className="animate-spin" />
                )}
                Ask
              </button>
            </div>

            {/* Output card */}
            <div className="panel flex min-h-[360px] flex-col gap-4 p-6">
              <div className="flex shrink-0 items-center justify-between gap-3">
                <h2 className="panel-title">{resultLabel || "Answer"}</h2>
                {result && !busy && (
                  <span className="flex items-center gap-1.5 text-[14px] font-semibold text-emerald-700">
                    <CircleCheck size={15} />
                    Ready
                  </span>
                )}
              </div>

              <div className="flex flex-1 flex-col">
                {busy ? (
                  <div className="flex flex-1 flex-col items-center justify-center gap-3">
                    <Loader2 className="animate-spin text-brand" size={30} />
                    <p className="text-[14px] text-ink-muted">
                      {activeAction === "Ask Question"
                        ? "Finding an answer…"
                        : `${activeAction} in progress…`}
                    </p>
                  </div>
                ) : result ? (
                  <>
                    {resultAction === "Translate" && (
                      <p className="mb-3 rounded-[8px] bg-brand/5 px-3 py-2 text-[13px] text-ink-muted">
                        This is an AI translation, not a certified one. Check it
                        against the original before relying on it.
                      </p>
                    )}
                    {/* dir="auto": Urdu reads right to left. */}
                    <p
                      dir="auto"
                      className="whitespace-pre-wrap break-words text-[15px] leading-relaxed text-black"
                    >
                      {result}
                    </p>
                    {sources.length > 0 && (
                      <SourceList sources={sources} onOpenPage={openPage} />
                    )}
                    {writtenFor && (
                      <p className="mt-4 text-[13px] text-ink-muted">
                        Written for: {writtenFor}, from{" "}
                        <Link
                          to="/profile"
                          className="font-semibold text-brand-dark hover:underline"
                        >
                          your profile
                        </Link>
                        .
                      </p>
                    )}
                  </>
                ) : (
                  <div className="flex flex-1 flex-col items-center justify-center gap-2 text-center">
                    <p className="text-[14px] text-ink-muted">
                      {file
                        ? "Choose an action above, or ask a question about this document."
                        : "Upload a PDF first. Your answer will appear here."}
                    </p>
                  </div>
                )}
              </div>

              {error && (
                <p className="shrink-0 text-[14px] text-red-600">{error}</p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const SourceList = ({ sources, onOpenPage }) => (
  <section className="mt-5 border-t border-line pt-4">
    <h3 className="text-[14px] font-semibold text-ink">From the document</h3>
    <ul className="mt-3 flex flex-col gap-3">
      {sources.map(({ page, quote, status }, i) => (
        <li key={i} className="rounded-[8px] border border-line p-3">
          <blockquote dir="auto" className="text-[14px] text-ink">
            “{quote}”
          </blockquote>
          <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[13px]">
            <button
              onClick={() => onOpenPage(page)}
              className="font-semibold text-brand-dark hover:underline"
            >
              Page {page}
            </button>
            <span className={SOURCE_STATUS[status].tone}>
              {SOURCE_STATUS[status].text}
            </span>
          </div>
        </li>
      ))}
    </ul>
  </section>
);

export default Docai;
