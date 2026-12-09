"use client";

/**
 * Posting management: every vacancy in every state, with the engagement
 * numbers a board owner actually needs (views, saves, applications), and
 * lifecycle actions that match the backend's transition endpoints.
 * Deleting is guarded by the server — a posting with applications gets a
 * 409 with the "archive instead" guidance, surfaced here verbatim.
 */

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Bookmark, Briefcase, Eye, Plus, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { CompanyAvatar } from "@/features/jobs/JobPostingCard";
import { formatSalary } from "@/features/jobs/jobFormat";
import { errorMessage } from "@/lib/api/client";
import type { JobPostingAdminSummary, PostingStatus } from "@/lib/api/types";
import { useAdminPostings, useDeletePosting, usePostingTransition } from "@/lib/hooks/use-postings";
import { toast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";

const STATUS_META: Record<PostingStatus, { label: string; className?: string }> = {
  draft: { label: "Draft" },
  published: { label: "Published" },
  closed: { label: "Closed" },
  archived: { label: "Archived" },
};

export function PostingStatusBadge({ posting }: { posting: Pick<JobPostingAdminSummary, "status" | "is_expired"> }) {
  if (posting.status === "published" && posting.is_expired) {
    return <Badge variant="destructive">Expired</Badge>;
  }
  const meta = STATUS_META[posting.status];
  return (
    <Badge
      variant={posting.status === "published" ? "default" : "secondary"}
      className={cn(posting.status === "draft" && "border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-400")}
    >
      {meta.label}
    </Badge>
  );
}

export default function AdminPostingsPage() {
  const router = useRouter();
  const [query, setQuery] = React.useState("");
  const [debounced, setDebounced] = React.useState("");
  const [status, setStatus] = React.useState<string>("all");
  const [toDelete, setToDelete] = React.useState<JobPostingAdminSummary | null>(null);
  const [deleteError, setDeleteError] = React.useState<string | null>(null);

  const transition = usePostingTransition();
  const remove = useDeletePosting();

  React.useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [query]);

  const postings = useAdminPostings({
    q: debounced || undefined,
    status: status === "all" ? undefined : (status as PostingStatus),
  });

  async function act(id: number, action: "publish" | "unpublish" | "close" | "archive") {
    try {
      await transition.mutateAsync({ id, action });
      toast({ title: `Posting ${action === "publish" ? "published" : action}`, description: "The board now reflects the new state." });
    } catch (err) {
      toast({ title: "Could not update the posting", description: errorMessage(err), variant: "destructive" });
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

  if (postings.isPending) {
    return (
      <div className="space-y-6">
        <PageHeader title="Job postings" description="Loading…" />
        <LoadingRows count={5} />
      </div>
    );
  }
  if (postings.isError) {
    return (
      <div className="space-y-4">
        <PageHeader title="Job postings" />
        <ErrorState error={postings.error} onRetry={() => void postings.refetch()} />
      </div>
    );
  }

  const items = postings.data?.items ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job postings"
        description="Real vacancies candidates apply to. Postings are born as drafts; publish when the copy, salary and application link are right."
        actions={
          <Button asChild>
            <Link href="/admin/postings/new"><Plus className="mr-2 h-4 w-4" aria-hidden="true" />New posting</Link>
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="space-y-2">
          <Label htmlFor="posting-search" className="sr-only">Search postings</Label>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" aria-hidden="true" />
            <Input id="posting-search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search title, company or location" className="pl-8" />
          </div>
        </div>
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger aria-label="Filter by posting status"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="published">Published</SelectItem>
            <SelectItem value="draft">Draft</SelectItem>
            <SelectItem value="closed">Closed</SelectItem>
            <SelectItem value="archived">Archived</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {items.length === 0 ? (
        <EmptyState
          icon={<Briefcase className="h-8 w-8" aria-hidden="true" />}
          title="No postings match"
          description="Create the first vacancy, or clear the search to see everything on the board."
          action={{ label: "New posting", onClick: () => router.push("/admin/postings/new") }}
        />
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <Table>
                <caption className="sr-only">Job postings with engagement</caption>
                <TableHeader>
                  <TableRow>
                    <TableHead>Posting</TableHead>
                    <TableHead>Destination</TableHead>
                    <TableHead className="text-right">Views</TableHead>
                    <TableHead className="text-right">Saves</TableHead>
                    <TableHead className="text-right">Applications</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((posting) => {
                    const salary = formatSalary(posting);
                    return (
                      <TableRow key={posting.id}>
                        <TableCell>
                          <div className="flex items-center gap-3">
                            <CompanyAvatar name={posting.company_name} logoUrl={posting.company_logo_url} size="sm" />
                            <div className="min-w-0">
                              <Link href={`/admin/postings/${posting.id}`} className="font-medium text-primary hover:underline">
                                {posting.title}
                              </Link>
                              <p className="text-xs text-muted-foreground">{posting.company_name}</p>
                            </div>
                          </div>
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-sm">
                          {posting.location}
                          <span className="block text-xs text-muted-foreground">
                            {salary ?? "Salary undisclosed"}
                            {posting.application_deadline ? ` · by ${posting.application_deadline}` : " · open until filled"}
                          </span>
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          <span className="inline-flex items-center gap-1"><Eye className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />{posting.views_count}</span>
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          <span className="inline-flex items-center gap-1"><Bookmark className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />{posting.saves_count}</span>
                        </TableCell>
                        <TableCell className="text-right tabular-nums font-medium">{posting.applications_count}</TableCell>
                        <TableCell><PostingStatusBadge posting={posting} /></TableCell>
                        <TableCell>
                          <div className="flex flex-wrap justify-end gap-1">
                            {posting.status !== "published" ? (
                              <Button size="sm" variant="outline" disabled={transition.isPending} onClick={() => void act(posting.id, "publish")}>Publish</Button>
                            ) : (
                              <Button size="sm" variant="outline" disabled={transition.isPending} onClick={() => void act(posting.id, "unpublish")}>Unpublish</Button>
                            )}
                            {posting.status === "published" ? (
                              <Button size="sm" variant="outline" disabled={transition.isPending} onClick={() => void act(posting.id, "close")}>Close</Button>
                            ) : null}
                            {posting.status !== "archived" ? (
                              <Button size="sm" variant="ghost" disabled={transition.isPending} onClick={() => void act(posting.id, "archive")}>Archive</Button>
                            ) : null}
                            <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive" onClick={() => { setDeleteError(null); setToDelete(posting); }}>
                              Delete
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      )}

      <p className="text-sm text-muted-foreground">{postings.data?.total ?? 0} posting(s) total.</p>

      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => { if (!open) setToDelete(null); }}
        title="Delete this posting?"
        description={
          <div className="space-y-2">
            <p>
              <strong>{toDelete?.title}</strong> at {toDelete?.company_name} will be removed permanently,
              together with its saves and view history.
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
