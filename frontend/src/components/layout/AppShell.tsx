"use client";

/**
 * The signed-in shell: sidebar on wide screens, drawer below `lg`.
 *
 * This replaces the old top header for app and admin screens. That header
 * carried thirteen links and only showed them at `2xl` (1536px and up);
 * below that width every destination hid behind a hamburger, and the admin
 * links swapped in for the user links depending on where you happened to
 * be standing. A sidebar groups the same routes into the sections people
 * actually think in — overview, profile, career tools, account — and is
 * visible as soon as there is room for it.
 *
 * The public pages keep the slim top header (`Header.tsx`): they have three
 * links, not thirteen.
 *
 * The session check stays in the server layouts (`app/(app)/layout.tsx`,
 * `app/(admin)/layout.tsx`); this component only renders navigation.
 */
import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ArrowLeft,
  Award,
  Briefcase,
  Building2,
  ClipboardList,
  FileSearch,
  FileText,
  Flag,
  FolderGit2,
  Gauge,
  GraduationCap,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  MessagesSquare,
  MessageSquare,
  Plus,
  Route,
  ScrollText,
  Settings,
  Shield,
  Sparkles,
  Tags,
  Target,
  TrendingUp,
  User,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { Brand } from "@/components/layout/Brand";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { SkipLink } from "@/components/shared/SkipLink";
import { useAuth } from "@/components/providers/AuthProvider";
import { cn } from "@/lib/utils";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
}

interface NavGroup {
  heading: string;
  items: NavItem[];
}

const appGroups: NavGroup[] = [
  {
    heading: "Overview",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { href: "/jobs", label: "Job board", icon: Briefcase },
      { href: "/recommendations", label: "Recommendations", icon: Sparkles },
    ],
  },
  {
    heading: "My profile",
    items: [
      { href: "/profile", label: "Profile", icon: User },
      { href: "/skills", label: "Skills", icon: Target },
      { href: "/projects", label: "Projects", icon: FolderGit2 },
      { href: "/education", label: "Education", icon: GraduationCap },
      { href: "/certifications", label: "Certifications", icon: Award },
      { href: "/resume", label: "Resume & CV", icon: FileText },
    ],
  },
  {
    heading: "Career tools",
    items: [
      { href: "/skill-gap", label: "Skill gap", icon: TrendingUp },
      { href: "/mentor", label: "AI mentor", icon: MessagesSquare },
      { href: "/roadmaps", label: "Learning roadmaps", icon: Route },
      { href: "/job-analysis", label: "Job analysis", icon: FileSearch },
      { href: "/interview", label: "Mock interview", icon: ClipboardList },
      { href: "/tracker", label: "Job tracker", icon: ListChecks },
    ],
  },
  {
    heading: "Account",
    items: [
      { href: "/settings", label: "LLM settings", icon: Settings },
      { href: "/feedback", label: "Feedback", icon: MessageSquare },
    ],
  },
];

const employerGroups: NavGroup[] = [
  {
    heading: "Employer",
    items: [
      { href: "/employer", label: "My postings", icon: Briefcase },
      { href: "/employer/new", label: "Post a job", icon: Plus },
    ],
  },
  {
    heading: "Account",
    items: [
      { href: "/settings", label: "LLM settings", icon: Settings },
      { href: "/feedback", label: "Feedback", icon: MessageSquare },
    ],
  },
];

const adminGroups: NavGroup[] = [
  {
    heading: "Administration",
    items: [
      { href: "/admin", label: "Overview", icon: LayoutDashboard },
      { href: "/admin/postings", label: "Job postings", icon: Briefcase },
      { href: "/admin/reports", label: "Posting reports", icon: Flag },
      { href: "/admin/jobs", label: "Job roles", icon: Building2 },
      { href: "/admin/taxonomy", label: "Taxonomy", icon: Tags },
      { href: "/admin/users", label: "Users", icon: Users },
      { href: "/admin/feedback", label: "Feedback", icon: MessagesSquare },
      { href: "/admin/audit", label: "Audit log", icon: ScrollText },
      { href: "/admin/evaluation", label: "Evaluation", icon: Gauge },
    ],
  },
];

/** Section index pages match exactly; everything else matches its children too. */
const exactHrefs = new Set(["/", "/dashboard", "/admin", "/employer"]);

function isActive(pathname: string, href: string): boolean {
  if (exactHrefs.has(href)) return pathname === href;
  return pathname === href || pathname.startsWith(`${href}/`);
}

