# Legaily

A legal-aid web app for India. It takes the two things that make law hard to
approach — documents written to be precise rather than readable, and case law
that is difficult to search — and puts both in plain language.

Built for two audiences: people dealing with a legal problem without a lawyer,
and advocates who want the drafting and diary work to take less time.

> **Not legal advice.** Everything here is general information. The AI features
> can be wrong, and the app says so on screen wherever it generates text.

---

## What it does

**For people who need legal help**

| Feature | What it does |
|---|---|
| **Doc.AI** | Upload a PDF (scanned ones included) and get it summarised, simplified, or translated, in English or any of 13 Indian languages. Ask free-form questions about it. The model reads the whole document, not a retrieved excerpt, quotes the passages an answer rests on, and checks each quote against the PDF. Answers are written for the role on your profile (an advocate gets legal terms, others plain language). |
| **Case Search** | Search real judgments from the Supreme Court, High Courts and tribunals via the Indian Kanoon API, filtered by court and date. Describe a problem in your own words to get suggested legal search terms. |
| **Judgment reader** | Read the full text beside an AI explanation written for your role, in English or any of the 13 languages, with quotes checked against the judgment. Star judgments to keep them, with private notes. |
| **Chatbot** | Describe a situation in your own words; get your rights, possible provisions, and concrete next steps — with pointers to real help (DLSA, NALSA helpline 15100). It notes the key facts you mention, which you can see and correct. Follow-ups work, and chats are saved to your account for 90 days unless you choose not to. |

**For advocates**

| Feature | What it does |
|---|---|
| **Draft editor** | Nine ready Indian templates (legal notice, S.138 cheque-bounce notice, affidavit, bail application, consumer complaint, rent agreement, power of attorney, RTI application, vakalatnama), your own saved templates, Word import, and PDF/DOCX export with basic formatting. |
| **Advocate diary** | Matters with their full hearing history, saved to your account. Flags matters with no next date, and copies upcoming hearings to Google Calendar. |
| **Document sharing** | Hidden for now: not linked from the app. Upload a file, get a share code, hand the code to whoever needs the document. |

---

## Stack

**Frontend** — React 18 (Create React App), Tailwind CSS, react-router,
react-big-calendar, lucide-react.

**Backend** — FastAPI, Firebase Admin SDK (Auth / Firestore / Storage),
Google Gemini (`google-genai`) for generation and embeddings, the Indian
Kanoon API for case law, numpy for retrieval, reportlab and python-docx for
document export.

No vector database and no local ML models. Doc.AI sends the PDF itself to
Gemini, which reads every page within its context window. The offline
case-search fallback is a numpy cosine similarity over precomputed Gemini
embeddings, which is faster than building an index for a corpus this size.

---

## Running it locally

### Prerequisites

- Node 18+ and Python 3.11+
- A Firebase project with **Authentication**, **Firestore** and **Storage** enabled
- A Google Gemini API key
- *(optional)* an Indian Kanoon API token — without it, case search falls back
  to a bundled offline dataset
- *(optional)* a Google OAuth client ID — without it, the diary works without
  calendar sync

### Backend

```bash
cd legaily-backend-fastapi
python -m venv venv && venv\Scripts\activate     # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                           # then fill in the values
uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

`.env.example` documents every variable. The ones that matter most:

| Variable | Needed for |
|---|---|
| `GEMINI_API_KEY` | Every AI feature. The app refuses to start without it. |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to a Firebase service-account JSON |
| `FIREBASE_API_KEY`, `FIREBASE_STORAGE_BUCKET` | Auth and file storage |
| `EMAIL`, `EMAIL_PASSWORD` | Gmail SMTP for share-code notifications |
| `INDIAN_KANOON_API_TOKEN` | Live case search. Blank is fine — it falls back. |
| `LANGSMITH_API_KEY` | Records speed, tokens and errors of Gemini calls, never what users write. Blank turns it off. |

Case search's offline fallback needs a one-off build:

```bash
python -m scripts.precompute_case_embeddings
```

### Frontend

```bash
cd legaily-frontend
npm install
npm start                                        # http://localhost:3000
```

`.env` already points at `http://127.0.0.1:8080`. Sign-in needs
`REACT_APP_FIREBASE_API_KEY` in `.env.local` (the same value as the backend's
`FIREBASE_API_KEY`); "Continue with Google" also needs
`REACT_APP_FIREBASE_AUTH_DOMAIN` (`<project-id>.firebaseapp.com`). For Google Calendar sync, add `REACT_APP_GOOGLE_CLIENT_ID`
there too.

### Tests

```bash
cd legaily-backend-fastapi && pytest tests/      # 426 tests
cd legaily-frontend && CI=true npx react-scripts build
```

Every external service is mocked, so the backend suite needs no credentials
and makes no billed calls.

---

## Costs

The Indian Kanoon API is prepaid: **₹0.50 a search**, **₹0.20 a judgment**.
New accounts get ₹500 of free credit, and non-commercial projects can apply
for ₹10,000/month free. To keep that bounded the app has a per-IP rate limit
and a **daily cap on billed calls** — past the cap, case search degrades to
the offline dataset instead of spending. Results and judgments are cached, and
cache hits never consume the daily allowance.

Gemini calls run on the free tier (20 requests a day for `gemini-3.6-flash` when
measured in December 2026), which is shared between document Q&A,
explanations and the chatbot.

---

## Known limitations

Stated plainly, because they matter more than the feature list.

- **Share codes are the only control on shared files.** Every page except the
  landing page, and every API route, requires sign-in, but any signed-in user holding a code can download that
  document, and there is no record of who did.
- **The profile "role" grants nothing.** It's descriptive personalisation, not
  authorisation.
- **Document sharing needs Firebase Storage enabled** on the project. Without
  it, uploads fail — as does the uploaded-template library in Drafts.
- **The offline case-law fallback covers Supreme Court judgments from 2024
  onward only** (~1,100), because that's as far back as the free eCourts
  dataset publishes headnotes. It exists so search never hard-fails, not as a
  substitute for the live API.
- **Hosted on free plans** (Vercel and Render). The backend sleeps when idle, so
  the first request can take up to a minute.
- **AI output is unverified.** Summaries and explanations are generated from
  the source document or judgment and can be wrong. The UI always keeps the
  original one click away.

---

## Data and attribution

Case law comes from the [Indian Kanoon API](https://api.indiankanoon.org/),
whose terms require visible attribution — the app credits IKanoon wherever
live results are shown.

The offline dataset is built from the
[Registry of Open Data on AWS](https://registry.opendata.aws/indian-supreme-court-judgments/)
mirror of the eCourts portal (CC-BY-4.0). Every record is a real judgment with
the Court's own published headnote; nothing is generated.
