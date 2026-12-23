import React from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  CalendarDays,
  FileText,
  FolderUp,
  MessageSquare,
  PenLine,
  Scale,
} from "lucide-react";
import homepageimg from "../assets/homepageimg.png";
import logo from "../assets/logo.png";
import uploadIcon from "../assets/upload.png";
import { useAuth } from "../auth/AuthContext";

// Visual layer follows the Figma "Home" frame (node 29:399). Colours, type
// and radii come from the tokens in tailwind.config.js. Content is static,
// so there is no component logic to preserve beyond the CTA route.

// Replaces three abstract claims, two of which described the same page
// (Doc.AI) and one of which — "find and view all case documents in a sorted
// manner" — described no feature that exists. These are the six things the
// app actually does, each linked to the page that does it; the previous
// cards were decorative, leaving the upload CTA as the only route off this
// page. Grouped because the app serves two quite different readers.
const FEATURE_GROUPS = [
  {
    audience: "If you need legal help",
    items: [
      {
        icon: FileText,
        title: "Understand any document",
        body: "Upload a PDF and get it summarised, simplified, or translated into 13 Indian languages.",
        to: "/doc.ai",
      },
      {
        icon: MessageSquare,
        title: "Ask a legal question",
        body: "Describe your situation in your own words and get your rights and next steps in plain language.",
        to: "/query-page",
      },
      {
        icon: Scale,
        title: "Find case law",
        body: "Search real judgments from the Supreme Court, High Courts and tribunals, each with a plain-language explanation.",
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
        body: "Ready Indian templates — notices, affidavits, bail applications — or import your own from Word.",
        to: "/drafts",
      },
      {
        icon: CalendarDays,
        title: "Track your hearings",
        body: "A diary that syncs to your Google Calendar, so a date never slips.",
        to: "/adv.diary",
      },
      {
        icon: FolderUp,
        title: "Share case documents",
        body: "Upload a filing and get a share code. Anyone you give it to can download the document.",
        to: "/share",
      },
    ],
  },
];

// This band used to carry three "testimonials" — all three the same
// paragraph, word for word the hero copy, attributed to named people. It is
// now what the app can honestly say about itself: no invented quotes, no
// names attached to words they never said.
const HOW_IT_WORKS = [
  {
    step: "Bring your problem",
    body: "A notice you don't understand, a question about your rights, or a judgment you need to read. Upload it, or just describe it.",
  },
  {
    step: "Get it in plain language",
    body: "Summaries, translations and explanations written for someone without legal training — with the source always one click away.",
  },
  {
    step: "Act on it",
    body: "Draft the reply, find the precedent, or take the next step, with pointers to real help like your District Legal Services Authority.",
  },
];

// The two-tone "Leg-ai-ly" wordmark helper lived here for the old
// "Welcome to Legaily" headline and had no other caller once that changed.
// The CTA button below renders its own variant (oversized "ai", all white),
// which is what the design specifies there.

