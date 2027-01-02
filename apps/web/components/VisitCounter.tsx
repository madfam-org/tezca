'use client';

import { useEffect, useRef } from 'react';
import { usePathname } from 'next/navigation';
import { countedPath, otherSite, VISITS_HOST, VISITS_PATH, websiteId, type Visit } from '@/lib/visits';

function refusesToBeCounted(): boolean {
    const browser = navigator as Navigator & { globalPrivacyControl?: boolean };
    return browser.doNotTrack === '1' || browser.globalPrivacyControl === true;
}

/** Tells this site's server which page was opened. Draws nothing. */
export function VisitCounter() {
    const pathname = usePathname();
    const arrived = useRef(false);

    useEffect(() => {
        if (!websiteId() || window.location.hostname !== VISITS_HOST || refusesToBeCounted()) return;
        const path = countedPath(pathname);
        if (!path) return;
        const visit: Visit = {
            path,
            // Only the first page of a visit has a site it comes from.
            from: arrived.current ? undefined : otherSite(document.referrer),
            screen: `${window.screen.width}x${window.screen.height}`,
            language: navigator.language,
        };
        arrived.current = true;
        fetch(VISITS_PATH, { method: 'POST', body: JSON.stringify(visit), keepalive: true }).catch(() => {});
    }, [pathname]);

    return null;
}
