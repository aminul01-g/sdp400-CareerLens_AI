/**
 * Guarded application shell.
 *
 * A **server** component: the real session check happens here, by calling the API
 * with the request's cookies forwarded. `src/middleware.ts` only checks token
 * presence (the Edge runtime cannot read `localStorage`), so this is the check that
 * actually decides whether to render.
 *
 * A cookie without a valid session produces a redirect rather than a broken shell.
 */
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { AppShell } from "@/components/layout/AppShell";
import { API_BASE_URL, TOKEN_COOKIE } from "@/lib/api/config";

async function hasValidSession(): Promise<boolean> {
  const token = (await cookies()).get(TOKEN_COOKIE)?.value;
  if (!token) return false;
  try {
    const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    return response.ok;
  } catch {
    // The API being unreachable must not render an authenticated shell that will
    // fail every subsequent request; treat it as signed out and let the client
    // surface the connection error.
    return false;
  }
}

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  if (!(await hasValidSession())) redirect("/login");

  return <AppShell variant="app">{children}</AppShell>;
}