export default function Home() {
  const { user } = useAuth();
  // Signed out, go straight to the popup rather than via the private page:
  // that detour unmounts this page and loses the scroll position behind it.
  const linkTo = (path) =>
    user ? { to: path } : { to: "/sign-in", state: { from: path } };

  return (
    <div className="w-full overflow-x-hidden bg-white font-poppins">
      {/* ---------- Hero ---------- */}
      <section className="relative">
        {/* Soft radial wash behind the hero, per the design's top-right glow */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute right-0 top-0 h-[420px] w-[60%] opacity-50"
          style={{
            background:
              "radial-gradient(closest-side, rgba(255,143,39,0.45), rgba(255,255,255,0) 100%)",
          }}
        />
        <div className="container relative mx-auto grid gap-10 px-6 pb-14 pt-12 lg:grid-cols-2 lg:pt-24 lg:items-center">
          <div>
            {/* "Welcome to Legaily" said nothing a visitor didn't already
                know from the logo. The name still appears in the header and
                on the CTA button beside this, so the headline is free to do
                actual work. */}
            <h1 className="text-3xl font-bold leading-tight sm:text-4xl sm:leading-tight lg:pl-20 lg:text-[40px]">
              Welcome to <span className="text-brand">Legaily</span>, your legal assistant
            </h1>
            {/* Was a description of Doc.AI alone — one of six features, and
                phrased as though uploading were the only way in. Two of the
                three user-facing features need no upload at all. */}
            <p className="mt-5 lg:pl-20 max-w-[465px] text-[16px] font-semibold leading-relaxed text-ink-muted">
              Legal documents are written to be precise, not readable. Upload a
              notice, contract or judgment and get it explained in plain
              language in English or your own. Or just ask a question and
              start there.
            </p>
          </div>

          {/* Dashed upload card */}
          <div className="lg:justify-self-end lg:pr-20">
            <div className="flex w-full max-w-[458px] flex-col items-center rounded-[32px] border-2 border-dashed border-brand bg-white px-6 py-12 sm:rounded-[60px] sm:px-8">
              <img src={uploadIcon} alt="" className="h-12 w-auto" />
              <Link {...linkTo("/doc.ai")} className="mt-8">
                {/* Design renders the wordmark all-white here with an
                    oversized "ai", unlike the two-tone treatment elsewhere. */}
                <button className="h-[44px] rounded-pill bg-gradient-to-r from-brand-from/70 to-brand-to whitespace-nowrap px-4 text-[15px] sm:px-8 sm:text-[17px] font-bold leading-none text-white transition-opacity hover:opacity-90">
                  Leg<span className="text-[26px] align-middle">ai</span>ly your
                  document
                </button>
              </Link>
            </div>
            <p className="mt-3 max-w-[458px] text-[10px] leading-snug text-ink-faint">
              By uploading an image or file you agree to our terms of service.
              Content must not contain any personal data. Read our privacy
              policy.
            </p>
          </div>
        </div>
      </section>

      {/* ---------- Feature cards ---------- */}
      <section className="container mx-auto space-y-10 px-6 pb-16 pt-10">
        {FEATURE_GROUPS.map((group) => (
          <div key={group.audience}>
            <h2 className="mb-4 text-[13px] font-bold uppercase tracking-wide text-ink-faint">
              {group.audience}
            </h2>
            <div className="grid gap-5 md:grid-cols-3">
              {group.items.map(({ icon: Icon, title, body, to }) => (
                <Link
                  key={title}
                  {...linkTo(to)}
                  className="group flex flex-col rounded-[24px] border border-ink-faint/25 bg-white p-6 shadow-brand-card transition-shadow hover:shadow-brand-glow"
                >
                  <span className="flex h-11 w-11 items-center justify-center rounded-full bg-gradient-to-r from-brand-from/80 to-brand-to">
                    <Icon size={20} className="text-white" />
                  </span>
                  <h3 className="mt-4 text-[18px] font-bold text-ink">
                    {title}
                  </h3>
                  <p className="mt-2 flex-1 text-[14px] leading-relaxed text-ink-muted">
                    {body}
                  </p>
                  <span className="mt-4 inline-flex items-center gap-1 text-[14px] font-semibold text-brand">
                    Open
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
      </section>

      {/* ---------- Value proposition ---------- */}
      {/* pb clears the wave that caps the testimonials band below — the wave
          is absolutely positioned above that section, so without this
          padding it overlaps this section's last line of copy. */}
      <section className="container mx-auto grid gap-10 px-6 pb-28 pt-20 sm:pb-40 lg:grid-cols-2 lg:items-center">
        <div>
          <h2 className="max-w-[520px] text-3xl font-bold leading-snug lg:text-[36px]">
            Get all your questions and queries of your documents solved in
            seconds..
          </h2>
          {/* Was the hero paragraph repeated word for word. Says something
              the hero doesn't now, and covers the features the hero copy
              predates. */}
          <p className="mt-6 max-w-[465px] text-[15px] font-medium leading-relaxed text-ink-muted">
            Ask a question about a notice, a contract or a judgment and get an
            answer you can actually read — backed by real Indian case law, not
            guesswork. Everything links back to the source document, so you
            can always check what it was based on.
          </p>
        </div>
        <img
          src={homepageimg}
          alt="Legal documents illustration"
          className="w-full max-w-[560px] object-contain lg:justify-self-end"
        />
      </section>

      {/* ---------- Testimonials (orange wave band) ---------- */}
      <section className="relative bg-brand pb-20 pt-4">
        {/* Wave that caps the top of the band, matching the design */}
        <div
          aria-hidden="true"
          className="absolute inset-x-0 -top-px -translate-y-full"
        >
          <svg
            viewBox="0 0 1440 120"
            preserveAspectRatio="none"
            className="h-[70px] w-full sm:h-[110px]"
          >
            <path
              d="M0,120 C240,20 480,0 720,28 C960,56 1200,110 1440,74 L1440,120 Z"
              fill="#ff512f"
            />
          </svg>
        </div>

        <div className="container mx-auto px-6">
          <p className="text-right text-[13px] font-semibold text-white/80">
            How it works
          </p>
          <h2 className="mt-1 text-right text-2xl font-bold leading-snug text-white lg:text-[32px]">
            From a document you can&apos;t read
            <br />
            to a step you can take
          </h2>

          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {HOW_IT_WORKS.map((item, index) => (
              <div
                key={item.step}
                className="rounded-[20px] bg-white p-6 shadow-lg"
              >
                <span
                  aria-hidden="true"
                  className="block text-[40px] font-bold leading-none text-brand"
                >
                  {index + 1}
                </span>
                <h3 className="mt-3 text-[15px] font-bold text-ink">
                  {item.step}
                </h3>
                <p className="mt-3 text-[12px] leading-relaxed text-ink-muted">
                  {item.body}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* The newsletter sign-up that sat here has been removed: there is no
          mailing list and no endpoint behind it, and an email box that
          silently discards what you type is worse than no email box.

          The footer's social icons and Terms/Privacy/Cookie links went with
          it — grey circles and unclickable text for pages that don't
          exist. */}

      {/* ---------- Footer ---------- */}
      <footer className="bg-brand-soft/70">
        <div className="container mx-auto flex flex-col items-start gap-3 px-6 py-8 md:flex-row md:items-center md:justify-between">
          <img src={logo} alt="Legaily" className="h-12 w-auto" />
          <p className="max-w-[520px] text-[11px] leading-relaxed text-ink-muted md:text-right">
            Legaily gives general information about Indian law, not legal
            advice. For your own case, consult an advocate or your District
            Legal Services Authority (free legal aid, helpline 15100).
          </p>
        </div>
      </footer>
    </div>
  );
}
