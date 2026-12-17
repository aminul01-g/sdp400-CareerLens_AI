"use client";

/**
 * Employer portal: an organisation's own postings, any status, with the
 * engagement counts and review state. New postings and edits are submitted
 * for administrator review before they appear on the public board.
 */
import * as React from "react";
import Link from "next/link";
import { Briefcase, Plus } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { useAuth } from "@/components/providers/AuthProvider";
import { PostingStatusBadge } from "@/features/jobs/PostingStatusBadge";
import { formatSalary } from "@/features/jobs/jobFormat";
import { errorMessage } from "@/lib/api/client";
import type { JobPostingAdminSummary } from "@/lib/api/types";
import {
  useCloseEmployerPosting,
  useDeleteEmployerPosting,
  useEmployerPostings,
} from "@/lib/hooks/use-postings";
import { toast } from "@/hooks/use-toast";

export default function EmployerHomePage() {
  const { user, isLoading: authLoading } = useAuth();
  const isEmployer = user?.role === "employer";
  const postings = useEmployerPostings();
  const close = useCloseEmployerPosting();
  const remove = useDeleteEmployerPosting();
  const [toDelete, setToDelete] = React.useState<JobPostingAdminSummary | null>(null);
  const [deleteError, setDeleteError] = React.useState<string | null>(null);

  if (authLoading) return <LoadingRows count={3} />;

  if (!isEmployer) {
    return (
      <div className="space-y-4">
        <PageHeader title="Employer portal" />
        <Alert>
          <AlertDescription>
            This area is for employer accounts. Sign in with an employer account or{" "}
            <Link href="/register?type=employer" className="font-medium underline">create one</Link> to submit job postings.
          </AlertDescription>
        </Alert>
        <Button asChild variant="outline"><Link href="/dashboard">Back to dashboard</Link></Button>
      </div>
    );
  }

  async function doClose(id: number) {
    try {
      await close.mutateAsync(id);
      toast({ title: "Posting closed", description: "It no longer accepts applications." });
    } catch (err) {
      toast({ title: "Could not close the posting", description: errorMessage(err), variant: "destructive" });
    }
  }

  async function doDelete() {
    if (!toDelete) return;
    setDeleteError(null);
    try {
      await remove.mutateAsync(toDelete.id);
      setToDelete(null);
      toast({ title: "Posting deleted" });
    } catch (err) {
      setDeleteError(errorMessage(err, "This posting could not be deleted."));
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="My job postings"
        description="Submit roles for administrator review, track their status, and manage the applicants who apply through CareerLens."
        actions={
          <Button asChild>
            <Link href="/employer/new"><Plus className="mr-2 h-4 w-4" aria-hidden="true" />New posting</Link>
          </Button>
        }
      />

      <Alert>
        <AlertDescription>
          New and edited postings are reviewed by an administrator before they go live. Published postings show their own engagement counts and applications here.
        </AlertDescription>
      </Alert>

      {postings.isPending ? (
        <LoadingRows count={4} />
      ) : postings.isError ? (
        <ErrorState error={postings.error} onRetry={() => void postings.refetch()} />
      ) : (postings.data?.items ?? []).length === 0 ? (
        <EmptyState
          icon={<Briefcase className="h-8 w-8" aria-hidden="true" />}
          title="No postings yet"
          description="Create your first role and submit it for review."
          action={{ label: "New posting", onClick: () => { window.location.assign("/employer/new"); } }}
        />
      ) : (
        <div className="grid gap-3">
          {postings.data!.items.map((posting) => {
            const salary = formatSalary(posting);
            return (
              <Card key={posting.id}>
                <CardContent className="flex flex-wrap items-start justify-between gap-4 p-4">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link href={`/employer/postings/${posting.id}`} className="font-semibold text-primary hover:underline">
                        {posting.title}
                      </Link>
                      <PostingStatusBadge posting={posting} />
                    </div>
                    <p className="text-sm text-muted-foreground">
                      {posting.company_name} · {posting.location}
                      {salary ? ` · ${salary}` : " · Salary undisclosed"}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {posting.applications_count} application{posting.applications_count === 1 ? "" : "s"} ·{" "}
                      {posting.views_count} view{posting.views_count === 1 ? "" : "s"} ·{" "}
                      {posting.saves_count} save{posting.saves_count === 1 ? "" : "s"}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button asChild size="sm" variant="outline">
                      <Link href={`/employer/postings/${posting.id}`}>Open</Link>
                    </Button>
                    {posting.status !== "closed" && posting.status !== "archived" ? (
                      <Button size="sm" variant="outline" disabled={close.isPending} onClick={() => void doClose(posting.id)}>
                        Close
                      </Button>
                    ) : null}
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-destructive hover:text-destructive"
                      onClick={() => { setDeleteError(null); setToDelete(posting); }}
                    >
                      Delete
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <p className="text-sm text-muted-foreground">{postings.data?.total ?? 0} posting(s) total.</p>

      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => { if (!open) setToDelete(null); }}
        title="Delete this posting?"
        description={
          <div className="space-y-2">
            <p>
              <strong>{toDelete?.title}</strong> at {toDelete?.company_name} will be removed permanently.
              Postings with applications cannot be deleted — close them instead.
            </p>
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
