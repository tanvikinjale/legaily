# Node.js backend inventory (`legaily-backend-node/`)

Documentation only — no code was changed to produce this. Written to support the target-state goal recorded in `CLAUDE.md` (consolidate the Node backend into the FastAPI backend so there's a single backend); this is the "what exists today" map that migration should start from.

**Scope**: all 10 source files in `legaily-backend-node/` were read in full:
```
server.js
config/firebase.js
config/htmltemplate.js
config/nodemailer.js
controllers/authController.js
controllers/draftController.js
controllers/pdfController.js
routes/authRoutes.js
routes/draftRoutes.js
routes/pdfRoutes.js
```
Confirmed by grep across all of them: no `jsonwebtoken`/JWT, no session middleware, no `passport`, no `mongoose`/`sequelize`/any ORM. `body-parser` is listed in `package.json` but never `require`d — the app uses only Express's built-in `express.json()`.

## Global middleware & app setup (`server.js`)

- `cors()` — wide open: `origin: "*"`, `credentials: true`, methods `GET, POST, PUT, DELETE`.
- `express.json()` — built-in body parsing (no `body-parser`, despite it being a dependency).
- Route mounting: `/api/auth` → `authRoutes`, `/api/pdf` → `pdfRoutes`, `/api/drafts` → `draftRoutes`.
- `GET /` — inline landing/health-check handler, returns a static JSON success message.
- Catch-all 404 handler and a generic error-handling middleware, both defined inline in `server.js` (not extracted to their own files).
- Port: `process.env.PORT || 8080`.

## Route inventory

| Method | Path | Controller | File | Middleware | Purpose |
|---|---|---|---|---|---|
| GET | `/` | inline | `server.js` | — | Landing/health check |
| POST | `/api/auth/register` | `registerUser` | `authController.js` | — | Create a Firebase Auth user via `createUserWithEmailAndPassword`. Body: `{ email, password }`. Returns `201` + the Firebase user object, or `400`/`500` on error. |
| POST | `/api/auth/login` | `loginUser` | `authController.js` | — | Sign in via `signInWithEmailAndPassword`. Body: `{ email, password }`. Returns `200` + user object, or `401` on invalid credentials. |
| POST | `/api/auth/logout` | `logoutUser` | `authController.js` | — | Calls `auth.signOut()` on the server-side SDK instance. Returns `200`. |
| GET | `/api/auth/getuser` | `getUser` | `authController.js` | — | Returns `auth.currentUser` (uid/email/emailVerified) or `401` if none. |
| POST | `/api/pdf/upload` | `uploadFileToFirestore` | `pdfController.js` | `multer` (memory storage, single file field `file`) | Uploads the file to Firebase Storage at `${email}/${uuid}/${originalname}`, then sends a Nodemailer notification email containing the generated unique ID. Body: `email` (form field) + `file`. |
| POST | `/api/pdf/access` | `retrievePdfFromFirestore` | `pdfController.js` | — | Looks up `${email}/${uniqueID}` in Firebase Storage, returns the first file found as a PDF download. Body: `{ email, uniqueID }`. `404` if empty/missing. |
| GET | `/api/drafts/getAllTemplateNames` | `getAllTemplateNames` | `draftController.js` | — | Lists everything under Firebase Storage `templates/`, returns `[{ name, url }]` (download URLs resolved via `getDownloadURL`). |
| GET | `/api/drafts/getTemplate` | `getTemplate` | `draftController.js` | — | Proxy-fetches a template's raw text content via `axios.get(url)`, where `url` is a query param supplied by the caller — see "Notes" below. |
| POST | `/api/drafts/convertFile` | `convertFile` | `draftController.js` | — | Converts `content` to a downloadable PDF (`pdfkit`, streamed response) or DOCX (`docx`, with a hand-rolled `**bold**`/`__underline__`/`==center==` markup parser). Body: `{ content, fileType, fileName }`. |
| POST | `/api/drafts/saveDraft` | `saveDraft` | `draftController.js` | — | **Stub.** The Firestore write is commented out in source; always returns `{ message: "Draft saved successfully" }` with no persistence. |

## Auth mechanism

Firebase Authentication (email/password) via the **client SDK** (`firebase/auth`), invoked *server-side* inside `authController.js` — not the Admin SDK, and not scoped per request.

- There is **no JWT issuance, no session cookie, and no per-request auth middleware** anywhere in this backend.
- `getUser`/`logoutUser` operate on `auth.currentUser` / `auth.signOut()` against the **single shared server-side SDK instance** — this is process-global state, not tied to the calling client. Under concurrent requests from different users this is unreliable (a correctness issue, not just a security one): one user's `getuser` call could observe another user's session state depending on request timing.
- **Every other route is unauthenticated.** `/api/pdf/upload`, `/api/pdf/access`, and all of `/api/drafts/*` have no auth check at all — anyone who knows the URL (and, for the PDF routes, the target email/uuid) can call them directly.
- The frontend's `PrivateRoutes.jsx` route-gating (checks `localStorage.getItem('userId')`) is client-side only and enforces nothing server-side — it is UX, not a security boundary.

## Data storage — no ORM, no schema files

There are no database model/schema definitions anywhere in this backend. Firebase products are used directly and ad hoc:

- **Firestore** (`admin.firestore()`, exported as `db` from `config/firebase.js`) — initialized but **never actually read or written anywhere** in the current code. The one place it would be used (`saveDraft`) has that logic commented out. Firestore is provisioned but effectively unused today.
- **Firebase Storage** — the de facto data store, used as a path-keyed blob store with two informal conventions (neither has a schema/validation layer):
  - `${email}/${uuid}/${filename}` — uploaded user PDFs (`pdfController.js`).
  - `templates/${name}` — draft document templates (`draftController.js`).
- **Firebase Auth** — the user store; no separate user-profile document/collection exists beyond what Firebase Auth itself holds (uid, email).

## External service calls

- **Firebase** (Auth, Storage, Firestore-admin) — `config/firebase.js`; credentials via env vars plus Application Default Credentials for the Admin SDK.
- **Gmail SMTP via Nodemailer** (`config/nodemailer.js`, HTML body built by `config/htmltemplate.js`) — sends the post-upload "here is your unique ID" email. Reads `EMAIL` / `EMAIL_PASSWORD` from the environment.
- **Outbound `axios.get`** in `draftController.getTemplate` — fetches whatever URL is passed in the `?url=` query param and returns its content. This is an open-URL-fetch pattern (the server will GET any URL a caller supplies) — flagged here for awareness during migration, not fixed in this pass.

## Environment variables referenced

`PORT`, `EMAIL`, `EMAIL_PASSWORD`, `FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN`, `FIREBASE_PROJECT_ID`, `FIREBASE_STORAGE_BUCKET`, `FIREBASE_MESSAGING_SENDER_ID`, `FIREBASE_APP_ID`, `FIREBASE_MEASUREMENT_ID`, plus Application Default Credentials (`GOOGLE_APPLICATION_CREDENTIALS` or equivalent) for the Admin SDK. The Firebase client-config vars all have hardcoded fallback values in `config/firebase.js` if unset.

## Notes for the FastAPI-consolidation migration

Informational only — not a task list to act on now:

- No route in this backend is authenticated except the auth routes themselves, and even those don't produce a verifiable token — the consolidated backend will need to design an auth layer from scratch (e.g. actually verifying Firebase ID tokens per request), not port anything that exists today.
- `auth.currentUser`/`auth.signOut()` being process-global rather than request-scoped should **not** be carried forward — it's a bug, not a pattern to preserve.
- Firestore is provisioned but unused; don't assume any existing Firestore data/collections need migrating.
- The two Firebase Storage path conventions (`${email}/${uuid}/filename`, `templates/name`) are the closest thing to a schema this backend has — any consolidation needs to either keep these paths or provide a migration for existing stored files.
- `saveDraft` is a stub — there's no existing draft-persistence behavior to replicate, only to (eventually) implement.
- The frontend calls the Node backend at a hardcoded `https://legailyjs.onrender.com/api/...` base URL (see `CLAUDE.md`) — consolidation will require updating every one of those call sites in `legaily-frontend/src/components/`.
