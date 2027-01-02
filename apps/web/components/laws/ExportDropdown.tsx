'use client';

import { useState, useRef, useEffect } from 'react';
import { Download, FileText, FileDown, Code, BookOpen, Braces, FileSpreadsheet, Loader2, Lock } from 'lucide-react';
import { useLang } from '@/components/providers/LanguageContext';
import { useAuth, type UserTier } from '@/components/providers/AuthContext';
import { API_BASE_URL, MONETIZATION_ENABLED } from '@/lib/config';
import { getAuthToken } from '@/lib/auth-token';
import { trackEvent } from '@/lib/analytics/posthog';
import { TierGate } from '@/components/TierGate';
import { InterestGate } from '@/components/InterestGate';

type ExportFormat = 'txt' | 'pdf' | 'latex' | 'docx' | 'epub' | 'json';

const FORMAT_TIERS: Record<ExportFormat, UserTier> = {
    txt: 'anon',
    pdf: 'free_member',
    json: 'free_member',
    latex: 'academic',
    docx: 'institutional',
    epub: 'institutional',
};

const TIER_RANK: Record<UserTier, number> = {
    anon: 0,
    free_member: 1,
    community: 1,
    essentials: 2,
    academic: 3,
    institutional: 4,
    madfam: 5,
};

const FORMAT_FEATURE_KEY: Record<ExportFormat, string> = {
    txt: '',
    pdf: '',
    json: '',
    latex: 'latex_export',
    docx: 'docx_export',
    epub: 'epub_export',
};

const content = {
    es: {
        download: 'Descargar',
        downloading: 'Descargando...',
        error: 'Error al descargar',
        loginRequired: 'Inicia sesión para descargar en este formato',
        academicRequired: 'Formato Academic — Actualiza tu cuenta',
        institutionalRequired: 'Formato Institutional — Actualiza tu cuenta',
        rateLimited: 'Has alcanzado el límite. Intenta de nuevo en',
        minutes: 'minutos',
        accountBadge: 'Cuenta',
        academicBadge: 'Academic',
        institutionalBadge: 'Institutional',
        formats: {
            txt: { label: 'Descargar TXT', desc: 'Texto plano' },
            pdf: { label: 'Descargar PDF', desc: 'Documento formateado' },
            latex: { label: 'Descargar LaTeX', desc: 'Documento .tex compilable' },
            docx: { label: 'Descargar DOCX', desc: 'Documento Word' },
            epub: { label: 'Descargar EPUB', desc: 'Libro electrónico' },
            json: { label: 'Descargar JSON', desc: 'Datos estructurados' },
        },
    },
    en: {
        download: 'Download',
        downloading: 'Downloading...',
        error: 'Download error',
        loginRequired: 'Sign in to download in this format',
        academicRequired: 'Academic format — Upgrade your account',
        institutionalRequired: 'Institutional format — Upgrade your account',
        rateLimited: 'Rate limit reached. Try again in',
        minutes: 'minutes',
        accountBadge: 'Account',
        academicBadge: 'Academic',
        institutionalBadge: 'Institutional',
        formats: {
            txt: { label: 'Download TXT', desc: 'Plain text' },
            pdf: { label: 'Download PDF', desc: 'Formatted document' },
            latex: { label: 'Download LaTeX', desc: 'Compilable .tex file' },
            docx: { label: 'Download DOCX', desc: 'Word document' },
            epub: { label: 'Download EPUB', desc: 'E-book' },
            json: { label: 'Download JSON', desc: 'Structured data' },
        },
    },
    nah: {
        download: 'Xictēmōhui',
        downloading: 'Motēmoa...',
        error: 'Tlahtlacōlli',
        loginRequired: 'Xicalaqui ic tictēmōz inin tlahtōlli',
        academicRequired: 'Academic tlahtōlli — Xiccuēpa mocuenta',
        institutionalRequired: 'Institutional tlahtōlli — Xiccuēpa mocuenta',
        rateLimited: 'Otitlāmic in tlanāhuatīlli. Xicchiya',
        minutes: 'minutos',
        accountBadge: 'Cuenta',
        academicBadge: 'Academic',
        institutionalBadge: 'Institutional',
        formats: {
            txt: { label: 'Xictēmōhui TXT', desc: 'Āmatl zan tlahtolli' },
            pdf: { label: 'Xictēmōhui PDF', desc: 'Āmatl tlachīhualli' },
            latex: { label: 'Xictēmōhui LaTeX', desc: 'Āmatl .tex' },
            docx: { label: 'Xictēmōhui DOCX', desc: 'Āmatl Word' },
            epub: { label: 'Xictēmōhui EPUB', desc: 'Āmoxtli digital' },
            json: { label: 'Xictēmōhui JSON', desc: 'Tlahtōlli tlanahuatīlli' },
        },
    },
};

