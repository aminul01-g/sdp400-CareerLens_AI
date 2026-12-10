"use client";

/**
 * The job board.
 *
 * Browsing is public — like Indeed and LinkedIn, a visitor can search before
 * creating an account — and personalised when signed in: every card then
 * carries the explainable match score against the posting's linked role,
 * plus saved/applied state. Saving, applying and tracking applications live
 * in the tabs beside Browse, in the "My Jobs" shape candidates already know.
 */

import * as React from "react";
import { Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Bell, Bookmark, Briefcase, ChevronLeft, ChevronRight, History, Search, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { JobPostingCard } from "@/features/jobs/JobPostingCard";
import { EMPLOYMENT_LABELS, WORKPLACE_LABELS } from "@/features/jobs/jobFormat";
import { useAuth } from "@/components/providers/AuthProvider";
import { jobsApi } from "@/lib/api/jobs";
import { useQuery } from "@tanstack/react-query";
import type { JobApplication } from "@/lib/api/types";
import {
  useMyApplications,
  usePostings,
  usePostingFacets,
  useRecentPostings,
  useSavedPostings,
  useWithdrawApplication,
} from "@/lib/hooks/use-postings";
import { useCreateSavedSearch } from "@/lib/hooks/use-tracker";
import { errorMessage } from "@/lib/api/client";
import { toast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 10;

const APPLICATION_STATUS_LABELS: Record<string, string> = {
  applied: "Applied",
  shortlisted: "Shortlisted",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
};

function SignInPrompt({ what }: { what: string }) {
  return (
    <EmptyState
      icon={<Briefcase className="h-8 w-8" aria-hidden="true" />}
      title={`Sign in to see ${what}`}
      description="Browsing is open to everyone. Create a free account to save jobs, track applications and see your match score on every posting."
      action={{ label: "Create an account", onClick: () => { window.location.href = "/register?from=/jobs"; } }}
      secondaryAction={{ label: "Sign in", href: "/login?from=/jobs" }}
    />
  );
}

function ApplicationRow({ application }: { application: JobApplication }) {
  const withdraw = useWithdrawApplication();
  const [confirming, setConfirming] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const withdrawn = application.status === "withdrawn";

  async function doWithdraw() {
    setError(null);
    try {
      await withdraw.mutateAsync(application.id);
      setConfirming(false);
      toast({ title: "Application withdrawn", description: "You can apply again any time before the deadline." });
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <li className="flex flex-wrap items-center gap-3 rounded-lg border p-4">
      <div className="min-w-0 flex-1">
        <Link href={`/jobs/${application.job_posting_id}`} className="font-medium hover:text-primary hover:underline">
          {application.posting_title}
        </Link>
        <p className="text-sm text-muted-foreground">
          {application.company_name} · {application.method === "external" ? "Applied on employer site" : "Applied here"}
          {application.created_at
            ? ` · ${new Date(application.created_at).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" })}`
            : ""}
        </p>
        {error ? <p className="pt-1 text-sm text-destructive" role="alert">{error}</p> : null}
      </div>
      <Badge variant={application.status === "offer" ? "default" : application.status === "rejected" || withdrawn ? "secondary" : "outline"}>
        {APPLICATION_STATUS_LABELS[application.status] ?? application.status}
      </Badge>
      {!withdrawn && application.status !== "rejected" ? (
        <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive" onClick={() => setConfirming(true)}>
          Withdraw
        </Button>
      ) : null}
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title="Withdraw this application?"
        description={
          <p>
            Your application to <strong>{application.posting_title}</strong> at {application.company_name} will be
            marked withdrawn. You can apply again before the deadline if you change your mind.
          </p>
        }
        confirmLabel="Withdraw application"
        isPending={withdraw.isPending}
        onConfirm={doWithdraw}
      />
    </li>
  );
}

function JobsBoardInner() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { isAuthenticated } = useAuth();

  const [query, setQuery] = React.useState(searchParams.get("q") ?? "");
  const [debounced, setDebounced] = React.useState(query);
  const [location, setLocation] = React.useState("all");
  const [category, setCategory] = React.useState(searchParams.get("category") ?? "all");
  const [employmentType, setEmploymentType] = React.useState("all");
  const [workplaceType, setWorkplaceType] = React.useState("all");
  const [minSalary, setMinSalary] = React.useState("");
  const [sort, setSort] = React.useState<"newest" | "deadline" | "salary_high" | "match">("newest");
  const [page, setPage] = React.useState(1);

  // Deep links: /jobs?role=3 from a recommendation, /jobs?q=python&category=…
  const roleParam = searchParams.get("role") ?? searchParams.get("job_role_id");
  const roleId = roleParam ? Number(roleParam) : undefined;
  const hasRoleFilter = roleId !== undefined && Number.isFinite(roleId);
  // Name the role in the active-filter banner below; the filter arrives via
  // the URL and there is no select control on this page to show it in.
  const linkedRole = useQuery({
    queryKey: ["jobs", "role-title", roleId ?? 0],
    queryFn: () => jobsApi.get(roleId as number),
    enabled: hasRoleFilter,
    staleTime: 5 * 60_000,
  });

  React.useEffect(() => {
    const timer = window.setTimeout(() => { setDebounced(query.trim()); setPage(1); }, 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  const facets = usePostingFacets();
  const postings = usePostings({
    q: debounced || undefined,
    location: location === "all" ? undefined : location,
    category: category === "all" ? undefined : category,
    employment_type: employmentType === "all" ? undefined : employmentType,
    workplace_type: workplaceType === "all" ? undefined : workplaceType,
    min_salary: minSalary ? Number(minSalary) : undefined,
    job_role_id: Number.isFinite(roleId) ? roleId : undefined,
    sort,
    page,
    page_size: PAGE_SIZE,
  });
  const createAlert = useCreateSavedSearch();

  async function saveCurrentSearchAsAlert() {
    const parts = [
      debounced || null,
      location !== "all" ? location : null,
      category !== "all" ? category : null,
      employmentType !== "all" ? employmentType : null,
      workplaceType !== "all" ? workplaceType : null,
      minSalary ? `min BDT ${minSalary}` : null,
      linkedRole.data?.title ?? null,
    ].filter(Boolean);
    try {
      await createAlert.mutateAsync({
        name: parts.length ? parts.join(" · ") : "All new jobs",
        q: debounced || undefined,
        location: location !== "all" ? location : undefined,
        category: category !== "all" ? category : undefined,
        employment_type: employmentType !== "all" ? employmentType : undefined,
        workplace_type: workplaceType !== "all" ? workplaceType : undefined,
        min_salary: minSalary ? Number(minSalary) : undefined,
        job_role_id: Number.isFinite(roleId) ? roleId : undefined,
        email_alerts: true,
      });
      toast({
        title: "Search saved",
        description: "New matching postings will appear in your tracker alerts, with an email when published.",
      });
    } catch (err) {
      toast({ title: "Could not save this search", description: errorMessage(err), variant: "destructive" });
    }
  }

  const saved = useSavedPostings(isAuthenticated);
  const applications = useMyApplications(isAuthenticated);
  const recent = useRecentPostings(isAuthenticated);

  const items = postings.data?.items ?? [];
  const total = postings.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  function resetFilters() {
    setQuery(""); setLocation("all"); setCategory("all");
    setEmploymentType("all"); setWorkplaceType("all"); setMinSalary(""); setPage(1);
    router.replace("/jobs");
  }

  return (
    <div className="container mx-auto space-y-6 px-4 py-8">
      <PageHeader
        title="Jobs"
        description="Live openings from employers, matched against your profile. Where a posting maps to a career role, your score is the engine's own — with the matched and missing skills shown, not a black box."
      />

      <Tabs defaultValue="browse">
        <TabsList aria-label="Job board sections">
          <TabsTrigger value="browse">Browse jobs</TabsTrigger>
          <TabsTrigger value="saved">
            <Bookmark className="mr-1.5 h-4 w-4" aria-hidden="true" /> Saved
          </TabsTrigger>
          <TabsTrigger value="applications">My applications</TabsTrigger>
        </TabsList>

        <TabsContent value="browse" className="space-y-6 pt-4">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <div className="space-y-2 xl:col-span-2">
              <Label htmlFor="job-search">Search jobs</Label>
              <div className="relative">
                <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" aria-hidden="true" />
                <Input
                  id="job-search" value={query} onChange={(e) => setQuery(e.target.value)}
                  placeholder="Job title, company, location or skill…" className="pl-8"
                />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="job-location">Location</Label>
              <Select value={location} onValueChange={(v) => { setLocation(v); setPage(1); }}>
                <SelectTrigger id="job-location"><SelectValue placeholder="Anywhere" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Anywhere</SelectItem>
                  {(facets.data?.locations ?? []).map((f) => (
                    <SelectItem key={f.value} value={f.value}>{f.value} ({f.count})</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="job-category">Category</Label>
              <Select value={category} onValueChange={(v) => { setCategory(v); setPage(1); }}>
                <SelectTrigger id="job-category"><SelectValue placeholder="All categories" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All categories</SelectItem>
                  {(facets.data?.categories ?? []).map((f) => (
                    <SelectItem key={f.value} value={f.value}>{f.value} ({f.count})</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="job-type">Employment type</Label>
              <Select value={employmentType} onValueChange={(v) => { setEmploymentType(v); setPage(1); }}>
                <SelectTrigger id="job-type"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All types</SelectItem>
                  {Object.entries(EMPLOYMENT_LABELS).map(([value, label]) => (
                    <SelectItem key={value} value={value}>{label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="job-workplace">Workplace</Label>
              <Select value={workplaceType} onValueChange={(v) => { setWorkplaceType(v); setPage(1); }}>
                <SelectTrigger id="job-workplace"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Any workplace</SelectItem>
                  {Object.entries(WORKPLACE_LABELS).map(([value, label]) => (
                    <SelectItem key={value} value={value}>{label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="job-salary">Minimum salary (BDT/month)</Label>
              <Input
                id="job-salary" type="number" min={0} inputMode="numeric" value={minSalary}
                onChange={(e) => { setMinSalary(e.target.value); setPage(1); }}
                placeholder="e.g. 80000"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="job-sort">Sort by</Label>
              <Select value={sort} onValueChange={(v) => { setSort(v as typeof sort); setPage(1); }}>
                <SelectTrigger id="job-sort"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="newest">Newest first</SelectItem>
                  <SelectItem value="deadline">Closing soonest</SelectItem>
                  <SelectItem value="salary_high">Highest salary</SelectItem>
                  <SelectItem value="match" disabled={!isAuthenticated}>Best match for me</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {isAuthenticated ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" onClick={() => void saveCurrentSearchAsAlert()} disabled={createAlert.isPending}>
                <Bell className="mr-2 h-4 w-4" aria-hidden="true" />
                {createAlert.isPending ? "Saving…" : "Save these filters as an alert"}
              </Button>
              <span className="text-xs text-muted-foreground">
                We email you when a matching job is published. Manage alerts in{" "}
                <Link href="/tracker" className="font-medium text-primary hover:underline">your tracker</Link>.
              </span>
            </div>
          ) : null}

          {sort === "match" && isAuthenticated ? (
            <p className="text-sm text-muted-foreground">
              Sorted by your match score. Postings without a linked career role have no
              score and sit at the end — we would rather show nothing than invent a percentage.
            </p>
          ) : null}

          {isAuthenticated && (recent.data?.length ?? 0) > 0 ? (
            <section aria-labelledby="recent-heading" className="space-y-3">
              <h2 id="recent-heading" className="flex items-center gap-2 font-semibold">
                <History className="h-4 w-4" aria-hidden="true" /> Recently viewed
              </h2>
              <div className="grid gap-3 lg:grid-cols-2">
                {recent.data!.map((posting) => (
                  <JobPostingCard key={posting.id} posting={posting} />
                ))}
              </div>
            </section>
          ) : null}

          {hasRoleFilter ? (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-primary/5 px-4 py-3" role="status">
              <p className="text-sm">
                Showing live openings for{" "}
                <strong>{linkedRole.data?.title ?? "the selected role"}</strong>
                {linkedRole.data?.family ? <span className="text-muted-foreground"> · {linkedRole.data.family}</span> : null}
              </p>
              <Button
                size="sm"
                variant="outline"
                className="ml-auto"
                onClick={() => { router.replace("/jobs"); setPage(1); }}
              >
                <X className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
                Clear role filter
              </Button>
            </div>
          ) : null}

          <section aria-labelledby="results-heading" className="space-y-3">
            <h2 id="results-heading" className="sr-only">Job results</h2>
            {postings.isPending ? (
              <LoadingRows count={4} />
            ) : postings.isError ? (
              <ErrorState error={postings.error} onRetry={() => void postings.refetch()} />
            ) : items.length === 0 ? (
              <EmptyState
                icon={<Search className="h-8 w-8" aria-hidden="true" />}
                title="No jobs match those filters"
                description="Try removing a filter or broadening the search. New postings appear as administrators publish them."
                action={{ label: "Clear all filters", onClick: resetFilters }}
              />
            ) : (
              <>
                <p className="text-sm text-muted-foreground" aria-live="polite">
                  {total} job{total === 1 ? "" : "s"} found
                </p>
                <div className="grid gap-3">
                  {items.map((posting) => (
                    <JobPostingCard key={posting.id} posting={posting} />
                  ))}
                </div>
                {totalPages > 1 ? (
                  <nav className="flex items-center justify-between pt-2" aria-label="Job results pages">
                    <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}>
                      <ChevronLeft className="mr-1 h-4 w-4" aria-hidden="true" /> Previous
                    </Button>
                    <span className="text-sm text-muted-foreground">Page {page} of {totalPages}</span>
                    <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setPage((p) => Math.min(totalPages, p + 1))}>
                      Next <ChevronRight className="ml-1 h-4 w-4" aria-hidden="true" />
                    </Button>
                  </nav>
                ) : null}
              </>
            )}
          </section>
        </TabsContent>

        <TabsContent value="saved" className="pt-4">
          {!isAuthenticated ? (
            <SignInPrompt what="your saved jobs" />
          ) : saved.isPending ? (
            <LoadingRows count={3} />
          ) : saved.isError ? (
            <ErrorState error={saved.error} onRetry={() => void saved.refetch()} />
          ) : (saved.data?.items.length ?? 0) === 0 ? (
            <EmptyState
              icon={<Bookmark className="h-8 w-8" aria-hidden="true" />}
              title="No saved jobs yet"
              description="Tap the bookmark on any job to keep it here — deadlines and all — instead of losing it in a tab."
            />
          ) : (
            <div className="grid gap-3">
              {saved.data!.items.map((posting) => (
                <JobPostingCard key={posting.id} posting={posting} />
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="applications" className="pt-4">
          {!isAuthenticated ? (
            <SignInPrompt what="your applications" />
          ) : applications.isPending ? (
            <LoadingRows count={3} />
          ) : applications.isError ? (
            <ErrorState error={applications.error} onRetry={() => void applications.refetch()} />
          ) : (applications.data?.items.length ?? 0) === 0 ? (
            <EmptyState
              icon={<Briefcase className="h-8 w-8" aria-hidden="true" />}
              title="No applications yet"
              description="When you apply — here or on an employer's site through CareerLens — it will be tracked here with its status."
            />
          ) : (
            <ul className={cn("grid gap-3")}>
              {applications.data!.items.map((application) => (
                <ApplicationRow key={application.id} application={application} />
              ))}
            </ul>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function JobsBoardPage() {
  return (
    <Suspense fallback={<div className="container mx-auto px-4 py-8"><LoadingRows count={4} /></div>}>
      <JobsBoardInner />
    </Suspense>
  );
}
