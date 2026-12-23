import React, { useState, useRef } from "react";
import axios from "axios";
import { Upload } from "lucide-react";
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

const Translate = () => {
  const [file, setFile] = useState(null);
  const [language, setLanguage] = useState("");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const fileInputRef = useRef(null);

  const handleFileChange = (e) => {
    setFile(e.target.files[0]);
  };

  const handleDragOver = (event) => {
    event.preventDefault();
  };

  const handleDrop = (event) => {
    event.preventDefault();
    if (event.dataTransfer.files && event.dataTransfer.files[0]) {
      setFile(event.dataTransfer.files[0]);
      setError("");
    }
  };

  const handleBrowseClick = () => {
    fileInputRef.current?.click();
  };

  const handleTranslate = async () => {
    if (!file || !language) {
      alert("Please select a file and a language.");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    // NB: differs from Docai.jsx's default query — preserved as-is.
    formData.append("query", question || "Summarise the document");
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

  // Replaces the previous switch-on-label dispatch — same handlers, same
  // order, without the missing default case the linter flagged.
  const actions = [
    { label: "Translate", run: handleTranslate, primary: true },
    { label: "Summarize", run: handleSummarize },
    { label: "Simplify Language", run: handleSimplify },
    { label: "Ask Question", run: handleGetAnswer },
  ];

  // Visual layer follows the Figma "document" frame (node 20:2), same as
  // Docai.jsx — these two components are near-duplicates of one another
  // (see CLAUDE.md's "Known inconsistencies").
  return (
    <div className="relative min-h-[92vh] w-full overflow-hidden bg-white p-6 font-poppins lg:p-10">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-40 bottom-0 h-[472px] w-[547px] opacity-50"
        style={{
          background:
            "radial-gradient(closest-side, rgba(255,143,39,0.45), rgba(255,255,255,0) 100%)",
        }}
      />

      <div className="relative mx-auto grid max-w-[1360px] gap-8 lg:grid-cols-2">
        {/* Left: upload */}
        <div>
          {file ? (
            <div className="flex h-[425px] flex-col items-center justify-center rounded-[60px] border-4 border-dashed border-brand bg-white px-8 text-center shadow-brand-card">
              <p className="truncate text-[15px] text-ink-muted">
                Selected file: {file.name}
              </p>
              <button
                onClick={handleBrowseClick}
                className="mt-4 text-[14px] font-semibold text-brand hover:underline"
              >
                Choose a different file
              </button>
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileChange}
                className="hidden"
                accept=".pdf"
              />
            </div>
          ) : (
            <div
              className="flex h-[425px] cursor-pointer flex-col items-center justify-center rounded-[60px] border-4 border-dashed border-brand bg-white px-8 text-center shadow-brand-card"
              onDragOver={handleDragOver}
              onDrop={handleDrop}
              onClick={handleBrowseClick}
            >
              <Upload className="mb-6 text-ink-muted" size={58} />
              <p className="text-[20px] text-ink-muted">
                Drag and Drop files to upload
              </p>
              <p className="mt-2 text-[20px] text-ink-muted">or</p>
              <button className="mt-6 h-[48px] rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-10 text-[16px] font-semibold text-white transition-opacity hover:opacity-90">
                Browse
              </button>
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileChange}
                className="hidden"
                accept=".pdf"
              />
            </div>
          )}
        </div>

        {/* Right: actions and output */}
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap gap-3">
            {actions.map(({ label, run, primary }) => (
              <button
                key={label}
                onClick={run}
                className={`h-[39px] rounded-pill px-6 text-[16px] font-bold text-white transition-opacity hover:opacity-90 ${
                  primary
                    ? "bg-gradient-to-r from-brand-from/80 to-brand-to"
                    : "bg-gradient-to-r from-[#ff917b]/80 to-[#fcca82]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="h-[41px] w-full max-w-[255px] rounded-[20px] border-2 border-brand bg-white px-4 text-[15px] text-ink-muted focus:outline-none focus:ring-1 focus:ring-brand"
          >
            <option value="">Select Language</option>
            {LANGUAGES.map(([code, name]) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </select>

          <input
            type="text"
            placeholder="Enter your question here"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="h-[41px] w-full rounded-[20px] border-2 border-brand px-4 text-[15px] text-ink placeholder:text-ink-muted focus:outline-none focus:ring-1 focus:ring-brand"
          />

          <div className="min-h-[300px] rounded-[19px] border-4 border-ink-muted/30 bg-white p-5 shadow-[0px_4px_4px_0px_rgba(0,0,0,0.10),0px_0px_10.4px_1px_rgba(0,0,0,0.10)]">
            <h3 className="text-[15px] text-ink-muted">Output</h3>
            <div className="mt-3 max-h-[300px] overflow-y-auto">
              <p className="whitespace-pre-wrap text-[14px] leading-relaxed text-ink">
                {result}
              </p>
            </div>
            {error && <p className="mt-2 text-[14px] text-red-500">{error}</p>}
          </div>
        </div>
      </div>
    </div>
  );
};

export default Translate;
