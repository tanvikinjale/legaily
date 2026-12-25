import React from "react";
import { Link } from "react-router-dom";

// Judgments the bot looked up. They are real search results; only the choice
// of which to show is the bot's.
const Judgments = ({ judgments, searchedFor }) => {
  if (!judgments?.length) return null;
  const live = judgments.some((j) => j.source !== "local");
  return (
    <div className="border-t border-line pt-3 text-[13px]">
      <h4 className="font-semibold text-ink">Judgments to read</h4>
      <ol className="mt-1.5 space-y-1.5">
        {judgments.map((j, i) => (
          <li key={j.case_id} className="rounded-[10px] border border-line px-3 py-2">
            {/* Offline results have no full text to open. */}
            {j.source !== "local" ? (
              <Link
                to={`/case/${encodeURIComponent(j.case_id)}`}
                className="font-semibold text-brand-dark hover:underline"
              >
                {i + 1}. {j.case_title}
              </Link>
            ) : (
              <span className="font-semibold">
                {i + 1}. {j.case_title}
              </span>
            )}
            <p className="text-ink-muted">{j.court}</p>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-[12px] text-ink-muted">
        Searched for “{searchedFor}”. The bot has seen only a short extract of
        each, so open a judgment to see what the court decided.{" "}
        {live ? (
          // Attribution is mandatory under Indian Kanoon's API terms.
          <>
            Case data powered by{" "}
            <a
              href="https://indiankanoon.org/"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-brand-dark hover:underline"
            >
              IKanoon
            </a>
          </>
        ) : (
          "Live search was unavailable, so these are from our offline Supreme Court collection (2024 onwards)."
        )}
      </p>
    </div>
  );
};

export default Judgments;
