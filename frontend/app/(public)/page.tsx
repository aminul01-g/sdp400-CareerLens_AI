import Link from "next/link";
import {
  ArrowRight,
  Bot,
  Briefcase,
  Check,
  FileSearch,
  ListChecks,
  Sparkles,
  Target,
  TrendingUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const features = [
  {
    icon: ListChecks,
    title: "A real profile, not a quiz",
    body: "Skills with a proficiency from 1 to 5, projects with a tech stack, education, and certifications — all stored in normalised tables, not a comma-separated text field.",
  },
  {
    icon: FileSearch,
    title: "CV analysis that shows its work",
    body: "Upload a PDF or DOCX. We extract the text, match it against a curated taxonomy of 250 skills and their aliases, and show you every match before anything is saved.",
  },
  {
    icon: TrendingUp,
    title: "A score you can check",
    body: "Compatibility combines weighted skill coverage with TF-IDF text similarity. You see both components, both weights, and the formula — not one opaque number.",
  },
  {
    icon: Target,
    title: "A gap report, in priority order",
    body: "Pick a target role and see exactly which skills you are missing, ranked by that role's importance weight, with critical and desirable items separated.",
  },
];

const steps = [
  { title: "Create your profile", body: "Add your headline, career goal, and the skills you actually have." },
  { title: "Upload your CV", body: "Let the extractor suggest skills, then confirm or reject each one." },
  { title: "Get ranked roles", body: "See which AI/ML roles fit, and exactly why each score came out where it did." },
  { title: "Close the gap", body: "Work down the missing skills in importance order, then generate again." },
];

const stats = [
  { value: "100", label: "job roles scored" },
  { value: "250", label: "skills in the taxonomy" },
  { value: "1,234", label: "weighted requirements" },
];

const trustPoints = [
  "Every score shows its working",
  "No trained black-box model",
  "Runs on your own data",
];

export default function LandingPage() {
  return (
    <div className="flex flex-col">
      {/* Hero */}
      <section className="relative overflow-hidden border-b bg-gradient-to-b from-primary/[0.07] to-background">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-32 -top-32 h-96 w-96 rounded-full bg-primary/10 blur-3xl"
        />
        <div className="container relative mx-auto grid gap-12 px-4 py-16 md:py-24 lg:grid-cols-2 lg:items-center">
          <div className="space-y-7">
            <Badge variant="outline" className="gap-1.5 border-primary/30 bg-background/70 px-3 py-1 text-primary">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Explainable AI/ML career matching
            </Badge>
            <h1 className="max-w-xl text-balance text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl lg:text-6xl">
              Know which AI/ML role fits you — <span className="text-primary">and why</span>
            </h1>
            <p className="max-w-xl text-lg leading-relaxed text-muted-foreground">
              CareerLens AI builds a profile from your skills, projects, and CV, then ranks
              AI/ML job roles with a compatibility score it will show you the working for.
              Every match comes with the matched and missing skills behind it.
            </p>
            <div className="flex flex-wrap gap-3">
              <Button asChild size="lg">
                <Link href="/register">
                  Get started
                  <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline">
                <Link href="/features">See how it works</Link>
              </Button>
            </div>
            <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-muted-foreground">
              {trustPoints.map((point) => (
                <li key={point} className="flex items-center gap-1.5">
                  <Check className="h-4 w-4 text-primary" aria-hidden="true" />
                  {point}
                </li>
              ))}
            </ul>
            <dl className="grid max-w-lg grid-cols-3 gap-4 border-t pt-6">
              {stats.map((stat) => (
                // Term before description in the DOM, value before label on
                // screen: axe's dlitem rule requires the former.
                <div key={stat.label} className="flex flex-col">
                  <dt className="order-2 mt-0.5 text-xs leading-snug text-muted-foreground">{stat.label}</dt>
                  <dd className="order-1 text-2xl font-bold tabular-nums tracking-tight">{stat.value}</dd>
                </div>
              ))}
            </dl>
          </div>

          <ScoreExample />
        </div>
      </section>

      {/* Features */}
      <section className="container mx-auto px-4 py-16 md:py-20">
        <div className="mx-auto max-w-2xl space-y-3 text-center">
          <p className="text-xs font-semibold uppercase tracking-widest text-primary">What it does</p>
          <h2 className="text-3xl font-bold tracking-tight">Four things, each one real</h2>
          <p className="text-muted-foreground">
            Not a chatbot wrapped around a quiz — a profile, an extractor, a scoring
            engine and a gap report, each doing one job you can inspect.
          </p>
        </div>
        <div className="mt-10 grid gap-5 md:grid-cols-2">
          {features.map((feature) => (
            <Card key={feature.title} className="transition-shadow hover:shadow-medium">
              <CardHeader className="pb-3">
                <span className="mb-2 flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
                  <feature.icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <CardTitle className="text-lg">{feature.title}</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-sm leading-relaxed text-muted-foreground">{feature.body}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section className="border-y bg-muted/40">
        <div className="container mx-auto px-4 py-16 md:py-20">
          <div className="mx-auto max-w-2xl space-y-3 text-center">
            <p className="text-xs font-semibold uppercase tracking-widest text-primary">How it works</p>
            <h2 className="text-3xl font-bold tracking-tight">From first skill to a plan</h2>
          </div>
          <ol className="relative mx-auto mt-12 grid max-w-5xl gap-8 md:grid-cols-4 md:gap-6">
            <span
              aria-hidden="true"
              className="absolute left-0 right-0 top-5 hidden border-t-2 border-dashed border-primary/25 md:block"
            />
            {steps.map((step, index) => (
              <li key={step.title} className="relative space-y-3">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-navy text-sm font-bold text-white shadow-sm ring-4 ring-muted">
                  {index + 1}
                </span>
                <h3 className="font-semibold tracking-tight">{step.title}</h3>
                <p className="text-sm leading-relaxed text-muted-foreground">{step.body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Job board + AI assistant */}
      <section className="container mx-auto px-4 py-16 md:py-20">
        <div className="grid gap-5 md:grid-cols-2">
          <Card className="overflow-hidden transition-shadow hover:shadow-medium">
            <CardHeader className="pb-3">
              <span className="mb-2 flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <Briefcase className="h-5 w-5" aria-hidden="true" />
              </span>
              <CardTitle className="text-xl">A job board over the same engine</CardTitle>
              <CardDescription className="leading-relaxed">
                Real vacancies layered over the 100 roles: search, filters, salary and
                deadlines, external Apply with a confirmation before you leave, and saved
                jobs. Every linked posting shows its explainable engine match — the same
                arithmetic, not a second opinion.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/jobs">
                  Browse the job board
                  <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
                </Link>
              </Button>
            </CardContent>
          </Card>

          <Card className="overflow-hidden transition-shadow hover:shadow-medium">
            <CardHeader className="pb-3">
              <span className="mb-2 flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <Bot className="h-5 w-5" aria-hidden="true" />
              </span>
              <CardTitle className="text-xl">An optional AI career assistant</CardTitle>
              <CardDescription className="leading-relaxed">
                A mentor that answers from your own record, four- and six-week learning
                roadmaps, a job-description analyser, a truthful CV advisor and a mock
                interview with a visible rubric — in English or Bangla. It explains and
                sequences; the engine still decides every number.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/register">
                  Create an account to try it
                  <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
                </Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      </section>

      {/* Closing call to action */}
      <section className="container mx-auto px-4 pb-20">
        <div className="bg-gradient-hero rounded-3xl px-6 py-14 text-center text-white shadow-medium sm:px-12">
          <h2 className="mx-auto max-w-2xl text-balance text-3xl font-bold tracking-tight">
            Start with what you already know
          </h2>
          <p className="mx-auto mt-3 max-w-xl leading-relaxed text-slate-200">
            Add five skills and you will get a ranked list. That is enough to be useful.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Button asChild size="lg" className="bg-white text-navy-deep shadow-sm hover:bg-slate-100">
              <Link href="/register">
                Create your free account
                <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
              </Link>
            </Button>
            <Button
              asChild
              size="lg"
              variant="outline"
              className="border-white/50 bg-transparent text-white shadow-none hover:bg-white/10 hover:text-white"
            >
              <Link href="/jobs">Browse jobs first</Link>
            </Button>
          </div>
        </div>
      </section>
    </div>
  );
}

/**
 * The anatomy of a score, with the arithmetic done: 0.6 × 0.51 + 0.4 × 0.26 = 0.41.
 * The predecessor's example drew a 62% bar over those same components.
 */
function ScoreExample() {
  return (
    <Card className="relative border-primary/15 shadow-medium">
      <CardHeader className="border-b">
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle className="text-lg">Machine Learning Engineer</CardTitle>
            <CardDescription>How a compatibility score is produced</CardDescription>
          </div>
          <Badge variant="secondary">Example</Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-5 pt-6">
        <div className="space-y-2">
          <div className="flex items-baseline justify-between">
            <span className="text-sm font-medium">Compatibility</span>
            <span className="text-3xl font-bold tabular-nums tracking-tight text-primary">41%</span>
          </div>
          <div className="h-2.5 w-full overflow-hidden rounded-full bg-secondary" aria-hidden="true">
            <div className="h-full rounded-full bg-primary" style={{ width: "41%" }} />
          </div>
        </div>

        <dl className="space-y-3">
          <ComponentRow label="Weighted skill coverage" weight="0.6" value="0.51" pct={51} />
          <ComponentRow label="TF-IDF text similarity" weight="0.4" value="0.26" pct={26} />
        </dl>

        <p className="rounded-lg bg-muted px-4 py-3 text-center font-mono text-sm text-foreground">
          0.6 × 0.51 + 0.4 × 0.26 = <span className="font-bold">0.41</span>
        </p>
        <p className="text-xs leading-relaxed text-muted-foreground">
          Both components and both weights are shown on every result, because a score you
          cannot check is not an explanation.
        </p>
      </CardContent>
    </Card>
  );
}

function ComponentRow({
  label,
  weight,
  value,
  pct,
}: {
  label: string;
  weight: string;
  value: string;
  pct: number;
}) {
  // dt/dd are direct children of the dl item (a grid row here, so the label
  // and value still sit on one line): axe's dlitem rule fails any wrapper
  // in between, however innocent it looks.
  return (
    <div className="grid grid-cols-[1fr_auto] items-baseline gap-y-1.5">
      <dt className="text-sm text-muted-foreground">
        {label} <span className="text-xs">(weight ×{weight})</span>
      </dt>
      <dd className="text-sm font-semibold tabular-nums">{value}</dd>
      <div className="col-span-2 h-1.5 w-full overflow-hidden rounded-full bg-secondary" aria-hidden="true">
        <div className="h-full rounded-full bg-primary/70" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
