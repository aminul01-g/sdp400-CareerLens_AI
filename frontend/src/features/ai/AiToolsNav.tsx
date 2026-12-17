"use client";

/**
 * The AI tools' sub-navigation.
 *
 * The sidebar groups these screens under "Career tools" rather than listing
 * each one, so the AI features get their own navigation, which appears on
 * every AI screen and nowhere else. It is a plain list of links rather than a tab
 * component so that each one is a real URL: a learner can bookmark the job
 * analyser, and the browser's back button works.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bot, ClipboardList, FileSearch, MessagesSquare, Route, Settings } from "lucide-react";

import { cn } from "@/lib/utils";

const links = [
  { href: "/mentor", label: "Mentor", icon: MessagesSquare },
  { href: "/roadmaps", label: "Roadmaps", icon: Route },
  { href: "/job-analysis", label: "Job analysis", icon: FileSearch },
  { href: "/interview", label: "Interview", icon: ClipboardList },
  { href: "/resume/advice", label: "CV advice", icon: Bot },
  { href: "/settings", label: "LLM settings", icon: Settings },
] as const;

export function AiToolsNav() {
  const pathname = usePathname();

  return (
    <nav aria-label="AI tools" className="border-b pb-4">
      <ul className="flex flex-wrap gap-1.5">
        {links.map((link) => {
          const Icon = link.icon;
          const isActive =
            pathname === link.href || pathname.startsWith(`${link.href}/`);
          return (
            <li key={link.href}>
              <Link
                href={link.href}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "inline-flex items-center gap-2 whitespace-nowrap rounded-full border px-3.5 py-1.5 text-sm font-medium transition-colors",
                  isActive
                    ? "border-primary bg-primary text-primary-foreground shadow-sm"
                    : "border-border bg-card text-muted-foreground hover:border-primary/40 hover:text-foreground",
                )}
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                {link.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
