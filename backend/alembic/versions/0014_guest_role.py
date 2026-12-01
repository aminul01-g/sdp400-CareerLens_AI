"""Revision 14 — the guest role for the read-only demo account.

``POST /api/auth/guest`` mints a session for the shared guest account, and the
guest guard in ``app/main.py`` refuses every write that account attempts. Both
need a role value the database will accept, so the ``user_role`` enum gains
``'guest'`` here.

Adding a value to a Postgres enum cannot run inside a transaction block, which
is why the statement runs in an autocommit block rather than through the
migration transaction like the rest of this file's history.

There is no downgrade. Postgres cannot remove a value from an enum, and
dropping and recreating the type would rewrite every row that references it.
A deployment that no longer wants guest sessions removes the endpoint and the
guard; the unused enum value is harmless.

Revision ID: 0014_guest_role
Revises: 0013_ai_features
Create Date: 2026-12-01
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0014_guest_role"
down_revision: str | None = "0013_ai_features"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE user_role ADD VALUE 'guest'")


def downgrade() -> None:
    # No downgrade: Postgres cannot remove an enum value. See the module
    # docstring — removing the guest feature means removing the endpoint and
    # the guard, not the enum value.
    pass
