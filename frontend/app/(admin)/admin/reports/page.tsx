"use client";

/**
 * Posting reports queue.
 *
 * Candidates can flag a posting as a scam, misleading, discriminatory, expired
 * or other. Each report is a row here with the reporter's own words and a
 * disposition (open → reviewing → resolved/dismissed) plus an optional note.
 * The queue never auto-removes a posting: moderation is an explicit human act.
 */
import * as React from "react";
import Link from "next/link";
import { ExternalLink, Flag, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { errorMessage } from "@/lib/api/client";
import type { PostingReport, ReportStatus } from "@/lib/api/types";
import { useAdminReports, useUpdatePostingReport } from "@/lib/hooks/use-postings";
import { toast } from "@/hooks/use-toast";

const REASON_LABELS: Record<string, string> = {
  scam: "Scam or fee request",
  misleading: "Misleading",
  discriminatory: "Discriminatory",
  expired: "Expired",
  other: "Other",
};

const STATUS_LABELS: Record<ReportStatus, string> = {
  open: "Open",
  reviewing: "Reviewing",
  resolved: "Resolved",
  dismissed: "Dismissed",
};

function ReportCard({ report }: { report: PostingReport }) {
  const update = useUpdatePostingReport();
  const [status, setStatus] = React.useState<ReportStatus>(report.status);
  const [note, setNote] = React.useState(report.resolution_note ?? "");

  React.useEffect(() => {
    setStatus(report.status);
    setNote(report.resolution_note ?? "");
  }, [report.id, report.status, report.resolution_note]);

  const dirty = status !== report.status || note.trim() !== (report.resolution_note ?? "");

  async function save() {
    try {
      await update.mutateAsync({
        reportId: report.id,
        status,
        resolution_note: note.trim() || null,
      });
      toast({ title: "Report updated", description: `Marked as ${STATUS_LABELS[status].toLowerCase()}.` });
    } catch (err) {
      toast({ title: "Could not update the report", description: errorMessage(err), variant: "destructive" });
    }
  }

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <CardTitle className="text-base">
              <Link href={`/admin/postings/${report.job_posting_id}`} className="text-primary hover:underline">
                {report.posting_title || `Posting #${report.job_posting_id}`}
              </Link>
              <span className="font-normal text-muted-foreground"> · {report.company_name}</span>
            </CardTitle>
            <CardDescription>
              Reported by {report.reporter_name || "candidate"} ({report.reporter_email || "unknown"})
              {report.created_at
                ? ` on ${new Date(report.created_at).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" })}`
                : ""}
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline">{REASON_LABELS[report.reason] ?? report.reason}</Badge>
            <Badge variant={report.status === "open" ? "destructive" : "secondary"}>
              {STATUS_LABELS[report.status]}
            </Badge>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {report.details ? (
          <p className="whitespace-pre-wrap rounded-md border bg-muted/40 p-3 text-sm">{report.details}</p>
        ) : (
          <p className="text-sm text-muted-foreground">No extra details were provided.</p>
        )}

        <div className="flex flex-wrap gap-2">
          <Button asChild size="sm" variant="outline">
            <Link href={`/admin/postings/${report.job_posting_id}`}>
              Review posting <ExternalLink className="ml-2 h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </Button>
          <Button asChild size="sm" variant="ghost">
            <Link href={`/jobs/${report.job_posting_id}`} target="_blank" rel="noreferrer">
              View public page <ExternalLink className="ml-2 h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </Button>
        </div>

        <div className="grid gap-3 border-t pt-3 md:grid-cols-[200px_1fr_auto] md:items-end">
          <div className="space-y-1.5">
            <Label htmlFor={`report-status-${report.id}`}>Disposition</Label>
            <Select value={status} onValueChange={(value) => setStatus(value as ReportStatus)}>
              <SelectTrigger id={`report-status-${report.id}`}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(Object.keys(STATUS_LABELS) as ReportStatus[]).map((value) => (
                  <SelectItem key={value} value={value}>{STATUS_LABELS[value]}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`report-note-${report.id}`}>Resolution note (optional)</Label>
            <Textarea
              id={`report-note-${report.id}`}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              rows={2}
              maxLength={2000}
              placeholder="What was checked and what action was taken…"
            />
          </div>
          <Button onClick={() => void save()} disabled={!dirty || update.isPending}>
            {update.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            Save disposition
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

export default function AdminReportsPage() {
  const [status, setStatus] = React.useState<string>("all");
  const reports = useAdminReports({
    status: status === "all" ? undefined : (status as ReportStatus),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Posting reports"
        description="Candidate flags on job postings. Triage each report, then resolve or dismiss it with a note for the audit log."
      />

      <div className="max-w-xs space-y-1.5">
        <Label htmlFor="report-filter">Filter by status</Label>
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger id="report-filter"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            {(Object.keys(STATUS_LABELS) as ReportStatus[]).map((value) => (
              <SelectItem key={value} value={value}>{STATUS_LABELS[value]}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {reports.isPending ? (
        <LoadingRows count={3} />
      ) : reports.isError ? (
        <ErrorState error={reports.error} onRetry={() => void reports.refetch()} />
      ) : (reports.data?.items ?? []).length === 0 ? (
        <EmptyState
          icon={<Flag className="h-8 w-8" aria-hidden="true" />}
          title="No reports here"
          description="When a candidate reports a posting, it appears in this queue for moderation."
        />
      ) : (
        <div className="grid gap-4">
          {reports.data!.items.map((report) => (
            <ReportCard key={report.id} report={report} />
          ))}
        </div>
      )}

      <p className="text-sm text-muted-foreground">{reports.data?.total ?? 0} report(s) total.</p>
    </div>
  );
}
