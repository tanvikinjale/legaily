"""Cross-cutting FastAPI dependencies shared by more than one router.

Phase 0 scaffolding — see migration/plan.md §1. Empty for now: nothing has
been migrated yet that needs a dependency shared across packages.
app.auth.dependencies.get_current_user stays in the auth package since it's
auth-specific, not cross-cutting infrastructure.
"""
