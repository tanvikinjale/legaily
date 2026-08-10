// Single source of truth for the backend base URL — see CLAUDE.md's
// "Frontend → backend wiring" and migration/plan.md §5.
//
// Previously every component hardcoded one of two different literal URLs
// (the Node backend at https://legailyjs.onrender.com, or the old FastAPI
// backend at http://127.0.0.1:8080) directly in its own axios/fetch call.
// Both backends have now been consolidated into legaily-backend-fastapi/app
// (see CLAUDE.md's "Unified backend migration" section) — every component
// points here now, so there is exactly one place left to change when that
// URL moves (e.g. once it's actually deployed somewhere other than local
// dev).
export const API_BASE_URL = process.env.REACT_APP_API_URL || "http://127.0.0.1:8080";
