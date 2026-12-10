"use client";

/**
 * One posting, in full: what the job is, what it pays, when it closes, how
 * you apply — and, when signed in and the posting maps to a career role,
 * exactly why your match score is what it is, with a straight line to the
 * skill-gap report that closes the distance.
 *
 * Applying externally always passes through a "you are leaving CareerLens"
 * confirmation, records the application first (so it is tracked here even
 * though the form lives on the employer's site), and only then opens the
 * employer's URL in a new tab with `noopener`.
 */

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft, Bookmark, Building2, CalendarClock, CheckCircle2, Clock,
  Download, ExternalLink, FileText, Globe, ListChecks, Loader2, MapPin, Send,
} from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingCards } from "@/components/shared/Loading";
import { CompanyAvatar, JobPostingCard, MatchBadge, SaveJobButton } from "@/features/jobs/JobPostingCard";
import {
  EMPLOYMENT_LABELS, WORKPLACE_LABELS, deadlineInfo, formatSalary, postedLabel,
} from "@/features/jobs/jobFormat";
import { useAuth } from "@/components/providers/AuthProvider";
import { errorMessage } from "@/lib/api/client";
import {
  useApplyToPosting, useGenerateResumePack, useJobPosting, useRecordPostingView,
  useSimilarPostings, useTrackPosting,
} from "@/lib/hooks/use-postings";
import { postingsApi } from "@/lib/api/postings";
import type { JobPosting } from "@/lib/api/types";
import { toast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";

function StringList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <section aria-label={title} className="space-y-2">
      <h2 className="font-semibold">{title}</h2>
      <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

export default function JobPostingDetailPage() {
  const params = useParams<{ id: string }>();
  const postingId = Number(params?.id);
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const posting = useJobPosting(Number.isFinite(postingId) ? postingId : null);
  const similar = useSimilarPostings(Number.isFinite(postingId) ? postingId : null);
  const recordView = useRecordPostingView();
  const apply = useApplyToPosting();

  const [leavingOpen, setLeavingOpen] = React.useState(false);
  const [coverMessage, setCoverMessage] = React.useState("");
  const [applyError, setApplyError] = React.useState<string | null>(null);
  const [internalSent, setInternalSent] = React.useState(false);
  const viewedRef = React.useRef<number | null>(null);

  const data = posting.data;

  // Record the view once per posting for signed-in visitors: it powers
  // "recently viewed" and the admin engagement counts.
  React.useEffect(() => {
    if (!data || !isAuthenticated || viewedRef.current === data.id) return;
    viewedRef.current = data.id;
    recordView.mutate(data.id);
  }, [data?.id, isAuthenticated]);

  if (posting.isPending || authLoading) {
    return (
      <div className="container mx-auto space-y-6 px-4 py-8">
        <LoadingCards count={2} />
      </div>
    );
  }

  if (posting.isError || !data) {
    return (
      <div className="container mx-auto space-y-4 px-4 py-8">
        <ErrorState error={posting.error ?? new Error("That job posting does not exist.")} title="Job not found" onRetry={() => void posting.refetch()} />
        <Button asChild variant="outline">
          <Link href="/jobs"><ArrowLeft className="mr-2 h-4 w-4" aria-hidden="true" /> Back to all jobs</Link>
        </Button>
      </div>
    );
  }

  const salary = formatSalary(data);
  const deadline = deadlineInfo(data);
  const posted = postedLabel(data.published_at ?? data.created_at);
  const closed = data.status === "closed" || data.is_expired;
  const loginHref = `/login?from=${encodeURIComponent(`/jobs/${data.id}`)}`;

  async function applyExternally() {
    setApplyError(null);
    try {
      const result = await apply.mutateAsync({ id: data!.id, method: "external" });
      setLeavingOpen(false);
      toast({ title: "Application recorded", description: "Opening the employer's application page in a new tab." });
      if (result.external_url) {
        window.open(result.external_url, "_blank", "noopener,noreferrer");
      }
    } catch (err) {
      setApplyError(errorMessage(err, "Could not record your application. Please try again."));
    }
  }

  async function applyInternally() {
    setApplyError(null);
    try {
      await apply.mutateAsync({ id: data!.id, cover_message: coverMessage.trim() || null, method: "internal" });
      setInternalSent(true);
      toast({ title: "Application sent", description: `${data!.company_name} can now see your application in CareerLens.` });
    } catch (err) {
      setApplyError(errorMessage(err, "Could not send your application. Please try again."));
    }
  }

  return (
    <div className="container mx-auto space-y-6 px-4 py-8">
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href="/jobs"><ArrowLeft className="mr-2 h-4 w-4" aria-hidden="true" /> All jobs</Link>
      </Button>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardContent className="space-y-4 p-6">
              <div className="flex flex-wrap items-start gap-4">
                <CompanyAvatar name={data.company_name} logoUrl={data.company_logo_url} />
                <div className="min-w-0 flex-1 space-y-1">
                  <h1 className="text-2xl font-bold leading-tight">{data.title}</h1>
                  <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-muted-foreground">
                    <span className="inline-flex items-center gap-1 font-medium text-foreground">
                      <Building2 className="h-4 w-4" aria-hidden="true" /> {data.company_name}
                    </span>
                    {data.company_website ? (
                      <a href={data.company_website} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-sm text-primary hover:underline">
                        <Globe className="h-3.5 w-3.5" aria-hidden="true" /> Website
                      </a>
                    ) : null}
                  </p>
                  <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
                    <span className="inline-flex items-center gap-1"><MapPin className="h-4 w-4" aria-hidden="true" />{data.location}</span>
                    <span>{WORKPLACE_LABELS[data.workplace_type] ?? data.workplace_type}</span>
                    <span>{EMPLOYMENT_LABELS[data.employment_type] ?? data.employment_type}</span>
                    {data.seniority ? <span>{data.seniority}</span> : null}
                    {posted ? <span>{posted}</span> : null}
                  </p>
                </div>
                <SaveJobButton posting={data} />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {data.is_featured ? <Badge>Featured</Badge> : null}
                {data.category ? <Badge variant="secondary">{data.category}</Badge> : null}
                {salary ? <Badge variant="outline" className="text-sm">{salary}</Badge> : null}
                {data.match ? <MatchBadge scorePct={data.match.score_pct} source={data.match.source} /> : null}
                {deadline ? (
                  <span className={cn("inline-flex items-center gap-1 text-sm", deadline.urgent ? "font-medium text-destructive" : "text-muted-foreground")}>
                    <CalendarClock className="h-4 w-4" aria-hidden="true" /> {deadline.label}
                  </span>
                ) : null}
              </div>

              {closed ? (
                <Alert>
                  <Clock className="h-4 w-4" aria-hidden="true" />
                  <AlertDescription>
                    This posting {data.status === "closed" ? "has been closed by the employer" : "passed its application deadline"} and is no longer accepting applications. The details below stay visible for reference.
                  </AlertDescription>
                </Alert>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardContent className="space-y-6 p-6">
              <section aria-label="Job description" className="space-y-2">
                <h2 className="font-semibold">About the job</h2>
                <div className="whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground">{data.description}</div>
              </section>
              <StringList title="What you will do" items={data.responsibilities} />
              <StringList title="What you will need" items={data.requirements} />
              {data.skills.length > 0 ? (
                <section aria-label="Skills" className="space-y-2">
                  <h2 className="font-semibold">Skills</h2>
                  <div className="flex flex-wrap gap-1.5">
                    {data.skills.map((skill) => (
                      <Badge key={skill} variant="outline">{skill}</Badge>
                    ))}
                  </div>
                </section>
              ) : null}
            </CardContent>
          </Card>

          {data.match && isAuthenticated ? (
            <Card>
              <CardHeader>
                <CardTitle>Your match, explained</CardTitle>
                <CardDescription>
                  {data.match.source === "recommendation_run"
                    ? `From your latest recommendation run for ${data.job_role_title ?? "this role"} — the same compatibility score, matched and missing skills.`
                    : `Weighted coverage of your confirmed skills against ${data.job_role_title ?? "this role"}'s requirements. Run a recommendation for the full engine score.`}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium">{Math.round(data.match.score_pct)}% match</span>
                    <span className="text-muted-foreground">{data.match.matched_skills.length} of {data.match.matched_skills.length + data.match.missing_skills.length} skills held</span>
                  </div>
                  <Progress value={data.match.score_pct} aria-label={`Match score ${Math.round(data.match.score_pct)} percent`} />
                </div>
                {data.match.matched_skills.length > 0 ? (
                  <div className="space-y-1.5">
                    <p className="text-sm font-medium">You already have</p>
                    <div className="flex flex-wrap gap-1.5">
                      {data.match.matched_skills.map((skill) => (
                        <Badge key={skill} variant="outline" className="border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400">{skill}</Badge>
                      ))}
                    </div>
                  </div>
                ) : null}
                {data.match.missing_skills.length > 0 ? (
                  <div className="space-y-1.5">
                    <p className="text-sm font-medium">Worth learning for this role</p>
                    <div className="flex flex-wrap gap-1.5">
                      {data.match.missing_skills.map((skill) => (
                        <Badge key={skill} variant="secondary">{skill}</Badge>
                      ))}
                    </div>
                  </div>
                ) : null}
                {data.job_role_id ? (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Button asChild size="sm" variant="outline">
                      <Link href={`/skill-gap?role=${data.job_role_id}`}>See your skill gap</Link>
                    </Button>
                    <Button asChild size="sm" variant="outline">
                      <Link href="/recommendations">Your recommendations</Link>
                    </Button>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}
        </div>

        <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start" aria-label="Apply">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Apply for this job</CardTitle>
              <CardDescription>
                {data.has_external_apply
                  ? "Applications are completed on the employer's own site. We record yours first so it stays tracked here."
                  : "Apply directly through CareerLens — the employer sees your application in their panel."}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {applyError ? (
                <p className="text-sm text-destructive" role="alert">{applyError}</p>
              ) : null}

              {data.has_applied || internalSent ? (
                <p className="flex items-start gap-2 text-sm text-emerald-700 dark:text-emerald-400" role="status">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    Application recorded. Track it any time under{" "}
                    <Link href="/jobs" className="font-medium underline">My applications</Link>.
                  </span>
                </p>
              ) : closed ? (
                <Button disabled className="w-full">Applications closed</Button>
              ) : !isAuthenticated ? (
                <>
                  <Button asChild className="w-full">
                    <Link href={loginHref}>Apply Now <ExternalLink className="ml-2 h-4 w-4" aria-hidden="true" /></Link>
                  </Button>
                  <p className="text-center text-xs text-muted-foreground">Sign in to apply and track this application.</p>
                </>
              ) : data.has_external_apply ? (
                <>
                  <Button className="w-full" onClick={() => setLeavingOpen(true)} disabled={apply.isPending}>
                    {apply.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                    Apply Now <ExternalLink className="ml-2 h-4 w-4" aria-hidden="true" />
                  </Button>
                  <p className="text-xs text-muted-foreground">
                    You will continue on {new URL(data.external_apply_url ?? "").hostname || "the employer's site"}.
                  </p>
                  <div className="space-y-2 border-t pt-3">
                    <Label htmlFor="cover-message">Or apply through CareerLens</Label>
                    <Textarea
                      id="cover-message" value={coverMessage} onChange={(e) => setCoverMessage(e.target.value)}
                      placeholder="A short note to the employer (optional)…"
                      rows={3} maxLength={2000}
                    />
                    <Button variant="outline" className="w-full" onClick={() => void applyInternally()} disabled={apply.isPending}>
                      <Send className="mr-2 h-4 w-4" aria-hidden="true" /> Send application here
                    </Button>
                  </div>
                </>
              ) : (
                <>
                  <div className="space-y-2">
                    <Label htmlFor="cover-message">Note to the employer (optional)</Label>
                    <Textarea
                      id="cover-message" value={coverMessage} onChange={(e) => setCoverMessage(e.target.value)}
                      placeholder="Why you are a good fit for this role…"
                      rows={4} maxLength={2000}
                    />
                  </div>
                  <Button className="w-full" onClick={() => void applyInternally()} disabled={apply.isPending}>
                    {apply.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : <Send className="mr-2 h-4 w-4" aria-hidden="true" />}
                    Apply Now
                  </Button>
                </>
              )}

              <Button variant="outline" className="w-full" asChild>
                <Link href="/jobs">
                  <Bookmark className="mr-2 h-4 w-4" aria-hidden="true" />
                  {data.is_saved ? "Saved — view your jobs" : "Browse saved jobs"}
                </Link>
              </Button>
            </CardContent>
          </Card>

          {isAuthenticated ? <ApplyPackCard posting={data} /> : null}

          <Card>
            <CardContent className="space-y-2 p-5 text-sm text-muted-foreground">
              <p className="font-medium text-foreground">About {data.company_name}</p>
              <p>Location: {data.location} · {WORKPLACE_LABELS[data.workplace_type] ?? data.workplace_type}</p>
              {data.application_deadline ? (
                <p>Deadline: {new Date(`${data.application_deadline}T12:00:00`).toLocaleDateString("en", { day: "numeric", month: "long", year: "numeric" })}</p>
              ) : (
                <p>Open until filled.</p>
              )}
              <p className="text-xs">CareerLens never charges candidates. Applications sent externally happen on the employer's site — check the address bar before sharing personal documents.</p>
            </CardContent>
          </Card>
        </aside>
      </div>

      {(similar.data?.length ?? 0) > 0 ? (
        <section aria-labelledby="similar-heading" className="space-y-3">
          <h2 id="similar-heading" className="text-lg font-semibold">Similar jobs</h2>
          <div className="grid gap-3 lg:grid-cols-2">
            {similar.data!.map((posting) => (
              <JobPostingCard key={posting.id} posting={posting} />
            ))}
          </div>
        </section>
      ) : null}

      <ConfirmDialog
        open={leavingOpen}
        onOpenChange={setLeavingOpen}
        title="You are leaving CareerLens"
        description={
          <div className="space-y-2">
            <p>
              Your application to <strong>{data.title}</strong> at {data.company_name} will be
              recorded here, then we will open the employer's application page in a new tab:
            </p>
            <p className="break-all font-medium text-foreground">{data.external_apply_url}</p>
            <p>Finish the application there to complete it with the employer.</p>
          </div>
        }
        confirmLabel="Continue to employer site"
        destructive={false}
        isPending={apply.isPending}
        onConfirm={applyExternally}
      />
    </div>
  );
}

/**
 * The Apply Pack: every existing tool, sequenced for this one posting.
 *
 * Skill gap → learning roadmap → CV advice → mock interview all deep-link
 * with this posting's linked role preselected. The tailored resume pack is
 * generated deterministically from the confirmed profile (skills ordered
 * by this role's weights; missing skills reported, never claimed) and
 * stored on the tracker entry, so the version sent stays downloadable.
 */
function ApplyPackCard({ posting }: { posting: JobPosting }) {
  const track = useTrackPosting();
  const generatePack = useGenerateResumePack();
  const [packError, setPackError] = React.useState<string | null>(null);

  const roleQuery = posting.job_role_id ? `?role=${posting.job_role_id}` : "";
  const pack = generatePack.data;

  async function download(format: "md" | "docx") {
    setPackError(null);
    try {
      const blob = await postingsApi.downloadResumePack(posting.id, format);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = format === "docx" ? "resume.docx" : "resume.md";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setPackError(errorMessage(err, "Could not download the resume pack."));
    }
  }

  async function doTrack() {
    try {
      await track.mutateAsync(posting.id);
      toast({
        title: "Tracked",
        description: "Find it in your tracker with its follow-up date and stage.",
      });
    } catch (err) {
      toast({
        title: "Could not track this job",
        description: errorMessage(err),
        variant: "destructive",
      });
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <FileText className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          Prepare your application
        </CardTitle>
        <CardDescription>
          One sequence for this posting: close the gaps, tailor your resume, and keep
          the application in your tracker.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {posting.job_role_id ? (
          <ol className="space-y-2 text-sm">
            <li>
              <Link className="font-medium text-primary hover:underline" href={`/skill-gap${roleQuery}`}>
                1. See your skill gap for {posting.job_role_title ?? "this role"}
              </Link>
            </li>
            <li>
              <Link className="font-medium text-primary hover:underline" href={`/roadmaps${roleQuery}`}>
                2. Build a learning roadmap for the missing skills
              </Link>
            </li>
            <li>
              <Link className="font-medium text-primary hover:underline" href={`/resume/advice${roleQuery}`}>
                3. Get CV advice for this role
              </Link>
            </li>
            <li>
              <Link className="font-medium text-primary hover:underline" href={`/interview${roleQuery}`}>
                4. Practise a mock interview for this role
              </Link>
            </li>
          </ol>
        ) : (
          <p className="text-sm text-muted-foreground">
            This posting is not linked to a career role, so there is no skill gap to
            sequence — but you can still generate a resume pack from your profile and
            track the application.
          </p>
        )}

        <div className="space-y-2 border-t pt-3">
          <p className="text-sm font-medium">5. Tailored resume pack</p>
          <p className="text-xs text-muted-foreground">
            Built from your confirmed skills, experience and projects — ordered by
            this role&apos;s requirement weights. Skills you do not yet hold are
            listed for you below and kept out of the document.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => void generatePack.mutateAsync(posting.id)}
              disabled={generatePack.isPending}
            >
              {generatePack.isPending ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <FileText className="mr-2 h-4 w-4" aria-hidden="true" />
              )}
              {pack ? "Regenerate pack" : "Generate pack"}
            </Button>
            {pack ? (
              <>
                <Button size="sm" variant="outline" onClick={() => void download("docx")}>
                  <Download className="mr-2 h-4 w-4" aria-hidden="true" /> DOCX
                </Button>
                <Button size="sm" variant="ghost" onClick={() => void download("md")}>
                  <Download className="mr-2 h-4 w-4" aria-hidden="true" /> Markdown
                </Button>
              </>
            ) : null}
          </div>
          {packError ? (
            <p className="text-sm text-destructive" role="alert">{packError}</p>
          ) : null}
          {pack && pack.missing_skills.length > 0 ? (
            <p className="text-xs text-muted-foreground">
              Still missing for this role: {pack.missing_skills.join(", ")}. They are
              not in the pack — learn them via the roadmap, then regenerate.
            </p>
          ) : null}
          {pack ? (
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground" role="status">
              <CheckCircle2 className="h-3.5 w-3.5 text-success" aria-hidden="true" />
              Pack stored on your tracker entry — the version you send stays
              downloadable even if your profile changes later.
            </p>
          ) : null}
        </div>

        <div className="space-y-2 border-t pt-3">
          <p className="text-sm font-medium">6. Track this application</p>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={() => void doTrack()} disabled={track.isPending}>
              {track.isPending ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <ListChecks className="mr-2 h-4 w-4" aria-hidden="true" />
              )}
              {track.isSuccess ? "Tracked — view tracker" : "Track this job"}
            </Button>
            {track.isSuccess ? (
              <Button size="sm" variant="ghost" asChild>
                <Link href="/tracker">Open tracker</Link>
              </Button>
            ) : null}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
