'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { BookOpen, Menu, X, LogIn, User } from 'lucide-react';
import { UserButton, SignedIn, SignedOut } from '@janua/nextjs';
import { ModeToggle } from '@/components/mode-toggle';
import { LanguageToggle } from '@/components/LanguageToggle';
import { CommandSearchTrigger } from '@/components/CommandSearch';
import { AuthModal } from '@/components/AuthModal';
import { NotificationBell } from '@/components/NotificationBell';
import { TrialBadge } from '@/components/TrialBadge';
import { useLang } from '@/components/providers/LanguageContext';

const content = {
    es: {
        home: 'Inicio',
        search: 'Buscar',
        explore: 'Explorar',
        categories: 'Categorías',
        states: 'Estados',
        compare: 'Comparar',
        graph: 'Grafo',
        favorites: 'Favoritos',
        plans: 'Planes',
        openMenu: 'Abrir menú',
        closeMenu: 'Cerrar menú',
        signIn: 'Iniciar sesión',
        account: 'Mi cuenta',
    },
    en: {
        home: 'Home',
        search: 'Search',
        explore: 'Explore',
        categories: 'Categories',
        states: 'States',
        compare: 'Compare',
        graph: 'Graph',
        favorites: 'Favorites',
        plans: 'Plans',
        openMenu: 'Open menu',
        closeMenu: 'Close menu',
        signIn: 'Sign in',
        account: 'My account',
    },
    nah: {
        home: 'Caltenco',
        search: 'Tlatemoliztli',
        explore: 'Tlaixmatiliztli',
        categories: 'Tlamantli',
        states: 'Altepetl',
        compare: 'Tlanānamiquiliztli',
        graph: 'Grafo',
        favorites: 'Tlapepenilistli',
        plans: 'Tlaxtlahuīlli',
        openMenu: 'Xictlapo tlahcuilōlli',
        closeMenu: 'Xictlatzacua tlahcuilōlli',
        signIn: 'Xicalaqui',
        account: 'Notocaitl',
    },
};

const NAV_LINKS = [
    { href: '/', key: 'home' as const },
    { href: '/busqueda', key: 'search' as const },
    { href: '/leyes', key: 'explore' as const },
    { href: '/categorias', key: 'categories' as const },
    { href: '/estados', key: 'states' as const },
    { href: '/comparar', key: 'compare' as const },
    { href: '/grafo', key: 'graph' as const },
    { href: '/favoritos', key: 'favorites' as const },
];

/**
 * Where the menu opens out into one row. It needs about 1,200 pixels; the
 * Náhuatl names need more than the row ever has, so there it stays folded.
 */
const OPENS_OUT = { flex: 'xl:flex', hidden: 'xl:hidden' };
const STAYS_FOLDED = { flex: '', hidden: '' };

