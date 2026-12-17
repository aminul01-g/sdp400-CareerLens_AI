"use client";

/**
 * Job-posting editor — the administrator's side of the board.
 *
 * One form, two modes: create (born a draft, published from the detail
 * screen once the copy is right) and edit. Every field the board renders
 * is here, including the two that make a posting more than a listing: the
 * external application URL (validated to a plain http(s) address before
 * it ever reaches the API) and the optional link to a knowledge-base
 * role, which is what earns candidates an explainable match score.
 */

import * as React from "react";
import { Loader2 } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api/client";
import type { JobPostingPayload } from "@/lib/api/postings";
import type { JobPosting } from "@/lib/api/types";
import { EMPLOYMENT_LABELS, WORKPLACE_LABELS } from "@/features/jobs/jobFormat";
import { useJobRoles } from "@/lib/hooks/use-jobs";
import {
  useCreateEmployerPosting,
  useCreatePosting,
  useUpdateEmployerPosting,
  useUpdatePosting,
} from "@/lib/hooks/use-postings";
import { toast } from "@/hooks/use-toast";

const SALARY_PERIODS = { monthly: "Monthly", annual: "Annual", hourly: "Hourly" } as const;

function linesToList(text: string): string[] {
  return text.split("\n").map((line) => line.trim()).filter(Boolean);
}

function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return (url.protocol === "http:" || url.protocol === "https:") && !url.username;
  } catch {
    return false;
  }
}