interface FormatConfig {
    format: ExportFormat;
    icon: React.ReactNode;
    tierBadge: 'account' | 'academic' | 'institutional' | null;
}

const FORMAT_LIST: FormatConfig[] = [
    { format: 'txt', icon: <FileText className="h-4 w-4 text-primary" />, tierBadge: null },
    { format: 'pdf', icon: <FileDown className="h-4 w-4 text-destructive" />, tierBadge: 'account' },
    { format: 'json', icon: <Braces className="h-4 w-4 text-muted-foreground" />, tierBadge: 'account' },
    { format: 'latex', icon: <Code className="h-4 w-4 text-purple-500" />, tierBadge: 'academic' },
    { format: 'docx', icon: <FileSpreadsheet className="h-4 w-4 text-foreground" />, tierBadge: 'institutional' },
    { format: 'epub', icon: <BookOpen className="h-4 w-4 text-orange-500" />, tierBadge: 'institutional' },
];

interface ExportDropdownProps {
    lawId: string;
}

export function ExportDropdown({ lawId }: ExportDropdownProps) {
    const { lang } = useLang();
    const { isAuthenticated, effectiveTier: tier } = useAuth();
    const t = content[lang];
    const [open, setOpen] = useState(false);
    const [loading, setLoading] = useState<ExportFormat | null>(null);
    const [message, setMessage] = useState<string | null>(null);
    const [showGate, setShowGate] = useState(false);
    const [gateRequiredTier, setGateRequiredTier] = useState<'academic' | 'institutional'>('academic');
    const [gatedFormat, setGatedFormat] = useState<ExportFormat | null>(null);
    const [rateLimitSecs, setRateLimitSecs] = useState<number | null>(null);
    const dropdownRef = useRef<HTMLDivElement>(null);

    // Close on click outside
    useEffect(() => {
        function handleClickOutside(e: MouseEvent) {
            if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
                setOpen(false);
                setMessage(null);
            }
        }
        if (open) {
            document.addEventListener('mousedown', handleClickOutside);
            return () => document.removeEventListener('mousedown', handleClickOutside);
        }
    }, [open]);

    const canAccess = (format: ExportFormat): boolean => {
        const requiredTier = FORMAT_TIERS[format];
        return TIER_RANK[tier] >= TIER_RANK[requiredTier];
    };

    const handleClick = async (format: ExportFormat) => {
        setMessage(null);

        // Check tier access on client side
        if (!canAccess(format)) {
            const requiredTier = FORMAT_TIERS[format];
            setGateRequiredTier(TIER_RANK[requiredTier] >= TIER_RANK['institutional'] ? 'institutional' : 'academic');
            setGatedFormat(format);
            setShowGate(true);
            trackEvent('export.tier_gated', { format, required_tier: requiredTier, user_tier: tier });
            return;
        }

        setLoading(format);
        const headers: Record<string, string> = {};

        // Include JWT if available
        const token = getAuthToken();
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        try {
            const url = `${API_BASE_URL}/laws/${lawId}/export/${format}/`;
            const res = await fetch(url, { headers });

            if (res.status === 429) {
                const data = await res.json().catch(() => ({ retry_after: 300 }));
                setRateLimitSecs(data.retry_after || 300);
                setShowGate(true);
                trackEvent('export.rate_limited', { format, retry_after: data.retry_after || 300 });
                return;
            }
            if (res.status === 403) {
                setShowGate(true);
                return;
            }
            if (!res.ok) throw new Error(`HTTP ${res.status}`);

            const blob = await res.blob();
            const downloadUrl = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = downloadUrl;
            const ext = format === 'latex' ? 'tex' : format;
            a.download = `${lawId.replace(/\//g, '_')}.${ext}`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(downloadUrl);
            setOpen(false);
            setMessage(null);
            trackEvent('export.downloaded', { format, law_id: lawId, tier });
        } catch (err) {
            console.error(`Export ${format} failed:`, err);
            setMessage(t.error);
        } finally {
            setLoading(null);
        }
    };

    return (
        <div className="relative" ref={dropdownRef}>
            <button
                onClick={() => { setOpen(!open); setMessage(null); }}
                className="inline-flex items-center gap-2 rounded-md border border-input bg-background px-4 py-2 text-sm font-medium hover:bg-accent hover:text-accent-foreground transition-colors print:hidden"
                aria-expanded={open}
                aria-haspopup="true"
            >
                <Download className="h-4 w-4" aria-hidden="true" />
                <span className="hidden sm:inline">{t.download}</span>
            </button>

            {open && (
                <div className="absolute right-0 top-full mt-1 w-56 max-w-[calc(100vw-2rem)] rounded-md border bg-popover shadow-md z-50">
                    <div className="p-1">
                        {FORMAT_LIST.map(({ format, icon, tierBadge }) => {
                            const accessible = canAccess(format);
                            const fmtContent = t.formats[format];
                            return (
                                <button
                                    key={format}
                                    onClick={() => handleClick(format)}
                                    disabled={loading !== null}
                                    className="flex w-full items-center gap-3 rounded-sm px-3 py-2 text-sm hover:bg-accent transition-colors disabled:opacity-50"
                                >
                                    {loading === format ? (
                                        <Loader2 className="h-4 w-4 animate-spin" />
                                    ) : !accessible ? (
                                        <Lock className="h-4 w-4 text-muted-foreground" />
                                    ) : (
                                        icon
                                    )}
                                    <div className="text-left flex-1">
                                        <div className="font-medium flex items-center gap-2">
                                            {fmtContent.label}
                                            {tierBadge === 'account' && (
                                                <span className="text-xs leading-none bg-primary/10 text-primary px-1.5 py-0.5 rounded">
                                                    {t.accountBadge}
                                                </span>
                                            )}
                                            {tierBadge === 'academic' && (
                                                <span className="text-xs leading-none bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300 px-1.5 py-0.5 rounded">
                                                    {t.academicBadge}
                                                </span>
                                            )}
                                            {tierBadge === 'institutional' && (
                                                <span className="text-xs leading-none bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300 px-1.5 py-0.5 rounded">
                                                    {t.institutionalBadge}
                                                </span>
                                            )}
                                        </div>
                                        <div className="text-xs text-muted-foreground">{fmtContent.desc}</div>
                                    </div>
                                </button>
                            );
                        })}
                    </div>

                    {message && (
                        <p role="alert" className="border-t px-3 py-2 text-sm text-destructive">{message}</p>
                    )}

                    {/* Tier gate / interest gate for locked formats / rate limits */}
                    {showGate && (
                        <div className="border-t p-2">
                            {rateLimitSecs != null || MONETIZATION_ENABLED ? (
                                <TierGate
                                    variant="inline"
                                    requiredTier={gateRequiredTier}
                                    feature={rateLimitSecs != null
                                        ? undefined
                                        : (isAuthenticated
                                            ? (lang === 'en' ? `Requires ${gateRequiredTier} tier` : lang === 'nah' ? `Monequi ${gateRequiredTier}` : `Requiere plan ${gateRequiredTier}`)
                                            : (lang === 'en' ? 'Create your free account to download PDF' : lang === 'nah' ? 'Xictlālia mocuenta ic PDF' : 'Crea tu cuenta gratuita para descargar en PDF'))}
                                    showCountdown={rateLimitSecs != null}
                                    retryAfterSeconds={rateLimitSecs ?? undefined}
                                    onDismiss={() => { setShowGate(false); setRateLimitSecs(null); }}
                                />
                            ) : (
                                <InterestGate
                                    variant="inline"
                                    featureKey={FORMAT_FEATURE_KEY[gatedFormat ?? 'latex'] || 'latex_export'}
                                    sourcePage="export_dropdown"
                                    onDismiss={() => { setShowGate(false); setGatedFormat(null); }}
                                />
                            )}
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}
