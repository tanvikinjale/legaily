"""Firebase Admin SDK initialization and accessors.

Python equivalent of legaily-backend-node/config/firebase.js's Admin SDK
half (this backend never needs the *client* SDK half Node also initialized
server-side — app/auth/service.py talks to the Identity Toolkit REST API
directly instead, see migration/plan.md §2).
"""
from typing import Optional

import firebase_admin
from firebase_admin import credentials, firestore, storage

from app.core.config import settings

_firebase_app: Optional[firebase_admin.App] = None


def get_firebase_app() -> firebase_admin.App:
    """Lazily initialize the Admin SDK on first real use.

    Deliberately not initialized at import time: importing this module (or
    running the test suite, which mocks around any real Firebase call)
    must not require Application Default Credentials to be configured.
    """
    global _firebase_app
    if _firebase_app is None:
        _firebase_app = firebase_admin.initialize_app(
            credentials.ApplicationDefault(),
            {"storageBucket": settings.firebase_storage_bucket},
        )
    return _firebase_app


def get_bucket():
    """Equivalent of Node's `storage` export (firebase/storage client SDK),
    used by app/documents and app/drafts for the same Storage paths Node
    used: `${email}/${uuid}/filename` and `templates/{name}`."""
    return storage.bucket(app=get_firebase_app())


def get_firestore_client():
    """Equivalent of Node's `db` export (admin.firestore()) — provisioned
    but never actually used in Node (see migration/node-backend-inventory.md).
    First real caller is app/drafts/service.save_draft()."""
    return firestore.client(app=get_firebase_app())
