import React, { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  CalendarDays,
  CloudUpload,
  FileText,
  MessageSquare,
  PenLine,
  Scale,
} from "lucide-react";
import logo from "../assets/logo.png";
import { useAuth } from "../auth/AuthContext";

// Only what the app really does, each linked to the page that does it.
// Grouped because the app serves two quite different readers.
const FEATURE_GROUPS = [
  {
    audience: "If you need legal help",
    items: [
      {
        icon: FileText,
        title: "Understand any document",
        body: "Upload a PDF and get it summarised, simplified or translated. Quotes link to the page they came from.",
        cta: "Upload a document",
        to: "/doc.ai",
      },
      {
        icon: MessageSquare,
        title: "Ask a legal question",
        body: "Describe your situation in your own words. Get your rights and next steps in plain language.",
        cta: "Ask the chatbot",
        to: "/query-page",
      },
      {
        icon: Scale,
        title: "Find case law",
        body: "Search judgments from the Supreme Court, High Courts and tribunals, then have one explained.",
        cta: "Search cases",
        to: "/available-documents",
      },
    ],
  },
  {
    audience: "If you practise law",
    items: [
      {
        icon: PenLine,
        title: "Draft faster",
        body: "Nine Indian templates, from a legal notice to a vakalatnama, or your own from Word. Download as PDF or DOCX.",
        cta: "Open drafts",
        to: "/drafts",
      },
      {
        icon: CalendarDays,
        title: "Track your hearings",
        body: "Every matter with its hearing history, a reminder when one has no next date, and Google Calendar sync.",
        cta: "Open the diary",
        to: "/adv.diary",
      },
    ],
  },
];

// The hero's example: one line of a notice, explained in three languages.
const MEANINGS = [
  [
    "en",
    "English",
    "A cheque was returned unpaid, and you are being asked for ₹45,000. Pay within 15 days of getting this notice, or the other side may file a case in court.",
  ],
  [
    "hi",
    "हिन्दी",
    "एक चेक बाउंस हुआ है और आपसे ₹45,000 माँगे जा रहे हैं। यह नोटिस मिलने के 15 दिन के भीतर भुगतान करें, नहीं तो सामने वाला पक्ष अदालत में केस कर सकता है।",
  ],
  [
    "mr",
    "मराठी",
    "एक चेक वटला नाही आणि तुमच्याकडे ₹45,000 मागितले जात आहेत. ही नोटीस मिळाल्यापासून 15 दिवसांत पैसे द्या, नाहीतर समोरची व्यक्ती न्यायालयात खटला दाखल करू शकते.",
  ],
];

// The languages Doc.AI answers in (LANGUAGES in app/genai/rag.py).
const LANGUAGES = [
  ["en", "English"],
  ["hi", "हिन्दी"],
  ["mr", "मराठी"],
  ["bn", "বাংলা"],
  ["ta", "தமிழ்"],
  ["te", "తెలుగు"],
  ["gu", "ગુજરાતી"],
  ["kn", "ಕನ್ನಡ"],
  ["ml", "മലയാളം"],
  ["pa", "ਪੰਜਾਬੀ"],
  ["or", "ଓଡ଼ିଆ"],
  ["as", "অসমীয়া"],
  ["ne", "नेपाली"],
  ["ur", "اردو"],
];

const HOW_IT_WORKS = [
  {
    step: "Bring your problem",
    body: "A notice you don't understand, a question about your rights, or a judgment you need to read.",
  },
  {
    step: "Read it in plain language",
    body: "Written for someone without legal training, with the source one click away.",
  },
  {
    step: "Act on it",
    body: "Draft the reply, find the precedent, or contact your District Legal Services Authority.",
  },
];

const WRAP = "mx-auto max-w-[1360px] px-4 sm:px-6 lg:px-12";
const HEADING = "text-[24px] font-bold leading-tight text-black lg:text-[32px]";

