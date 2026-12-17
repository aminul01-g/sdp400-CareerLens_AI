"use client";

/**
 * One employer posting: review status, close/delete actions, the applicant
 * pipeline for this role, and the edit form (which resubmits for review).
 */
import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingCards, LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { useAuth } from "@/components/providers/AuthProvider";
import { JobPostingForm } from "@/features/admin/JobPostingForm";
import { PostingStatusBadge } from "@/features/jobs/PostingStatusBadge";
import { errorMessage } from "@/lib/api/client";
import type { ApplicationStatus, JobApplication } from "@/lib/api/types";
import {
  useCloseEmployerPosting,
  useDeleteEmployerPosting,
  useEmployerPosting,
  useEmployerPostingApplications,
  useSetEmployerApplicationStatus,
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

function ApplicantStatusSelect({ application }: { application: JobApplication }) {
  const setStatus = useSetEmployerApplicationStatus();
  async function change(status: string) {
    try {
      await setStatus.mutateAsync({ applicationId: application.id, status });
      toast({ title: "Application updated", description: `${application.applicant_name} is now “${status}”.` });
    } catch (err) {
      toast({ title: "Could not update", description: errorMessage(err), variant: "destructive" });
    }
  }
  return (
    <Select value={application.status} onValueChange={(value) => void change(value)} disabled={setStatus.isPending}>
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

export default function EmployerPostingDetailPage() {
  const params = useParams<{ id: string }>();
  const postingId = Number(params?.id);
  const { user, isLoading: authLoading } = useAuth();
  const isEmployer = user?.role === "employer";
  const posting = useEmployerPosting(isEmployer && Number.isFinite(postingId) ? postingId : null);
  const applications = useEmployerPostingApplications(
    isEmployer && Number.isFinite(postingId) ? postingId : null,
  );
  const close = useCloseEmployerPosting();
  const remove = useDeleteEmployerPosting();
  const [confirmDelete, setConfirmDelete] = React.useState(false);
  const [deleteError, setDeleteError] = React.useState<string | null>(null);

  if (authLoading) return <LoadingRows count={3} />;

  if (!isEmployer) {
    return (
      <div className="space-y-4">
        <PageHeader title="Employer posting" />
        <Alert>
          <AlertDescription>Only employer accounts can manage their own postings.</AlertDescription>
        </Alert>
        <Button asChild variant="outline"><Link href="/dashboard">Back to dashboard</Link></Button>
      </div>
    );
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
        <ErrorState
          error={posting.error ?? new Error("That posting does not exist.")}
          onRetry={() => void posting.refetch()}
        />
      </div>
    );
  }

  const data = posting.data;
  const apps = applications.data?.items ?? [];

  async function doClose() {
    try {
      await close.mutateAsync(data.id);
      toast({ title: "Posting closed", description: "It no longer accepts applications." });
    } catch (err) {
      toast({ title: "Could not close the posting", description: errorMessage(err), variant: "destructive" });
    }
  }

  async function doDelete() {
    setDeleteError(null);
    try {
      await remove.mutateAsync(data.id);
      toast({ title: "Posting deleted" });
      window.location.assign("/employer");
    } catch (err) {
      setDeleteError(errorMessage(err, "This posting could not be deleted."));
    }
  }

  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href="/employer"><ArrowLeft className="mr-2 h-4 w-4" aria-hidden="true" /> My postings</Link>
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
            This posting is awaiting administrator review. You can still edit it, but edits reset the review.
          </AlertDescription>
        </Alert>
      ) : data.status === "draft" ? (
        <Alert>
          <AlertDescription>
            This posting is a draft and is hidden from the board. Edit and resubmit it for review.
          </AlertDescription>
        </Alert>
      ) : data.status === "closed" ? (
        <Alert>
          <AlertDescription>
            {data.published_at
              ? "This posting is closed. It remains visible for reference but no longer accepts applications."
              : "This posting was closed before it was published, so it is not shown on the board. Edit and save it to resubmit for review."}
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="flex flex-wrap items-center gap-2 rounded-lg border p-3">
        <span className="text-sm font-medium">Actions:</span>
        {data.status !== "closed" && data.status !== "archived" ? (
          <Button size="sm" variant="outline" disabled={close.isPending} onClick={() => void doClose()}>
            Close posting
          </Button>
        ) : null}
        <Button
          size="sm"
          variant="ghost"
          className="text-destructive hover:text-destructive"
          onClick={() => { setDeleteError(null); setConfirmDelete(true); }}
        >
          Delete posting
        </Button>
        <span className="ml-auto text-sm text-muted-foreground">
          {applications.data?.total ?? 0} application(s)
        </span>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Applications ({apps.length})</CardTitle>
          <CardDescription>Move candidates through your hiring pipeline. Status changes are visible to them immediately.</CardDescription>
        </CardHeader>
        <CardContent>
          {applications.isPending ? (
            <LoadingCards count={2} />
          ) : applications.isError ? (
            <ErrorState error={applications.error} onRetry={() => void applications.refetch()} />
          ) : apps.length === 0 ? (
            <EmptyState
              title="No applications yet"
              description="Internal applications and externally recorded ones will appear here once candidates apply."
            />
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
                        {application.created_at
                          ? new Date(application.created_at).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" })
                          : "—"}
                      </TableCell>
                      <TableCell className="text-right">
                        <ApplicantStatusSelect application={application} />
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
          <CardDescription>Saving changes resubmits the posting for administrator review before it is visible again.</CardDescription>
        </CardHeader>
        <CardContent>
          <JobPostingForm key={data.id} initial={data} variant="employer" onSaved={() => undefined} />
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title="Delete this posting?"
        description={
          <div className="space-y-2">
            <p><strong>{data.title}</strong> at {data.company_name} will be removed permanently. Postings with applications cannot be deleted — close them instead.</p>
            {deleteError ? <p className="text-destructive" role="alert">{deleteError}</p> : null}
          </div>
        }
        confirmLabel="Delete posting"
        isPending={remove.isPending}
        onConfirm={doDelete}
      />
    </div>
  );
}
