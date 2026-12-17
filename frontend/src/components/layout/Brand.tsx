import Link from "next/link";
import { Brain } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * The wordmark: a fixed-navy tile with the lens mark, so it reads the same
 * on the page background, in the sidebar, and on the navy footer.
 *
 * `onDark` is for surfaces that stay navy in both themes (the footer),
 * where the theme's `primary` colour cannot be used for text.
 */
export function Brand({
  href,
  onDark = false,
  /** Hide the wordmark below 400px so the icon alone carries the header on narrow screens. */
  compactOnSmall = false,
  className,
}: {
  href: string;
  onDark?: boolean;
  compactOnSmall?: boolean;
  className?: string;
}) {
  return (
    <Link href={href} className={cn("flex items-center gap-2.5 whitespace-nowrap font-semibold", className)}>
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy text-white shadow-sm">
        <Brain className="h-5 w-5" aria-hidden="true" />
      </span>
      <span
        className={cn(
          "tracking-tight",
          onDark ? "text-white" : "text-foreground",
          compactOnSmall && "max-[399px]:hidden",
        )}
      >
        CareerLens{" "}
        <span className={onDark ? "text-blue-300" : "text-primary"}>AI</span>
      </span>
    </Link>
  );
}
