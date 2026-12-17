"use client";

/**
 * One posting, administered: edit the copy, drive the lifecycle
 * (publish / unpublish / close / archive), watch the engagement, and work
 * the application pipeline — shortlist, interview, offer — without
 * leaving the panel.
 */

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Bookmark, ExternalLink, Eye } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingCards, LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { JobPostingForm } from "@/features/admin/JobPostingForm";
import { PostingStatusBadge } from "@/features/jobs/PostingStatusBadge";
import { errorMessage } from "@/lib/api/client";
import type { ApplicationStatus, JobApplication } from "@/lib/api/types";
import {
  useAdminPosting,
  useAdminPostingApplications,
  usePostingTransition,
  useSetApplicationStatus,
} from "@/lib/hooks/use-postings";
import { toast } from "@/hooks/use-toast";

const PIPELINE: { value: ApplicationStatus; label: string }[] = [
  { value: "applied", label: "Applied" },
  { value: "shortlisted", label: "Shortlisted" },
  { value: "interview", label: "Interview" },
  { value: "offer", label: "Offer" },
  { value: "rejected", label: "Rejected" },
  { value: "withdrawn", label: "Withdrawn" },
];

function ApplicationStatusSelect({ application }: { application: JobApplication }) {
  const setStatus = useSetApplicationStatus();
  async function change(status: string) {
    try {
      await setStatus.mutateAsync({ applicationId: application.id, status });
      toast({ title: "Application updated", description: `${application.applicant_name} is now “${status}”.` });
    } catch (err) {
      toast({ title: "Could not update", description: errorMessage(err), variant: "destructive" });
    }
  }
  return (
    <Select value={application.status} onValueChange={(v) => void change(v)} disabled={setStatus.isPending}>
      <SelectTrigger className="w-36" aria-label={`Status for ${application.applicant_name}`}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {PIPELINE.map((step) => (
          <SelectItem key={step.value} value={step.value}>{step.label}</SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export default function AdminPostingDetailPage() {
  const params = useParams<{ id: string }>();
  const postingId = Number(params?.id);
  const posting = useAdminPosting(Number.isFinite(postingId) ? postingId : null);
  const applications = useAdminPostingApplications(Number.isFinite(postingId) ? postingId : null);
  const transition = usePostingTransition();

  async function act(action: "publish" | "unpublish" | "close" | "archive") {
    try {
      await transition.mutateAsync({ id: postingId, action });
      toast({ title: `Posting ${action === "publish" ? "published" : action}` });
    } catch (err) {
      toast({ title: "Could not update the posting", description: errorMessage(err), variant: "destructive" });
    }
  }

  if (posting.isPending) {
    return (
      <div className="space-y-6">
        <PageHeader title="Posting" description="Loading…" />
        <LoadingRows count={4} />
      </div>
    );
  }
  if (posting.isError || !posting.data) {
    return (
      <div className="space-y-4">
        <PageHeader title="Posting" />
        <ErrorState error={posting.error ?? new Error("That posting does not exist.")} onRetry={() => void posting.refetch()} />
      </div>
    );
  }

  const data = posting.data;
  const apps = applications.data?.items ?? [];

  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href="/admin/postings"><ArrowLeft className="mr-2 h-4 w-4" aria-hidden="true" /> All postings</Link>
      </Button>

      <PageHeader
        title={data.title}
        description={`${data.company_name} · ${data.location}`}
        actions={
          <>
            <PostingStatusBadge posting={data} />
            {data.status === "published" ? (
              <Button asChild size="sm" variant="outline">
                <Link href={`/jobs/${data.id}`} target="_blank" rel="noreferrer">
                  View on board <ExternalLink className="ml-2 h-4 w-4" aria-hidden="true" />
                </Link>
              </Button>
            ) : null}
          </>
        }
      />

      {data.status === "pending_review" ? (
        <Alert>
          <AlertDescription>
            This posting was submitted by an employer and is awaiting review. Check the copy, salary, deadline and application destination before publishing.
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="flex flex-wrap items-center gap-2 rounded-lg border p-3">
        <span className="text-sm font-medium">Lifecycle:</span>
        {data.status !== "published" ? (
          <Button size="sm" disabled={transition.isPending} onClick={() => void act("publish")}>Publish posting</Button>
        ) : (
          <>
            <Button size="sm" variant="outline" disabled={transition.isPending} onClick={() => void act("unpublish")}>Unpublish (to draft)</Button>
            <Button size="sm" variant="outline" disabled={transition.isPending} onClick={() => void act("close")}>Close applications</Button>
          </>
        )}
        {data.status !== "archived" ? (
          <Button size="sm" variant="ghost" disabled={transition.isPending} onClick={() => void act("archive")}>Archive</Button>
        ) : null}
        <span className="ml-auto flex items-center gap-4 text-sm text-muted-foreground">
          <span className="inline-flex items-center gap-1"><Eye className="h-4 w-4" aria-hidden="true" />{applications.data?.total ?? 0} applications</span>
          <span className="inline-flex items-center gap-1"><Bookmark className="h-4 w-4" aria-hidden="true" />{data.is_saved ? "saved by you" : "—"}</span>
        </span>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Applications ({apps.length})</CardTitle>
          <CardDescription>Work each candidate along the pipeline. Status changes are visible to the candidate immediately.</CardDescription>
        </CardHeader>
        <CardContent>
          {applications.isPending ? (
            <LoadingCards count={2} />
          ) : applications.isError ? (
            <ErrorState error={applications.error} onRetry={() => void applications.refetch()} />
          ) : apps.length === 0 ? (
            <EmptyState title="No applications yet" description="Applications — internal ones sent here and external ones recorded on the way out — will appear here." />
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <caption className="sr-only">Applications for {data.title}</caption>
                <TableHeader>
                  <TableRow>
                    <TableHead>Candidate</TableHead>
                    <TableHead>How</TableHead>
                    <TableHead>Note</TableHead>
                    <TableHead>Applied</TableHead>
                    <TableHead className="text-right">Pipeline status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {apps.map((application) => (
                    <TableRow key={application.id}>
                      <TableCell>
                        <span className="font-medium">{application.applicant_name}</span>
                        <span className="block text-xs text-muted-foreground">{application.applicant_email}</span>
                      </TableCell>
                      <TableCell>
                        <Badge variant={application.method === "external" ? "secondary" : "outline"}>
                          {application.method === "external" ? "Employer site" : "In CareerLens"}
                        </Badge>
                      </TableCell>
                      <TableCell className="max-w-xs">
                        <span className="line-clamp-2 text-sm text-muted-foreground">{application.cover_message ?? "—"}</span>
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-sm">
                        {application.created_at ? new Date(application.created_at).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" }) : "—"}
                      </TableCell>
                      <TableCell className="text-right">
                        <ApplicationStatusSelect application={application} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Edit posting</CardTitle>
          <CardDescription>Changes apply to the live board immediately when the posting is published.</CardDescription>
        </CardHeader>
        <CardContent>
          <JobPostingForm key={data.id} initial={data} onSaved={() => undefined} />
        </CardContent>
      </Card>
    </div>
  );
}
