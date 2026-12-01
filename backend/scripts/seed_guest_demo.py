"""Seed the shared guest demo account and its demo profile.

Run:  python -m scripts.seed_guest_demo

Idempotent: ``guest_service.ensure_guest_account`` creates the account and its
demo data when they are missing and repairs them when they have drifted, so
re-running changes nothing. That property is what makes it safe as a
deployment step — it runs in the Render start command, so a cold start
restores the demo after an admin wipes it.

The account has no usable password and can only be entered through
``POST /api/auth/guest``. Nothing here prints a credential, because there is
not one to print.
"""

from __future__ import annotations

import logging
import sys

from app.db.session import session_scope
from app.services.guest_service import GUEST_EMAIL, ensure_guest_account

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("seed_guest_demo")


def main() -> int:
    with session_scope() as db:
        user = ensure_guest_account(db)
        skills = len(user.skills)
        print(f"guest account: {GUEST_EMAIL} (id={user.id}, role={user.role.value})")
        print(f"  demo skills={skills} projects={len(user.projects)}")
    print("\nGuest entry point: POST /api/auth/guest (no credentials).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
