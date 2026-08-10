# Migration plan: consolidate the Node backend into FastAPI

Planning document only — **no implementation code included, nothing here has been built**. Built directly on `migration/node-backend-inventory.md`, `migration/fastapi-backend-inventory.md`, and `migration/gap-analysis.md`; re-derives no facts, only decisions. For you to review before any phase starts.

## Guiding constraint

Zero/minimal downtime means: **Node stays fully live and untouched until the very last phase.** FastAPI grows to become a superset of both backends' route surfaces first; only once every frontend call site has been proven working against FastAPI does Node get switched off. Every intermediate state must be a working product, not a half-migrated one.

## Phases at a glance

| Phase | What moves | Node impact | Frontend impact | Risk |
|---|---|---|---|---|
| 0 | Scaffolding: FastAPI restructured into routers/services/schemas; Firebase Admin SDK added; auth dependency + `/auth/*` built but unused | None | None (shared API client added but still points at today's URLs) | LOW |
| 1 | Read-only, non-auth drafts endpoints | None | `Drafts.jsx`: 3 of 4 calls repointed | LOW |
| 2 | Stateful, non-auth endpoints (PDF upload/access, real `saveDraft`) | None | `JudgeView.jsx`, `LawyerView.jsx`, `Drafts.jsx`'s 4th call repointed | MED |
| 3 | Auth cutover (register/login/logout/getuser) | Node's auth routes go unused but stay deployed as fallback | `SignIn.jsx`, `Signup.jsx` repointed; shared client starts attaching `Authorization` header | HIGH (most coordinated step — done last, on purpose) |
| 4 | Decommission | `legaily-backend-node` undeployed/archived | Node base-URL config removed entirely | LOW (by now everything's already proven) |

Note what's conspicuously absent from this table: `/ask` and `/process_pdf/` (translate/summarize/simplify/Q&A). They're **already on FastAPI** — this migration doesn't touch them except to move them into the new folder structure in Phase 0. Only 5 frontend files actually point at Node today (`SignIn.jsx`, `Signup.jsx`, `JudgeView.jsx`, `LawyerView.jsx`, `Drafts.jsx`, per the gap analysis) — that's the entire frontend blast radius for this whole migration.

---

## 1. Target folder structure

Today's FastAPI backend is one file (`main.py`). Proposed structure, introduced in Phase 0 as a behavior-preserving refactor before anything new is added:

```
legaily-backend-fastapi/
├── app/
│   ├── main.py                  # app factory: creates FastAPI(), mounts routers, CORS, startup events
│   ├── core/
│   │   ├── config.py            # pydantic Settings — all env vars in one place (GEMINI_*, FIREBASE_*, EMAIL_*)
│   │   └── firebase.py          # firebase-admin init (Auth/Storage/Firestore) — Python equivalent of Node's config/firebase.js
│   ├── auth/
│   │   ├── router.py            # POST /api/auth/register, /login, /logout ; GET /api/auth/getuser
│   │   ├── service.py           # calls Firebase Identity Toolkit REST API + firebase-admin token verification
│   │   ├── dependencies.py      # get_current_user() — the Depends() used to protect routes
│   │   └── schemas.py           # RegisterRequest, LoginRequest, UserResponse, etc.
│   ├── documents/                # was Node's pdfRoutes/pdfController
│   │   ├── router.py             # POST /api/pdf/upload, /api/pdf/access
│   │   ├── service.py            # Firebase Storage read/write, email notification
│   │   └── schemas.py
│   ├── drafts/                   # was Node's draftRoutes/draftController
│   │   ├── router.py             # GET getAllTemplateNames/getTemplate, POST convertFile/saveDraft
│   │   ├── service.py            # template fetch, PDF/DOCX generation, markup parser, real saveDraft persistence
│   │   └── schemas.py
│   ├── genai/                    # today's main.py content, relocated not rewritten
│   │   ├── router.py             # POST /ask, POST /process_pdf/
│   │   ├── rag.py                # GeminiEmbeddings, FAISS wiring, generate_content()
│   │   ├── case_search.py        # sentence-transformers + cosine similarity over indian_court_cases.json
│   │   └── schemas.py
│   ├── email/
│   │   └── service.py            # SMTP send + HTML template (port of config/nodemailer.js + htmltemplate.js)
│   └── deps.py                   # any cross-cutting FastAPI dependencies shared by >1 router
├── tests/                        # currently none anywhere in the project — new
├── indian_court_cases.json       # unchanged, stays at the same relative path genai/case_search.py expects
├── requirements.txt
├── render.yaml
├── .env.example
└── .gitignore
```

Each router mounts under the **same path prefix its Node equivalent used** (`/api/auth`, `/api/pdf`, `/api/drafts`) — see §5 for why that's the load-bearing decision that keeps frontend changes small. `/ask` and `/process_pdf/` keep their current unprefixed paths unchanged (no frontend call site for either needs to move).

`service.py` files own all external-service calls (Firebase, SMTP, Gemini); `router.py` files stay thin (parse request → call service → shape response), matching the controller/route split the Node backend already used — this is a familiar pattern being carried over, not a new one being invented.

---

## 2. Auth migration strategy

**There is no JWT or session logic to port** — per `migration/node-backend-inventory.md`, Node never issued one; it called Firebase's client SDK server-side and returned whatever Firebase gave back, with no verification step anywhere downstream. So this isn't "move existing auth code" — it's "build real auth for the first time," using Firebase (already the identity provider both backends already depend on) rather than introducing a new one.

**Recommendation: custom auth built on Firebase, not `fastapi-users`.**

`fastapi-users` assumes *you* own the user table (SQLAlchemy/Beanie/Mongo backends) and it manages password hashing/storage itself. Adopting it would mean migrating every existing account's credentials out of Firebase Auth into a store fastapi-users controls — Firebase never exposes password hashes for that kind of transfer, so in practice that means a forced password-reset flow for the entire existing user base. That's a real downtime/disruption event, directly conflicting with the zero/minimal-downtime constraint. Custom auth that keeps Firebase as the identity provider requires no user migration at all — every existing account keeps working unchanged.

**How it works:**
- `POST /api/auth/register` / `POST /api/auth/login` — FastAPI's `auth/service.py` calls Firebase's **Identity Toolkit REST API** (`accounts:signUp` / `accounts:signInWithPassword`, keyed by the Firebase Web API key) directly over HTTP. This reproduces what Node's `firebase/auth` client SDK was doing server-side, but as a plain REST call — no client SDK needed in Python. Response includes an `idToken` (short-lived, ~1hr) and a `refreshToken`.
- FastAPI returns `{ idToken, refreshToken, uid, email }` to the frontend instead of Node's current `{ message, user }` shape. The frontend stores `idToken`/`refreshToken` (replacing today's bare `localStorage.setItem('userId', ...)`).
- **Protecting routes**: a `get_current_user` dependency (`auth/dependencies.py`) reads the `Authorization: Bearer <idToken>` header and verifies it with `firebase_admin.auth.verify_id_token(token)` — this call **is** supported by the Admin SDK (unlike password verification, which isn't). This fixes the process-global `auth.currentUser` bug documented in the gap analysis for free: identity becomes properly request-scoped instead of shared mutable server state.
- **Token refresh**: ID tokens expire hourly. The shared frontend API client (§5) needs a 401-triggered refresh using the stored `refreshToken` against Firebase's `securetoken.googleapis.com` endpoint. This is new client-side logic that doesn't exist today (today's "session" never expires because it's just a `uid` string sitting in `localStorage`) — call this out explicitly since it's real, if small, new frontend work.
- `GET /api/auth/getuser` becomes `Depends(get_current_user)` reading the verified token claims directly — no more shared-state bug.
- `POST /api/auth/logout` becomes a client-side-only operation (discard the stored tokens) — Firebase ID tokens can't be server-side revoked cheaply per-request the way a session cookie can, so there's nothing meaningful for the backend to do here beyond returning `200`. Matches what Node's `signOut()` was already accomplishing in practice (it only ever signed out the server's shared SDK instance, not the calling user).

**Which routes require auth going forward?** Today, literally nothing does — not even Node's own `/api/pdf/*` and `/api/drafts/*`. Recommend requiring `get_current_user` on `/api/pdf/upload`, `/api/pdf/access`, and `/api/drafts/saveDraft` once it exists (Phase 2), since these are inherently user-scoped actions; leave the read-only template/case-search endpoints open. **This is a product decision, not a technical one — flagging for your confirmation, not deciding unilaterally.**

---

## 3. Database strategy

Per the gap analysis: **neither backend has an ORM, and neither has a real database in active use today.** Node's Firestore client is initialized but never actually read or written; FastAPI has no database access of any kind. So the "keep two DB clients temporarily vs. migrate ORM in one shot" framing doesn't quite apply — there's no ORM on either side, and no data to migrate between two databases, because there's only ever been one real data store: **Firebase itself** (Storage for files, Auth for users), which is external to both backends and not owned by either one's codebase.

**Recommendation: keep Firebase as the system of record throughout, just called from FastAPI instead of Node.**

- No user accounts move (they already live in Firebase Auth, addressed by UID regardless of which backend talks to it).
- No uploaded files move (they already live in Firebase Storage, addressed by the same `${email}/${uuid}/filename` and `templates/{name}` paths regardless of caller).
- Both backends can safely point at the **same Firebase project simultaneously** for the entire migration window — this isn't a "sync two databases" problem the way a Mongo→Postgres migration would be, because Firebase is the one shared, always-consistent source of truth reachable from either backend. There's no drift risk from running Node and FastAPI against it concurrently.
- Firestore, being unused today, needs no migration either — when `saveDraft` gets real persistence in Phase 2, it's implemented directly and only in FastAPI; there's no existing Firestore data anywhere to reconcile.

**Out of scope for this migration, flagged for a future decision**: whether Firebase/Firestore remains the long-term data layer once it's actually load-bearing (post Phase 2), or whether a proper relational database (Postgres + SQLAlchemy, most likely) gets introduced later for structured data like drafts/case-notes. Bringing that in now would add a second, genuinely new migration (Firestore → Postgres) on top of this one — not recommended in the same pass.

---

## 4. Order of migration

Ranked by the gap analysis's risk ratings — **lowest-risk, non-auth, read-heavy endpoints first; auth infrastructure built early but its user-facing cutover happens last.**

**Phase 1 — read-only, no state changes, no auth:**
- `GET /` (health check — trivial, good first smoke test for the new app structure)
- `GET /api/drafts/getAllTemplateNames`
- `GET /api/drafts/getTemplate` (worth tightening the current open-URL-fetch pattern here while it's being rewritten anyway — flagged in the gap analysis; not silently "fixed," a decision to make when this phase is scoped in detail)
- `POST /api/drafts/convertFile` (pure transform: text in, file out — no Firebase/auth dependency at all)

**Phase 2 — stateful, still no auth required (yet):**
- `POST /api/pdf/upload`, `POST /api/pdf/access` (Firebase Storage read/write + email notification)
- `POST /api/drafts/saveDraft` — since the current version is a no-op stub, this is the one place in the whole migration where "port the behavior" doesn't apply; it's a from-scratch implementation with no regression risk because there's no real existing behavior to preserve.
- This is also the natural point to decide/implement auth-gating on these three routes (§2) now that the dependency exists from Phase 0.

**Phase 3 — auth cutover, deliberately last:**
- Why last, not first: register/login are the highest-blast-radius, most fragility-prone endpoints in the whole system (`SignIn.jsx` deep-destructures the response with no fallback; `Signup.jsx` already has a live response-shape bug — see gap analysis). Cutting these over first, before the router/service/schema pattern has been proven on lower-stakes endpoints, means the riskiest change also carries the most process risk.
- Why the *infrastructure* (dependency + `/auth/*` router) is built in **Phase 0**, not Phase 3: everything migrated in Phases 1–2 should be written against the final `get_current_user` shape from day one, even while unenforced, so nothing needs reworking later. "Build early, cut over late" — not "do last."
- Fix the pre-existing `Signup.jsx` → `userId` bug as part of this cutover, since the response contract is being touched anyway (see gap analysis §4).
- Node's `/api/auth/*` stays deployed and functional throughout Phase 3 as an instant fallback — only removed in Phase 4.

**Phase 4 — decommission:**
- Grep the frontend for the Node base URL (the same technique `CLAUDE.md` already documents for finding call sites) to confirm zero references remain.
- Undeploy `legaily-backend-node`, remove its base-URL env var from the frontend, update `CLAUDE.md`'s architecture section to reflect the single-backend end state.

---

## 5. Frontend changes — avoiding a big-bang rewrite

**Scope check first**: only **5 frontend files** call the Node backend at all today — `SignIn.jsx`, `Signup.jsx`, `JudgeView.jsx`, `LawyerView.jsx`, `Drafts.jsx` (per the gap analysis). Everything else (`Docai.jsx`, `Translate.jsx`, `AvailableDocuments.jsx`, `QueryPage.jsx`) already talks only to FastAPI and needs zero changes for this migration. That's the entire blast radius.

**Step 0 (Phase 0, ships before any endpoint migrates, itself non-breaking):**
Introduce one shared API client (e.g. `src/api/client.js`) reading `REACT_APP_NODE_API_URL` and `REACT_APP_FASTAPI_API_URL` from env, both **defaulting to today's hardcoded values** — so this step changes nothing behaviorally, it just replaces "grep for the literal URL string in every component" (the pattern `CLAUDE.md` currently documents as necessary) with one config point to flip per component, later. The client also becomes the one place that later attaches the `Authorization` header and handles token refresh (§2) — built once, used incrementally.

**Path compatibility is the key lever**: because Phase 0's FastAPI routers mount at the *same paths* Node used (`/api/auth/login`, `/api/pdf/upload`, `/api/drafts/getAllTemplateNames`, etc. — see §1), migrating a component is a **one-line base-URL swap per call site**, not a path or payload rewrite. Each of the 5 files above gets touched exactly once, independently, when its corresponding backend endpoint(s) reach the phase above:

| File | Calls to repoint | Phase |
|---|---|---|
| `Drafts.jsx` | 3 of 4 (`getAllTemplateNames`, `getTemplate`, `convertFile`) | 1 |
| `JudgeView.jsx` | 1 (`upload`) | 2 |
| `LawyerView.jsx` | 1 (`access`) | 2 |
| `Drafts.jsx` | 4th call (`saveDraft`) | 2 |
| `SignIn.jsx` | 1 (`login`) | 3 |
| `Signup.jsx` | 1 (`register`) | 3 |

**Why this avoids a big-bang rewrite**: every row above is independently revertible — if a cutover misbehaves, flip that one component's call back to the Node base URL (Node is still fully live until Phase 4) with no effect on any other component. No coordinated flag-day deploy is ever required; each row ships and soaks on its own schedule.

**Final cleanup (Phase 4)**: once all six rows are confirmed stable, delete `REACT_APP_NODE_API_URL` and any remaining Node-specific handling from the shared client.

---

## Decisions needed from you before Phase 0 starts

This plan makes a recommendation on each, but these are explicitly open for your review, not settled:

1. **Auth-gating scope** (§2) — should `/api/pdf/upload`, `/api/pdf/access`, and `/api/drafts/saveDraft` require login once migrated, given they don't today?
2. **`getTemplate`'s open-URL-fetch pattern** (§4, Phase 1) — tighten it (e.g. validate the URL belongs to this project's Storage bucket) during the rewrite, or carry it forward unchanged for now?
3. **Auth token model** (§2) — confirms the Identity-Toolkit-REST-API approach (frontend never touches Firebase directly, minimal frontend change) over having the frontend adopt the Firebase JS SDK directly (larger frontend change, removes FastAPI as a proxy in the login path, but is a legitimate alternative worth naming).
4. **Long-term data layer** (§3) — explicitly deferred, but flagging now so it's a conscious "not now" rather than an oversight.
