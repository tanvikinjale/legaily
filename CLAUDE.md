# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Architecture overview

One frontend, one backend:

```
React frontend (legaily-frontend)
   │
   └──> FastAPI backend (legaily-backend-fastapi/app/)
           auth + cases + documents + drafts + genai + profile
           (Firebase Auth/Storage/Firestore, Gmail SMTP,
            Google Gemini, Indian Kanoon API)
```

**Nothing is deployed and there is no deploy config in this repo** — see "Migration status". `legaily-backend-node` (the original Express backend) and the original top-level `main.py` are both deleted; `app/` replaced them. If an old Render service is still running somewhere, it is serving code that exists nowhere here.

## Repository layout

- `legaily-frontend/` — React 18 app (Create React App), the "Legaily" legal-aid UI. Talks to one backend via `REACT_APP_API_URL` (`src/api/config.js`), default `http://127.0.0.1:8080`.
- `legaily-backend-fastapi/` — the FastAPI backend, all of it under `app/`. The original top-level `main.py` (AI/NLP-only) and both deploy configs have been deleted; `app/` replaced them entirely.
- `migration/` — **local only, gitignored, not on GitHub.** Planning docs from the Node→FastAPI consolidation (`plan.md`, `node-backend-inventory.md`, `fastapi-backend-inventory.md`, `gap-analysis.md`). The migration is finished and `node-backend-inventory.md` describes a directory that no longer exists, so they were unpublished rather than deleted. **A fresh clone will not have them** — references to `migration/*` below are pointers into that local record, not into the repo. Anything still load-bearing has been lifted into this file.
- `README.md` — the public-facing readme: features, setup, costs, and an explicit "known limitations" section covering the auth gap and the Storage dependency.

There is no root-level package.json, workspace config, or CI — each service is developed and run independently, from its own directory.

## Chatbot: where we stopped (2026-12-25)

Delete this section once the list is done. Details of each part are under "Chatbot" in Features.

**Done:** streaming, judgment search as a tool and answer styles, tried with real Gemini on 2026-12-25 through the real `/chatbot` route (four questions, one run each, unsaved chats). Not yet looked at in a browser with real replies. `evals/results/` stays uncommitted.

What the real tests showed:
- Styles were right for "Hi", "What is an FIR?" and a Hindi problem, and none of them searched. The question asking for judgments did, with general words only, and the reply claimed no holdings.
- **The wait is before Gemini starts writing**: 11–16 s, then the text finishes within about 2 s, so streaming hides little of it. With judgments the text started after 51 s.
- The judgment reply was padded (legal aid three times, "your case" to someone who described none) and mixed general knowledge in with what the search showed.
- Gemini often answered 503 (overloaded). The free tier's 20 daily requests reset around 1:30 pm IST.

**Next, in this order:**
1. **Shorten the wait**: try a lower thinking setting, and compare answer quality before keeping it.
2. **Tighten the judgment prompt** (`chatbot._results_prompt`): keep general knowledge apart from the results, and drop the padding.
3. **Hierarchical chunking for the law library** (agreed, not started): search sub-sections, give the bot the whole section. Split only at sub-sections, provisos and explanations; label each piece with Act, chapter, section and heading; about 5 whole sections per message with a size limit; keep the full heading list. Sections over 1,500 characters split gives about 1,100 pieces, so search in memory, no vector database. One embedding call per message, no extra generation request. Chapters are not in `statutes.json` yet. The embedding free tier is 1,000 a day, so building may take two days. Write search test questions first, some in Hindi, and measure how often the right section is in the top 5.
4. **More laws** after that: Consumer Protection Act, cheque-bounce sections of the NI Act, RTI Act, Domestic Violence Act; then BSA; then IPC and CrPC. Most have been amended, so they need a current official text, not the original Gazette copy.

**Waiting for the user:** legal review of the test answers (`evals/chatbot_questions.json`), a paid Gemini plan before real users, the Firestore TTL policy for old chats, and a signed-in look at the case file and law panels.

## Features

