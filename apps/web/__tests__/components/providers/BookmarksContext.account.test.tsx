import { act, render, screen, waitFor } from '@testing-library/react';
import { useEffect } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { mockAuth } from '../../helpers/auth-mock';

const useAuth = vi.hoisted(() => vi.fn());
vi.mock('@/components/providers/AuthContext', () => ({ useAuth }));
vi.mock('@/lib/auth-token', () => ({ getAuthToken: () => 'a-token' }));
const api = vi.hoisted(() => ({ getBookmarks: vi.fn(), changeBookmarks: vi.fn() }));
vi.mock('@/lib/api', () => ({ api }));

import { BookmarksProvider, useBookmarks } from '@/components/providers/BookmarksContext';

const DAY = '2027-01-01T00:00:00Z';
const law = (id: string) => ({ id, name: `Ley ${id}`, bookmarkedAt: DAY });
const signedIn = (userId = 'ana') => mockAuth({ isAuthenticated: true, userId });
const signedOut = mockAuth({});

let actions: ReturnType<typeof useBookmarks>;
function Ids() {
    const favourites = useBookmarks();
    useEffect(() => { actions = favourites; });
    return <p data-testid="ids">{favourites.bookmarks.map((b) => b.id).join(',')}</p>;
}
const page = () => <BookmarksProvider><Ids /></BookmarksProvider>;
const ids = () => screen.getByTestId('ids').textContent;
const kept = () => JSON.parse(localStorage.getItem('bookmarks') ?? '[]').map((b: { id: string }) => b.id);

/** A browser as it was left: its list, and whose account it belongs to. */
function browserWith(list: string[], owner?: string) {
    localStorage.setItem('bookmarks', JSON.stringify(list.map(law)));
    if (owner) localStorage.setItem('bookmarks_account', owner);
}

/** An account that answers as the API does. */
function accountWith(...list: string[]) {
    let laws = list.map(law);
    api.getBookmarks.mockImplementation(async () => ({ laws }));
    api.changeBookmarks.mockImplementation(async (_token, { action, law_id, laws: joined }) => {
        const more = action === 'join' ? joined : action === 'add' ? [{ id: law_id }] : [];
        laws = laws.filter((l) => action !== 'remove' || l.id !== law_id);
        for (const { id } of more) if (!laws.some((l) => l.id === id)) laws = [...laws, law(id)];
        return { laws };
    });
    return () => laws.map((l) => l.id);
}

beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    vi.spyOn(console, 'error').mockImplementation(() => {});
    useAuth.mockReturnValue(signedIn());
});

describe('favourites', () => {
    it('join the account on signing in, and nothing is lost', async () => {
        browserWith(['lft', 'cpeum']);
        const account = accountWith('lisr', 'cpeum');
        render(page());
        await waitFor(() => expect(ids()).toBe('lisr,cpeum,lft'));
        expect(account()).toEqual(['lisr', 'cpeum', 'lft']);
    });

    it('follow the account afterwards: what was removed elsewhere does not come back', async () => {
        browserWith(['lisr', 'cpeum'], 'ana');
        const account = accountWith('cpeum', 'lft');
        render(page());
        await waitFor(() => expect(ids()).toBe('cpeum,lft'));
        expect(api.changeBookmarks).not.toHaveBeenCalled();
        expect(account()).toEqual(['cpeum', 'lft']);
    });

    it('reach the account at each change', async () => {
        const account = accountWith('cpeum');
        render(page());
        await waitFor(() => expect(ids()).toBe('cpeum'));
        await act(async () => actions.toggleBookmark('lft', 'Ley lft'));
        await act(async () => actions.removeBookmark('cpeum'));
        await waitFor(() => expect(account()).toEqual(['lft']));
        expect([ids(), kept()]).toEqual(['lft', ['lft']]);
    });

    it('do not say that a law was saved when the account did not take it', async () => {
        accountWith('cpeum');
        render(page());
        await waitFor(() => expect(ids()).toBe('cpeum'));
        api.changeBookmarks.mockRejectedValue(new Error('no'));
        await act(async () => actions.toggleBookmark('lft', 'Ley lft'));
        await waitFor(() => expect(ids()).toBe('cpeum'));
        await act(async () => actions.removeBookmark('cpeum'));
        await waitFor(() => expect(ids()).toBe('cpeum'));
    });

    it('stay in the browser when they could not join, and join the next time', async () => {
        browserWith(['lft']);
        api.changeBookmarks.mockRejectedValue(new Error('no'));
        const { unmount } = render(page());
        await waitFor(() => expect(console.error).toHaveBeenCalled());
        expect([kept(), localStorage.getItem('bookmarks_account')]).toEqual([['lft'], null]);
        unmount();
        accountWith('cpeum');
        render(page());
        await waitFor(() => expect(ids()).toBe('cpeum,lft'));
    });

    it('leave the browser on signing out', async () => {
        accountWith('cpeum');
        const { rerender } = render(page());
        await waitFor(() => expect(ids()).toBe('cpeum'));
        useAuth.mockReturnValue(signedOut);
        rerender(page());
        await waitFor(() => expect(ids()).toBe(''));
        expect([kept(), localStorage.getItem('bookmarks_account')]).toEqual([[], null]);
    });

    it('of one person never join the account of another', async () => {
        browserWith(['lft'], 'ana');
        const account = accountWith('cpeum');
        useAuth.mockReturnValue(signedIn('luis'));
        render(page());
        await waitFor(() => expect(ids()).toBe('cpeum'));
        expect(account()).toEqual(['cpeum']);
    });

    it('wait while the session is being checked', () => {
        browserWith(['lft'], 'ana');
        useAuth.mockReturnValue(mockAuth({ isChecking: true }));
        render(page());
        expect(ids()).toBe('lft');
        expect(api.getBookmarks).not.toHaveBeenCalled();
    });

    it('stay in the browser, and go nowhere, for a person who is signed out', async () => {
        useAuth.mockReturnValue(signedOut);
        render(page());
        await act(async () => actions.toggleBookmark('lft', 'Ley lft'));
        expect([ids(), kept()]).toEqual(['lft', ['lft']]);
        expect(api.getBookmarks).not.toHaveBeenCalled();
        expect(api.changeBookmarks).not.toHaveBeenCalled();
    });
});
