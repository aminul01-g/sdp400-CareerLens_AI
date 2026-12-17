import type { JobPostingSummary } from "@/lib/api/types";

export const EMPLOYMENT_LABELS: Record<string, string> = {
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  internship: "Internship",
  freelance: "Freelance",
};

export const WORKPLACE_LABELS: Record<string, string> = {
  on_site: "On-site",
  hybrid: "Hybrid",
  remote: "Remote",
};

export const SALARY_PERIOD_SUFFIX: Record<string, string> = {
  monthly: "/month",
  annual: "/year",
  hourly: "/hour",
};

const CURRENCY_SYMBOLS: Record<string, string> = {
  BDT: "৳",
  USD: "$",
  EUR: "€",
  GBP: "£",
};

export function formatSalary(posting: Pick<JobPostingSummary, "salary_min" | "salary_max" | "salary_currency" | "salary_period">): string | null {
  const { salary_min: min, salary_max: max, salary_currency: currency, salary_period: period } = posting;
  if (min == null && max == null) return null;
  const symbol = CURRENCY_SYMBOLS[currency] ?? `${currency} `;
  const fmt = (value: number) =>
    `${symbol}${new Intl.NumberFormat("en", { maximumFractionDigits: 0 }).format(value)}`;
  const suffix = SALARY_PERIOD_SUFFIX[period] ?? "";
  if (min != null && max != null && min !== max) return `${fmt(min)} – ${fmt(max)}${suffix}`;
  return `${fmt((min ?? max) as number)}${suffix}`;
}

export function deadlineInfo(posting: Pick<JobPostingSummary, "application_deadline" | "is_expired" | "status">): { label: string; urgent: boolean } | null {
  if (posting.status === "closed") return { label: "Closed", urgent: true };
  if (posting.is_expired) return { label: "Deadline passed", urgent: true };
  if (!posting.application_deadline) return null;
  const deadline = new Date(`${posting.application_deadline}T23:59:59`);
  const days = Math.ceil((deadline.getTime() - Date.now()) / 86_400_000);
  if (days <= 0) return { label: "Deadline passed", urgent: true };
  if (days === 1) return { label: "Closes tomorrow", urgent: true };
  if (days <= 7) return { label: `Closes in ${days} days`, urgent: true };
  return {
    label: `Apply by ${deadline.toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" })}`,
    urgent: false,
  };
}

export function postedLabel(iso: string | null): string | null {
  if (!iso) return null;
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
  if (days <= 0) return "Posted today";
  if (days === 1) return "Posted yesterday";
  if (days < 30) return `Posted ${days}d ago`;
  return `Posted ${new Date(iso).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" })}`;
}

export function matchTone(scorePct: number): string {
  if (scorePct >= 70) return "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30";
  // amber-800, not 700: 700 on the 15% tint measures under 4.5:1 and axe
  // flags the badge (see the dashboard run in `e2e/a11y.spec.ts`).
  if (scorePct >= 40) return "bg-amber-500/15 text-amber-800 dark:text-amber-400 border-amber-500/30";
  return "bg-muted text-muted-foreground border-border";
}