function SidebarColumn({
  variant,
  onNavigate,
  onClose,
}: {
  variant: "app" | "admin";
  onNavigate?: () => void;
  onClose?: () => void;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, isAdmin, isEmployer, logout } = useAuth();

  async function handleSignOut() {
    await logout();
    router.push("/login");
  }

  const groups =
    variant === "admin" ? adminGroups : isEmployer ? employerGroups : appGroups;
  const homeHref =
    variant === "admin" ? "/admin" : isEmployer ? "/employer" : "/dashboard";

  return (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      <div className="flex h-16 items-center justify-between border-b border-sidebar-border px-5">
        <Brand href={homeHref} />
        {onClose ? (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
            className="flex h-9 w-9 items-center justify-center rounded-lg hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      <nav aria-label={variant === "admin" ? "Admin" : "Main"} className="flex-1 overflow-y-auto px-3 py-5">
        <div className="space-y-6">
          {groups.map((group) => (
            <div key={group.heading} className="space-y-1">
              <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-widest text-muted-foreground">
                {group.heading}
              </p>
              <ul className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = isActive(pathname, item.href);
                  return (
                    <li key={item.href}>
                      <Link
                        href={item.href}
                        onClick={onNavigate}
                        aria-current={active ? "page" : undefined}
                        className={cn(
                          "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                          active
                            ? "bg-sidebar-primary text-sidebar-primary-foreground shadow-sm"
                            : "text-sidebar-foreground/85 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                        )}
                      >
                        <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />
                        {item.label}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}

          {variant === "admin" ? (
            <div className="space-y-1">
              <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-widest text-muted-foreground">
                Signed in as
              </p>
              <Link
                href="/dashboard"
                onClick={onNavigate}
                className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-sidebar-foreground/85 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
              >
                <ArrowLeft className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />
                Back to the app
              </Link>
            </div>
          ) : isAdmin ? (
            <div className="space-y-1">
              <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-widest text-muted-foreground">
                Admin
              </p>
              <Link
                href="/admin"
                onClick={onNavigate}
                aria-current={isActive(pathname, "/admin") ? "page" : undefined}
                className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-sidebar-foreground/85 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
              >
                <Shield className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />
                Admin panel
              </Link>
            </div>
          ) : null}
        </div>
      </nav>

      {user ? (
        <div className="border-t border-sidebar-border px-4 py-4">
          <div className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-sm font-semibold text-primary"
            >
              {user.name.trim().charAt(0).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-sidebar-foreground">{user.name}</p>
              <p className="truncate text-xs text-muted-foreground">{user.email}</p>
            </div>
            <ThemeToggle />
          </div>
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="mt-3 flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-destructive transition-colors hover:bg-sidebar-accent"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Sign out
          </button>
        </div>
      ) : null}
    </div>
  );
}

export function AppShell({
  variant,
  children,
}: {
  variant: "app" | "admin";
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const { user } = useAuth();
  const [drawerOpen, setDrawerOpen] = React.useState(false);

  // Close the drawer on navigation, on Escape, and lock body scroll while open.
  React.useEffect(() => setDrawerOpen(false), [pathname]);
  React.useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    document.addEventListener("keydown", onKeyDown);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [drawerOpen]);

  const homeHref =
    variant === "admin" ? "/admin" : user?.role === "employer" ? "/employer" : "/dashboard";

  return (
    <div className="flex min-h-screen">
      <SkipLink />

      <aside className="sticky top-0 hidden h-screen w-72 shrink-0 border-r border-sidebar-border lg:block">
        <SidebarColumn variant={variant} />
      </aside>

      {drawerOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <button
            type="button"
            aria-label="Close navigation"
            className="absolute inset-0 bg-navy-ink/60"
            onClick={() => setDrawerOpen(false)}
          />
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="relative w-80 max-w-[85vw] shadow-strong"
          >
            <SidebarColumn
              variant={variant}
              onNavigate={() => setDrawerOpen(false)}
              onClose={() => setDrawerOpen(false)}
            />
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-40 flex h-16 items-center gap-3 border-b bg-background/95 px-4 backdrop-blur supports-[backdrop-filter]:bg-background/80 lg:hidden">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-expanded={drawerOpen}
            aria-label="Open navigation"
            className="flex h-10 w-10 items-center justify-center rounded-lg hover:bg-accent hover:text-accent-foreground"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>
          <Brand href={homeHref} compactOnSmall />
          <div className="ml-auto">
            <ThemeToggle />
          </div>
        </header>

        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-8 sm:px-6 lg:px-8"
        >
          {children}
        </main>

        <footer className="border-t">
          <div className="mx-auto flex w-full max-w-[1400px] flex-col gap-1 px-4 py-5 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
            <p>© {new Date().getFullYear()} CareerLens AI — SDP400, BUBT.</p>
            <p>Explainable matching — every score shows its working.</p>
          </div>
        </footer>
      </div>
    </div>
  );
}
