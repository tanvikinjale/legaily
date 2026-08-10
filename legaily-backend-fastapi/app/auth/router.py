"""Auth endpoints — migrated from legaily-backend-node/routes/authRoutes.js +
controllers/authController.js (see migration/plan.md §2, §4 Phase 3).

Request/response shapes are preserved exactly so the React frontend needs
no changes yet: SignIn.jsx reads `.user.uid`/`.user.email`; neither it nor
Signup.jsx reads anything else off the `user` object (confirmed by reading
both components directly, not assumed). NOT yet mounted into the live app
(the top-level main.py) or any deployment — see app/main.py, which mounts
this only into the new, still-undeployed app.main:app.

One deliberate behavior change, scoped narrowly: GET /api/auth/getuser now
requires a real `Authorization: Bearer <idToken>` header, verified
server-side per request, instead of Node's version, which read shared,
process-global SDK state with no per-request check at all — a correctness
bug flagged in migration/node-backend-inventory.md, not a pattern worth
preserving. Nothing in the frontend calls this endpoint today (grepped
across legaily-frontend/src), so this changes no observed frontend
behavior; it's called out because it's the one place "exact parity" and
"don't silently preserve a known bug" were in tension.
"""
from fastapi import APIRouter, Depends, status

from app.auth import service
from app.auth.dependencies import get_current_user
from app.auth.schemas import GetUserResponse, LoginRequest, LogoutResponse, RegisterRequest, UserResponse

router = APIRouter()


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserResponse)
async def register(payload: RegisterRequest):
    return service.register_user(payload.email, payload.password)


@router.post("/login", response_model=UserResponse)
async def login(payload: LoginRequest):
    return service.login_user(payload.email, payload.password)


@router.post("/logout", response_model=LogoutResponse)
async def logout():
    # Node's version called the shared server-side SDK's auth.signOut(),
    # which in practice only ever signed out that process-global SDK
    # instance, not the calling user (see migration/node-backend-inventory.md).
    # There is no equivalent server-side state here to clear under a
    # Bearer-token model — the client simply discards its stored token —
    # so this always succeeds, which is the only outcome Node's version
    # realistically ever produced anyway.
    return {"message": "User logged out successfully"}


@router.get("/getuser", response_model=GetUserResponse)
async def getuser(current_user: dict = Depends(get_current_user)):
    return {
        "userId": current_user["uid"],
        "email": current_user.get("email"),
        "emailVerified": current_user.get("emailVerified", False),
    }
