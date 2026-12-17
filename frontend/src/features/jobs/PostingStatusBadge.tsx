"use client";

import { Badge } from "@/components/ui/badge";
import type { PostingStatus } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const STATUS_META: Record<PostingStatus, { label: string; className?: string }> = {
  draft: { label: "Draft" },
  pending_review: { label: "Pending review" },
  published: { label: "Published" },
  closed: { label: "Closed" },
  archived: { label: "Archived" },
};

/** Shared badge for every posting list/detail screen (admin and employer). */
export function PostingStatusBadge({
  posting,
}: {
  posting: { status: PostingStatus; is_expired?: boolean };
}) {
  if (posting.status === "published" && posting.is_expired) {
    return <Badge variant="destructive">Expired</Badge>;
  }
  const meta = STATUS_META[posting.status];
  return (
    <Badge
      variant={posting.status === "published" ? "default" : "secondary"}
      className={cn(
        (posting.status === "draft" || posting.status === "pending_review") &&
          "border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-400",
      )}
    >
      {meta.label}
    </Badge>
  );
}
