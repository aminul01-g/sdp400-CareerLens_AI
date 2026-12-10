"use client";

/**
 * CV upload and whole-profile import.
 *
 * The confirmation step is the point of this screen. Everything the document
 * states — skills, jobs, education, certifications, projects — is *staged* as
 * proposals; nothing scoring-relevant reaches the profile until the user
 * accepts it, which is what makes "every skill in the profile is
 * user-confirmed" a real invariant rather than a UI convention. Blank
 * narrative profile fields (headline, bio, location, links) are the one
 * exception: they are filled automatically on upload, because they can only
 * ever replace an empty value. One "Import selected" action then applies
 * every accepted section together via POST /api/cv/{id}/apply.
 *
 * The four failure modes each get distinct copy, because each needs a different
 * user action:
 *   415 wrong type     -> upload a PDF or DOCX
 *   413 too large     -> upload something under 5 MB
 *   422 scanned PDF   -> upload a text-based file, or add skills manually
 *   500 extraction    -> try again, or add skills manually
 */
import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle, CheckCircle2, FileText, Loader2, Trash2, Upload, X, XCircle,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Progress } from "@/components/ui/progress";
import { Slider } from "@/components/ui/slider";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { ApiError } from "@/lib/api/config";
import { errorMessage } from "@/lib/api/client";
import type { AtsReport, DetectedSkill, UploadResponse } from "@/lib/api/types";
import { useApplyCv, useDeleteUpload, useUploadCv, useUploads } from "@/lib/hooks/use-cv";

const MAX_BYTES = 5 * 1024 * 1024;
const ACCEPT = ".pdf,.docx";

interface Selection {
  accepted: boolean;
  proficiency: number;
}

