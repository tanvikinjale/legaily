import React from "react";
import { TriangleAlert } from "lucide-react";

// The official text of the BNS and BNSS sections an answer names, looked up
// by the server. An entry with no heading is a number the Act doesn't have.
const CitedSections = ({ sections }) => {
  if (!sections?.length) return null;
  return (
    <div className="border-t border-line pt-3 text-[13px]">
      <h4 className="font-semibold text-ink">Check the law cited here</h4>
      <ul className="mt-1.5 space-y-1.5">
        {sections.map((s) => (
          <li key={`${s.code} ${s.number}`}>
            {s.heading ? (
              <details className="rounded-[10px] border border-line px-3 py-2">
                <summary className="cursor-pointer">
                  <span className="font-semibold">
                    {s.code} {s.number}
                  </span>{" "}
                  {s.heading}
                </summary>
                {s.note && <p className="mt-2 font-semibold">{s.note}</p>}
                <p className="mt-2 max-h-72 overflow-y-auto">{s.text}</p>
                <a
                  href={`${s.source}#page=${s.page}`}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-2 inline-block text-brand-dark underline"
                >
                  Open in the Gazette of India (page {s.page})
                </a>
              </details>
            ) : (
              <p className="flex items-start gap-2 rounded-[10px] bg-red-50 px-3 py-2 text-red-700">
                <TriangleAlert size={16} className="mt-0.5 shrink-0" />
                The {s.code} has no Section {s.number}. Don't rely on this number.
              </p>
            )}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-[12px] text-ink-muted">
        Text as enacted in December 2023; later amendments are not included.
        Only BNS and BNSS sections are looked up, not other laws.
      </p>
    </div>
  );
};

export default CitedSections;
