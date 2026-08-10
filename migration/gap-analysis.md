# Gap analysis: Node backend vs FastAPI backend

Built from `migration/node-backend-inventory.md` and `migration/fastapi-backend-inventory.md`, plus direct reads of every frontend component that calls either backend (`SignIn.jsx`, `Signup.jsx`, `JudgeView.jsx`, `LawyerView.jsx`, `Drafts.jsx`, `AvailableDocuments.jsx`, `QueryPage.jsx`) done for this pass. Documentation only — no code changed. Written to inform the single-backend consolidation goal recorded in `CLAUDE.md`.

## Top risks at a glance

| # | Risk | Category | Rating |
|---|---|---|---|
| 1 | No persistent data layer exists anywhere in the system today (not an ORM mismatch — an absence) | DB/ORM | **HIGH** |
| 2 | Auth is split with no bridge: Node "owns" identity but issues nothing verifiable; FastAPI trusts nothing | Overlapping concern | **HIGH** |
| 3 | FastAPI has no Firebase integration at all — can't touch Storage/Firestore/Auth if it absorbed Node's responsibilities | No equivalent | **HIGH** |
| 4 | `Signup.jsx` reads a response field (`userId`) the register endpoint never returns — already broken today | Frontend breakage | **HIGH** (pre-existing bug) |
| 5 | `Docai.jsx` + `Translate.jsx` — 8 call sites across 2 components hardcode `/process_pdf/`'s path and response shape | Frontend breakage | **HIGH** |
| 6 | `SignIn.jsx` deep-destructures the login response with no fallback | Frontend breakage | **HIGH** |

## 1. Overlapping concerns

| Concern | Node side | FastAPI side | Nature of overlap | Risk |
|---|---|---|---|---|
| Auth / identity | "Owns" identity via Firebase Auth client SDK (`authController.js`), but issues no verifiable token and enforces no auth on any other route | Zero identity awareness; no code checks any inbound header/token at all (grep-confirmed) | **Split without a bridge** — both backends serve the same logged-in user conceptually, but neither can prove who's calling, and FastAPI has no way to even ask | **HIGH** |
| CORS policy | `cors()` with `origin: "*"`, `credentials: true` (`server.js`) | `CORSMiddleware` with `allow_origins=["*"]`, `allow_credentials=True` (`main.py`) | **Duplicated** — same permissive intent, configured independently in two languages/frameworks; also, `*` + credentials is a technically-invalid CORS combination on both sides | LOW–MED |
| PDF upload/handling | Persists to Firebase Storage under `${email}/${uuid}/filename`, emails a unique ID (`pdfController.js`) | Ingests a PDF purely to chunk/embed/answer in-memory, never persists it (`main.py`) | **Split, disconnected** — these are two unrelated "upload a PDF" flows (`JudgeView.jsx` → Node vs `Docai.jsx`/`Translate.jsx` → FastAPI). A document uploaded to one is invisible to the other; there's no shared document identity | MED |
| Draft persistence | `saveDraft` stub always returns success; the real Firestore write is commented out | No draft concept exists at all | **One-sided illusion** — the frontend (`Drafts.jsx`) tells the user "Draft saved successfully" when nothing was persisted; nothing on the FastAPI side could pick up the slack either | MED |
| Env/secret loading pattern | `config/firebase.js` hardcodes fallback values in source if env vars are unset | `main.py` requires `GEMINI_API_KEY` with no fallback (raises at startup) — the stricter pattern, added during this session's Gemini migration | **Inconsistent conventions** for the same general concern; not a functional conflict, but worth standardizing on the stricter (no-fallback) pattern during consolidation | LOW |

## 2. Node libraries/patterns with no direct FastAPI equivalent yet

| Node library/pattern | Purpose | FastAPI equivalent today | Gap | Risk |
|---|---|---|---|---|
| `firebase` / `firebase-admin` (client + admin SDKs) | Auth, Storage, Firestore access | **None** — no Firebase package anywhere in `requirements.txt` | FastAPI cannot touch Storage/Firestore/Auth at all right now; absorbing any Node responsibility here means adding this integration from zero | **HIGH** |
| `multer` (memory storage, multipart middleware) | Buffer an uploaded file for the upload route | FastAPI's native `UploadFile`/`File(...)` already covers *ingestion* (used in `/process_pdf/`) | The *mechanism* has an equivalent; the *persist-to-storage-and-notify* workflow around it does not | MED–HIGH |
| Nodemailer + Gmail SMTP (`config/nodemailer.js`, `config/htmltemplate.js`) | Transactional "here's your unique ID" email | None implemented | Straightforward to port (`smtplib`/`aiosmtplib`), but nothing exists today | LOW–MED |
| `pdfkit` / `docx` + hand-rolled markup parser (`draftController.parseFormattedContent`) | Generate downloadable PDF/DOCX drafts | None — FastAPI only ever returns plain-text JSON answers | Needed for draft-conversion feature parity if this responsibility moves over | MED |
| `uuid` (npm) | Generate the per-upload folder ID | Python stdlib `uuid` — not currently used anywhere in FastAPI, but trivial to add | Trivial | LOW |
| Express's inline 404 handler + generic error middleware (`server.js`) | Central `{error: message}` error shaping | FastAPI relies on default exception handling plus ad hoc `try/except` → `HTTPException` inside `/process_pdf/`; `/ask` has no error handling at all | Minor consistency gap, not a functional blocker | LOW |
| `body-parser` | Listed as a dependency | N/A | **Not actually a gap** — Node itself never uses it either (only `express.json()`); noted so it isn't mistaken for a pattern that needs porting | — |

