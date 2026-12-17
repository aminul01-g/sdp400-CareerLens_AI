/**
 * Site footer.
 *
 * Fixed navy in both themes (see the `navy` colours in `tailwind.config.ts`),
 * so the page ends on the same note however the reader's OS is set. Text on
 * it is white and slate-300, both comfortably over 4.5:1 on navy-deep.
 */
import Link from "next/link";
import { Brand } from "@/components/layout/Brand";

const productLinks = [
  { href: "/features", label: "Features" },
  { href: "/jobs", label: "Job board" },
  { href: "/dashboard", label: "Dashboard" },
  { href: "/recommendations", label: "Recommendations" },
  { href: "/skill-gap", label: "Skill Gap" },
];

const resourceLinks = [
  { href: "/about", label: "About" },
  { href: "/feedback", label: "Feedback" },
  { href: "/register", label: "Create an account" },
];

const linkClassName =
  "text-sm text-slate-300 transition-colors hover:text-white hover:underline hover:underline-offset-4";

export function Footer() {
  return (
    <footer className="bg-navy-deep text-white">
      <div className="container mx-auto px-4 py-14">
        <div className="grid gap-10 md:grid-cols-4">
          <div className="space-y-4 md:col-span-2">
            <Brand href="/" onDark />
            <p className="max-w-sm text-sm leading-relaxed text-slate-300">
              An AI-powered job and career recommendation system. Build a profile, upload
              your CV, and get a ranked list of roles with an explained compatibility
              score and a prioritised skill-gap report — every number shown with its
              working.
            </p>
          </div>

          <nav className="space-y-3.5" aria-label="Product">
            <p className="text-sm font-semibold text-white">Product</p>
            <ul className="space-y-2.5">
              {productLinks.map((link) => (
                <li key={link.href}>
                  <Link href={link.href} className={linkClassName}>
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>

          <nav className="space-y-3.5" aria-label="Resources">
            <p className="text-sm font-semibold text-white">Resources</p>
            <ul className="space-y-2.5">
              {resourceLinks.map((link) => (
                <li key={link.href}>
                  <Link href={link.href} className={linkClassName}>
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="mt-10 flex flex-col gap-2 border-t border-white/15 pt-6 text-sm text-slate-300 sm:flex-row sm:items-center sm:justify-between">
          <p>© {new Date().getFullYear()} CareerLens AI — SDP400, BUBT.</p>
          <p>
            Built with Next.js, FastAPI, PostgreSQL, scikit-learn, and spaCy. The matching
            engine uses unsupervised similarity and rule-based weighting — no trained
            classifier.
          </p>
        </div>
      </div>
    </footer>
  );
}

export default Footer;
