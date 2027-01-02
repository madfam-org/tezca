'use client';

import {
    createContext,
    useCallback,
    useContext,
    useEffect,
    useMemo,
    useRef,
    useState,
    useSyncExternalStore,
    type ReactNode,
} from 'react';
import { identifyUser, resetUser, trackEvent } from '@/lib/analytics/posthog';
import { getAuthToken, readClaims } from '@/lib/auth-token';
import { API_BASE_URL } from '@/lib/config';
import { endSession, keepSessionFresh, onSessionChange, sessionStatus } from '@/lib/session';
import { resolveTezcaTier, type UserTier } from '@/lib/tezca-tier';

export type { UserTier };

interface AuthState {
    isAuthenticated: boolean;
    /** Not known yet: the page just opened, or a session is being renewed. */
    isChecking: boolean;
    tier: UserTier;
    effectiveTier: UserTier;
    trialTier: UserTier | null;
    trialEndsAt: Date | null;
    trialCcProvided: boolean;
    isOnTrial: boolean;
    userId: string | null;
    email: string | null;
    name: string | null;
    signOut: () => void;
}

const defaultState: AuthState = {
    isAuthenticated: false,
    isChecking: false,
    tier: 'anon',
    effectiveTier: 'anon',
    trialTier: null,
    trialEndsAt: null,
    trialCcProvided: false,
    isOnTrial: false,
    userId: null,
    email: null,
    name: null,
    signOut: () => {},
};

const AuthContext = createContext<AuthState>(defaultState);

const NO_TRIAL = {
    trialTier: null as UserTier | null,
    trialEndsAt: null as Date | null,
    trialCcProvided: false,
};

/**
 * Who is signed in and with which Tezca plan, read from the access token that
 * `lib/session.ts` keeps and renews. The API reads the same token, so the page
 * and the API agree on the plan.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
    const token = useSyncExternalStore(onSessionChange, getAuthToken, () => null);
    const status = useSyncExternalStore(onSessionChange, sessionStatus, () => 'checking' as const);
    const [trialState, setTrialState] = useState(NO_TRIAL);

    useEffect(() => keepSessionFresh(), []);

    const handleSignOut = useCallback(() => {
        trackEvent('auth.signed_out', {});
        resetUser();
        void endSession().then((next) => window.location.assign(next));
    }, []);

    useEffect(() => {
        if (!token) return;
        let active = true;
        fetch(`${API_BASE_URL}/trial/status/`, {
            headers: { 'Authorization': `Bearer ${token}` },
        })
            .then(res => res.ok ? res.json() : null)
            .then(data => {
                if (!active) return;
                setTrialState(data?.active
                    ? {
                        trialTier: data.trial_tier as UserTier,
                        trialEndsAt: data.trial_ends_at ? new Date(data.trial_ends_at) : null,
                        trialCcProvided: data.trial_cc_provided ?? false,
                    }
                    : NO_TRIAL);
            })
            .catch(() => {});
        return () => { active = false; };
    }, [token]);

    const state = useMemo<AuthState>(() => {
        const claims = token ? readClaims(token) : null;
        if (!claims) {
            return { ...defaultState, isChecking: status === 'checking', signOut: handleSignOut };
        }

        const isTrialActive = trialState.trialTier !== null && trialState.trialEndsAt !== null && trialState.trialEndsAt > new Date();
        const baseTier = resolveTezcaTier(claims);
        return {
            isAuthenticated: true,
            isChecking: false,
            tier: baseTier,
            effectiveTier: isTrialActive ? trialState.trialTier! : baseTier,
            ...trialState,
            isOnTrial: isTrialActive,
            userId: (claims.sub || claims.user_id || null) as string | null,
            email: (claims.email || null) as string | null,
            name: (claims.name || claims.full_name || null) as string | null,
            signOut: handleSignOut,
        };
    }, [token, status, trialState, handleSignOut]);

    const prevAuthRef = useRef(false);
    useEffect(() => {
        if (state.isAuthenticated && !prevAuthRef.current && state.userId) {
            identifyUser(state.userId, { email: state.email, name: state.name, tier: state.tier });
        }
        prevAuthRef.current = state.isAuthenticated;
    }, [state.isAuthenticated, state.userId, state.email, state.name, state.tier]);

    return <AuthContext.Provider value={state}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
    return useContext(AuthContext);
}