- **Document translation** — upload a PDF, get a faithful full translation. Implemented as `/process_pdf/` with `task=translate`, which uses its own instruction (`rag._TRANSLATE_INSTRUCTION`, no simplifying or explaining) and ignores `query`. The default, `task=ask`, answers `query` in plain language. `translation_language` applies to **every** task (a code in `rag.LANGUAGES`; anything else is a 400). **Gemini writes the answer in that language directly** — `deep-translator` is no longer used here: it translated an English answer after the fact and rejects text over 5,000 characters, which whole-document answers routinely exceed. The response still carries both `answer` and `translated_answer` (identical when a language is given), so either reader keeps working.
- **Document summarization** and **simplification** — same `/process_pdf/` endpoint, just called with a different canned `query` string (`"Summarize the document"` / `"Simplify the language of the document"`). There is no dedicated summarize/simplify route server-side — it's all prompt variation on one endpoint. Driven from `Docai.jsx` and `Translate.jsx` (two near-duplicate frontend components that both wrap this same endpoint).
- **Document Q&A** — free-form question against an uploaded PDF, same `/process_pdf/` endpoint with the user's question as `query`.

  **All four send the whole PDF to Gemini** (`rag.answer_about_document`) — no text extraction, chunking or retrieval. The previous pipeline embedded 1,000-char chunks and answered from the top 4, so "Summarize the document" summarised ~4 pages' worth of fragments chosen by similarity to the word "summarize", and scanned PDFs (no text layer, common for Indian court papers) produced nothing. Verified live 2026-11-12: a 12-page agreement whose penalty clause is only on the last page is summarised with that clause; an image-only scan is read correctly; a Marathi answer comes back in Marathi; a 28MB PDF goes through the Files API path.
  - ≤18MB goes **inline** (nothing stored on Google's side — the right default for legal documents). 18–40MB goes through the **Files API** and is deleted in a `finally` as soon as the answer returns, rather than left for the 48h expiry. Inline requests are capped at ~20MB total, hence the split.
  - Server-side validation: `%PDF-` magic bytes (not the client's content type), 40MB cap (413, matching `Docai.jsx`'s client-side limit), non-empty. A Gemini 400 on a valid upload (encrypted, damaged, >1,000 pages) becomes a **422** with a readable message. `src/api/errors.js` shows 4xx details to the user instead of a generic error.
  - **Checked quotes** (`app/genai/citations.py`): `task=ask` uses Gemini's JSON mode (`DocumentModelReply`) and returns `sources: [{page, quote, status}]`. Each quote is looked up in the PDF's text layer with `pypdf`: `verified`, `not_found`, or `unchecked` (scans, and unmatched Indian-language text, which often extracts as garbage; a failed match there proves nothing). Text extraction is used for this check **only**; it is not a return to the retrieval pipeline.
  - **Written for the user's role**: the route reads the profile role server-side and `rag.AUDIENCES` sets the style (Advocate, Law student, Court staff; everyone else gets plain language). Accuracy rules are shared. A failed lookup falls back to plain language. The role is self-declared, so keep it to style.
  - **Gemini outages**: its 429 and 503 become a 503 with a readable message, which `src/api/errors.js` shows.
  - **Cut-off output says so**: if Gemini hits its output-token limit (likely on translations of long documents), `generate_content` appends a visible note instead of returning a half answer that looks complete.
  - **Now rate limited** (`RateLimitDetail`) — it was the only Gemini route that wasn't, and it now sends whole documents.
  - **Cost tradeoff, accepted**: every question re-sends the whole document (~258 input tokens/page), so there is no longer a per-document cache. Gemini context caching or a Files-API-by-hash cache would fix that; the latter keeps documents on Google's side for up to 48h, so weigh it before adding.
  - **Latency**: 6–12s for a 12-page document. One early call took 216s and never reproduced; the SDK retries internally with backoff and no request timeout is set, so a stuck upstream call can hang a request for minutes. A per-call `http_options` timeout is the likely fix if it recurs.
- **Chatbot** — `QueryPage.jsx` → `POST /chatbot` (`app/genai/chatbot.py`). **Implemented; this was dead from the project's start** — the frontend called the route and no backend ever served it. It now answers general questions about Indian law via Gemini.

  The response shape was **not invented** — `QueryPage.jsx` already rendered `{lawyer_response, potential_charges[], rights[], next_steps[]}`, so the backend matches that exactly and the transcript rendering needed no changes. Those four fields come from **Gemini's `response_schema` (JSON mode)**, not from parsing prose: a missing section is then a schema violation rather than a silent rendering gap. Verified live — the SDK accepts a pydantic model as the schema.

  **Judgment search as a tool**: Gemini fills in `case_search` when a question needs judgments (asked for case law, how courts decided, a particular case). The server then searches through `search_cases`, and a second Gemini call answers from the results and picks which to show, by number, so a judgment on the page is always a real result (`Judgments.jsx`). At most one search a message. It costs ₹0.50 and a second Gemini request, so ordinary questions must not trigger it.
  - Search extracts are short and can be a lawyer's argument (seen live), so the prompt forbids saying what a court held.
  - The words go to Indian Kanoon: general legal terms only, never the user's details. The page shows the words used. If the second call fails, the results are still shown.
  - Done with a field in the JSON reply rather than Gemini's function calling, so it works with JSON mode and streaming unchanged.

  **Answer styles**: the model picks `style` (greeting, quick, follow_up, situation, urgent) before writing, which decides the length and whether lists are used. Only the prompt enforces it: code doesn't delete lists, because a wrongly chosen style would then lose next steps.

  **Written for the user's role**, like Doc.AI: `chatbot.AUDIENCES` sets the style from the profile role, read server-side. The "Never" rules and the 112 rule sit outside it and apply to everyone; keep them there.

  **Saved chats** (`app/chats/`): Firestore `chats/{userId}/conversations/{id}`, **one document per conversation** with its messages in an array, so deleting or expiring it leaves nothing behind (Firestore doesn't cascade to subcollections). The 1MB document limit is handled by `is_full()`. With `save: true` the server reads the history itself and ignores any in the request; "Don't save this chat" sends `save: false` plus its own `history`, and nothing is stored.
  - **History** is every turn that fits `MAX_HISTORY_TOKENS`, including the lists with numbered steps, so "explain step 2" works. When the oldest turns are left out, `history_trimmed` makes the page say so.
  - **Retries**: the client picks `message_id` and reuses it when resending; an answered message returns its stored reply. A new conversation's id is its first message's id.
  - **Retention**: 90 days after the last message. The code never returns an expired chat, and deletes it the next time its owner lists their chats. ⚠️ Owners who never return need a **Firestore TTL policy**, which is not set up: `gcloud firestore fields ttls update expires_at --collection-group=conversations --enable-ttl`.
  - The open chat is in the URL (`?chat=<id>`), an opaque id only its owner can load. **Never log message text.**
  - **Case file** (`app/genai/case_file.py`): facts the user has stated (dates, places, people, stage...), stored in the same document as a map by id, shown in a panel (`CaseFile.jsx`) where the user can correct or delete them, and sent with every message even when old messages no longer fit. Never shared between conversations. Gemini proposes changes in the **same call** as the answer (`ChatModelReply.fact_updates`, first so the answer can use them); a separate call would halve the free quota. Each change needs a quote from the user's newest message, checked in code, so the bot's own statements can't become facts. `follow_up_question` asks for a missing fact that would change the answer. Unsaved chats send `facts` themselves.
  - The prompt says which criminal code applies by the date of the offence (1 July 2024). Early test answers listed both codes under potential charges. The procedure code (CrPC or BNSS) goes by the date of the step instead. Section numbers reused by the new codes are described only for the few listed in the prompt (482, 302) or given in the official headings and text, each checked: the bot called BNS 302 "snatching" from memory, and the test question passed it. Check a number before adding it.
  - Tried with real Gemini output on 2026-12-25 (four messages in three chats): facts were noted, a corrected date replaced the old fact and moved the answer from IPC to BNS, an undated offence got a follow-up question, and a crisis message stored nothing.
  - **Test questions**: `legaily-backend-fastapi/evals/chatbot_questions.json`. The expected answers are drafts until `reviewed_by` is filled in; `basis` says how each was checked. Run them with `python -m scripts.eval_chatbot <name>` (about 80 Gemini calls, resumable; results in `evals/results/`). ⚠️ The free tier allows **20 generation requests a day** for `gemini-3.6-flash` (measured 2026-12-24), shared by the whole app, so a full run needs the paid tier or several days. Run it under a new name after any change to the prompt or context, and compare.
  - **Law library** (`app/genai/statutes.py`, data in `statutes.json`): every section of the BNS (358) and BNSS (531), from the Gazette PDFs by `python -m scripts.build_statutes`, which checks their hashes. `section()` looks one up; `mentions()` finds the sections a text refers to. **As enacted in December 2023, with no later or state amendments**, so never present it as the current law without saying so. BNS 106(2) was held back from commencement (`NOTES`). Sections of other Acts are "not checked", never "wrong".
    - **Before answering**, `as_prompt()` gives the bot the text of sections named in the user's message or the last reply (at most 24,000 characters). For an IPC or CrPC number it gives what the new code uses that number for. Same Gemini call.
    - **After answering**, `cited()` looks up the BNS/BNSS sections in the reply, and `CitedSections.jsx` shows them, with a warning for a number the Act doesn't have. Worked out on every read, never stored. It finds "Section 318 of the BNS", "BNS की धारा 318" and, in any language, "BNS 318", also with the Act's other name in brackets ("... संहिता, 2023 (BNSS) की धारा 173"); it misses an Act named earlier in the sentence ("In the BNS, murder is under Section 103"). The prompt tells the bot to write references in one of those ways.
    - **Every heading is in the system instruction** (`headings()`, about 11,000 tokens a message), so the bot picks numbers from the official list. It comes first and never changes, so Gemini can cache it.
    - A real but wrong number still gets no warning; the heading beside it is how a reader can tell. For a section the bot picks by itself it has the heading, not the text, so conditions and exceptions can be missing (it left one out of BNSS 479 on 2026-12-25).
  - **Daily limit per user** (`app/chats/usage.py`): `CHATBOT_DAILY_MESSAGES`, default 10, `-1` disables, resets at midnight India time. The count is in Firestore `chat_usage/{userId}` (date and count only), taken in a transaction before the Gemini call and given back if no answer came. Unsaved chats count too; a resent message that was already answered doesn't. If Firestore can't be reached the message goes through. The refusal is a 429 that carries 112, 14416 and 15100, because it replaces an answer someone may urgently need: keep them. Chatbot only; Doc.AI, explanations and search suggestions use the same Gemini quota without a per-user limit.
  - **Streaming**: with `stream: true` (what `src/api/chatbot.js` sends) the reply comes as lines of JSON: `draft`s with the reply so far, `searching` if judgments are looked up, then one `reply` or `error`. Refusals (400, 404, 429) are still ordinary HTTP errors, and an already answered message comes back whole. Drafts are read from half-written JSON (`chatbot._draft`) and never carry facts or cited sections, which are only checked at the end. The work runs in its own task, so closing the page doesn't lose the answer. The page keeps the start of the reply in view unless the reader scrolls.
  - **Next phases**: legal review of the test questions.

  **Safety posture — don't loosen without thinking about who's reading.** The system prompt forbids inventing section numbers, claiming to be a lawyer, and promising outcomes; it points at real help (DLSA, NLSA helpline 15100, 112 for emergencies). Someone who may hurt themselves gets Tele-MANAS (14416) and no legal lists. The UI carries a matching always-visible disclaimer. Same reasoning as the judgment explainer's.
- **Indian case search** — `POST /ask`, backed by the **live Indian Kanoon API** (`app/genai/kanoon.py`) with the local dataset as an automatic fallback. This replaced the previous local-only search; anything claiming `/ask` is "not a live external API integration" is out of date.

  **How the two paths interact** (`app/genai/case_search.py`'s `search_cases` dispatcher): if `INDIAN_KANOON_API_TOKEN` is set, query Indian Kanoon; on any `KanoonError` — bad token, spent prepaid balance, timeout, unparseable payload — log a warning and fall through to local semantic search. Both paths return the **same case shape**, so nothing downstream branches on which answered; each case carries a `source` field (`"indiankanoon"` / `"local"`) that the UI uses for attribution and for the "these are offline results" notice. Court/date filters are meaningful to Indian Kanoon only — the local dataset is Supreme Court 2024+ in its entirety, so a fallback response ignores them and says so.

  **Indian Kanoon specifics — measured against the live API, not their docs.** Their documentation was wrong about three separate things, each of which failed *silently*. Verify anything new here against a real response rather than trusting the docs:

  | Their docs say | The live API actually does |
  |---|---|
  | `doctypes`/`fromdate`/`todate` are request parameters | **Ignored as parameters.** They must be folded into `formInput` (`"query doctypes:supremecourt fromdate:01-01-2015"`). As params: 1708 hits, 9 of 10 the wrong court. Inline: 92 hits, all correct. No error either way — just unfiltered results. See `kanoon.build_form_input` |
  | `found` is "the total number of documents matching" | It's a **human-readable string**, `"1 - 10 of 16430"`. `int()` on it raised, and the fallback quietly reported the page size — so "showing 10 of 10" and the Load-more button never appeared. See `kanoon._parse_found` |
  | `/doc/` returns `citeList` / `citedbyList` | The keys are **`cites` / `citedby`**. Reading only the documented names gave every judgment an empty citation list. Both spellings are now accepted |

  - Search is `POST /search/` with parameters **in the query string, not a body** (a JSON body is silently ignored). Auth is `Authorization: Token <token>`. `pagenum` is 0-based at 10 results a page. There is **no sort parameter** — don't offer date sorting in the UI.
  - **Costs, per uncached call**: search ₹0.50, judgment ₹0.20 — against a prepaid balance. Hence the bounded LRUs in `kanoon.py` (searches and documents cached separately) and no search-as-you-type. Signup includes ₹500 free credit; non-commercial use can apply for ₹10,000/month free after admin verification.
  - **Attribution is mandatory** under their T&Cs — `AvailableDocuments.jsx` and `CaseDetail.jsx` render a "powered by IKanoon" credit whenever live results are shown. Don't remove it. Their terms ask for their logo specifically; the current text credit is a stand-in.
  - `headline` snippets and the full `doc` are **raw HTML**, stripped server-side in `kanoon.strip_html` — deliberately, so no third-party markup reaches `dangerouslySetInnerHTML`.
  - **Old judgments arrive one HTML block per hard-wrapped source line**, not per paragraph (a 1993 judgment: 1,385 blocks, 1,245 under 60 chars). `strip_html` reflows those into paragraphs, gated on `_looks_hard_wrapped` — the gate matters, since reflowing genuinely paragraphed text would glue it all together.
  - `publishdate` is the date key — **confirmed live** for both search hits and documents.
  - Search hits also carry `citation` ("1993 AIR 1960"), `author`, `bench`, `numcites`/`numcitedby`. None are surfaced yet; `citation` is the obvious next one.

  The fallback dataset is **real Indian Supreme Court judgments** (1,110 records, 2024–2026), built by `scripts/build_case_dataset.py` from the [Registry of Open Data on AWS](https://registry.opendata.aws/indian-supreme-court-judgments/) mirror of the official eCourts portal, CC-BY-4.0. Every record is a real case with the Court's own published headnote as its `description` — nothing is generated.

  It previously contained **generated placeholder data** — titles were Faker-style business lorem ("Deploy Granular E-Services", "Disintermediate Cross-Platform Communities") and 10,000 rows shared only 4,334 distinct descriptions, so search returned confident nonsense. **Do not "restore" a larger dataset by generating text.** ~1,100 is the real ceiling because the Supreme Court only began publishing digital headnotes around 2024; pre-2024 judgments exist in the source but have an empty `description`, and fabricated case law in a legal-aid app is worse than a small corpus.
  **Search page state** (`AvailableDocuments.jsx`): `active` is what the shown results were searched with, and "Load more" uses it rather than the edited fields. The last search is kept in a module variable, tied to the user id, so "Back to search" restores it; it is deliberately not in the URL or browser storage. `/ask` 503s are written for users; the setup detail goes to the log.

- **Profile** — `Profile.jsx` at `/profile`, reached from the header avatar (which was previously a `<button>` with no handler). Shows the Firebase email, photo, join date and sign-in methods (read-only, from the session; password users can email themselves a reset link), an **editable display name and role** persisted to Firestore, and counts of the user's saved cases, templates, diary entries and recent searches, each labelled "on your account" vs "on this device only".

  ⚠️ **The role grants nothing.** It's self-declared personalisation. The user's identity is now verified, but the role is just what they typed; a permission would need a role assigned server-side.

- **Document sharing** (**hidden since 2026-12-25** at the user's request: no real use yet, and it can't work without Firebase Storage) — the menu link and the Home card are gone; the page and its routes still exist. To bring it back, restore the entries in `Header.jsx` and `Home.jsx`. `ShareDocument.jsx` at `/share`. Upload a PDF → get a share code; paste a code → download the document.

  **This replaced `JudgeView.jsx` and `LawyerView.jsx` (both deleted).** That pair framed the feature as a judge handing a document to a lawyer, and it could not work: files were stored at `{email}/{uuid}/` and `retrieve_file` listed the prefix for the **caller's own** email, so the only person who could redeem a code was the person who created it. Lawyer View's "Enter Email" box was decorative — the code sent `localStorage.email`, not the typed value. Nothing enforced the roles either; both screens were visible to any signed-in user, and Judge View's "Review" button had no handler.

  Now: `shares/{code}/{filename}`, keyed on the code alone. The code is a uuid4 — 122 bits, so **the code IS the secret**, the same model as an unlisted share link. `/judge-view` and `/lawyer-view` redirect to `/share` so old links don't 404.

  ⚠️ Both routes require sign-in, but any signed-in user holding a code can download the document, and there is no per-user access control or audit trail. Acceptable for passing a filing to opposing counsel; not for anything needing proof of who fetched it.

  🚨 **Firebase Storage is not enabled on this project, so this feature cannot work live yet.** Verified 2026-08-10: neither `legaily-88f56.firebasestorage.app` (what `.env` names) nor `legaily-88f56.appspot.com` exists — `bucket.exists()` is False for both, and uploads fail with *"The specified bucket does not exist."* This is **pre-existing and unrelated to the reframe**; it also silently breaks `/api/drafts/getAllTemplateNames` (the "Uploaded library" group, which is why that fetch is deliberately swallowed in `Drafts.jsx`). Fix in the Firebase console: Storage → Get started, then confirm the provisioned bucket name matches `FIREBASE_STORAGE_BUCKET`. Everything else — Firestore, Auth, Gemini, Indian Kanoon — works.

- **Draft editor** — `Drafts.jsx`, with three template sources side by side: **common** (Firestore `common_templates`, seeded from `app/drafts/templates.py` — 9 Indian legal drafts: legal notice, S.138 cheque-bounce notice, affidavit, bail application, consumer complaint, rent agreement, power of attorney, RTI application, vakalatnama), **the user's own** (Firestore, saved from the editor *or imported from a Word file*), and the original **Firebase Storage library** (`getAllTemplateNames`, unchanged).

  **Firestore is the store of record for common templates; the Python constant is the seed AND the fallback.** `list_common_templates()` reads Firestore, seeds it from the bundle on first run (so they're editable from the console without a redeploy), and falls back to the bundle if Firestore is unavailable. That fallback is deliberate — a drafting tool showing an empty list because a service account is missing is worse than one serving slightly stale copies. Results are sorted by (category, name); Firestore streams by document id, which would otherwise shuffle the categories together.

  **Word import** — `POST /api/drafts/userTemplates/upload` takes a `.docx` (or `.txt`) and converts it back into the editor's markup: bold → `**`, underline → `__`, centred paragraph → `==...==`. Only body paragraphs are read; tables, headers/footers, images and footnotes are dropped, because the editor is a plain textarea with three inline markers and has nowhere to put them. `.doc` (the old binary format) is rejected with a message telling the user to re-save as `.docx`, since python-docx cannot read it.

  **My drafts** (`/api/drafts/mine`, Firestore `drafts/{userId}/items/{id}`): the editor saves by itself 1.5s after typing stops (`src/api/useDraftAutosave.js`). Opening a template creates nothing; the first change does. The open draft is in the URL (`?draft=<id>`). Each save sends the `revision` it last saw, and the server refuses it (409) if another tab changed or deleted the draft since; the same open editor may resend, in case an answer got lost. Switching waits for the save, and stays put if it fails. The old single draft in `drafts/{userId}` is moved into the list on first load. Never log a draft's text or name. Autosave tests: `CI=true npx react-scripts test --watchAll=false src/api`.

  **Editor** (`DraftText.jsx`, Tiptap, loaded only when a draft is opened) shows real formatting with a toolbar. What is stored is still text with `**`, `__` and `==`; `src/api/draftMarkup.js` converts both ways and **must follow the same rules as the exports below**, or the page and the download differ. There is no Save button: autosave does it.

  **Exports** (`_parse_formatted_content` feeds both PDF and DOCX):
  - `==TITLE` and `==TITLE==` are the same. Bold and underline combine. Three or more `_` or `=` in a row are text: `______` is a blank to fill in.
  - A long run of spaces (8 in a line, 20 at its start) puts what follows at the right margin, which is how templates place signatures and "... Petitioner". Word import turns right-aligned text back into spaces.
  - PDF fonts (`app/drafts/pdf_fonts.py`): Times, plus bundled Noto fonts for ₹ and nine Indian scripts. Indian scripts need **`uharfbuzz`**; without it reportlab prints broken letters and says nothing, so the module imports it on purpose. reportlab shapes a word with its first letter's font, so `_shape_word` replaces that function: check a rendered Hindi PDF by eye after upgrading reportlab, since extracted text looks fine either way.
  - Characters no font has (Urdu, emoji) get a 422 that suggests Word, instead of black boxes.

- **Advocate diary** — `AdvDiary.jsx`, with `DiaryDialogs.jsx`, `src/api/diary.js` (the rules, tested), `useDiary.js` and `/api/diary` (`app/diary/`). Firestore `diary/{userId}/matters/{id}`: **one document per matter, holding all its hearings**. Matters name clients: never log their contents.
  - After a hearing, "Record outcome" stores what happened and adds the next date as a new hearing, so the history stays. An open matter whose last hearing has passed is listed under "Needs a next date".
  - A hearing without a time has `time: ""` and is shown as all day, never as midnight.
  - Saves send the `revision` last seen and get a 409 if the matter changed elsewhere. `keepGoogleDetails` stops our own Google sync from counting as such a change.
  - **PDFs stay in the browser** (IndexedDB, `diaryFiles.js`), keyed by account, because Firebase Storage isn't enabled. The form says so.
  - The old diary was in `localStorage` (`legaily.diaryEntries`), not tied to any account, so it is only added to one when the user clicks "Add to my account". Each entry is removed from the browser only once it is saved.
  - **Google Calendar** (`src/api/googleCalendar.js`): Google Identity Services plus the Calendar REST API. Not `gapi-script`, which wraps a service Google shut down in 2023; it is unused and safe to remove. Needs `REACT_APP_GOOGLE_CLIENT_ID`; **blank is a supported state**. Scope is `calendar.events` only.
    - The token is never stored, only a "was connected" flag **per Legaily account**. It lasts about an hour, after which the page offers to reconnect.
    - Hearings from today on are sent when connected. `google_sent` holds what Google was last told, so anything added or changed while disconnected is sent on reconnecting. A new event uses the hearing's own id, so it can't be created twice.
    - Only the matter, date, time and stage are sent, never notes or outcomes. Changes made in Google are not read back.
    - ⚠️ Tested only against stand-ins for Google (2026-12-25); remove this once it has run for real.
  - `src/styles/calendar.css` themes `react-big-calendar`, whose internals Tailwind can't reach.

## Migration status: single backend, and no deployment

The consolidation recorded in `migration/plan.md` is **complete**. There is now exactly one backend — `legaily-backend-fastapi/app/` — and nothing else to migrate.

**What's true:**
- Every route that used to live in `legaily-backend-node` (auth, PDF upload/access, draft templates/convert/save) and in the original top-level `main.py` (`/ask`, `/process_pdf/`) lives in `app/`, with unit tests for all of it (426 tests, `pytest tests/`).
- **`legaily-backend-node/` and the original `legaily-backend-fastapi/main.py` are both deleted.** `app/` fully replaced them. `main.py` had already become unrunnable — it imported `sentence_transformers`, `nltk` and `faiss`, all removed from `requirements.txt` in the efficiency pass.
- `legaily-frontend` points at `app/` (`REACT_APP_API_URL=http://127.0.0.1:8080`).
- Much of `app/` **has** now been verified against real infrastructure: Firestore (profiles, saved cases, draft templates), Gemini (chatbot, explanations, embeddings) and the live Indian Kanoon API were all exercised end-to-end, not just via mocked `TestClient`.

**What's NOT true — don't assume otherwise:**
- **There is no deployment configuration at all.** `render.yaml` and `vercel.json` were deleted: the first deployed the now-deleted `main.py`, the second pointed at `backend/main.py` and `api/main.py`, which never existed here. Nothing in this repo describes how to deploy it. Adding that is a from-scratch task, not an edit.
- **Any old Render/Vercel service is beyond this repo's reach.** If `https://legailyjs.onrender.com` (the old Node backend) is still running, it is serving code that exists nowhere here. Stopping it requires the Render dashboard.
- **Firebase Storage is not enabled on the project**, so the `/api/pdf/*` share flow and the Storage-backed draft library cannot work live — see "Document sharing" in Features.

**For a real deployment**, the pieces are: a start command (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`), the env vars listed under "Environment variables", a way to supply the service-account JSON that `GOOGLE_APPLICATION_CREDENTIALS` points at, and a static build of `legaily-frontend` with `REACT_APP_API_URL` set to the deployed backend.

## Commands

### Frontend (`legaily-frontend/`)
```
npm install
npm start          # dev server on http://localhost:3000
npm test           # CRA/Jest watch mode (only the default CRA boilerplate test exists)
npm run build      # production build
```
Styling mixes Tailwind (`tailwind.config.js`) with MUI (`@mui/material`) and hand-written CSS in `src/styles/`.

Backend base URL is `REACT_APP_API_URL` (see `.env`, committed with a default of `http://127.0.0.1:8080`) — every component imports it from `src/api/config.js` rather than hardcoding a URL. `legaily-backend-fastapi/app/` needs to actually be running at that URL for the app to work end-to-end locally.

### FastAPI backend (`legaily-backend-fastapi/`)

**`app/` — the unified backend, what local dev actually runs:**
```
python -m venv venv && venv\Scripts\activate   # a venv/ already exists in this dir
pip install -r requirements.txt
copy .env.example .env                          # then fill in real GEMINI_API_KEY, FIREBASE_API_KEY, etc.
uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```
Requires real Firebase (Application Default Credentials + `FIREBASE_STORAGE_BUCKET`) and Gmail SMTP creds to actually exercise `/api/pdf/*`/`/api/drafts/*`/email; `pytest` does not need any of that (see below).

`/ask` needs `case_embeddings.npy`, a build artifact — generate it once with:
```
python -m scripts.build_case_dataset            # rebuild indian_court_cases.json from source (rarely needed)
python -m scripts.precompute_case_embeddings    # ~23 API calls, resumable via a checkpoint file
```
**Free-tier quota is the practical constraint here**, not runtime: Gemini's free tier allows 100 embed requests/minute and **1,000/day**, so a full precompute of 1,110 cases can exhaust a day's allowance in one go (it used to starve `/process_pdf/` too; that route no longer embeds anything). The script checkpoints to `case_embeddings.partial.npy` and resumes, so hitting the cap mid-run is safe — just re-run it.

> **Built on 2026-12-24: all 1,110 cases** (3.4MB, checked with Indian Kanoon simulated as down). It is committed, so clones and deployments have the fallback; commit it again after rebuilding.
Re-run it after changing `GEMINI_EMBEDDING_MODEL` or `GEMINI_EMBEDDING_DIMENSIONS`; the saved matrix is only valid for the model+dimension that produced it (`case_search.py` raises a clear error if the row count doesn't match the dataset, but it cannot detect a model change — that's on you).
```
pytest tests/            # run from legaily-backend-fastapi/, no real credentials needed — Firebase/SMTP/Gemini/HTTP calls are all mocked
pytest tests/test_auth.py -v
```

**Dependency history worth knowing** — `requirements.txt`'s `fastapi`/`pydantic`/`langchain` pins were bumped together (0.95.2→0.141.1 / 1.10.7→2.13.4 / 0.0.218→1.3.14), because `google-genai` requires `pydantic>=2.0.0` **at every version ever published** and cannot coexist with the old pins at all — a fresh `pip install -r requirements.txt` could never have produced a working environment. That upgrade moved `app/core/config.py`'s `Settings` from `pydantic.BaseSettings` to `pydantic_settings.BaseSettings`. Two more gaps surfaced getting a clean install: `python-multipart` was missing despite `File(...)`/`Form(...)` being in use, and `faiss-cpu` was never listed at all — both moot now, since the code that needed FAISS is gone.

## Architecture

`rag.generate_content()` remains the single LLM call site and now takes optional `system_instruction` and `response_schema` — the latter is what puts Gemini into JSON mode for the chatbot. `strip_markdown` moved to `app/core/text.py` when the chatbot needed it too; both it and the judgment explainer render model output as plain text, and the model emits Markdown regardless of what the prompt says.

### Frontend → backend wiring
Every component imports `API_BASE_URL` from `src/api/config.js` (`process.env.REACT_APP_API_URL`, default `http://127.0.0.1:8080`) instead of hardcoding a URL — there is exactly one place to change the target. All components that call a backend (`SignIn.jsx`, `Signup.jsx`, `ShareDocument.jsx`, `Drafts.jsx`, `AvailableDocuments.jsx`, `CaseDetail.jsx`, `Docai.jsx`, `Translate.jsx`, `QueryPage.jsx`, `Profile.jsx`) point at the same `API_BASE_URL`. `QueryPage.jsx`'s `/chatbot` call now reaches a real endpoint (see Features).

### Auth model
The Firebase **client SDK owns the session**. `SignIn.jsx` calls `signIn()` in `src/auth/AuthContext.jsx`; the SDK stores and refreshes the session, and `useAuth()` exposes `{user, loading}`. Nothing identity-related is in the app's own `localStorage` keys any more (the provider deletes the old `userId`/`email` keys). `signUp()` creates the account with the client SDK too, which signs you in straight away.

- Requests needing identity go through `src/api/client.js`: `api` (axios) or `authFetch`, which attach `Authorization: Bearer <idToken>`. **Never send a `userId`**; the server ignores it.
- On the server, user-owned routes take `user_id: str = Depends(get_current_user_id)` (`app/auth/dependencies.py`). Any new per-user route must do the same.
- **Every backend route requires a token** except `/` and `/api/auth/{register,login,logout}`. It's applied to the routers in `app/main.py`, so new endpoints are protected by default; `tests/test_protected_routes.py` walks the whole API to check. Feature tests use the `signed_in` fixture in `tests/conftest.py`. `/api/pdf/upload`'s notification goes to the token's address.
- **`/` is the public landing page; every other page requires sign-in** (add new ones inside the `<PrivateRoute>` layout route in `App.js`). `/sign-in`, `/sign-up` and `/forgot-password` are popups (`AuthModal.jsx`, a native `<dialog>`) over the blurred landing page, not pages of their own. `/home` redirects to `/`.
- `AuthModal` is the single place that navigates after authenticating: to `location.state.from`, or `/doc.ai`. The forms only sign in. Pass `state` along when linking between them.
- Header nav links show only when signed in. Below `lg` they collapse into a menu button (`Header.jsx`).
- Password reset (`ForgotPassword.jsx`) sends Firebase's own email and uses its hosted reset page. The confirmation is the same whether or not the account exists; keep it that way.
- Google sign-in uses `signInWithPopup` and needs `REACT_APP_FIREBASE_AUTH_DOMAIN` (blank hides the button), the Google provider enabled in Firebase (it is), and the site's domain under Firebase Auth → Settings → Authorized domains. It is separate from the diary's Google Calendar connection.
- `PrivateRoutes.jsx` is navigation only, not the security boundary.

### Backend (`legaily-backend-fastapi/app/`)

**The only backend.** Package layout: `auth/`, `cases/`, `chats/`, `diary/`, `documents/`, `drafts/`, `genai/`, `profile/`, `email/`, `core/` (routers/services/schemas per domain — see `migration/plan.md` §1). Run with `uvicorn app.main:app`, which is what `API_BASE_URL` points at (`http://127.0.0.1:8080`). **Not deployed anywhere** — there is no deploy config in this repo at all (see "Migration status").

Migrated routes preserve their origin's exact request/response shapes — status codes, JSON keys, even plain-text vs. JSON error bodies, and the old top-level `main.py`'s `{"detail": ...}` vs. the Node backend's `{"error": ...}` convention, both kept rather than unified. Routes added since (`/chatbot`, `/api/cases/*`, `/api/profile`, the drafts template endpoints) use `{"error": ...}` under `/api/*` and `{"detail": ...}` at the top level, matching that split. See `migration/plan.md` §5 and the callouts below.

Endpoint status:

| Method | Path | Status | Notes |
|---|---|---|---|
| GET | `/` | ✅ Migrated, tested | Health check |
| POST | `/api/auth/register` | ✅ Migrated, tested | Calls Identity Toolkit REST API + verifies the token via firebase-admin, instead of trusting an unverified client-SDK object the way the old Node backend did (see `migration/node-backend-inventory.md`) |
| POST | `/api/auth/login` | ✅ Migrated, tested | Same generic 401-on-any-failure the old Node backend had, preserved |
| POST | `/api/auth/logout` | ✅ Migrated, tested | Always succeeds — no server-side session exists to clear under a Bearer-token model |
| GET | `/api/auth/getuser` | ✅ Migrated, tested | Response shape preserved; **mechanism changed** — requires a real `Authorization: Bearer` header verified per-request, fixing a process-global `auth.currentUser` bug the old Node backend had. Nothing in the frontend calls this endpoint |
| POST | `/api/pdf/upload` | ✅ **Reframed**, tested | Stores at `shares/{code}/{filename}` and **returns the code**. No longer uses the old `${email}/${uuid}/` path — see below |
| POST | `/api/pdf/access` | ✅ **Reframed**, tested | Redeems a code. Takes `{uniqueID}` only; the `email` field is gone |
| GET | `/api/drafts/getAllTemplateNames` | ✅ Migrated, tested | Returns `{name, file}`; `file` goes to `getTemplate`. (Was `{name, url}` with signed URLs) |
| GET | `/api/drafts/getTemplate` | ✅ Migrated, tested, **fixed** | Takes `?file=`, read from the bucket's `templates/` folder. Used to GET any `url` it was given (SSRF) — never reintroduce a URL parameter |
| POST | `/api/drafts/convertFile` | ✅ Migrated, tested, **two fixes** | PDF via `reportlab`, DOCX + the `**bold**`/`__underline__`/`==centre==` parser via `python-docx`. **Two deliberate divergences from the Node original**, both because the ported behaviour was actively wrong: (1) a closed `==...==` pair used to delete its own enclosed text *and* come out left-aligned — now flushes like the other markers, with alignment driven by "did this line carry a marker"; (2) the PDF branch ignored markup entirely and printed literal `**`/`==` into the document — it now renders the same formatting DOCX does. Error responses are plain text here, not JSON |
| GET | `/api/drafts/commonTemplates` | ✅ New, tested | Firestore `common_templates`, seeded from `app/drafts/templates.py` and falling back to it when Firestore is unavailable. Content inline (one request, unlike the Storage pair) |
| GET/POST/DELETE | `/api/drafts/userTemplates` | ✅ New, tested | A user's own saved templates, Firestore `draft_templates/{userId}/templates/{id}` — a **subcollection**. Requires a Bearer token |
| POST | `/api/drafts/userTemplates/upload` | ✅ New, tested | Import a `.docx`/`.txt` as a user template, converting Word formatting back into the editor's markup |
| GET, GET/PUT/DELETE | `/api/drafts/mine`, `/api/drafts/mine/{draft_id}` | ✅ New, tested | The user's drafts, saved by the editor itself; the list comes without the text. PUT creates or updates: 409 if changed elsewhere, 413 over 900KB. Replaces `saveDraft`, which kept one draft that nothing could reopen |
| GET, PUT/DELETE | `/api/diary`, `/api/diary/{matter_id}` | ✅ New, tested | Diary matters with their hearings. PUT creates or updates the whole matter; 409 if it changed elsewhere |
| POST | `/ask` | ✅ Migrated, tested, **rewritten, now live-backed** | Live Indian Kanoon search with local fallback (see Features). Rate limited (429 + `Retry-After`); degrades to local search once the daily cap is spent. Request body gained optional `doctypes`/`fromdate`/`todate`/`pagenum`; a bare `{"query": ...}` still works. **Response shape changed** from `{"cases": [...]}` to `{"cases": [...], "found": N, "pagenum": N}` when pagination landed; which source answered is still reported per-case, not as a top-level key. Returns 503 (not a bare 500) when both sources are unavailable. Errors use `{"detail": ...}`, not `{"error": ...}` — this endpoint never used the Node convention |
| GET | `/api/cases/{tid}` | ✅ New, tested | Full judgment text + `cites`/`cited_by` (with `num_cites`/`num_cited_by` totals). **Costs ₹0.20** per uncached call; rate limited. 503 with no token, and a distinct 503 once the daily cap is spent — there's no local fallback, since the offline dataset holds headnotes, not judgment text |
| POST | `/api/cases/{tid}/explain` | ✅ New, tested | Explanation written directly in `translation_language` (a `rag.LANGUAGES` code) for the reader's profile role (`cases/service.AUDIENCES`). Sends the **whole** judgment up to 600,000 characters; beyond that the MIDDLE is dropped and `truncated` is true, because the decision is at the end. Returns `sources`, each quote looked up in the text with the paragraph it is in. Cached by (tid, language, role). Rate limited |
| POST | `/ask/suggest` | ✅ New, tested | Up to 3 legal search terms for a problem described in everyday words, any language (`app/genai/search_terms.py`). One Gemini call, **no** Indian Kanoon call: the user picks one before anything is searched |
| GET/PUT | `/api/profile` | ✅ New, tested | Display name + self-declared role, Firestore `profiles/{userId}`. A **single document** per user — correct here, unlike the list-shaped features. `GET /api/profile/roles` serves the allowed values so the dropdown and the server validation can't drift. ⚠️ The role is **descriptive, not an authorisation claim** |
| GET/POST, PATCH/DELETE | `/api/cases/saved`, `/api/cases/saved/{case_id}` | ✅ New, tested | Per-user saved cases with a private note, Firestore `saved_cases/{userId}/cases/{case_id}`, newest first. Saving uses `create()`, not `set()`, so saving again never wipes the note. `source` is worked out from the id (Indian Kanoon ids are numeric, offline ones are neutral citations like "2024 INSC 1055"), and `GET /api/cases/{tid}` refuses non-numeric ids without paying for a lookup. Not rate limited: costs nothing. Frontend: `src/api/useSavedCases.js` + `SavedCaseControls.jsx`, shared by the search and judgment pages |
| POST | `/chatbot` | ✅ **New — was dead from day one** | General Indian-law Q&A via Gemini JSON mode. Saves to and reads history from `app/chats` with `save: true`; otherwise takes `history`. Messages up to 8,000 characters. 503 with a readable message on a Gemini outage. Rate limited; one Indian Kanoon search (₹0.50) and a second Gemini call only when the bot asks for judgments. 502 on a malformed model response |
| GET/DELETE, PATCH/DELETE | `/api/chats`, `/api/chats/{chat_id}`, `/api/chats/{chat_id}/facts/{fact_id}` | ✅ New, tested | List (without messages), open, delete one, delete all; correct or delete a case file fact. Messages are only ever added by `/chatbot`. Not rate limited: costs nothing |
| POST | `/process_pdf/` | ✅ Migrated, tested, **rewritten twice** | Sends the **whole PDF** to Gemini (inline ≤18MB, Files API up to 40MB) instead of answering from top-4 retrieved chunks. Answers in `translation_language` directly. Rate limited; 400 non-PDF / unknown language, 413 >40MB, 422 unreadable PDF (see Features) |

### GenAI pipeline (`app/genai/`)

Rewritten in the efficiency pass; `app/genai/embeddings.py` is now the single place embeddings are produced, for both endpoints.

**Models**: `gemini-3.6-flash` for generation, `gemini-embedding-001` at 768 dims (MRL-truncated from its native 3072) for embeddings. Four things here were verified against the live API and are easy to get wrong:
- **Both previous defaults were dead.** `text-embedding-004` **404s and no longer appears in `models.list()` at all**, and `gemini-2.5-flash` returns *"no longer available to new users."* Neither could have worked against a current key — worth re-checking whenever a model default is inherited rather than tested.
- `gemini-3.6-flash` is pinned deliberately rather than the `gemini-flash-latest` alias, which also works but silently shifts model behavior underneath you.
- `embed_content` accepts **at most 100 contents per request**, and the free tier starts 429ing around 100 — hence `MAX_BATCH = 50` plus exponential backoff.
- **MRL-truncated vectors come back unnormalized** (a 768-dim vector measured norm 0.59; only the full 3072-dim output is pre-normalized). `embeddings.normalize()` is therefore mandatory, not cosmetic — skipping it silently corrupts every similarity score rather than raising.

**`/ask`** now goes to Indian Kanoon first (see Features) and only reaches the embedding path below when there's no token or the API fails. Note that the fallback costs a Gemini embed call per query while the live path costs none — the two failure modes are independent. (`/process_pdf/` no longer uses the embed quota at all.)

**`/ask`'s local fallback** loads `case_embeddings.npy` (~30MB, precomputed) and makes one API call to embed the query, then a single numpy matmul (`argpartition` top-k). Previously it downloaded a ~250MB sentence-transformers model and re-embedded all 10,000 cases *at every process startup*. Two deliberate behavior changes came with the rewrite, both improvements rather than ports: the NLTK lemmatize/stopword preprocessing is **gone** (that pipeline predates embedding models and degrades them), and query/document sides now use the asymmetric `RETRIEVAL_QUERY`/`RETRIEVAL_DOCUMENT` task types. These change result *ordering*, not response shape.

**`/process_pdf/`** no longer has a retrieval pipeline at all: the PDF goes to Gemini whole (see "Document Q&A" in Features for why, and for the inline/Files API split). The earlier FAISS→numpy rewrite and its content-hash cache are gone with it. `rag.py` keeps its name because `generate_content`, the single LLM call site, lives there.

**Concurrency**: Gemini calls use the SDK's native async client (`client.aio`), so no thread offload is needed for them. `/process_pdf/` has no blocking step left (no local PDF parsing or translation). This matters — a blocking call on the event loop previously took the *entire server* down, not just the one request.

**Retries**: both embedding paths retry transient failures (429/503) with exponential backoff, but on deliberately different budgets — the offline script retries patiently (a build can wait), while `aembed_texts` on the request path gives up after 3 attempts rather than hanging a user's request for a minute. Sustained quota exhaustion therefore still surfaces as a 500; that's intended, not a gap.

**Encoding**: anything reading `indian_court_cases.json` must pass `encoding="utf-8"` explicitly. Real judgment text contains non-ASCII (curly quotes, ₹, diacritics in party names) and `Path.read_text()` defaults to the locale codec — cp1252 on Windows — which raises on those bytes. This was invisible until the dataset became real; the old placeholder data was pure ASCII.

**Dependencies removed** in this pass, deliberately — don't re-add without reading the note in `requirements.txt`: `sentence-transformers`, `torch`, `transformers`, `faiss-cpu`, `langchain-community`, `langchain` (meta-package), `nltk`. That's ~3GB reclaimed, and `google-genai` is now the only ML/AI runtime dependency. `langchain-text-splitters` and `PyPDF2` were removed later, with `/process_pdf/`'s chunking pipeline — nothing from the LangChain family remains.

Dependencies added across the earlier migration (`requirements.txt`): `firebase-admin`, `requests`, `python-multipart`, `reportlab`, `python-docx`, `numpy`, `pytest`/`httpx`, plus the major `fastapi`/`pydantic` version bump described under Commands above. `pyarrow` is pinned as **build-time only** — `scripts/build_case_dataset.py` reads the source dataset's parquet metadata; nothing imports it at runtime, so it can be omitted from a trimmed deploy image.

**Incidental findings, unrelated to the migration itself, surfaced while getting a clean install working — none caused by this session's work:**
- `python-multipart` was missing even though `main.py`'s `/process_pdf/` already uses `File(...)`/`Form(...)`, which FastAPI can't parse without it.
- `faiss-cpu` was never listed at all — `langchain_community.vectorstores.FAISS` silently can't function without it.
- `sentence-transformers==2.2.2`'s own pin was incompatible with any currently-installable `huggingface_hub` (`cached_download` was removed).
- `google-genai` (added in an earlier session) requires `pydantic>=2.0.0` and can't coexist with the old `fastapi==0.95.2`/`langchain==0.0.218` pins at all — a fresh `pip install -r requirements.txt` could never have produced a working environment since that change was made. Worth checking whether the actual Render deployment was ever affected.

## Environment variables & third-party services

**FastAPI backend (`legaily-backend-fastapi/.env`, see `.env.example`):**
- `GEMINI_API_KEY` — required; the app raises at startup if it's unset (no hardcoded fallback).
- `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`, `GEMINI_EMBEDDING_DIMENSIONS` — optional overrides, default to `gemini-3.6-flash`, `gemini-embedding-001`, and `768`. Changing either embedding setting invalidates `case_embeddings.npy` — re-run the precompute script.
- `FIREBASE_API_KEY` (Identity Toolkit REST calls), `FIREBASE_STORAGE_BUCKET`, `EMAIL`/`EMAIL_PASSWORD` (Gmail SMTP), and `GOOGLE_APPLICATION_CREDENTIALS` for the Firebase Admin SDK.
- `INDIAN_KANOON_API_TOKEN` — optional, but `/ask` silently falls back to the local dataset without it. **Blank is a supported state, not a misconfiguration** — that's what makes the app usable before signup. `INDIAN_KANOON_BASE_URL` overrides the API host and should not normally be set.
- `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT` (APAC; must match the account's region), `LANGSMITH_AGENT_ID` (`legaily`, must already exist in LangSmith), `LANGSMITH_AGENT_ENVIRONMENT` (`local`), `LANGSMITH_TRACING` (`false` turns it off without removing the key) — optional, see "Third-party services".
- `CHATBOT_DAILY_MESSAGES` (10) — chatbot answers per user per day; raise it on a paid Gemini plan.
- `INDIAN_KANOON_DAILY_CALL_CAP` (100), `RATE_LIMIT_REQUESTS` (20), `RATE_LIMIT_WINDOW_SECONDS` (60), `TRUST_PROXY_HEADERS` (false) — the cost guards; see "Third-party services" below for how each behaves and why the defaults are what they are.

**Frontend (`legaily-frontend/.env.local`):** `REACT_APP_FIREBASE_API_KEY` — needed for sign-in, same value as the backend's `FIREBASE_API_KEY`. A public identifier, not a secret. Blank means nobody can sign in, so no page is reachable.

**Third-party services:**
- **Indian Kanoon API** (`app/genai/kanoon.py`) — live case-law search behind `/ask` and judgment reading behind `/api/cases/*`. Prepaid and **billed per call** (₹0.50/search, ₹0.20/judgment), unlike everything else here; see the Features section for the free allowances and the mandatory attribution requirement.

  **Cost guards** (`app/core/limits.py`, wired up in `app/core/guards.py`) — the billed routes need sign-in, but anyone can register, so spend is also bounded:
  - **Per-IP rate limit** (`RATE_LIMIT_REQUESTS`, default 20/60s) as a route dependency on `/ask`, `GET /api/cases/{tid}` and `/api/cases/{tid}/explain`. Returns 429 with `Retry-After`. Saved-cases routes are deliberately *not* limited — they cost nothing, and throttling someone's own bookmark list alongside searches would be pointless. The limiter's key map is LRU-bounded; an unbounded dict keyed by client IP is its own memory-exhaustion vector.
  - **Daily cap on billed calls** (`INDIAN_KANOON_DAILY_CALL_CAP`, default 100/UTC day, `-1` disables). Charged inside `kanoon._request` — **the only outbound call site** — so cache hits and local-fallback responses never consume it, and the charge happens *before* the call so a stream of failures can't slip past. Past the cap, `/ask` degrades to the local dataset; `/api/cases/*` returns **503 saying the daily limit was hit**, not a generic 502, because there is no fallback for judgment text and "try again" would be wrong advice.
  - `KanoonBudgetError` subclasses `KanoonError` on purpose, so every existing `except KanoonError` keeps degrading gracefully while callers that can say something better are able to single it out.
  - ⚠️ **Both guards are in-process.** Two consequences: with `--workers N` the effective ceiling becomes cap × N, and a restart resets both (so a crash-loop resets the daily budget repeatedly). Making them durable and shared needs a Redis or Firestore counter and a round-trip per search — deliberately not done; the in-process version bounds the realistic failure mode (a script in a loop) at a known cost.
  - `TRUST_PROXY_HEADERS` is **off by default**. Only turn it on behind a proxy that overwrites `X-Forwarded-For` (Render does); if nothing sets the header, trusting it lets a caller forge a fresh identity per request and bypass the limiter entirely.

- **Firebase** (Auth, Storage, Firestore via Admin SDK) — user accounts, uploaded PDFs, draft templates.
- **Gmail SMTP** — transactional email notifications (`app/email/service.py`).
- **Google Gemini** (`google-genai` SDK) — all GenAI calls: generation *and* both endpoints' embeddings. The only ML/AI runtime dependency now; nothing runs locally.
- **LangSmith** (`app/core/tracing.py`) — optional, blank `LANGSMITH_API_KEY` = off. Records each `generate_content` call: feature, model, time, tokens, finish reason, error type, and a saved chat's random id as `thread_id`. Traces go to an agent and environment, so never also set `LANGSMITH_PROJECT`. **App traces never contain text** (questions, answers, documents, user ids, error messages), because users describe legal problems and LangSmith is another company; ask the user before changing that. `scripts/eval_chatbot.py` uses made-up questions, so it sends full text and attaches each question's pass/fail as a score. Pass `feature=` on any new `generate_content` call. Embedding calls are not recorded. Checked with a real account on 2026-12-25 (traces, and the scores of 8 test questions). Scores must name the agent (`address`), which LangSmith requires from February 2027. To read data back, use `client.runs.query()`: `list_runs()` stops working then.
- **Google Translate is no longer used** (`deep-translator` removed). Gemini writes in the target language itself; the translator rejected text over 5,000 characters, so long explanations silently stayed in English.
- **Google Calendar** (browser-side, via Google Identity Services + the Calendar REST API) — the advocate's diary. Frontend-only: the backend never sees the token. Needs `REACT_APP_GOOGLE_CLIENT_ID`; optional. See "Advocate diary" in Features.

**How auth works now**: see "Auth model" under Architecture. The `/api/auth/*` routes still exist and are tested, but the frontend calls none of them: it uses the Firebase client SDK directly.

**Historical note**: the deleted Node backend used to run this differently — through Firebase's *client* SDK server-side, with no per-request identity check at all (`getUser`/`logoutUser` read shared, process-global SDK state). `app/`'s design deliberately does not preserve that mechanism, only the response shapes. See `migration/node-backend-inventory.md` for the full original behavior, since the source itself is gone.

## Current look: the Doc.AI style (2026-12-25)

Every page except the chatbot follows `Docai.jsx`: off-white page, white panels with a hairline border, titles on the left, solid dark orange pill buttons, input on the left and results on the right. The user approved this design: https://claude.ai/artifact/PuX23zQSs4BjLKUYdfqwop. Where the Figma section below disagrees, this wins.

- Shared classes are in `src/index.css`: `.page`, `.page-body`, `.page-title`, `.page-intro`, `.panel`, `.panel-title`, `.btn`, `.btn-outline`, `.field`, `.field-label`. Use them for new pages.
- `.btn` (solid) is for a page's main action, `.btn-outline` for the rest. White text on the brand gradient was too hard to read, so don't bring the gradient back on buttons.
- Small orange links use `text-brand-dark`; plain `brand` is too light to read on white at that size.
- Menu names and page headings match (Case Search, Chatbot, Drafts, Diary), except Doc.AI, headed "Understand a document". Dates shown to users go through `src/api/formatDate.js`.
- Still missing compared with a professional site: privacy policy, terms and contact pages, and telling users that their documents go to Google's Gemini.
- `AuthCard.jsx` is the layout of the three sign-in popups.
- **The chatbot page keeps its earlier layout**: the user tried the new one and preferred the old. Only its colours match the rest.
- `ShareDocument.jsx` and `Translate.jsx` (both hidden) still have the old look.
- The Hindi and Marathi example on the landing page (`MEANINGS` in `Home.jsx`) needs checking by a fluent reader.

## Figma redesign (superseded by the section above)

The frontend is being restyled to match a Figma design. **Visual layer only — component logic, state, and routing must stay intact.**

- File: `https://www.figma.com/design/KY7u4Rgz5Nc2FwjLedMlhk/lega` (fileKey `KY7u4Rgz5Nc2FwjLedMlhk`, single page `0:1`)
- Workflow: load the `figma:figma-design-to-code` skill **before** calling `get_design_context` — it's a hard prerequisite. `get_design_context` on `0:1` fails ("nothing selected"); target specific frames by node id.
- The file defines **no Figma variables** (`get_variable_defs` returns `{}`), so all values are raw hex. They're transcribed into `legaily-frontend/tailwind.config.js` — use those tokens (`brand`, `ink`, `brand-gradient`, `shadow-brand-glow`, `rounded-pill/card`, `font-poppins`, `font-jakarta`) rather than re-hardcoding hexes. Fonts load in `public/index.html`.

| Screen | Node | Component | Status |
|---|---|---|---|
| login | `37:536` | `SignIn.jsx` | ✅ done |
| signup | `84:32` | `Signup.jsx` | ✅ done |
| Home | `29:399` | `Home.jsx` + `Header.jsx` | ✅ done |
| Judge view | `26:28` | ~~`JudgeView.jsx`~~ | ⛔ component deleted — folded into `ShareDocument.jsx` (see Features) |
| Lawyer View | `26:66` | ~~`LawyerView.jsx`~~ | ⛔ component deleted — folded into `ShareDocument.jsx` |
| Query Page | `16:68` | `QueryPage.jsx` / `AvailableDocuments.jsx` | ✅ done |
| document | `20:2` | `Docai.jsx` / `Translate.jsx` | ✅ done |
| draft | `31:2` | `Drafts.jsx` | ✅ done (see caveat) |

**All screens are now styled.** `CI=true npx react-scripts build` compiles with **zero warnings** — keep it that way; it's the cheapest regression gate this project has.

Caveat on `draft` (`31:2`): that frame does **not** depict the app's Drafts editor. It's a Home variant with a document workspace — no template dropdown, textarea, or Save/PDF/DOCX controls. `Drafts.jsx` was therefore styled with the design system established by the other frames plus that frame's document-panel treatment, rather than forced into a mismatched layout. If a real Drafts frame gets added to the Figma file, that component is the one to revisit.

Two internal renames done for clarity (default exports unchanged, so no import churn): `AvailableDocuments.jsx` exported a component named `QueryPage`, and `Docai.jsx` exported one named `Translate` — both collided with the *other* file's component name and made it easy to edit the wrong one.

Elements in the design with no backing logic were omitted rather than shipped dead, consistent with the deviations listed below: the Doc.AI output panel's copy/download icons, its recent-document thumbnails and "View all" link, and the Home newsletter's submit.

**Deliberate deviations from the design — don't "correct" these without asking:**
- Auth fields are labelled **Email**, not the design's "Username" — the field is bound to an email the API validates as one.
- **The Home newsletter form is omitted**: no endpoint exists, and shipping dead controls in a legal app is worse than omitting them.
- `Header.jsx` keeps the **app's real routes**, not the marketing nav (Home/About Us/Contact Us/Help) shown on the Home frame — those pages don't exist. The Figma *login* frame shows this same app nav, which is where the styling came from.

**Verify visually, not just by compiling.** Two real bugs this pass only showed up in a browser: a decorative wave that overlapped the paragraph above it, and a stray nav scrollbar. Conversely, one "horizontal overflow" turned out to be a mid-render screenshot — measure the DOM (`scrollWidth` vs `clientWidth`, element rects) before changing layout. `CI=true npx react-scripts build` treats warnings as errors and is a good gate; the only warnings left are in the two not-yet-redesigned files.

## Known inconsistencies to be aware of

- `Docai.jsx` (`/doc.ai`) and `Translate.jsx` (`/idk`, not linked from anywhere) both drive the same `/process_pdf/` endpoint. Only `Docai.jsx` sends `task`, so `/idk` still "translates" by asking for an explanation — check both before assuming a change to PDF Q&A only needs to happen in one place.
- **There is nothing deployed and no deploy config.** Port `8080` is a local convention only — nothing enforces it beyond `legaily-frontend/.env`'s default. See "Migration status" for what a real deployment would need.
- **Firebase Storage is not enabled on the project**, so `/api/pdf/*` (document sharing) and `/api/drafts/getAllTemplateNames` (the uploaded template library) cannot work live, whatever the code does. Firestore, Auth, Gemini and Indian Kanoon all work.

## Security notes (do not "fix" silently — flag to the user first)

- **Historical leak, still worth acting on**: the old top-level `main.py` and `render.yaml` (both now deleted) once contained a hardcoded OpenAI API key in plaintext. The backend has long since moved to Gemini and reads `GEMINI_API_KEY` from the environment with no fallback. **The original OpenAI key should still be revoked in the OpenAI dashboard** if that hasn't been done — deleting the files does not un-leak it.
- **`git init` was run fresh on 2026-08-10**, so this repo has no history predating it. Nothing secret is in the tree — `secret/`, `legaily-backend-fastapi/.env` and `.env.local` are gitignored — but that also means there is no history to recover a lost `.env` from.
- **The deleted `legaily-backend-node/.env` file may have held real secrets** (Gmail app password, Firebase config) that existed nowhere else — this repo has no git history to recover them from. If any of those values aren't saved elsewhere (a password manager, the Render dashboard's own env var storage, etc.), they need to be treated as lost, not just rotated as a precaution.
