"use client";

/**
 * My job tracker.
 *
 * The personal pipeline around every application — including jobs found on
 * bdjobs, LinkedIn or a company site that CareerLens never hosted. Board
 * applications made through `/jobs` are auditable events; this page is the
 * seeker's own record on top of them: stage, contact, follow-up date, notes,
 * and the tailored resume pack that was sent.
 *
 * Saved searches live here too: the filters you watch, their current live
 * matches, and email alerts when a matching posting is newly published.
 */
import * as React from "react";
import Link from "next/link";
import {
  Bell, CalendarClock, ExternalLink, Loader2, Plus, Trash2,
} from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { errorMessage } from "@/lib/api/client";
import type { SavedSearchWithMatches, TrackerEntry, TrackerStage } from "@/lib/api/types";
import {
  useCreateSavedSearch, useCreateTrackerEntry, useDeleteSavedSearch,
  useDeleteTrackerEntry, useSavedSearches, useTrackerEntries, useUpdateTrackerEntry,
} from "@/lib/hooks/use-tracker";
import { toast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";

const STAGE_LABELS: Record<TrackerStage, string> = {
  bookmarked: "Bookmarked",
  applying: "Applying",
  applied: "Applied",
  interviewing: "Interviewing",
  offer: "Offer",
  accepted: "Accepted",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
};

const ACTIVE_STAGES: TrackerStage[] = [
  "bookmarked",
  "applying",
  "applied",
  "interviewing",
  "offer",
];
const CLOSED_STAGES: TrackerStage[] = ["accepted", "rejected", "withdrawn"];

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function followUpLabel(value: string | null): { text: string; overdue: boolean } | null {
  if (!value) return null;
  const day = value.slice(0, 10);
  const today = todayIso();
  if (day < today) return { text: `Follow-up overdue (${day})`, overdue: true };
  if (day === today) return { text: "Follow up today", overdue: false };
  return { text: `Follow up on ${day}`, overdue: false };
}

export default function TrackerPage() {
  const entries = useTrackerEntries();
  const searches = useSavedSearches();
  const create = useCreateTrackerEntry();

  const [title, setTitle] = React.useState("");
  const [company, setCompany] = React.useState("");
  const [url, setUrl] = React.useState("");
  const [stage, setStage] = React.useState<TrackerStage>("bookmarked");
  const [followUp, setFollowUp] = React.useState("");
  const [formError, setFormError] = React.useState<string | null>(null);

  async function addEntry(event: React.FormEvent) {
    event.preventDefault();
    setFormError(null);
    try {
      await create.mutateAsync({
        title: title.trim(),
        company_name: company.trim(),
        url: url.trim() || null,
        stage,
        follow_up_date: followUp || null,
      });
      setTitle("");
      setCompany("");
      setUrl("");
      setFollowUp("");
      toast({ title: "Added to your tracker" });
    } catch (err) {
      setFormError(errorMessage(err, "Could not add that job."));
    }
  }

  const all = entries.data ?? [];
  const due = all.filter(
    (entry) =>
      entry.follow_up_date &&
      entry.follow_up_date.slice(0, 10) <= todayIso() &&
      ACTIVE_STAGES.includes(entry.stage),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="My job tracker"
        description="Your own pipeline for every job you are chasing — board postings and jobs found anywhere else — with follow-up dates, contacts and the resume pack you sent."
      />

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Track a job from anywhere</CardTitle>
          <CardDescription>
            Paste the details from bdjobs, LinkedIn or a company page. Board postings
            can also be tracked from their page with one click.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void addEntry(e)} className="grid gap-3 md:grid-cols-4">
            <div className="space-y-1.5">
              <Label htmlFor="track-title">Job title</Label>
              <Input id="track-title" value={title} onChange={(e) => setTitle(e.target.value)} required placeholder="Data Analyst" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="track-company">Company</Label>
              <Input id="track-company" value={company} onChange={(e) => setCompany(e.target.value)} required placeholder="Company name" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="track-url">Posting URL (optional)</Label>
              <Input id="track-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" inputMode="url" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1.5">
                <Label htmlFor="track-stage">Stage</Label>
                <Select value={stage} onValueChange={(v) => setStage(v as TrackerStage)}>
                  <SelectTrigger id="track-stage"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {Object.entries(STAGE_LABELS).map(([value, label]) => (
                      <SelectItem key={value} value={value}>{label}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="track-followup">Follow up on</Label>
                <Input id="track-followup" type="date" value={followUp} onChange={(e) => setFollowUp(e.target.value)} />
              </div>
            </div>
            <div className="flex items-center gap-3 md:col-span-4">
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : <Plus className="mr-2 h-4 w-4" aria-hidden="true" />}
                Add to tracker
              </Button>
              {formError ? <p className="text-sm text-destructive" role="alert">{formError}</p> : null}
            </div>
          </form>
        </CardContent>
      </Card>

      {due.length > 0 ? (
        <Alert role="status">
          <CalendarClock className="h-4 w-4" aria-hidden="true" />
          <AlertDescription>
            <span className="font-medium">{due.length} follow-up{due.length === 1 ? "" : "s"} due:</span>{" "}
            {due.map((entry) => `${entry.title} at ${entry.company_name}`).join(" · ")}
          </AlertDescription>
        </Alert>
      ) : null}

      {entries.isPending ? (
        <LoadingRows count={3} />
      ) : entries.isError ? (
        <ErrorState error={entries.error} onRetry={() => void entries.refetch()} />
      ) : all.length === 0 ? (
        <EmptyState
          title="Nothing tracked yet"
          description="Track a board posting from its page, or add a job from anywhere above. Stages, contacts and follow-up dates will live here."
        />
      ) : (
        <>
          <div className="grid gap-4 xl:grid-cols-5">
            {ACTIVE_STAGES.map((stageValue) => {
              const inStage = all.filter((entry) => entry.stage === stageValue);
              return (
                <section key={stageValue} aria-label={STAGE_LABELS[stageValue]} className="space-y-2">
                  <h2 className="flex items-center gap-2 text-sm font-semibold">
                    {STAGE_LABELS[stageValue]}
                    <Badge variant="secondary">{inStage.length}</Badge>
                  </h2>
                  {inStage.length === 0 ? (
                    <p className="rounded-md border border-dashed p-3 text-xs text-muted-foreground">Nothing here.</p>
                  ) : (
                    inStage.map((entry) => <TrackerCard key={entry.id} entry={entry} />)
                  )}
                </section>
              );
            })}
          </div>

          {all.some((entry) => CLOSED_STAGES.includes(entry.stage)) ? (
            <section aria-label="Closed" className="space-y-3">
              <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">Closed</h2>
              <div className="grid gap-3 md:grid-cols-2">
                {all
                  .filter((entry) => CLOSED_STAGES.includes(entry.stage))
                  .map((entry) => (
                    <TrackerCard key={entry.id} entry={entry} />
                  ))}
              </div>
            </section>
          ) : null}
        </>
      )}

      <SavedSearches searches={searches.data ?? []} isPending={searches.isPending} isError={searches.isError} onRetry={() => void searches.refetch()} />
    </div>
  );
}

function TrackerCard({ entry }: { entry: TrackerEntry }) {
  const update = useUpdateTrackerEntry();
  const remove = useDeleteTrackerEntry();
  const [stage, setStage] = React.useState<TrackerStage>(entry.stage);
  const [followUp, setFollowUp] = React.useState(entry.follow_up_date?.slice(0, 10) ?? "");
  const [confirming, setConfirming] = React.useState(false);
  const due = followUpLabel(entry.follow_up_date);
  const dirty = stage !== entry.stage || followUp !== (entry.follow_up_date?.slice(0, 10) ?? "");

  React.useEffect(() => {
    setStage(entry.stage);
    setFollowUp(entry.follow_up_date?.slice(0, 10) ?? "");
  }, [entry.id, entry.stage, entry.follow_up_date]);

  async function save() {
    try {
      await update.mutateAsync({
        id: entry.id,
        body: { stage, follow_up_date: followUp || null },
      });
      toast({ title: "Tracker updated" });
    } catch (err) {
      toast({ title: "Could not update", description: errorMessage(err), variant: "destructive" });
    }
  }

  return (
    <Card>
      <CardContent className="space-y-2 p-3 text-sm">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            {entry.job_posting_id ? (
              <Link href={`/jobs/${entry.job_posting_id}`} className="font-medium hover:text-primary hover:underline">
                {entry.title}
              </Link>
            ) : (
              <p className="font-medium">{entry.title}</p>
            )}
            <p className="text-xs text-muted-foreground">
              {entry.company_name}
              {entry.location ? ` · ${entry.location}` : ""}
            </p>
          </div>
          {entry.url ? (
            <a href={entry.url} target="_blank" rel="noopener noreferrer" aria-label={`Open the posting for ${entry.title}`} className="text-primary hover:underline">
              <ExternalLink className="h-4 w-4" aria-hidden="true" />
            </a>
          ) : null}
        </div>

        {due ? (
          <p className={cn("flex items-center gap-1 text-xs", due.overdue ? "font-medium text-destructive" : "text-muted-foreground")}>
            <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" /> {due.text}
          </p>
        ) : null}
        {entry.contact_name ? (
          <p className="text-xs text-muted-foreground">
            Contact: {entry.contact_name}
            {entry.contact_email ? ` · ${entry.contact_email}` : ""}
          </p>
        ) : null}
        {entry.has_tailored_resume ? (
          <Badge variant="outline" className="font-normal">Resume pack stored</Badge>
        ) : null}

        <div className="flex items-center gap-2 pt-1">
          <Select value={stage} onValueChange={(v) => setStage(v as TrackerStage)}>
            <SelectTrigger aria-label={`Stage for ${entry.title}`} className="h-8 flex-1 text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(STAGE_LABELS).map(([value, label]) => (
                <SelectItem key={value} value={value}>{label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Input
            type="date"
            value={followUp}
            onChange={(e) => setFollowUp(e.target.value)}
            aria-label={`Follow-up date for ${entry.title}`}
            className="h-8 flex-1 text-xs"
          />
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => void save()} disabled={!dirty || update.isPending}>
            {update.isPending ? <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
            Save
          </Button>
          <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive" onClick={() => setConfirming(true)}>
            <Trash2 className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" /> Remove
          </Button>
        </div>
        <ConfirmDialog
          open={confirming}
          onOpenChange={setConfirming}
          title="Stop tracking this job?"
          description={<p><strong>{entry.title}</strong> at {entry.company_name} will be removed from your tracker. Applications already recorded on the job board are not affected.</p>}
          confirmLabel="Remove from tracker"
          destructive
          isPending={remove.isPending}
          onConfirm={async () => {
            await remove.mutateAsync(entry.id);
            setConfirming(false);
          }}
        />
      </CardContent>
    </Card>
  );
}

function SavedSearches({
  searches,
  isPending,
  isError,
  onRetry,
}: {
  searches: SavedSearchWithMatches[];
  isPending: boolean;
  isError: boolean;
  onRetry: () => void;
}) {
  const create = useCreateSavedSearch();
  const remove = useDeleteSavedSearch();
  const [name, setName] = React.useState("");
  const [q, setQ] = React.useState("");
  const [location, setLocation] = React.useState("");
  const [emailAlerts, setEmailAlerts] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  async function add(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await create.mutateAsync({
        name: name.trim(),
        q: q.trim() || undefined,
        location: location.trim() || undefined,
        email_alerts: emailAlerts,
      });
      setName("");
      setQ("");
      setLocation("");
      toast({ title: "Search saved", description: "New matching postings will appear here (and by email, if enabled)." });
    } catch (err) {
      setError(errorMessage(err, "Could not save that search."));
    }
  }

  return (
    <section aria-labelledby="alerts-heading" className="space-y-3">
      <h2 id="alerts-heading" className="flex items-center gap-2 text-lg font-semibold">
        <Bell className="h-5 w-5 text-muted-foreground" aria-hidden="true" />
        Saved searches &amp; alerts
      </h2>
      <Card>
        <CardContent className="pt-4">
          <form onSubmit={(e) => void add(e)} className="grid gap-3 md:grid-cols-4">
            <div className="space-y-1.5">
              <Label htmlFor="alert-name">Name</Label>
              <Input id="alert-name" value={name} onChange={(e) => setName(e.target.value)} required placeholder="SQL roles in Dhaka" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="alert-q">Keyword (optional)</Label>
              <Input id="alert-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. SQL" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="alert-location">Location (optional)</Label>
              <Input id="alert-location" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Dhaka" />
            </div>
            <div className="flex items-end gap-3">
              <label htmlFor="alert-email" className="flex items-center gap-2 text-sm">
                <Checkbox id="alert-email" checked={emailAlerts} onCheckedChange={(v) => setEmailAlerts(v === true)} />
                Email me on new matches
              </label>
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : <Plus className="mr-2 h-4 w-4" aria-hidden="true" />}
                Save search
              </Button>
            </div>
            {error ? <p className="text-sm text-destructive md:col-span-4" role="alert">{error}</p> : null}
          </form>
          <p className="pt-2 text-xs text-muted-foreground">
            You can also save the filters you are using on the job board with one click there.
          </p>
        </CardContent>
      </Card>

      {isPending ? (
        <LoadingRows count={2} />
      ) : isError ? (
        <ErrorState error={new Error("Saved searches could not be loaded.")} onRetry={onRetry} />
      ) : searches.length === 0 ? (
        <p className="text-sm text-muted-foreground">No saved searches yet.</p>
      ) : (
        <div className="grid gap-3">
          {searches.map((search) => (
            <Card key={search.id}>
              <CardContent className="space-y-2 p-4 text-sm">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-medium">{search.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {[search.q, search.location, search.category, search.job_role_title].filter(Boolean).join(" · ") || "All live postings"}
                      {" · "}
                      {search.matching_count} current match{search.matching_count === 1 ? "" : "es"}
                      {search.email_alerts ? " · email alerts on" : " · email alerts off"}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="text-destructive hover:text-destructive"
                    onClick={async () => {
                      try {
                        await remove.mutateAsync(search.id);
                      } catch (err) {
                        toast({ title: "Could not delete", description: errorMessage(err), variant: "destructive" });
                      }
                    }}
                    disabled={remove.isPending}
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    <span className="sr-only">Delete saved search {search.name}</span>
                  </Button>
                </div>
                {search.matches.length > 0 ? (
                  <ul className="space-y-1">
                    {search.matches.map((posting) => (
                      <li key={posting.id}>
                        <Link href={`/jobs/${posting.id}`} className="text-primary hover:underline">
                          {posting.title} — {posting.company_name}
                        </Link>
                        <span className="text-muted-foreground"> · {posting.location}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </section>
  );
}
