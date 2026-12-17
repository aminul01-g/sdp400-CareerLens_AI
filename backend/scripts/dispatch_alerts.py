"""Send saved-search alert digests for postings the publish hook missed.

Run:  python -m scripts.dispatch_alerts [--dry-run]

This is the cron-ready catch-up half of alerts. The API notifies matching
saved searches when a posting is published; if a mail failure, a crash or a
skipped hook left a search behind, this sweep finds the postings published
after its watermark and sends one digest per search. It is idempotent:
``last_notified_at`` advances only after a delivery that did not fail.

Schedule it however the deployment prefers — a Render cron job, a system cron
entry, or a platform scheduler:

    0 8 * * *  cd /app && python -m scripts.dispatch_alerts

``--dry-run`` reports what would be sent without sending mail or changing
any watermark.
"""

from __future__ import annotations

import argparse
import logging

from app.db.session import session_scope
from app.services.tracker_service import dispatch_due_alerts

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("dispatch_alerts")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send saved-search alert digests for unannounced matches."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be sent without sending mail or updating watermarks.",
    )
    args = parser.parse_args()

    try:
        with session_scope() as db:
            result = dispatch_due_alerts(db, dry_run=args.dry_run)
    except Exception:
        logger.exception("Alert dispatch failed")
        return 1

    mode = "dry run" if args.dry_run else "sweep"
    logger.info(
        "Alert %s: checked=%d matched=%d notified=%d postings=%d",
        mode,
        result.searches_checked,
        result.searches_matched,
        result.searches_notified,
        result.postings_matched,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
