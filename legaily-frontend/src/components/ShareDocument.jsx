import React, { useCallback, useState } from "react";
import axios from "axios";
import { useDropzone } from "react-dropzone";
import { Check, Copy, Download, Loader2, Upload } from "lucide-react";
import { API_BASE_URL } from "../api/config";

// Replaces JudgeView.jsx and LawyerView.jsx, which framed this as a judge
// handing a document to a lawyer. Nothing enforced those roles — both pages
// were visible to any signed-in user — and the retrieval path was keyed on
// the caller's OWN email, so the only person who could ever redeem a code
// was the person who created it. One honest screen instead: send a
// document, or fetch one someone sent you.
const ShareDocument = () => {
  const [file, setFile] = useState(null);
  const [code, setCode] = useState("");
  const [copied, setCopied] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");

  const [inputCode, setInputCode] = useState("");
  const [fetching, setFetching] = useState(false);
  const [fetchError, setFetchError] = useState("");
  const [received, setReceived] = useState(null);

  const email = localStorage.getItem("email");

  const onDrop = useCallback((accepted) => {
    if (!accepted[0]) return;
    setFile(accepted[0]);
    setCode("");
    setUploadError("");
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({ onDrop });

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setUploadError("");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("email", email || "");
      const { data } = await axios.post(`${API_BASE_URL}/api/pdf/upload`, form);
      setCode(data.code);
    } catch (err) {
      setUploadError(
        err.response?.data?.error || "Upload failed. Please try again."
      );
    } finally {
      setUploading(false);
    }
  };

  const copyCode = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard is blocked in some browsers/contexts; the code is on
      // screen and selectable either way.
      setCopied(false);
    }
  };

  const handleFetch = async () => {
    if (!inputCode.trim()) return;
    setFetching(true);
    setFetchError("");
    setReceived(null);
    try {
      const { data } = await axios.post(
        `${API_BASE_URL}/api/pdf/access`,
        { uniqueID: inputCode.trim() },
        { responseType: "blob" }
      );
      const url = URL.createObjectURL(
        new Blob([data], { type: "application/pdf" })
      );
      setReceived(url);
    } catch (err) {
      setFetchError(
        err.response?.status === 404
          ? "No document found for that code. Check it and try again."
          : "Could not fetch that document. Please try again."
      );
    } finally {
      setFetching(false);
    }
  };

  const pill =
    "flex h-[39px] items-center gap-2 rounded-pill px-6 text-[15px] font-semibold transition-opacity disabled:cursor-not-allowed disabled:opacity-50";

  return (
    <div className="min-h-[92vh] w-full bg-white p-6 font-poppins lg:min-h-[calc(100vh-72px)] lg:p-8">
      <div className="mx-auto max-w-[1360px]">
        <h1 className="text-[28px] font-bold text-black">Share a document</h1>
        <p className="mt-2 max-w-[720px] text-[14px] text-ink-muted">
          Upload a file to get a share code, or enter a code someone gave you
          to download their document.
        </p>

        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          {/* Send ------------------------------------------------------ */}
          <section className="rounded-[19px] border border-ink-faint/25 bg-white p-6 shadow-brand-card">
            <h2 className="text-[16px] font-semibold text-ink">
              Send a document
            </h2>

            <div
              {...getRootProps()}
              className={`mt-4 flex h-[220px] cursor-pointer flex-col items-center justify-center gap-3 rounded-[16px] border-2 border-dashed border-brand bg-white px-6 text-center transition-colors ${
                isDragActive ? "bg-brand/5" : ""
              }`}
            >
              <input {...getInputProps()} accept=".pdf" />
              <Upload className="text-ink-muted" size={38} />
              <p className="text-[15px] text-ink-muted">
                {isDragActive
                  ? "Drop the file here"
                  : "Drag and drop a PDF, or"}
              </p>
              <span className="rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-6 py-2 text-[14px] font-semibold text-white">
                Browse
              </span>
            </div>

            {file && (
              <p className="mt-3 truncate text-[13px] text-ink-muted">
                Selected: {file.name}
              </p>
            )}

            <button
              onClick={handleUpload}
              disabled={!file || uploading}
              className={`${pill} mt-4 bg-gradient-to-r from-brand-from/80 to-brand-to text-white hover:opacity-90`}
            >
              {uploading && <Loader2 size={16} className="animate-spin" />}
              {uploading ? "Uploading…" : "Upload and get code"}
            </button>

            {uploadError && (
              <p className="mt-3 text-[13px] text-red-600">{uploadError}</p>
            )}

            {code && (
              <div className="mt-4 rounded-[14px] bg-brand/5 p-4">
                <p className="text-[13px] font-semibold text-ink">
                  Share this code with the recipient
                </p>
                <div className="mt-2 flex flex-wrap items-center gap-3">
                  <code className="min-w-0 flex-1 break-all rounded-[10px] border border-ink-faint/25 bg-white px-3 py-2 text-[13px] text-ink">
                    {code}
                  </code>
                  <button
                    onClick={copyCode}
                    className="flex items-center gap-1.5 text-[13px] font-semibold text-brand hover:underline"
                  >
                    {copied ? <Check size={14} /> : <Copy size={14} />}
                    {copied ? "Copied" : "Copy"}
                  </button>
                </div>
                {/* The code is the only thing protecting the file, so say so
                    rather than letting someone paste it into a group chat
                    assuming it's just an id. */}
                <p className="mt-3 text-[12px] text-ink-muted">
                  Anyone with this code can download the document — send it the
                  way you would a password.
                  {email && ` A copy has also been emailed to ${email}.`}
                </p>
              </div>
            )}
          </section>

          {/* Receive --------------------------------------------------- */}
          <section className="rounded-[19px] border border-ink-faint/25 bg-white p-6 shadow-brand-card">
            <h2 className="text-[16px] font-semibold text-ink">
              Receive a document
            </h2>
            <p className="mt-1 text-[13px] text-ink-muted">
              Paste the code you were given. You do not need to be the person
              it was sent to.
            </p>

            <div className="mt-4 flex flex-wrap gap-3">
              <input
                type="text"
                value={inputCode}
                onChange={(e) => setInputCode(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleFetch()}
                placeholder="Enter share code"
                className="h-[42px] min-w-0 flex-1 rounded-[20px] border-2 border-brand px-4 text-[14px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand"
              />
              <button
                onClick={handleFetch}
                disabled={!inputCode.trim() || fetching}
                className={`${pill} bg-gradient-to-r from-brand-from/80 to-brand-to text-white hover:opacity-90`}
              >
                {fetching && <Loader2 size={16} className="animate-spin" />}
                {fetching ? "Fetching…" : "Get document"}
              </button>
            </div>

            {fetchError && (
              <p className="mt-3 text-[13px] text-red-600">{fetchError}</p>
            )}

            <div className="mt-4 h-[300px] overflow-hidden rounded-[16px] border border-ink-faint/25">
              {received ? (
                <iframe
                  src={received}
                  title="Shared document"
                  className="h-full w-full border-none"
                />
              ) : (
                <div className="flex h-full items-center justify-center px-6 text-center text-[14px] text-ink-muted">
                  The document will appear here.
                </div>
              )}
            </div>

            {received && (
              <a
                href={received}
                download="shared-document.pdf"
                className="mt-3 inline-flex items-center gap-1.5 text-[13px] font-semibold text-brand hover:underline"
              >
                <Download size={14} />
                Download
              </a>
            )}
          </section>
        </div>
      </div>
    </div>
  );
};

export default ShareDocument;