export default function ResumePage() {
  const router = useRouter();
  const uploads = useUploads();
  const uploadCv = useUploadCv();
  const deleteUpload = useDeleteUpload();
  const applyCv = useApplyCv();

  const [file, setFile] = React.useState<File | null>(null);
  const [dragging, setDragging] = React.useState(false);
  const [progress, setProgress] = React.useState<number | null>(null);
  const [uploadError, setUploadError] = React.useState<{ message: string; code: string } | null>(null);
  const [result, setResult] = React.useState<UploadResponse | null>(null);
  const [selections, setSelections] = React.useState<Record<number, Selection>>({});
  // Education/certification/project proposals are selected by index (their
  // order in the upload response); work-history proposals by their row id.
  const [educationSelection, setEducationSelection] = React.useState<Set<number>>(new Set());
  const [certificationSelection, setCertificationSelection] = React.useState<Set<number>>(new Set());
  const [projectSelection, setProjectSelection] = React.useState<Set<number>>(new Set());
  const [workSelection, setWorkSelection] = React.useState<Set<number>>(new Set());
  const [overwriteProfile, setOverwriteProfile] = React.useState(false);
  const [pendingRemoval, setPendingRemoval] = React.useState<number | null>(null);
  const [confirmed, setConfirmed] = React.useState<string | null>(null);

  function toggleIn(setter: React.Dispatch<React.SetStateAction<Set<number>>>, value: number, on: boolean) {
    setter((previous) => {
      const next = new Set(previous);
      if (on) next.add(value);
      else next.delete(value);
      return next;
    });
  }

  function validate(candidate: File): string | null {
    const extension = candidate.name.slice(candidate.name.lastIndexOf(".")).toLowerCase();
    if (![".pdf", ".docx"].includes(extension)) {
      return "That file type is not supported. Upload a PDF or DOCX file.";
    }
    if (candidate.size > MAX_BYTES) {
      return `That file is ${(candidate.size / 1024 / 1024).toFixed(1)} MB. The limit is 5 MB.`;
    }
    if (candidate.size === 0) return "That file is empty.";
    return null;
  }

  async function startUpload(candidate: File) {
    const problem = validate(candidate);
    if (problem) {
      setUploadError({ message: problem, code: "client_validation" });
      setFile(null);
      return;
    }
    setFile(candidate);
    setUploadError(null);
    setResult(null);
    setConfirmed(null);
    setProgress(0);
    try {
      const response = await uploadCv.mutateAsync({ file: candidate, onProgress: setProgress });
      setResult(response);
      // Default to accepting everything: the user is confirming, not hunting.
      setSelections(
        Object.fromEntries(
          response.detected_skills.map((skill) => [skill.skill_id, { accepted: true, proficiency: 3 }]),
        ),
      );
      setEducationSelection(new Set(response.education_proposals.map((_, i) => i)));
      setCertificationSelection(new Set(response.certification_proposals.map((_, i) => i)));
      setProjectSelection(new Set(response.project_proposals.map((_, i) => i)));
      setWorkSelection(new Set(response.work_history.map((entry) => entry.id)));
    } catch (error) {
      const code = error instanceof ApiError ? error.code : "upload_failed";
      setUploadError({ message: errorMessage(error, "The upload failed."), code });
      setFile(null);
    } finally {
      setProgress(null);
    }
  }

  async function handleApply() {
    if (!result) return;
    const skillPayload = Object.entries(selections).map(([skillId, selection]) => ({
      skill_id: Number(skillId),
      accepted: selection.accepted,
      proficiency: selection.accepted ? selection.proficiency : undefined,
    }));
    try {
      const outcome = await applyCv.mutateAsync({
        id: result.resume_upload_id,
        payload: {
          profile_mode: overwriteProfile ? "overwrite" : "fill_empty",
          education_indexes: [...educationSelection],
          certification_indexes: [...certificationSelection],
          project_indexes: [...projectSelection],
          work_history_ids: [...workSelection],
          skills: skillPayload,
        },
      });
      const parts: string[] = [];
      if (outcome.skills_added) parts.push(`${outcome.skills_added} skill${outcome.skills_added === 1 ? "" : "s"}`);
      if (outcome.education_added) parts.push(`${outcome.education_added} education record${outcome.education_added === 1 ? "" : "s"}`);
      if (outcome.certifications_added) parts.push(`${outcome.certifications_added} certification${outcome.certifications_added === 1 ? "" : "s"}`);
      if (outcome.projects_added) parts.push(`${outcome.projects_added} project${outcome.projects_added === 1 ? "" : "s"}`);
      if (outcome.work_history_confirmed) parts.push(`${outcome.work_history_confirmed} role${outcome.work_history_confirmed === 1 ? "" : "s"}`);
      if (outcome.profile_fields_applied.length) parts.push(`${outcome.profile_fields_applied.length} profile field${outcome.profile_fields_applied.length === 1 ? "" : "s"}`);
      setConfirmed(
        parts.length
          ? `Imported into your profile: ${parts.join(", ")}.`
          : "Nothing new to import — everything selected is already on your profile.",
      );
    } catch (error) {
      setUploadError({ message: errorMessage(error, "We could not save your choices."), code: "confirm_failed" });
    }
  }

  const acceptedCount = result
    ? result.detected_skills.filter((s) => selections[s.skill_id]?.accepted).length
    : 0;
  const selectedExtras = result
    ? educationSelection.size +
      certificationSelection.size +
      projectSelection.size +
      workSelection.size
    : 0;
  const isApplying = applyCv.isPending;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Resume analysis"
        description="Upload a CV and we will extract its text and detect which taxonomy skills it mentions. You confirm the result before anything is added to your profile."
      />

      <Alert>
        <AlertTitle>Scanned PDFs cannot be read</AlertTitle>
        <AlertDescription>
          We do not perform OCR, so an image-only PDF has no text to analyse. If your CV is a
          scan, upload a text-based PDF or a DOCX file — or{" "}
          <Link href="/skills" className="font-medium text-primary hover:underline">
            add your skills manually
          </Link>
          , which works identically.
        </AlertDescription>
      </Alert>

      {uploadError ? (
        <Alert variant="destructive" role="alert">
          <AlertTitle>
            {uploadError.code === "ocr_not_supported"
              ? "This looks like a scanned document"
              : uploadError.code === "payload_too_large"
                ? "That file is too large"
                : uploadError.code === "unsupported_media_type"
                  ? "Unsupported file type"
                  : "The upload did not work"}
          </AlertTitle>
          <AlertDescription className="flex items-start justify-between gap-3">
            {uploadError.message}
            <Button variant="ghost" size="sm" onClick={() => setUploadError(null)}>
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Upload your CV</CardTitle>
          <CardDescription>PDF or DOCX, at most 5 MB.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              const dropped = event.dataTransfer.files?.[0];
              if (dropped) void startUpload(dropped);
            }}
            className={`flex flex-col items-center justify-center gap-3 rounded-lg border-2 border-dashed px-6 py-12 text-center transition-colors ${
              dragging ? "border-primary bg-primary/5" : "border-muted-foreground/30"
            }`}
          >
            <Upload className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
            <div className="space-y-1">
              <p className="font-medium">Drag a file here, or choose one</p>
              <p className="text-sm text-muted-foreground">
                Your file is processed to extract text and detect skills. Nothing is saved to
                your profile until you confirm it.
              </p>
            </div>
            <label className="cursor-pointer">
              <span className="inline-flex h-10 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90">
                Choose a file
              </span>
              <input
                type="file"
                accept={ACCEPT}
                className="sr-only"
                onChange={(event) => {
                  const chosen = event.target.files?.[0];
                  if (chosen) void startUpload(chosen);
                }}
              />
            </label>
          </div>

          {uploadCv.isPending ? (
            <div className="space-y-2">
              <Progress value={progress ?? 0} aria-label="Upload progress" />
              <p className="text-sm text-muted-foreground" role="status">
                {progress !== null && progress < 100
                  ? `Uploading ${file?.name ?? "file"} — ${Math.round(progress * 100)}%`
                  : "Uploaded. Extracting text and detecting skills…"}
              </p>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {result ? (
        <Card className="border-primary/40">
          <CardHeader>
            <CardTitle>Confirm and import</CardTitle>
            <CardDescription>
              We found {result.detected_skills.length} skill
              {result.detected_skills.length === 1 ? "" : "s"} in {result.filename} (
              {result.text_length.toLocaleString()} characters
              {result.page_count ? `, ${result.page_count} page${result.page_count === 1 ? "" : "s"}` : ""}
              ), plus the profile, education, certifications, projects and roles below.
              Accept the ones that are accurate, then import them in one click.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {result.already_confirmed.length > 0 ? (
              <Alert>
                <AlertDescription>
                  You already have {result.already_confirmed.join(", ")} in your profile.
                </AlertDescription>
              </Alert>
            ) : null}

            {result.ats_report ? <AtsReportCard report={result.ats_report} /> : null}

            {result.profile_proposal &&
            (result.profile_proposal.headline ||
              result.profile_proposal.bio ||
              result.profile_proposal.location ||
              Object.keys(result.profile_proposal.links).length > 0) ? (
              <div className="space-y-2">
                <p className="text-sm font-medium">Your profile, read from the CV preamble and summary</p>
                <div className="space-y-2 rounded-md border border-dashed p-3 text-sm">
                  {result.profile_autofilled.length > 0 ? (
                    <p className="text-xs text-muted-foreground" role="status">
                      Blank fields were filled automatically: {result.profile_autofilled.join(", ")}.
                      Edit them any time on your{" "}
                      <Link href="/profile" className="text-primary hover:underline">profile</Link>.
                    </p>
                  ) : null}
                  {result.profile_proposal.headline ? (
                    <p><span className="font-medium">{result.profile_proposal.headline}</span>
                      {result.profile_proposal.location ? <span className="text-muted-foreground"> · {result.profile_proposal.location}</span> : null}
                    </p>
                  ) : null}
                  {result.profile_proposal.bio ? (
                    <p className="line-clamp-3 text-muted-foreground">{result.profile_proposal.bio}</p>
                  ) : null}
                  <div className="flex flex-wrap gap-1.5">
                    {result.profile_proposal.seniority ? <Badge variant="outline">{result.profile_proposal.seniority}</Badge> : null}
                    {result.profile_proposal.education_level ? <Badge variant="outline">{result.profile_proposal.education_level}</Badge> : null}
                    {result.profile_proposal.years_experience != null ? (
                      <Badge variant="outline">{result.profile_proposal.years_experience} yrs experience</Badge>
                    ) : null}
                    {Object.entries(result.profile_proposal.links).map(([key, url]) => (
                      <Badge key={key} variant="outline" className="font-normal">{key}: {url}</Badge>
                    ))}
                  </div>
                  <label htmlFor="overwrite-profile" className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Checkbox
                      id="overwrite-profile"
                      checked={overwriteProfile}
                      disabled={isApplying}
                      onCheckedChange={(checked) => setOverwriteProfile(checked === true)}
                      aria-label="Replace existing profile fields with the CV values"
                    />
                    Replace existing profile fields with the CV values (default keeps what you typed)
                  </label>
                </div>
              </div>
            ) : null}

            {result.education_proposals.length > 0 ? (
              <div className="space-y-2">
                <p className="text-sm font-medium">We read {result.education_proposals.length} education record{result.education_proposals.length === 1 ? "" : "s"} from your CV</p>
                <ul className="divide-y rounded-md border border-dashed">
                  {result.education_proposals.map((entry, index) => (
                    <li key={`${entry.institution}-${index}`} className="flex items-start gap-3 p-3 text-sm">
                      <Checkbox
                        id={`edu-${index}`}
                        checked={educationSelection.has(index)}
                        disabled={isApplying}
                        onCheckedChange={(checked) => toggleIn(setEducationSelection, index, checked === true)}
                        className="mt-0.5"
                      />
                      <label htmlFor={`edu-${index}`} className="min-w-0 flex-1 cursor-pointer">
                        <span className="block font-medium">{entry.degree}</span>
                        <span className="block text-xs text-muted-foreground">
                          {entry.institution}
                          {entry.start_year || entry.end_year
                            ? ` · ${[entry.start_year, entry.end_year].filter(Boolean).join(" – ")}`
                            : ""}
                          {entry.grade ? ` · ${entry.grade}` : ""}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {result.certification_proposals.length > 0 ? (
              <div className="space-y-2">
                <p className="text-sm font-medium">We read {result.certification_proposals.length} certification{result.certification_proposals.length === 1 ? "" : "s"} from your CV</p>
                <ul className="divide-y rounded-md border border-dashed">
                  {result.certification_proposals.map((entry, index) => (
                    <li key={`${entry.name}-${index}`} className="flex items-start gap-3 p-3 text-sm">
                      <Checkbox
                        id={`cert-${index}`}
                        checked={certificationSelection.has(index)}
                        disabled={isApplying}
                        onCheckedChange={(checked) => toggleIn(setCertificationSelection, index, checked === true)}
                        className="mt-0.5"
                      />
                      <label htmlFor={`cert-${index}`} className="min-w-0 flex-1 cursor-pointer">
                        <span className="block font-medium">{entry.name}</span>
                        <span className="block text-xs text-muted-foreground">
                          {entry.issuer}
                          {entry.issued_on ? ` · ${entry.issued_on.slice(0, 4)}` : ""}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {result.project_proposals.length > 0 ? (
              <div className="space-y-2">
                <p className="text-sm font-medium">We read {result.project_proposals.length} project{result.project_proposals.length === 1 ? "" : "s"} from your CV</p>
                <ul className="divide-y rounded-md border border-dashed">
                  {result.project_proposals.map((entry, index) => (
                    <li key={`${entry.title}-${index}`} className="flex items-start gap-3 p-3 text-sm">
                      <Checkbox
                        id={`proj-${index}`}
                        checked={projectSelection.has(index)}
                        disabled={isApplying}
                        onCheckedChange={(checked) => toggleIn(setProjectSelection, index, checked === true)}
                        className="mt-0.5"
                      />
                      <label htmlFor={`proj-${index}`} className="min-w-0 flex-1 cursor-pointer">
                        <span className="block font-medium">{entry.title}</span>
                        <span className="mt-0.5 line-clamp-2 block text-xs text-muted-foreground">{entry.description}</span>
                        {entry.tech_stack.length > 0 ? (
                          <span className="mt-1.5 flex flex-wrap gap-1.5">
                            {entry.tech_stack.map((slug) => (
                              <Badge key={slug} variant="outline" className="font-mono text-xs">{slug}</Badge>
                            ))}
                          </span>
                        ) : null}
                      </label>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {result.work_history.length > 0 ? (
              <div className="space-y-2">
                <p className="text-sm font-medium">We read {result.work_history.length} role{result.work_history.length === 1 ? "" : "s"} from your experience section</p>
                <ul className="divide-y rounded-md border border-dashed">
                  {result.work_history.map((entry) => (
                    <li key={entry.id} className="flex items-start gap-3 p-3 text-sm">
                      <Checkbox
                        id={`work-${entry.id}`}
                        checked={workSelection.has(entry.id)}
                        disabled={isApplying}
                        onCheckedChange={(checked) => toggleIn(setWorkSelection, entry.id, checked === true)}
                        className="mt-0.5"
                      />
                      <label htmlFor={`work-${entry.id}`} className="min-w-0 flex-1 cursor-pointer">
                        <span className="block font-medium">
                          {entry.title ? `${entry.title} · ` : null}{entry.employer}
                        </span>
                        <span className="block text-xs text-muted-foreground">
                          {[entry.start_date, entry.end_date]
                            .filter(Boolean)
                            .join(" – ") || "No dates found"}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-muted-foreground">
                  Checked roles count towards your experience once imported.
                </p>
              </div>
            ) : null}

            {result.achievements.length > 0 ? (
              <div className="space-y-2">
                <p className="text-sm font-medium">
                  We read {result.achievements.length} quantified claim
                  {result.achievements.length === 1 ? "" : "s"} from your CV
                </p>
                <ul className="divide-y rounded-md border border-dashed">
                  {result.achievements.map((claim, index) => (
                    <li
                      key={`${claim.text}-${index}`}
                      className="flex flex-wrap items-center gap-3 p-3 text-sm"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block">{claim.text}</span>
                        <span className="block text-xs text-muted-foreground">
                          {claim.metric} &middot;{" "}
                          {claim.attribution === "individual"
                            ? "reads as your own work"
                            : claim.attribution === "team"
                              ? "reads as the team's work"
                              : "does not say whose work it was"}
                        </span>
                      </span>
                      <Badge variant="outline">{claim.unit}</Badge>
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-muted-foreground">
                  These are read by a rule, not by a model, and they do not
                  change your score. They are here so you can see what the
                  document claims before you edit your CV to say it better.
                </p>
              </div>
            ) : null}

            {result.detected_skills.length === 0 ? (
              <EmptyState
                title="No taxonomy skills detected"
                description="Nothing in this document matched the taxonomy. You can add skills manually, or try a CV with a skills section."
                action={{ label: "Add skills manually", onClick: () => router.push("/skills") }}
              />
            ) : (
              <>
                <ul className="divide-y rounded-md border">
                  {result.detected_skills.map((skill) => (
                    <DetectedRow
                      key={skill.skill_id}
                      skill={skill}
                      selection={selections[skill.skill_id] ?? { accepted: false, proficiency: 3 }}
                      disabled={isApplying}
                      onToggle={(accepted) =>
                        setSelections((prev) => ({
                          ...prev,
                          [skill.skill_id]: { ...(prev[skill.skill_id] ?? { proficiency: 3 }), accepted },
                        }))
                      }
                      onProficiency={(proficiency) =>
                        setSelections((prev) => ({
                          ...prev,
                          [skill.skill_id]: { ...(prev[skill.skill_id] ?? { accepted: true }), proficiency },
                        }))
                      }
                    />
                  ))}
                </ul>

                <div>
                  <Button
                    variant="ghost"
                    onClick={() =>
                      setSelections((prev) =>
                        Object.fromEntries(
                          Object.entries(prev).map(([id, s]) => [id, { ...s, accepted: true }]),
                        ),
                      )
                    }
                  >
                    Accept all skills
                  </Button>
                </div>
              </>
            )}

            <div className="flex flex-wrap items-center gap-3 border-t pt-4">
              <Button
                onClick={() => void handleApply()}
                disabled={isApplying || (acceptedCount === 0 && selectedExtras === 0)}
              >
                {isApplying ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                Import into my profile
                {acceptedCount + selectedExtras > 0
                  ? ` (${acceptedCount + selectedExtras} selected)`
                  : ""}
              </Button>
              {confirmed ? (
                <span className="flex items-center gap-1.5 text-sm text-emerald-700 dark:text-emerald-400" role="status">
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  {confirmed}{" "}
                  <Link href="/profile" className="underline">View your profile</Link>
                </span>
              ) : null}
            </div>
          </CardContent>
        </Card>
      ) : null}

      <section aria-labelledby="uploads-heading" className="space-y-3">
        <h2 id="uploads-heading" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
          Your uploads
        </h2>
        {uploads.isPending ? (
          <LoadingRows count={2} />
        ) : uploads.isError ? (
          <ErrorState error={uploads.error} onRetry={() => void uploads.refetch()} />
        ) : (uploads.data?.items ?? []).length === 0 ? (
          <EmptyState
            icon={<FileText className="h-8 w-8" aria-hidden="true" />}
            title="No uploads yet"
            description="Anything you upload appears here, with its detected skills and a delete button."
          />
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {uploads.data?.items.map((upload) => (
              <Card key={upload.id}>
                <CardContent className="space-y-2 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate font-medium">{upload.original_filename}</p>
                      <p className="text-xs text-muted-foreground">
                        {(upload.size_bytes / 1024).toFixed(0)} KB ·{" "}
                        {upload.created_at ? new Date(upload.created_at).toLocaleDateString() : ""}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Badge
                        variant={upload.status === "confirmed" ? "secondary" : upload.status === "failed" ? "destructive" : "outline"}
                      >
                        {upload.status}
                      </Badge>
                      <Button
                        variant="ghost" size="icon"
                        onClick={() => setPendingRemoval(upload.id)}
                        aria-label={`Delete ${upload.original_filename}`}
                      >
                        <Trash2 className="h-4 w-4 text-destructive" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>
                  {upload.detected_skills.length > 0 ? (
                    <p className="text-xs text-muted-foreground">
                      {upload.detected_skills.length} skill
                      {upload.detected_skills.length === 1 ? "" : "s"} detected
                      {upload.achievements.length > 0
                        ? `, ${upload.achievements.length} quantified claim${
                            upload.achievements.length === 1 ? "" : "s"
                          }`
                        : ""}
                    </p>
                  ) : null}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>

      <ConfirmDialog
        open={pendingRemoval != null}
        onOpenChange={(open) => !open && setPendingRemoval(null)}
        title="Delete this upload?"
        confirmLabel="Delete permanently"
        isPending={deleteUpload.isPending}
        description={
          <>
            <p>The stored file and its extracted text are removed permanently.</p>
            <p className="font-medium text-foreground">
              Kept: any skills you already confirmed from this CV. Those live in your profile
              and are not affected.
            </p>
          </>
        }
        onConfirm={async () => {
          if (pendingRemoval == null) return;
          try { await deleteUpload.mutateAsync(pendingRemoval); }
          catch (error) { setUploadError({ message: errorMessage(error), code: "delete_failed" }); }
          finally { setPendingRemoval(null); }
        }}
      />
    </div>
  );
}

/**
 * How an ATS parser is likely to read this document. Every check is a rule
 * over the extracted text with its evidence shown — a readability report,
 * not a prediction about any employer's system.
 */
function AtsReportCard({ report }: { report: AtsReport }) {
  const attention = report.checks.filter((check) => check.status !== "pass");
  return (
    <section aria-label="ATS readability report" className="space-y-3 rounded-md border p-4">
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm font-medium">ATS readability</p>
        <span className="text-2xl font-bold tabular-nums text-primary">{report.score_pct}%</span>
        <Badge variant="outline">{report.band}</Badge>
        <span className="text-xs text-muted-foreground">
          {report.word_count} words · {report.quantified_results} quantified result
          {report.quantified_results === 1 ? "" : "s"}
        </span>
      </div>
      <Progress value={report.score_pct} aria-label={`ATS readability ${report.score_pct} percent`} />
      <div className="flex flex-wrap gap-1.5">
        {report.categories.map((category) => (
          <Badge key={category.name} variant="secondary" className="font-normal">
            {category.name}: {category.score_pct}%
          </Badge>
        ))}
      </div>
      {attention.length > 0 ? (
        <ul className="space-y-1.5 text-sm">
          {attention.map((check) => (
            <li key={check.key} className="flex items-start gap-2">
              {check.status === "fail" ? (
                <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-destructive" aria-hidden="true" />
              ) : (
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
              )}
              <span>
                <span className="font-medium">{check.label}.</span>{" "}
                <span className="text-muted-foreground">{check.detail}</span>
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="flex items-center gap-2 text-sm text-emerald-700 dark:text-emerald-400" role="status">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          Every readability check passed.
        </p>
      )}
      <p className="text-xs text-muted-foreground">
        Rules over the extracted text — contact details, recognised sections, quantified
        results, filler phrases, length and file type. It describes this document, not any
        particular employer&apos;s ATS.
      </p>
    </section>
  );
}

function DetectedRow({
  skill, selection, disabled, onToggle, onProficiency,
}: {
  skill: DetectedSkill;
  selection: Selection;
  disabled: boolean;
  onToggle: (accepted: boolean) => void;
  onProficiency: (proficiency: number) => void;
}) {
  return (
    <li className="flex flex-col gap-2 p-3 sm:flex-row sm:items-center sm:gap-4">
      <div className="flex min-w-0 flex-1 items-start gap-3">
        <Checkbox
          id={`accept-${skill.skill_id}`}
          checked={selection.accepted}
          disabled={disabled}
          onCheckedChange={(checked) => onToggle(checked === true)}
          className="mt-0.5"
        />
        <label htmlFor={`accept-${skill.skill_id}`} className="min-w-0 flex-1 cursor-pointer">
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{skill.canonical_name}</span>
            <Badge variant="outline" className="font-mono text-xs">“{skill.surface_form}”</Badge>
            {skill.already_confirmed ? <Badge variant="secondary">Already added</Badge> : null}
            {skill.is_declared ? (
              <Badge variant="outline" title="Found in a section where you list your skills.">
                Declared
              </Badge>
            ) : skill.section ? (
              <Badge variant="outline" className="font-normal">
                Mentioned in {skill.section}
              </Badge>
            ) : null}
          </span>
          <span className="mt-0.5 block text-xs text-muted-foreground">
            {skill.category} · seen {skill.occurrence_count} time
            {skill.occurrence_count === 1 ? "" : "s"}
          </span>
        </label>
      </div>

      {selection.accepted ? (
        <div className="flex shrink-0 items-center gap-3 sm:w-56">
          <label htmlFor={`prof-${skill.skill_id}`} className="text-xs text-muted-foreground">
            Proficiency
          </label>
          <Slider
            id={`prof-${skill.skill_id}`}
            min={1} max={5} step={1}
            value={[selection.proficiency]}
            disabled={disabled}
            onValueCommit={([value]) => onProficiency(value)}
            className="flex-1"
            aria-label={`Proficiency for ${skill.canonical_name}`}
          />
          <span className="w-6 text-right text-sm font-semibold">{selection.proficiency}</span>
        </div>
      ) : null}
    </li>
  );
}
