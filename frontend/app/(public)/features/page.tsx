import type { Metadata } from "next";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/shared/PageHeader";

export const metadata: Metadata = { title: "Features" };

/**
 * Features.
 *
 * Ported from the predecessor's `Features.tsx`, and rewritten to describe what the
 * shipped system actually does. The old page described a career quiz and a chatbot;
 * neither exists in CareerLens AI, and a features page that lists features the
 * product does not have is worse than no page.
 */
const modules = [
  {
    title: "Authentication",
    description: "Register, log in, log out, and refresh, with JWT bearer tokens and enforced user/admin roles. Every write requires a valid token, and every user-owned read is scoped by user id in the query itself.",
    points: ["bcrypt password hashing", "Case-insensitive unique email", "Explicit token expiry", "Admin role gate on every admin route"],
  },
  {
    title: "Profile",
    description: "Headline, career goal, bio, location, years of experience, preferred role family, and links. Create, read, edit, and delete — with the delete scoped to the profile row so the account and its other modules survive.",
    points: ["Full C/R/U/D", "Partial updates that distinguish absent from null", "URL validation on every link", "Live child counts in one request"],
  },
  {
    title: "Skills",
    description: "Add skills from a curated taxonomy of 250 skills across 100 career roles, each with proficiency from 1 to 5. Search matches aliases, so typing 'sklearn' finds Scikit-learn.",
    points: ["250 skills, 1,016 normalised surface forms", "Proficiency 1–5 with a written rubric", "Provenance: manual, CV-extracted, or earned by completing a roadmap task", "Bulk confirmation of detected skills"],
  },
  {
    title: "Projects, education, certifications",
    description: "Record what you have built and what you have studied. Project tech stacks are canonicalised through the taxonomy, so 'sklearn' and 'Scikit-learn' cannot become two different facts.",
    points: ["Full C/R/U/D on all three", "Ownership enforced in the query", "Date and year-range validation", "Unrecognised technologies flagged, not discarded"],
  },
  {
    title: "AI resume analysis",
    description: "Upload a PDF or DOCX. Text is extracted, matched against the taxonomy with spaCy phrase matching, and shown to you for confirmation before anything is saved. A scanned PDF says so clearly instead of reporting zero skills. The same upload carries a deterministic ATS readability report — contact details, recognised sections, quantified results and filler phrases, each check showing its evidence.",
    points: ["PDF and DOCX, 5 MB limit", "Extension and content type both validated", "Detected skills staged, never auto-saved", "Idempotent confirmation", "ATS readability report with per-check evidence"],
  },
  {
    title: "AI job matching",
    description: "A ranked list of AI/ML roles with a compatibility percentage that decomposes into its two components, plus the matched and missing skills with their weights.",
    points: ["0.6 × coverage + 0.4 × cosine", "Every role explained", "Zero-match roles kept, not hidden", "Stored runs, immutable and re-readable"],
  },
  {
    title: "Skill-gap analysis",
    description: "Pick any target role and see the required skills minus yours, ordered strictly by that role's importance weight, banded into critical, important, and desirable.",
    points: ["Descending weight order", "Tier badges at 0.8 and 0.5", "Matched skills with your proficiency", "Reads confirmed skills only"],
  },
  {
    title: "Learning roadmaps that close the loop",
    description: "Generate a four- or six-week plan for a role from your verified skill gaps, work through it task by task, and record the skill each completed task earned — at a proficiency you claim yourself. Re-running recommendations then shows the measured change in your run history.",
    points: ["Tasks target only engine-verified gaps", "Verified learning resources only — the model never sees a URL", "Completed task → confirmed skill, user-confirmed proficiency", "Score trend across your stored runs"],
  },
  {
    title: "Job board, tracker & alerts",
    description: "Browse live vacancies whose match score is the engine's own number for the linked role — matched and missing skills shown, never a black box. Track any job, including ones found elsewhere, through your own pipeline with contacts and follow-up dates, save searches for email alerts, and generate a tailored resume pack per posting from your confirmed record.",
    points: ["Explainable posting match, or no score at all", "Personal tracker: stages, contacts, follow-ups, notes", "Saved-search alerts on publish, plus live matches on demand", "Tailored resume pack — missing skills reported, never claimed"],
  },
  {
    title: "Optional AI career assistant",
    description: "A conversational mentor grounded in your own record, in English or Bangla, plus a job-description analyser, a truthful CV advisor and a rubric-scored mock interview. The engine still owns every number: the model cannot invent a skill, a link or a line of your history. Bring your own provider key, or self-host with a local model.",
    points: ["Off unless a provider is configured", "BYOK: Groq, OpenAI, OpenRouter, Together, DeepSeek, Ollama…", "Keys encrypted at rest, never returned by the API", "Core features identical with no provider at all"],
  },
  {
    title: "Admin knowledge base",
    description: "An in-app panel for maintaining job roles, their required skills, and each skill's importance weight — with validation, conflict handling, and a live tier badge as the weight moves.",
    points: ["Role CRUD", "Atomic skill-set replacement", "Taxonomy maintenance with alias-collision checks", "Real aggregates, never invented numbers"],
  },
];

export default function FeaturesPage() {
  return (
    <div className="container mx-auto space-y-8 px-4 py-12">
      <PageHeader
        title="Features"
        description="Everything described here is implemented, tested, and reachable from this application."
      />

      <div className="grid gap-6 md:grid-cols-2">
        {modules.map((module) => (
          <Card key={module.title}>
            <CardHeader>
              <CardTitle>{module.title}</CardTitle>
              <CardDescription>{module.description}</CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                {module.points.map((point) => (
                  <li key={point}>{point}</li>
                ))}
              </ul>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Optional: the AI assistant</CardTitle>
          <CardDescription>Off by default, and nothing depends on it</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-sm text-muted-foreground">
          <p>
            If a provider is configured — by the deployment, or by you in LLM settings with
            your own key — the mentor, roadmaps, job-description analyser, CV advisor and
            mock interview become available. With no provider they answer{" "}
            <code className="rounded bg-muted px-1 py-0.5 text-xs">503</code> and nothing
            else changes. The assistant explains and sequences; the deterministic engine
            still decides every number.
          </p>
        </CardContent>
      </Card>

      <div className="flex justify-center pt-4">
        <Button asChild size="lg">
          <Link href="/register">Try it with your own CV</Link>
        </Button>
      </div>
    </div>
  );
}
