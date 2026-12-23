import React, { useState, useCallback } from "react";
import axios from "axios";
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
import { API_BASE_URL } from "../api/config";
import { describeError } from "../api/errors";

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

// What the Output panel calls each action's result, keyed by button label.
const OUTPUT_LABELS = {
  Translate: "Translation",
  Summarize: "Summary",
  "Simplify Language": "Simplified language",
  "Ask Question": "Answer",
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
  const [language, setLanguage] = useState("");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const [pdfUrl, setPdfUrl] = useState(null);
  // Label of the action currently running (null when idle) — drives both the
  // per-button spinner and the dimming of every *other* button.
  const [activeAction, setActiveAction] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  // Which action the Output panel is currently showing (or running).
  const [resultLabel, setResultLabel] = useState("");
  const [uploadedAt, setUploadedAt] = useState(null);
  const [showPreview, setShowPreview] = useState(false);

  const onDrop = useCallback((acceptedFiles) => {
    const dropped = acceptedFiles[0];
    if (!dropped) return;
    if (dropped.size > MAX_BYTES) {
      setError("That file is larger than 40 MB. Please upload a smaller PDF.");
      return;
    }
    setError("");
    // NOT set here. Selecting a local file is instantaneous — the only slow
    // part is rendering the PDF, and the preview is collapsed by default in
    // this layout. Setting it on drop left the card spinning forever, since
    // the iframe that clears it was never mounted.
    setIsUploading(false);
    setShowPreview(false);
    setFile(dropped);
    setPdfUrl(URL.createObjectURL(dropped));
    setUploadedAt(new Date());
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({ onDrop });

  const handleTranslate = async () => {
    if (!file || !language) {
      alert("Please select a file and a language.");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    formData.append(
      "query",
      question ||
        "explain each and every line the document while maintaining same paragraph and also remove the markdown and html tags"
    );
    formData.append("translation_language", language);

    try {
      const response = await axios.post(
        `${API_BASE_URL}/process_pdf/`,
        formData,
        {
          headers: { "Content-Type": "multipart/form-data" },
        }
      );
      setResult(response.data.translated_answer || "No translation available.");
      setError("");
    } catch (error) {
      console.error("Error translating document:", error);
      setError(describeError(error, "Error translating document. Please try again."));
    }
  };

  const handleSummarize = async () => {
    if (!file) {
      alert("Please select a file.");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    formData.append("query", question || "Summarize the document");

    try {
      const response = await axios.post(
        `${API_BASE_URL}/process_pdf/`,
        formData,
        {
          headers: { "Content-Type": "multipart/form-data" },
        }
      );
      setResult(response.data.answer || "No summary available.");
      setError("");
    } catch (error) {
      console.error("Error summarizing document:", error);
      setError(describeError(error, "Error summarizing document. Please try again."));
    }
  };

  const handleSimplify = async () => {
    if (!file) {
      alert("Please select a file.");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    formData.append("query", "Simplify the language of the document");

    try {
      const response = await axios.post(
        `${API_BASE_URL}/process_pdf/`,
        formData,
        {
          headers: { "Content-Type": "multipart/form-data" },
        }
      );
      setResult(response.data.answer || "No simplified version available.");
      setError("");
    } catch (error) {
      console.error("Error simplifying document:", error);
      setError(describeError(error, "Error simplifying document. Please try again."));
    }
  };

  const handleGetAnswer = async () => {
    if (!file || !question) {
      alert("Please select a file and enter a question.");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    formData.append("query", question);

    try {
      const response = await axios.post(
        `${API_BASE_URL}/process_pdf/`,
        formData,
        {
          headers: { "Content-Type": "multipart/form-data" },
        }
      );
      setResult(response.data.answer || "No answer available.");
      setError("");
    } catch (error) {
      console.error("Error getting answer:", error);
      setError(describeError(error, "Error getting answer. Please try again."));
    }
  };

  // The design puts three tools in a row and moves the fourth ("Ask") into
  // the query bar beside the question field, where it belongs.
  const TOOL_ACTIONS = [
    { label: "Summarize", run: handleSummarize, icon: Sparkles, },
    { label: "Simplify Language", run: handleSimplify, icon: PenLine },
    { label: "Translate", run: handleTranslate, icon: Globe },
  ];

  // One action at a time: the handlers all hit the same `/process_pdf/`
  // endpoint and write to the same `result`, so overlapping runs would race.
  const runAction = async (label, run) => {
    if (activeAction) return;
    setActiveAction(label);
    // The panel belongs to this action from now on, so drop the previous
    // one's output rather than leaving it sitting under a new heading.
    setResult("");
    setError("");
    setResultLabel(OUTPUT_LABELS[label]);
    try {
      await run();
    } finally {
      setActiveAction(null);
    }
  };

  const busy = activeAction !== null;

  // Layout follows the "doc-ai-clean-minimal" frame (Figma file
  // CMV96xEk70INJHT4ZiW7KA, node 2:9): off-white canvas, a 480px ingress
  // column beside a flexible operations column. Header excluded, as asked.
  //
  // Buttons and type deliberately do NOT follow that frame's flat #ea580c /
  // #09090b palette — they use this app's brand tokens (gradient pills,
  // `ink` text) so Doc.AI still looks like the rest of Legaily. The frame's
  // neutral chrome (surface canvas, hairline card borders) is kept, since
  // that is what gives the layout its clean feel.
  return (
    <div className="min-h-[92vh] w-full bg-surface font-poppins lg:min-h-[calc(100vh-72px)]">
      <div className="mx-auto max-w-[1360px] px-6 lg:px-12">
        {/* Hero banner */}
        <div className="pb-4 pt-8">
          <h1 className="text-[28px] font-bold leading-tight text-black">
            Legal Document Intelligence
          </h1>
          <p className="mt-2 max-w-[720px] text-[14px] text-ink-muted">
            Upload case briefs, statutory material or draft files to immediately
            analyze, query, or restructure your legal arguments.
          </p>
        </div>

        {/* Workspace */}
        <div className="flex flex-col gap-8 pb-12 lg:flex-row">
          {/* Ingress panel */}
          <div className="flex w-full flex-col gap-6 lg:w-[480px] lg:shrink-0">
            <div
              {...getRootProps()}
              className={`flex h-[280px] cursor-pointer flex-col items-center justify-center gap-4 rounded-pill border-2 border-dashed border-brand bg-white p-8 text-center transition-colors ${
                isDragActive ? "bg-brand/5" : ""
              }`}
            >
              <input {...getInputProps()} accept=".pdf" />
              <CloudUpload className="text-brand" size={40} strokeWidth={1.5} />
              <div className="flex flex-col gap-1.5">
                <p className="text-[15px] font-medium text-ink">
                  {isDragActive
                    ? "Drop the file here"
                    : "Drag and drop case files here"}
                </p>
                {/* The design says "PDF, DOCX, TXT". The backend extracts text
                    with PyPDF2, which reads PDFs only — claiming the other two
                    would be false. */}
                <p className="text-[12px] text-ink-muted">
                  Supports PDF up to 40MB
                </p>
              </div>
              <span className="rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-6 py-2.5 text-[14px] font-semibold text-white">
                Browse Files
              </span>
            </div>

            {file && (
              <div className="rounded-[8px] border border-line bg-white p-4">
                <div className="flex items-center gap-3">
                  <Briefcase
                    className="shrink-0 text-brand"
                    size={24}
                    strokeWidth={1.5}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[13px] font-semibold text-ink">
                      {file.name}
                    </p>
                    <p className="text-[11px] text-ink-muted">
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
                <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-[12px]">
                  <button
                    onClick={() => {
                      // Spinner belongs to the iframe, so it starts when the
                      // iframe is about to mount and ends on its onLoad.
                      if (!showPreview) setIsUploading(true);
                      setShowPreview((v) => !v);
                    }}
                    className="flex items-center gap-1.5 font-semibold text-brand hover:underline"
                  >
                    {showPreview && isUploading && (
                      <Loader2 size={12} className="animate-spin" />
                    )}
                    {showPreview ? "Hide preview" : "Preview document"}
                  </button>
                  <button
                    onClick={() => {
                      setFile(null);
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
                    src={pdfUrl}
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
                {TOOL_ACTIONS.map(({ label, run, icon: Icon, primary }) => {
                  const isRunning = activeAction === label;
                  return (
                    <button
                      key={label}
                      onClick={() => runAction(label, run)}
                      disabled={busy}
                      className={`flex items-center gap-1.5 rounded-pill px-5 py-2.5 text-[13px] transition-opacity bg-gradient-to-r from-brand-from/80 to-brand-to font-semibold text-white ${
                        // While one action runs it stays fully opaque; the
                        // others fade back so it's obvious which one you're
                        // waiting on.
                        busy
                          ? isRunning
                            ? "cursor-wait opacity-100"
                            : "cursor-not-allowed opacity-40"
                          : "hover:opacity-90"
                      }`}
                    >
                      {isRunning ? (
                        <Loader2 size={14} className="animate-spin" />
                      ) : (
                        <Icon size={14} />
                      )}
                      {label}
                    </button>
                  );
                })}
              </div>

              <label className="flex items-center gap-2 rounded-[6px] border border-line bg-white px-3 py-2 text-[12px]">
                <span className="font-medium text-ink-muted">To Language:</span>
                <span className="relative flex items-center">
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                    className="appearance-none bg-transparent pr-5 font-semibold text-ink focus:outline-none"
                  >
                    <option value="">English</option>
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
                  e.key === "Enter" &&
                  !busy &&
                  runAction("Ask Question", handleGetAnswer)
                }
                placeholder={`Ask any question about this document (e.g., "What are the termination liabilities?")`}
                className="min-w-0 flex-1 bg-transparent text-[14px] text-ink placeholder:text-ink-muted focus:outline-none"
              />
              <button
                onClick={() => runAction("Ask Question", handleGetAnswer)}
                disabled={busy}
                className={`flex shrink-0 items-center gap-1.5 rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-5 py-2 text-[13px] font-semibold text-white transition-opacity ${
                  busy ? "cursor-not-allowed opacity-50" : "hover:opacity-90"
                }`}
              >
                {activeAction === "Ask Question" && (
                  <Loader2 size={13} className="animate-spin" />
                )}
                Ask Doc AI
              </button>
            </div>

            {/* Output card */}
            <div className="flex h-[360px] flex-col gap-4 rounded-[12px] border border-line bg-white p-6 shadow-[0px_4px_6px_rgba(0,0,0,0.03)]">
              <div className="flex shrink-0 items-center justify-between gap-3">
                <h2 className="text-[14px] font-bold uppercase text-ink">
                  Analysis Insights :
                </h2>
                <StatusPill busy={busy} action={activeAction} label={resultLabel} hasResult={Boolean(result)} />
              </div>

              <div className="min-h-0 flex-1 overflow-y-auto">
                {busy ? (
                  <div className="flex h-full flex-col items-center justify-center gap-3">
                    <Loader2 className="animate-spin text-brand" size={30} />
                    <p className="text-[13px] text-ink-muted">
                      {activeAction === "Ask Question"
                        ? "Finding an answer…"
                        : `${activeAction} in progress…`}
                    </p>
                  </div>
                ) : result ? (
                  <>
                    {/* <p className="text-[16px] font-semibold text-ink">
                      {resultLabel}
                    </p> */}
                    <p className="mt-3 whitespace-pre-wrap text-[13px] leading-relaxed text-ink-muted">
                      {result}
                    </p>
                  </>
                ) : (
                  <div className="flex h-full flex-col items-center justify-center gap-2 text-center">
                    <p className="text-[14px] text-ink-muted">
                      {file
                        ? "Choose an action above, or ask a question about this document."
                        : "Upload a document to get started."}
                    </p>
                  </div>
                )}
              </div>

              {error && (
                <p className="shrink-0 text-[13px] text-red-600">{error}</p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

// The design's static "SYSTEM IDLE" chip, wired to what the page is actually
// doing. Also where the per-action result label lives now that the output
// heading is fixed text.
const StatusPill = ({ busy, action, label, hasResult }) => {
  const state = busy
    ? { dot: "bg-brand animate-pulse", text: `${action} RUNNING`, tone: "text-brand" }
    : hasResult
    ? { dot: "bg-ok", text: `${label} READY`, tone: "text-ok" }
    : { dot: "bg-ok", text: "SYSTEM IDLE", tone: "text-ok" };

  return (
    <span className="flex shrink-0 items-center gap-1.5">
      <span className={`h-1.5 w-1.5 rounded-full ${state.dot}`} />
      <span className={`text-[11px] font-semibold uppercase ${state.tone}`}>
        {state.text}
      </span>
    </span>
  );
};

export default Docai;
