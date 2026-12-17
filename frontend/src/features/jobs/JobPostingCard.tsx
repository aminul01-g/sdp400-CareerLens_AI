"use client";

import Link from "next/link";
import { Bookmark, Building2, CheckCircle2, Clock, MapPin, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { JobPostingSummary } from "@/lib/api/types";
import { useAuth } from "@/components/providers/AuthProvider";
import { useToggleSavePosting } from "@/lib/hooks/use-postings";
import { cn } from "@/lib/utils";
import {
  EMPLOYMENT_LABELS,
  WORKPLACE_LABELS,
  deadlineInfo,
  formatSalary,
  matchTone,
  postedLabel,
} from "./jobFormat";

export function CompanyAvatar({ name, logoUrl, size = "md" }: { name: string; logoUrl?: string | null; size?: "sm" | "md" }) {
  const dims = size === "sm" ? "h-9 w-9 text-sm" : "h-12 w-12 text-base";
  if (logoUrl) {
    return (
      // Company logos are administrator-supplied URLs; a plain img keeps this
      // free of next/image remote-pattern configuration for arbitrary hosts.
      <img src={logoUrl} alt="" className={cn("shrink-0 rounded-lg border bg-background object-contain p-1", dims)} loading="lazy" />
    );
  }
  return (
    <span aria-hidden="true" className={cn("flex shrink-0 items-center justify-center rounded-lg bg-primary/10 font-semibold text-primary", dims)}>
      {name.trim().charAt(0).toUpperCase() || "?"}
    </span>
  );
}

export function MatchBadge({ scorePct, source }: { scorePct: number; source?: string }) {
  return (
    <Badge variant="outline" className={cn("gap-1", matchTone(scorePct))} title={source === "recommendation_run" ? "Your engine compatibility with this posting's role" : "Weighted coverage of your confirmed skills"}>
      <Sparkles className="h-3 w-3" aria-hidden="true" />
      {Math.round(scorePct)}% match
    </Badge>
  );
}

export function SaveJobButton({ posting }: { posting: JobPostingSummary }) {
  const { isAuthenticated } = useAuth();
  const toggle = useToggleSavePosting();
  if (!isAuthenticated) {
    return (
      <Button asChild variant="ghost" size="icon" aria-label={`Sign in to save ${posting.title}`}>
        <Link href={`/login?from=${encodeURIComponent(`/jobs/${posting.id}`)}`}>
          <Bookmark className="h-4 w-4" aria-hidden="true" />
        </Link>
      </Button>
    );
  }
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={posting.is_saved ? `Remove ${posting.title} from saved jobs` : `Save ${posting.title}`}
      aria-pressed={posting.is_saved}
      disabled={toggle.isPending}
      onClick={() => toggle.mutate(posting.id)}
    >
      <Bookmark className={cn("h-4 w-4", posting.is_saved && "fill-primary text-primary")} aria-hidden="true" />
    </Button>
  );
}

export function JobPostingCard({ posting }: { posting: JobPostingSummary }) {
  const salary = formatSalary(posting);
  const deadline = deadlineInfo(posting);
  const posted = postedLabel(posting.published_at ?? posting.created_at);
  return (
    <Card className="min-w-0 transition-shadow hover:shadow-md">
      <CardContent className="flex gap-4 p-5">
        <CompanyAvatar name={posting.company_name} logoUrl={posting.company_logo_url} />
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <Link href={`/jobs/${posting.id}`} className="font-semibold leading-snug hover:text-primary hover:underline">
                {posting.title}
              </Link>
              {/* A div, not a p: Badge renders a div, and a div inside a p is a hydration error. */}
              <div className="flex items-center gap-1 text-sm text-muted-foreground">
                <Building2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span className="truncate">{posting.company_name}</span>
                {posting.is_featured ? <Badge className="ml-1 shrink-0">Featured</Badge> : null}
              </div>
            </div>
            <SaveJobButton posting={posting} />
          </div>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
              {posting.location}
            </span>
            <span>{WORKPLACE_LABELS[posting.workplace_type] ?? posting.workplace_type}</span>
            <span>{EMPLOYMENT_LABELS[posting.employment_type] ?? posting.employment_type}</span>
            {posting.seniority ? <span>{posting.seniority}</span> : null}
            {salary ? <span className="font-medium text-foreground">{salary}</span> : null}
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-0.5">
            {posting.match ? <MatchBadge scorePct={posting.match.score_pct} source={posting.match.source} /> : null}
            {posting.category ? <Badge variant="secondary">{posting.category}</Badge> : null}
            {posting.has_applied ? (
              <Badge variant="outline" className="gap-1 border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400">
                <CheckCircle2 className="h-3 w-3" aria-hidden="true" /> Applied
              </Badge>
            ) : null}
            {deadline ? (
              <span className={cn("inline-flex items-center gap-1 text-xs", deadline.urgent ? "font-medium text-destructive" : "text-muted-foreground")}>
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                {deadline.label}
              </span>
            ) : null}
            {posted ? <span className="text-xs text-muted-foreground">{posted}</span> : null}
            <span className="ml-auto">
              <Button asChild size="sm" variant={posting.has_applied ? "outline" : "default"}>
                <Link href={`/jobs/${posting.id}`}>{posting.has_applied ? "View application" : "View job"}</Link>
              </Button>
            </span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