## 3. Database access / ORM — flagged as the key risk, but not the one the question assumes

**Neither backend uses a traditional ORM.** Checked both `package.json` (Node) and `requirements.txt` (FastAPI) directly — no Mongoose, Prisma, or Sequelize on the Node side; no SQLAlchemy, Motor, or any DB driver on the FastAPI side.

- **Node**: the only "database" touchpoint is `admin.firestore()` (`config/firebase.js`, raw Admin SDK client — no ODM, no schema). It is initialized but **never actually read or written** anywhere in the current code; the one call site that would use it (`draftController.saveDraft`) has that logic commented out.
- **FastAPI**: no database access of any kind. Its only "storage" is a static, read-only local file (`indian_court_cases.json`) and an in-memory FAISS index that's rebuilt from scratch on every `/process_pdf/` request and discarded immediately after.

**The actual risk isn't an ORM mismatch to reconcile — it's that there is no persistent structured data layer anywhere in this system today.**

- No user-generated data survives a restart anywhere except what already lives directly in Firebase Storage/Auth.
- Draft saving is not real (the UI reports success on a no-op).
- Any consolidation plan that assumes there's an existing schema/ORM to migrate off of will be planning against something that doesn't exist — this needs to be **designed from scratch**, not ported.

Risk: **HIGH** — precisely because it's easy to miss if the question asked is "Mongoose vs SQLAlchemy" (neither exists) rather than "is there a database at all" (no).

## 4. Frontend endpoints that would break on path/response-shape changes

### Backed by the Node backend

| Frontend file | Call sites | Endpoint | Response shape actually consumed | Fragility | Risk |
|---|---|---|---|---|---|
| `SignIn.jsx` | 1 | `POST /api/auth/login` | `user.data.user.uid`, `user.data.user.email` — deep destructure, no optional chaining/fallback; the catch block also assumes `error.response.data` exists | Any shape change breaks login outright, including the error path | **HIGH** |
| `Signup.jsx` | 1 | `POST /api/auth/register` | Reads `response.data.userId` — but `registerUser` (`authController.js`) returns `{ message, user }`, no top-level `userId` field | **Already broken today**: `localStorage.setItem("userId", undefined)` on every signup. Not a future migration risk — a live bug the consolidation should fix rather than faithfully preserve | **HIGH** (pre-existing) |
| `JudgeView.jsx` | 1 | `POST /api/pdf/upload` | `setResponse(data)` — no destructuring, consumed loosely | Resilient to shape changes | LOW |
| `LawyerView.jsx` | 1 | `POST /api/pdf/access` | Raw binary (`responseType: 'blob'`), wrapped directly into `new Blob([data])` | Breaks if the response ever becomes JSON (or vice versa) instead of a raw PDF stream | MED–HIGH |
| `Drafts.jsx` | 4 (`getAllTemplateNames`, `getTemplate`, `convertFile`, `saveDraft`) | GET/GET/POST/POST `/api/drafts/*` | Array of `{name,url}`; raw template text; file blob; stub success message | Each shape is consumed fairly directly (array iterated, text set as-is, blob downloaded); `saveDraft`'s "success" is already meaningless, so there's nothing real to break there specifically | MED (4 call sites = wider blast radius if paths move) |

### Backed by the FastAPI backend

| Frontend file | Call sites | Endpoint | Response shape actually consumed | Fragility | Risk |
|---|---|---|---|---|---|
| `Docai.jsx` | 4 (translate/summarize/simplify/Q&A) | `POST /process_pdf/` | `response.data.answer` / `response.data.translated_answer`, each with a string fallback | Fallback-guarded per call, but 4 hardcoded call sites in this file alone | MED |
| `Translate.jsx` | 4 (same 4 actions — near-duplicate of `Docai.jsx`) | `POST /process_pdf/` | Same shape as above | Same contract duplicated in a second component — doubles the blast radius for any path/shape change | **HIGH** (8 total call sites across both components depend on one endpoint's shape) |
| `AvailableDocuments.jsx` | 1 | `POST /ask` | `response.data.cases || []` | Resilient response handling; separately, the file's internal component is still named `const QueryPage` (leftover from being copy-pasted off `QueryPage.jsx`) — not a runtime risk, but a real trap for whoever edits this during migration and grabs the wrong file | MED |
| `QueryPage.jsx` | 1 | `POST /chatbot` | N/A | **Already broken** (404 — no such route exists in `main.py`, per the FastAPI inventory). Nothing to preserve; the migration should either implement `/chatbot` or remove this dead call | N/A / already-broken |

## Cross-cutting note

Three separate findings in this pass point at the same underlying pattern: the frontend was built faster than the backends could keep up, so several "features" are UI-only illusions today — `saveDraft` (§1, §3), the `Signup.jsx` → `userId` mismatch (§4), and the `/chatbot` dead call (§4). None of these are migration regressions to guard against; they're pre-existing gaps the consolidation is a natural opportunity to actually close, rather than carry forward silently.
