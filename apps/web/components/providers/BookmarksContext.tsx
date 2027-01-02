'use client';

import { createContext, useContext, useCallback, useEffect, useSyncExternalStore } from 'react';
import { api, type AccountBookmark } from '@/lib/api';
import { getAuthToken } from '@/lib/auth-token';
import { useAuth } from '@/components/providers/AuthContext';

interface Bookmark {
    id: string;
    name: string;
    bookmarkedAt: string;
}

interface BookmarksContextType {
    bookmarks: Bookmark[];
    isBookmarked: (id: string) => boolean;
    toggleBookmark: (id: string, name: string) => void;
    removeBookmark: (id: string) => void;
}

const BookmarksContext = createContext<BookmarksContextType | undefined>(undefined);
const STORAGE_KEY = 'bookmarks';
const OWNER_KEY = 'bookmarks_account';

// Cached snapshot — only re-parse when raw string changes
let cachedRaw: string | null = null;
let cachedBookmarks: Bookmark[] = [];
const EMPTY: Bookmark[] = [];

// Subscribers for useSyncExternalStore
let listeners: (() => void)[] = [];
function emitChange() {
    listeners.forEach((l) => l());
}

function getSnapshot(): Bookmark[] {
    if (typeof window === 'undefined') return EMPTY;
    if (typeof localStorage === 'undefined' || typeof localStorage.getItem !== 'function') return EMPTY;
    try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (raw !== cachedRaw) {
            cachedRaw = raw;
            cachedBookmarks = raw ? JSON.parse(raw) : [];
        }
        return cachedBookmarks;
    } catch {
        return EMPTY;
    }
}

function getServerSnapshot(): Bookmark[] {
    return EMPTY;
}

function store(next: Bookmark[]) {
    const raw = JSON.stringify(next);
    try {
        if (typeof localStorage !== 'undefined' && typeof localStorage.setItem === 'function') {
            localStorage.setItem(STORAGE_KEY, raw);
        }
    } catch {
        // localStorage unavailable
    }
    // Update cache immediately so getSnapshot returns stable reference
    cachedRaw = raw;
    cachedBookmarks = next;
    emitChange();
}

/** Whose account the list in this browser belongs to; null while it is nobody's. */
function listOwner(): string | null {
    try {
        return localStorage.getItem(OWNER_KEY);
    } catch {
        return null;
    }
}

function setListOwner(userId: string | null) {
    try {
        if (userId) localStorage.setItem(OWNER_KEY, userId);
        else localStorage.removeItem(OWNER_KEY);
    } catch {
        // localStorage unavailable
    }
}

function fromAccount(laws: AccountBookmark[]): Bookmark[] {
    const known = new Map(getSnapshot().map((b) => [b.id, b]));
    return laws.map((law) => ({
        id: law.id,
        name: law.name ?? known.get(law.id)?.name ?? law.id,
        bookmarkedAt: law.bookmarkedAt ?? known.get(law.id)?.bookmarkedAt ?? '',
    }));
}

// Calls to the account go one at a time, so that the last answer is the last word.
let waiting = 0;
let lastCall: Promise<unknown> = Promise.resolve();

function askAccount(call: () => Promise<{ laws: AccountBookmark[] }>): Promise<boolean> {
    waiting += 1;
    const answer = lastCall.then(call).then(
        ({ laws }) => {
            waiting -= 1;
            // A later change is on its way: its answer will have this one in it.
            if (waiting === 0 && listOwner()) store(fromAccount(laws));
            return true;
        },
        (error) => {
            waiting -= 1;
            console.error(error);
            return false;
        },
    );
    lastCall = answer;
    return answer;
}

/**
 * The favourite laws. Signed out, they live in this browser. Signed in, they
 * live in the account, and the browser holds a copy:
 *
 * - on signing in, the list this browser kept joins the account's, once;
 * - after that the account's list is the one that counts, so a law removed on
 *   another device does not come back from this one;
 * - on signing out the copy leaves the browser, so that the next person does
 *   not see it.
 */
export function BookmarksProvider({ children }: { children: React.ReactNode }) {
    const { userId, isChecking } = useAuth();
    const subscribe = useCallback((listener: () => void) => {
        listeners = [...listeners, listener];
        return () => {
            listeners = listeners.filter((l) => l !== listener);
        };
    }, []);

    const bookmarks = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);

    useEffect(() => {
        if (isChecking) return;
        const owner = listOwner();
        if (owner && owner !== userId) {
            store([]);
            setListOwner(null);
        }
        const token = userId && getAuthToken();
        if (!userId || !token) return;
        const own = listOwner() ? [] : getSnapshot();
        void askAccount(async () => {
            const answer = own.length
                ? await api.changeBookmarks(token, { action: 'join', laws: own.map(({ id, bookmarkedAt }) => ({ id, bookmarkedAt })) })
                : await api.getBookmarks(token);
            // Only now: a list that did not reach the account stays this
            // browser's own, and joins the next time.
            setListOwner(userId);
            return answer;
        });
    }, [userId, isChecking]);

    const isBookmarked = useCallback((id: string) => bookmarks.some((b) => b.id === id), [bookmarks]);

    const change = useCallback((action: 'add' | 'remove', bookmark: Bookmark) => {
        const apply = (what: 'add' | 'remove') => {
            const others = getSnapshot().filter((b) => b.id !== bookmark.id);
            store(what === 'add' ? [...others, bookmark] : others);
        };
        apply(action);
        const token = userId && getAuthToken();
        if (!token) return;
        void askAccount(() => api.changeBookmarks(token, { action, law_id: bookmark.id })).then((done) => {
            // The account did not take it, so the page does not say that it did.
            if (!done) apply(action === 'add' ? 'remove' : 'add');
        });
    }, [userId]);

    const removeBookmark = useCallback((id: string) => {
        const bookmark = getSnapshot().find((b) => b.id === id);
        if (bookmark) change('remove', bookmark);
    }, [change]);

    const toggleBookmark = useCallback((id: string, name: string) => {
        if (getSnapshot().some((b) => b.id === id)) removeBookmark(id);
        else change('add', { id, name, bookmarkedAt: new Date().toISOString() });
    }, [change, removeBookmark]);

    return (
        <BookmarksContext.Provider value={{ bookmarks, isBookmarked, toggleBookmark, removeBookmark }}>
            {children}
        </BookmarksContext.Provider>
    );
}

export function useBookmarks() {
    const ctx = useContext(BookmarksContext);
    if (!ctx) throw new Error('useBookmarks must be used within BookmarksProvider');
    return ctx;
}
