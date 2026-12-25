import type { ReactNode } from 'react';

const TOC_WIDTHS = ['w-4/5', 'w-3/5', 'w-5/6', 'w-2/3', 'w-3/4', 'w-4/6', 'w-5/6', 'w-3/5'];

/** What the server already knows of a law while its text loads. */
export interface LawDetailHead {
    name: string;
    /** Its category, tier and state, in words. */
    labels: string[];
}

interface LawDetailSkeletonProps {
    head?: LawDetailHead;
    /** The law's text, when the server read it: shown in place of the article placeholders. */
    text?: ReactNode;
    /**
     * False when nothing more is coming (the reader's tools could not load):
     * the placeholders that promise more are left out and nothing pulses.
     */
    pending?: boolean;
}

export function LawDetailSkeleton({ head, text, pending = true }: LawDetailSkeletonProps) {
    return (
        <div className={`min-h-screen bg-background${head ? '' : ' animate-pulse'}`}>
            {/* Header: the law's own name when the server knows it, else a skeleton */}
            <div className="border-b bg-card">
                {head ? (
                    <div className="container mx-auto px-4 py-6 sm:py-8 space-y-4">
                        <p className="text-sm text-muted-foreground">{head.labels.join(' · ')}</p>
                        <h1 className="text-xl sm:text-3xl md:text-4xl font-bold tracking-tight text-foreground">
                            {head.name}
                        </h1>
                    </div>
                ) : (
                    <div className="container mx-auto px-4 py-8">
                        <div className="flex gap-2 mb-4">
                            <div className="h-6 w-20 rounded bg-muted" />
                            <div className="h-6 w-16 rounded bg-muted" />
                        </div>
                        <div className="h-10 w-3/4 rounded bg-muted mb-4" />
                        <div className="h-4 w-48 rounded bg-muted" />
                    </div>
                )}
            </div>
            {/* Content skeleton */}
            {/* With the text in hand only the table of contents is still a placeholder, so only it pulses. */}
            <div className={`container mx-auto flex flex-col lg:flex-row gap-8 px-4 py-8${head && !text ? ' animate-pulse' : ''}`}>
                {/* TOC */}
                {pending && (
                    <aside className={`lg:w-80 flex-shrink-0${text ? ' animate-pulse' : ''}`} aria-hidden="true">
                        <div className="bg-card border rounded-lg p-4 space-y-3">
                            {TOC_WIDTHS.map((w, i) => (
                                <div key={i} className={`h-4 rounded bg-muted ${w}`} />
                            ))}
                        </div>
                    </aside>
                )}
                {/* Articles: the law's own text when the server read it, else placeholders */}
                {text ? (
                    <main className="flex-1 min-w-0">{text}</main>
                ) : (
                    <main className="flex-1 space-y-6">
                        {[...Array(4)].map((_, i) => (
                            <div key={i} className="bg-card border rounded-lg p-6 space-y-3">
                                <div className="h-5 w-32 rounded bg-muted" />
                                <div className="h-4 w-full rounded bg-muted" />
                                <div className="h-4 w-5/6 rounded bg-muted" />
                                <div className="h-4 w-4/6 rounded bg-muted" />
                            </div>
                        ))}
                    </main>
                )}
            </div>
        </div>
    );
}
