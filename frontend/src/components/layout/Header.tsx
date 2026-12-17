"use client";

/**
 * Public header.
 *
 * Signed-in screens use the sidebar shell (`AppShell.tsx`); this header is
 * for the pages anyone can open — the landing page, the job board, the auth
 * forms. It therefore carries only the three public destinations, plus the
 * account menu when signed in. The thirteen app routes live in the sidebar,
 * where they do not need a 1536px viewport to be reachable.
 *
 * The admin group is a client-side affordance only. The real enforcement is
 * `require_role("admin")` on every `/api/admin/*` route.
 */
import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ChevronDown, LogOut, Menu, Shield, X } from "lucide-react";
import { Brand } from "@/components/layout/Brand";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAuth } from "@/components/providers/AuthProvider";
import { cn } from "@/lib/utils";

const publicNavLinks = [
  { href: "/jobs", label: "Jobs" },
  { href: "/features", label: "Features" },
  { href: "/about", label: "About" },
] as const;

export function Header() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, isAuthenticated, isAdmin, isGuest, logout, isLoading } = useAuth();
  const [mobileOpen, setMobileOpen] = React.useState(false);

  // Close the mobile menu on navigation; leaving it open hides the page the user
  // just asked for.
  React.useEffect(() => setMobileOpen(false), [pathname]);

  const isActive = (href: string) =>
    pathname === href || pathname.startsWith(`${href}/`);

  async function handleSignOut() {
    await logout();
    router.push("/login");
  }

  const homeHref = isAuthenticated ? "/dashboard" : "/";

  return (
    <>
    <header className="sticky top-0 z-40 w-full border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80">
      <div className="container mx-auto flex h-16 items-center justify-between gap-4 px-4">
        <Brand href={homeHref} compactOnSmall />

        <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
          {publicNavLinks.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              aria-current={isActive(link.href) ? "page" : undefined}
              className={cn(
                "rounded-lg px-3.5 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground",
                isActive(link.href) && "bg-accent text-accent-foreground",
              )}
            >
              {link.label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-1.5">
          <ThemeToggle />
          {isLoading ? (
            <div className="h-9 w-24 animate-pulse rounded-md bg-muted" aria-hidden="true" />
          ) : isAuthenticated && user ? (
            <>
              <Button asChild size="sm" className="hidden sm:inline-flex">
                <Link href="/dashboard">Open dashboard</Link>
              </Button>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="gap-2"
                    // The name is hidden on small viewports, so the button
                    // would otherwise have no accessible name at all.
                    aria-label={`Account menu for ${user.name}`}
                  >
                    <span className="hidden max-w-32 truncate sm:inline">{user.name}</span>
                    <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                      {user.name.trim().charAt(0).toUpperCase()}
                    </span>
                    <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-56">
                  <DropdownMenuLabel>
                    <span className="block truncate text-sm font-medium">{user.name}</span>
                    <span className="block truncate text-xs font-normal text-muted-foreground">{user.email}</span>
                  </DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem asChild>
                    <Link href="/dashboard">Dashboard</Link>
                  </DropdownMenuItem>
                  <DropdownMenuItem asChild>
                    <Link href="/profile">Profile</Link>
                  </DropdownMenuItem>
                  <DropdownMenuItem asChild>
                    <Link href="/recommendations">Recommendations</Link>
                  </DropdownMenuItem>
                  <DropdownMenuItem asChild>
                    <Link href="/settings">LLM settings</Link>
                  </DropdownMenuItem>
                  {isAdmin ? (
                    <DropdownMenuItem asChild>
                      <Link href="/admin">
                        <Shield className="mr-2 h-4 w-4" aria-hidden="true" />
                        Admin panel
                      </Link>
                    </DropdownMenuItem>
                  ) : null}
                  <DropdownMenuSeparator />
                  <DropdownMenuItem onSelect={() => void handleSignOut()} className="text-destructive focus:text-destructive">
                    <LogOut className="mr-2 h-4 w-4" aria-hidden="true" />
                    Sign out
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </>
          ) : (
            // Both auth buttons are hidden below `sm`, because at 320 CSS
            // pixels the logo, two buttons and the menu button do not fit and
            // the header overflows sideways. The browser suite measured the
            // overflow; the two links are in the mobile panel below, so
            // nothing is lost. See `frontend/e2e/reflow.spec.ts`.
            <>
              <Button asChild variant="ghost" size="sm" className="hidden sm:inline-flex">
                <Link href="/login">Log in</Link>
              </Button>
              <Button asChild size="sm" className="hidden sm:inline-flex">
                <Link href="/register">Get started</Link>
              </Button>
            </>
          )}

          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            aria-expanded={mobileOpen}
            aria-label={mobileOpen ? "Close navigation" : "Open navigation"}
            onClick={() => setMobileOpen((open) => !open)}
          >
            {mobileOpen ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
          </Button>
        </div>
      </div>

      {mobileOpen ? (
        <div className="border-t md:hidden">
          <nav className="container mx-auto flex flex-col gap-1 px-4 py-3" aria-label="Mobile">
            {publicNavLinks.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                aria-current={isActive(link.href) ? "page" : undefined}
                className={cn(
                  "rounded-lg px-3 py-2.5 text-sm font-medium hover:bg-accent",
                  isActive(link.href) && "bg-accent",
                )}
              >
                {link.label}
              </Link>
            ))}
            {!isAuthenticated ? (
              <>
                <p
                  role="heading"
                  aria-level={2}
                  className="px-3 pb-1 pt-3 text-xs font-semibold uppercase tracking-wide text-muted-foreground"
                >
                  Account
                </p>
                <Link
                  href="/login"
                  className="rounded-lg px-3 py-2.5 text-sm font-medium hover:bg-accent"
                >
                  Log in
                </Link>
                <Link
                  href="/register"
                  className="rounded-lg px-3 py-2.5 text-sm font-medium hover:bg-accent"
                >
                  Get started
                </Link>
              </>
            ) : (
              <Link
                href="/dashboard"
                className="rounded-lg px-3 py-2.5 text-sm font-medium hover:bg-accent"
              >
                Open dashboard
              </Link>
            )}
          </nav>
        </div>
      ) : null}
    </header>
      {isGuest ? (
        <div className="border-b bg-muted/60" role="status">
          <p className="container mx-auto px-4 py-2 text-center text-sm text-muted-foreground">
            You&apos;re exploring the demo as a guest — changes aren&apos;t saved.{" "}
            <Link href="/register" className="font-medium text-primary hover:underline">
              Create an account
            </Link>{" "}
            to keep your work.
          </p>
        </div>
      ) : null}
    </>
  );
}

export default Header;