export default function Home() {
  const { user } = useAuth();
  // Signed out, go straight to the popup rather than via the private page:
  // that detour unmounts this page and loses the scroll position behind it.
  const linkTo = (path) =>
    user ? { to: path } : { to: "/sign-in", state: { from: path } };

  return (
    <div className="w-full bg-surface font-poppins text-ink">
      <main>
        <section
          className={`${WRAP} grid items-center gap-12 py-12 lg:grid-cols-[5fr_6fr] lg:py-[72px]`}
        >
          <div>
            <h1 className="[text-wrap:balance] text-[34px] font-bold leading-[1.12] tracking-[-0.02em] text-black sm:text-[44px] xl:text-[54px]">
              Understand the legal paper in your hand
            </h1>
            <p className="mt-5 max-w-[500px] text-[16px] leading-relaxed text-ink-muted sm:text-[17px]">
              Upload a notice, contract or judgment and Legaily explains it in
              plain language, in English or 13 Indian languages. No document?
              Just ask your question.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                {...linkTo("/doc.ai")}
                className="btn min-h-[50px] px-7 text-[16px]"
              >
                <CloudUpload size={19} />
                Upload a document
              </Link>
              <Link
                {...linkTo("/query-page")}
                className="btn-outline min-h-[50px] px-6 text-[16px]"
              >
                Ask a question
              </Link>
            </div>
          </div>

          <ExplainedNotice />
        </section>

        <section className="border-y border-line bg-white">
          <div className={`${WRAP} py-16`}>
            <h2 className={HEADING}>Choose where to start</h2>
            {FEATURE_GROUPS.map(({ audience, items }) => (
              <div key={audience} className="mt-8">
                <h3 className="text-[14px] font-semibold text-ink-muted">
                  {audience}
                </h3>
                <div
                  className={`mt-3.5 grid gap-5 ${
                    items.length === 2 ? "md:grid-cols-2" : "md:grid-cols-3"
                  }`}
                >
                  {items.map(({ icon: Icon, title, body, cta, to }) => (
                    <Link
                      key={title}
                      {...linkTo(to)}
                      className="panel group flex flex-col p-6 transition-colors hover:border-brand"
                    >
                      <Icon
                        size={28}
                        strokeWidth={1.5}
                        className="text-brand"
                      />
                      <h4 className="mt-4 text-[18px] font-semibold text-black">
                        {title}
                      </h4>
                      <p className="mb-5 mt-2 text-[14px] leading-relaxed text-ink-muted">
                        {body}
                      </p>
                      <span className="mt-auto flex items-center gap-1.5 text-[14px] font-semibold text-brand-dark">
                        {cta}
                        <ArrowRight
                          size={15}
                          className="transition-transform group-hover:translate-x-1"
                        />
                      </span>
                    </Link>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section
          className={`${WRAP} grid items-center gap-8 py-16 lg:grid-cols-[2fr_3fr] lg:gap-16`}
        >
          <div>
            <h2 className={HEADING}>Read it in the language you think in</h2>
            <p className="mt-3.5 max-w-[440px] text-[15px] leading-relaxed text-ink-muted">
              Summaries, answers, translations and judgment explanations come in
              any of these.
            </p>
          </div>
          <ul className="flex flex-wrap gap-x-7 gap-y-1.5">
            {LANGUAGES.map(([code, name]) => (
              <li
                key={code}
                lang={code}
                className="text-[22px] font-medium leading-normal text-black lg:text-[32px]"
              >
                {name}
              </li>
            ))}
          </ul>
        </section>

        <section className="border-t border-line bg-white">
          <div className={`${WRAP} py-16`}>
            <h2 className={HEADING}>
              From a document you can&apos;t read to a step you can take
            </h2>
            <ol className="mt-8 grid gap-8 md:grid-cols-3">
              {HOW_IT_WORKS.map(({ step, body }, index) => (
                <li key={step} className="flex gap-4">
                  <span
                    aria-hidden="true"
                    className="text-[40px] font-bold leading-none text-brand"
                  >
                    {index + 1}
                  </span>
                  <div>
                    <h3 className="text-[17px] font-semibold text-black">
                      {step}
                    </h3>
                    <p className="mt-1.5 text-[14px] leading-relaxed text-ink-muted">
                      {body}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Darker than the brand gradient so the white text is readable. */}
        <section className="bg-gradient-to-r from-[#c93a14] to-[#b5520a] text-white">
          <div
            className={`${WRAP} flex flex-wrap items-center justify-between gap-x-12 gap-y-6 py-11`}
          >
            <div>
              <h2 className="text-[24px] font-bold leading-tight">
                Need a person, not an app?
              </h2>
              <p className="mt-2 max-w-[520px] text-[15px] leading-relaxed">
                Free legal aid is available through your District Legal Services
                Authority.
              </p>
            </div>
            <dl className="flex flex-wrap gap-x-10 gap-y-4">
              {[
                ["Legal aid helpline", "15100"],
                ["Emergency", "112"],
              ].map(([name, number]) => (
                <div key={number}>
                  <dt className="text-[14px]">{name}</dt>
                  <dd className="text-[36px] font-bold leading-tight">
                    <a href={`tel:${number}`} className="hover:underline">
                      {number}
                    </a>
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        </section>
      </main>

      <footer
        className={`${WRAP} flex flex-wrap items-center justify-between gap-4 py-6`}
      >
        <img src={logo} alt="Legaily" className="h-12 w-auto" />
        <p className="max-w-[560px] text-[13px] leading-relaxed text-ink-muted">
          Legaily gives general information about Indian law, not legal advice.
          For your own case, consult an advocate or your District Legal Services
          Authority.
        </p>
      </footer>
    </div>
  );
}

const ExplainedNotice = () => {
  const [language, setLanguage] = useState("en");
  const [, , meaning] = MEANINGS.find(([code]) => code === language);

  return (
    <div className="panel min-w-0 overflow-hidden">
      <div className="p-5 sm:p-6">
        <div className="flex justify-between gap-3 text-[13px] font-semibold text-ink-muted">
          <h2>What the notice says</h2>
          <span>Example</span>
        </div>
        <p className="mt-3 font-serif text-[16px] leading-[1.7] text-black">
          “…you are hereby called upon to make payment of the said sum of Rs.
          45,000/-{" "}
          <mark className="bg-brand/15 text-inherit">
            within fifteen days of the receipt of this notice
          </mark>
          , failing which my client shall be constrained to initiate proceedings
          under Section 138 of the Negotiable Instruments Act, 1881…”
        </p>
      </div>
      <div className="border-t-2 border-dashed border-brand bg-brand/5 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <h2 className="text-[13px] font-semibold">What it means for you</h2>
          <div className="flex gap-1.5">
            {MEANINGS.map(([code, name]) => (
              <button
                key={code}
                type="button"
                lang={code}
                aria-pressed={code === language}
                onClick={() => setLanguage(code)}
                className={`min-h-[40px] rounded-pill border bg-white px-3.5 text-[14px] font-semibold ${
                  code === language
                    ? "border-brand text-brand-dark"
                    : "border-line text-ink hover:border-brand"
                }`}
              >
                {name}
              </button>
            ))}
          </div>
        </div>
        {/* Tall enough for the longest one, so switching moves nothing. */}
        <p
          lang={language}
          aria-live="polite"
          className="mt-3.5 min-h-[165px] text-[17px] font-medium leading-[1.7] text-black sm:min-h-[125px]"
        >
          {meaning}
        </p>
      </div>
    </div>
  );
};
