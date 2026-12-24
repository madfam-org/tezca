"use client";

import { Suspense, useEffect } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import posthog from "posthog-js";
import { initPostHog } from "@/lib/analytics/posthog";

/**
 * Starts PostHog and counts page views. It draws nothing.
 *
 * It reads the query string, and in a page built ahead of time Next leaves
 * everything up to the nearest `<Suspense>` for the browser to draw. So it has a
 * boundary of its own, below, and never wraps the page.
 */
function PageviewTracker() {
  const pathname = usePathname();
  const searchParams = useSearchParams();

  useEffect(() => { initPostHog(); }, []);

  useEffect(() => {
    if (posthog.__loaded) {
      posthog.capture("$pageview");
    }
  }, [pathname, searchParams]);

  return null;
}

/**
 * Until 2026-12-24 this component read the query string itself, around the whole
 * page, inside a boundary with an empty fallback. Every page built ahead of time
 * was served with no text at all: the home page's HTML held ten words.
 */
export function PostHogProvider({ children }: { children: React.ReactNode }) {
  return (
    <>
      <Suspense fallback={null}>
        <PageviewTracker />
      </Suspense>
      {children}
    </>
  );
}