export function Navbar() {
    const { lang } = useLang();
    const t = content[lang];
    const wide = lang === 'nah' ? STAYS_FOLDED : OPENS_OUT;
    const pathname = usePathname();
    const isHome = pathname === '/';
    // Key mobile menu state to pathname — resets to false on navigation
    const [mobileState, setMobileState] = useState<{ path: string; open: boolean }>({ path: pathname, open: false });
    const mobileOpen = mobileState.path === pathname && mobileState.open;
    const setMobileOpen = (open: boolean) => setMobileState({ path: pathname, open });

    const [scrolled, setScrolled] = useState(false);
    const [authModalOpen, setAuthModalOpen] = useState(false);

    useEffect(() => {
        const handleScroll = () => setScrolled(window.scrollY > 10);
        window.addEventListener('scroll', handleScroll, { passive: true });
        return () => window.removeEventListener('scroll', handleScroll);
    }, []);

    const isTransparent = isHome && !scrolled && !mobileOpen;

    return (
        <>
            <nav
                className={`sticky top-0 z-40 transition-all duration-200 ${
                    isTransparent
                        ? 'bg-transparent'
                        : 'bg-background/80 backdrop-blur-lg border-b border-border'
                }`}
            >
                <div className="mx-auto max-w-7xl px-4 sm:px-6">
                    <div className="flex h-14 items-center justify-between">
                        {/* Brand */}
                        <Link href="/" className="flex items-center gap-2 font-bold text-lg">
                            <BookOpen className="h-5 w-5 text-primary" aria-hidden="true" />
                            <span>Tezca</span>
                        </Link>

                        {/* Desktop nav links */}
                        <div className={`hidden ${wide.flex} items-center`}>
                            {NAV_LINKS.map((link) => {
                                const isActive = pathname === link.href;
                                return (
                                    <Link
                                        key={link.href}
                                        href={link.href}
                                        className={`px-2 py-1.5 rounded-md text-sm font-medium whitespace-nowrap transition-colors ${
                                            isActive
                                                ? 'bg-primary/10 text-primary'
                                                : 'text-muted-foreground hover:text-foreground hover:bg-muted/50'
                                        }`}
                                    >
                                        {t[link.key]}
                                    </Link>
                                );
                            })}
                        </div>

                        {/* Right side: search + auth + toggles */}
                        <div className="flex items-center gap-2">
                            <CommandSearchTrigger />
                            <div className="hidden sm:block">
                                <LanguageToggle />
                            </div>
                            <NotificationBell />
                            <TrialBadge />
                            <SignedIn>
                                <div className="flex items-center gap-1">
                                    <Link
                                        href="/cuenta"
                                        className="hidden sm:flex items-center gap-1.5 px-2 py-1.5 rounded-md text-sm font-medium whitespace-nowrap text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors"
                                    >
                                        <User className="h-4 w-4" aria-hidden="true" />
                                        <span>{t.account}</span>
                                    </Link>
                                    <UserButton afterSignOut={() => window.location.assign('/')} />
                                </div>
                            </SignedIn>
                            <SignedOut>
                                <Link
                                    href="/precios"
                                    className="hidden sm:flex items-center gap-1.5 px-2 py-1.5 rounded-md text-sm font-medium whitespace-nowrap text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors"
                                >
                                    {t.plans}
                                </Link>
                                <button
                                    onClick={() => setAuthModalOpen(true)}
                                    className="hidden sm:flex items-center gap-1.5 px-2 py-1.5 rounded-md text-sm font-medium whitespace-nowrap text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors"
                                    aria-label={t.signIn}
                                >
                                    <LogIn className="h-4 w-4" aria-hidden="true" />
                                    <span>{t.signIn}</span>
                                </button>
                            </SignedOut>
                            <ModeToggle />
                            {/* Mobile hamburger */}
                            <button
                                className={`${wide.hidden} p-2 rounded-md hover:bg-muted/50 transition-colors`}
                                onClick={() => setMobileOpen(!mobileOpen)}
                                aria-label={mobileOpen ? t.closeMenu : t.openMenu}
                                aria-expanded={mobileOpen}
                            >
                                {mobileOpen ? (
                                    <X className="h-5 w-5" />
                                ) : (
                                    <Menu className="h-5 w-5" />
                                )}
                            </button>
                        </div>
                    </div>
                </div>

                {/* Mobile slide panel */}
                {mobileOpen && (
                    <div className={`${wide.hidden} max-h-[calc(100dvh-3.5rem)] overflow-y-auto border-t border-border bg-background/95 backdrop-blur-lg animate-slide-down`}>
                        <div className="px-4 py-4 space-y-1">
                            {NAV_LINKS.map((link) => {
                                const isActive = pathname === link.href;
                                return (
                                    <Link
                                        key={link.href}
                                        href={link.href}
                                        className={`block px-3 py-2.5 rounded-md text-sm font-medium transition-colors ${
                                            isActive
                                                ? 'bg-primary/10 text-primary'
                                                : 'text-muted-foreground hover:text-foreground hover:bg-muted/50'
                                        }`}
                                    >
                                        {t[link.key]}
                                    </Link>
                                );
                            })}
                            <SignedOut>
                                <Link
                                    href="/precios"
                                    className="block px-3 py-2.5 rounded-md text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors"
                                >
                                    {t.plans}
                                </Link>
                                <button
                                    onClick={() => {
                                        setMobileOpen(false);
                                        setAuthModalOpen(true);
                                    }}
                                    className="flex items-center gap-2 w-full px-3 py-2.5 rounded-md text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors"
                                >
                                    <LogIn className="h-4 w-4" aria-hidden="true" />
                                    {t.signIn}
                                </button>
                            </SignedOut>
                            <div className="pt-3 px-3 sm:hidden">
                                <LanguageToggle />
                            </div>
                        </div>
                    </div>
                )}
            </nav>

            <AuthModal open={authModalOpen} onClose={() => setAuthModalOpen(false)} />
        </>
    );
}