export function JobPostingForm({
  initial,
  onSaved,
  variant = "admin",
}: {
  initial?: JobPosting | null;
  onSaved: (id: number) => void;
  /** Admin forms create drafts; employer forms submit postings for review. */
  variant?: "admin" | "employer";
}) {
  const isEdit = Boolean(initial);
  const isEmployer = variant === "employer";
  const adminCreate = useCreatePosting();
  const adminUpdate = useUpdatePosting();
  const employerCreate = useCreateEmployerPosting();
  const employerUpdate = useUpdateEmployerPosting();
  const create = isEmployer ? employerCreate : adminCreate;
  const update = isEmployer ? employerUpdate : adminUpdate;
  const roles = useJobRoles();

  const [title, setTitle] = React.useState(initial?.title ?? "");
  const [companyName, setCompanyName] = React.useState(initial?.company_name ?? "");
  const [logoUrl, setLogoUrl] = React.useState(initial?.company_logo_url ?? "");
  const [website, setWebsite] = React.useState(initial?.company_website ?? "");
  const [jobRoleId, setJobRoleId] = React.useState<string>(initial?.job_role_id ? String(initial.job_role_id) : "none");
  const [category, setCategory] = React.useState(initial?.category ?? "");
  const [location, setLocation] = React.useState(initial?.location ?? "");
  const [workplaceType, setWorkplaceType] = React.useState(initial?.workplace_type ?? "on_site");
  const [employmentType, setEmploymentType] = React.useState(initial?.employment_type ?? "full_time");
  const [seniority, setSeniority] = React.useState(initial?.seniority ?? "");
  const [description, setDescription] = React.useState(initial?.description ?? "");
  const [responsibilities, setResponsibilities] = React.useState((initial?.responsibilities ?? []).join("\n"));
  const [requirements, setRequirements] = React.useState((initial?.requirements ?? []).join("\n"));
  const [skills, setSkills] = React.useState((initial?.skills ?? []).join(", "));
  const [salaryMin, setSalaryMin] = React.useState(initial?.salary_min != null ? String(initial.salary_min) : "");
  const [salaryMax, setSalaryMax] = React.useState(initial?.salary_max != null ? String(initial.salary_max) : "");
  const [salaryCurrency, setSalaryCurrency] = React.useState(initial?.salary_currency ?? "BDT");
  const [salaryPeriod, setSalaryPeriod] = React.useState(initial?.salary_period ?? "monthly");
  const [externalUrl, setExternalUrl] = React.useState(initial?.external_apply_url ?? "");
  const [deadline, setDeadline] = React.useState(initial?.application_deadline ?? "");
  const [isFeatured, setIsFeatured] = React.useState(initial?.is_featured ?? false);

  const [fieldErrors, setFieldErrors] = React.useState<Record<string, string>>({});
  const [formError, setFormError] = React.useState<string | null>(null);
  const pending = isEmployer
    ? employerCreate.isPending || employerUpdate.isPending
    : adminCreate.isPending || adminUpdate.isPending;

  function validate(): JobPostingPayload | null {
    const errors: Record<string, string> = {};
    if (!title.trim()) errors.title = "A job title is required.";
    if (!companyName.trim()) errors.companyName = "The company name is required.";
    if (!location.trim()) errors.location = "A location is required (use “Remote (Bangladesh)” where it fits).";
    if (!description.trim()) errors.description = "A description is required — it is what candidates read.";
    for (const [key, value, label] of [
      ["externalUrl", externalUrl, "External application URL"],
      ["logoUrl", logoUrl, "Company logo URL"],
      ["website", website, "Company website"],
    ] as const) {
      if (value.trim() && !isHttpUrl(value.trim())) {
        errors[key] = `${label} must be a full http:// or https:// URL.`;
      }
    }
    const min = salaryMin ? Number(salaryMin) : null;
    const max = salaryMax ? Number(salaryMax) : null;
    if (min != null && min < 0) errors.salaryMin = "Salary cannot be negative.";
    if (max != null && max < 0) errors.salaryMax = "Salary cannot be negative.";
    if (min != null && max != null && min > max) errors.salaryMax = "Maximum salary must be at least the minimum.";
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return null;

    return {
      title: title.trim(),
      company_name: companyName.trim(),
      company_logo_url: logoUrl.trim() || null,
      company_website: website.trim() || null,
      job_role_id: jobRoleId === "none" ? null : Number(jobRoleId),
      category: category.trim(),
      location: location.trim(),
      workplace_type: workplaceType,
      employment_type: employmentType,
      seniority: seniority.trim() || null,
      description: description.trim(),
      responsibilities: linesToList(responsibilities),
      requirements: linesToList(requirements),
      skills: skills.split(",").map((s) => s.trim()).filter(Boolean),
      salary_min: min,
      salary_max: max,
      salary_currency: salaryCurrency.trim().toUpperCase() || "BDT",
      salary_period: salaryPeriod,
      external_apply_url: externalUrl.trim() || null,
      application_deadline: deadline || null,
      is_featured: isEmployer ? false : isFeatured,
    };
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setFormError(null);
    const payload = validate();
    if (!payload) return;
    try {
      if (isEdit && initial) {
        await update.mutateAsync({ id: initial.id, body: payload });
        toast(
          isEmployer
            ? { title: "Changes submitted for review", description: "An administrator will review the updated posting before it is published." }
            : { title: "Posting updated", description: "Your changes are live in the admin panel and on the board." },
        );
        onSaved(initial.id);
      } else {
        const created = await create.mutateAsync(payload);
        toast(
          isEmployer
            ? { title: "Posting submitted for review", description: "An administrator will check it before it appears on the job board." }
            : { title: "Draft posting created", description: "Review it, then publish when it is ready for candidates." },
        );
        onSaved(created.id);
      }
    } catch (err) {
      setFormError(errorMessage(err, "The posting could not be saved."));
    }
  }

  const field = (id: string) =>
    fieldErrors[id] ? (
      <p className="text-sm text-destructive" role="alert">{fieldErrors[id]}</p>
    ) : null;

  const inputCls = "space-y-2";

  return (
    <form onSubmit={onSubmit} className="space-y-6" noValidate>
      {formError ? (
        <Alert variant="destructive">
          <AlertDescription>{formError}</AlertDescription>
        </Alert>
      ) : null}

      {isEmployer ? (
        <Alert>
          <AlertDescription>
            Employer postings are reviewed by a moderator before they appear on the board. Editing a submitted or published posting sends it back for review.
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        <div className={inputCls}>
          <Label htmlFor="posting-title">Job title *</Label>
          <Input id="posting-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Machine Learning Engineer" maxLength={160} />
          {field("title")}
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-company">Company name *</Label>
          <Input id="posting-company" value={companyName} onChange={(e) => setCompanyName(e.target.value)} placeholder="Dhaka Data Labs" maxLength={160} />
          {field("companyName")}
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-logo">Company logo URL (optional)</Label>
          <Input id="posting-logo" value={logoUrl} onChange={(e) => setLogoUrl(e.target.value)} placeholder="https://…/logo.png" />
          {field("logoUrl")}
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-website">Company website (optional)</Label>
          <Input id="posting-website" value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="https://company.example" />
          {field("website")}
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-location">Location *</Label>
          <Input id="posting-location" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Dhaka" maxLength={160} />
          {field("location")}
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-category">Category</Label>
          <Input id="posting-category" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Leave blank to use the linked role's family" maxLength={80} />
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <div className={inputCls}>
          <Label htmlFor="posting-workplace">Workplace type</Label>
          <Select value={workplaceType} onValueChange={(v) => setWorkplaceType(v as typeof workplaceType)}>
            <SelectTrigger id="posting-workplace"><SelectValue /></SelectTrigger>
            <SelectContent>
              {Object.entries(WORKPLACE_LABELS).map(([value, label]) => (
                <SelectItem key={value} value={value}>{label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-employment">Employment type</Label>
          <Select value={employmentType} onValueChange={(v) => setEmploymentType(v as typeof employmentType)}>
            <SelectTrigger id="posting-employment"><SelectValue /></SelectTrigger>
            <SelectContent>
              {Object.entries(EMPLOYMENT_LABELS).map(([value, label]) => (
                <SelectItem key={value} value={value}>{label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-seniority">Seniority (optional)</Label>
          <Input id="posting-seniority" value={seniority} onChange={(e) => setSeniority(e.target.value)} placeholder="Mid-level, Senior, Entry…" maxLength={40} />
        </div>
      </div>

      <fieldset className="space-y-3 rounded-lg border p-4">
        <legend className="px-1 text-sm font-medium">Salary (optional — leave blank to hide)</legend>
        <div className="grid gap-4 sm:grid-cols-4">
          <div className={inputCls}>
            <Label htmlFor="posting-salary-min">Minimum</Label>
            <Input id="posting-salary-min" type="number" min={0} inputMode="numeric" value={salaryMin} onChange={(e) => setSalaryMin(e.target.value)} placeholder="80000" />
            {field("salaryMin")}
          </div>
          <div className={inputCls}>
            <Label htmlFor="posting-salary-max">Maximum</Label>
            <Input id="posting-salary-max" type="number" min={0} inputMode="numeric" value={salaryMax} onChange={(e) => setSalaryMax(e.target.value)} placeholder="120000" />
            {field("salaryMax")}
          </div>
          <div className={inputCls}>
            <Label htmlFor="posting-salary-currency">Currency</Label>
            <Input id="posting-salary-currency" value={salaryCurrency} onChange={(e) => setSalaryCurrency(e.target.value)} maxLength={3} />
          </div>
          <div className={inputCls}>
            <Label htmlFor="posting-salary-period">Period</Label>
            <Select value={salaryPeriod} onValueChange={(v) => setSalaryPeriod(v as typeof salaryPeriod)}>
              <SelectTrigger id="posting-salary-period"><SelectValue /></SelectTrigger>
              <SelectContent>
                {Object.entries(SALARY_PERIODS).map(([value, label]) => (
                  <SelectItem key={value} value={value}>{label}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
      </fieldset>

      <div className="grid gap-4 md:grid-cols-2">
        <div className={inputCls}>
          <Label htmlFor="posting-role">Link to a career role (for match scores)</Label>
          <Select value={jobRoleId} onValueChange={setJobRoleId}>
            <SelectTrigger id="posting-role"><SelectValue placeholder="No linked role" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="none">No linked role</SelectItem>
              {(roles.data?.items ?? []).map((role) => (
                <SelectItem key={role.id} value={String(role.id)}>{role.title} — {role.family}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">
            Linked postings show each candidate an explainable match % from the recommendation engine.
          </p>
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-deadline">Application deadline (optional)</Label>
          <Input id="posting-deadline" type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          <p className="text-xs text-muted-foreground">After this date the posting leaves the board automatically.</p>
        </div>
      </div>

      <div className={inputCls}>
        <Label htmlFor="posting-external">External application URL</Label>
        <Input id="posting-external" value={externalUrl} onChange={(e) => setExternalUrl(e.target.value)} placeholder="https://company.example/careers/apply" />
        {field("externalUrl")}
        <p className="text-xs text-muted-foreground">
          Leave blank to take applications inside CareerLens. With a URL, “Apply Now” records the application
          here, warns the candidate they are leaving, then opens your page.
        </p>
      </div>

      <div className={inputCls}>
        <Label htmlFor="posting-description">Description *</Label>
        <Textarea id="posting-description" value={description} onChange={(e) => setDescription(e.target.value)} rows={6} maxLength={12000} placeholder="What the team does, what the role owns, and why it matters…" />
        {field("description")}
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className={inputCls}>
          <Label htmlFor="posting-responsibilities">Responsibilities (one per line)</Label>
          <Textarea id="posting-responsibilities" value={responsibilities} onChange={(e) => setResponsibilities(e.target.value)} rows={5} />
        </div>
        <div className={inputCls}>
          <Label htmlFor="posting-requirements">Requirements (one per line)</Label>
          <Textarea id="posting-requirements" value={requirements} onChange={(e) => setRequirements(e.target.value)} rows={5} />
        </div>
      </div>

      <div className={inputCls}>
        <Label htmlFor="posting-skills">Skills shown on the posting (comma-separated)</Label>
        <Input id="posting-skills" value={skills} onChange={(e) => setSkills(e.target.value)} placeholder="Python, FastAPI, PostgreSQL" />
      </div>

      {isEmployer ? null : (
        <div className="flex items-center gap-3">
          <Switch id="posting-featured" checked={isFeatured} onCheckedChange={setIsFeatured} />
          <Label htmlFor="posting-featured">Feature this posting at the top of the board</Label>
        </div>
      )}

      <div className="flex flex-wrap gap-2 pt-2">
        <Button type="submit" disabled={pending}>
          {pending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : null}
          {isEmployer
            ? isEdit
              ? "Save and resubmit for review"
              : "Submit posting for review"
            : isEdit
              ? "Save changes"
              : "Create draft posting"}
        </Button>
      </div>
    </form>
  );
}
