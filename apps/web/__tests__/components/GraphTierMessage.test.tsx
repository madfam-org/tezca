import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mockAuth } from '../helpers/auth-mock';
import { makeLangMock, langState } from '../helpers/lang-mock';

const mockUseLang = makeLangMock();
vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: () => mockUseLang(),
}));

const mockUseAuth = vi.fn(() => mockAuth({ tier: 'anon' }));
vi.mock('@/components/providers/AuthContext', () => ({
    useAuth: () => mockUseAuth(),
}));

vi.mock('@/lib/config', () => ({
    MONETIZATION_ENABLED: false,
}));

vi.mock('@/components/InterestGate', () => ({
    InterestGate: ({ featureKey, variant }: any) => (
        <div data-testid="interest-gate" data-feature={featureKey} data-variant={variant} />
    ),
}));

vi.mock('@/components/TierGate', () => ({
    TierGate: ({ requiredTier, variant }: any) => (
        <div data-testid="tier-gate" data-tier={requiredTier} data-variant={variant} />
    ),
}));

import { GraphTierMessage } from '@/components/graph/GraphTierMessage';

describe('GraphTierMessage', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockUseLang.mockReturnValue(langState('es'));
    });

    it('renders InterestGate for anon users when monetization disabled', () => {
        mockUseAuth.mockReturnValue(mockAuth({ tier: 'anon' }));
        render(<GraphTierMessage />);
        const gate = screen.getByTestId('interest-gate');
        expect(gate.getAttribute('data-feature')).toBe('graph_api');
        expect(gate.getAttribute('data-variant')).toBe('inline');
    });

    it('returns null for institutional users', () => {
        mockUseAuth.mockReturnValue(mockAuth({ tier: 'institutional', isAuthenticated: true }));
        const { container } = render(<GraphTierMessage />);
        expect(container.innerHTML).toBe('');
    });

    it('returns null for madfam users', () => {
        mockUseAuth.mockReturnValue(mockAuth({ tier: 'madfam', isAuthenticated: true }));
        const { container } = render(<GraphTierMessage />);
        expect(container.innerHTML).toBe('');
    });

});
