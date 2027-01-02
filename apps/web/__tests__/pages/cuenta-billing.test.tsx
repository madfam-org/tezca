import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mockAuth } from '../helpers/auth-mock';

// Mock next/navigation
vi.mock('next/navigation', () => ({
    useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
    useSearchParams: () => new URLSearchParams(),
    usePathname: () => '/cuenta/billing',
}));

const mockRenewSession = vi.hoisted(() => vi.fn(async () => true));
vi.mock('@/lib/session', () => ({ renewSession: mockRenewSession }));

// Mock @tezca/ui
vi.mock('@tezca/ui', () => ({
    Button: ({ children, ...props }: any) => <button {...props}>{children}</button>,
}));

// Mock LanguageContext
vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: () => ({ lang: 'es' as const, setLang: vi.fn() }),
}));

// Mock AuthContext (overridable per test)
const mockUseAuth = vi.fn();
vi.mock('@/components/providers/AuthContext', () => ({
    useAuth: () => mockUseAuth(),
}));

// Mock the MONETIZATION_ENABLED flag (overridable per test)
const mockMonetization = vi.fn(() => false);
vi.mock('@/lib/config', () => ({
    get MONETIZATION_ENABLED() {
        return mockMonetization();
    },
}));

// Mock InterestGate so we can assert it's shown when monetization is off
vi.mock('@/components/InterestGate', () => ({
    InterestGate: ({ featureKey }: { featureKey: string }) => (
        <div data-testid="interest-gate" data-feature={featureKey}>
            interest-gate
        </div>
    ),
}));

vi.mock('@/components/TierComparison', () => ({
    TierComparison: () => <div data-testid="tier-comparison" />,
}));

// Pull in the page after mocks are registered
import BillingPage from '@/app/cuenta/billing/page';

describe('/cuenta/billing', () => {
    beforeEach(() => {
        mockUseAuth.mockReset();
        mockMonetization.mockReset();
        mockMonetization.mockReturnValue(false);
        vi.spyOn(global, 'fetch').mockResolvedValue({ ok: true, json: async () => ({}) } as Response);
    });

    describe('when MONETIZATION_ENABLED=false (pre-monetization)', () => {
        beforeEach(() => {
            mockMonetization.mockReturnValue(false);
            mockUseAuth.mockReturnValue(
                mockAuth({ isAuthenticated: true, tier: 'free_member' }),
            );
        });

        it('renders the InterestGate fallback with featureKey="billing"', () => {
            render(<BillingPage />);
            const gate = screen.getByTestId('interest-gate');
            expect(gate).toBeInTheDocument();
            expect(gate.dataset.feature).toBe('billing');
        });

        it('does not call Dhanam', () => {
            render(<BillingPage />);
            expect(global.fetch).not.toHaveBeenCalled();
        });

        it('shows the Spanish "billing not yet active" copy', () => {
            render(<BillingPage />);
            expect(screen.getByText(/aún no está activa/i)).toBeInTheDocument();
        });
    });

    describe('when MONETIZATION_ENABLED=true and user is unpaid', () => {
        beforeEach(() => {
            mockMonetization.mockReturnValue(true);
            mockUseAuth.mockReturnValue(
                mockAuth({ isAuthenticated: true, tier: 'free_member' }),
            );
        });

        it('shows TierComparison upgrade prompt', () => {
            render(<BillingPage />);
            expect(screen.getByTestId('tier-comparison')).toBeInTheDocument();
            expect(screen.getByText(/^Si acabas de pagar, tu plan aparece aquí/)).toBeInTheDocument();
        });

        it('does NOT show the customer portal link (user has no paid tier)', () => {
            render(<BillingPage />);
            expect(screen.queryByText(/portal de cliente/i)).not.toBeInTheDocument();
        });

        it('does not call Dhanam for an unpaid user', () => {
            render(<BillingPage />);
            expect(global.fetch).not.toHaveBeenCalled();
        });
    });

    describe('when MONETIZATION_ENABLED=true and user has paid tier', () => {
        beforeEach(() => {
            mockMonetization.mockReturnValue(true);
            mockUseAuth.mockReturnValue(
                mockAuth({
                    isAuthenticated: true,
                    tier: 'essentials',
                    userId: 'user-123',
                }),
            );
        });

        it('renders the customer portal CTA', () => {
            render(<BillingPage />);
            expect(screen.getByText(/portal de cliente/i)).toBeInTheDocument();
        });

        it('sends the subscriber to the signed-in billing page, without a user id', () => {
            render(<BillingPage />);
            const link = screen.getByText(/portal de cliente/i).closest('a');
            expect(link).toHaveAttribute('href', 'https://app.dhan.am/billing');
        });

        it('says in Spanish what the portal is for, and promises no invoice files', () => {
            render(<BillingPage />);
            expect(screen.getByText(/consulta tu historial de pagos/i)).toBeInTheDocument();
            expect(screen.queryByText(/descarg|download/i)).not.toBeInTheDocument();
        });

        it('does not tell someone with a plan to wait for it', () => {
            render(<BillingPage />);
            expect(screen.queryByText(/acabas de pagar/)).not.toBeInTheDocument();
        });

        it('shows no invoice list and sends nothing about the person to Dhanam', () => {
            render(<BillingPage />);
            expect(screen.queryByText(/historial de facturas|sin facturas/i)).not.toBeInTheDocument();
            expect(global.fetch).not.toHaveBeenCalled();
        });
    });

    it('reads the plan again during the first minute, so a purchase shows by itself', () => {
        vi.useFakeTimers();
        mockRenewSession.mockClear();
        mockMonetization.mockReturnValue(true);
        mockUseAuth.mockReturnValue(mockAuth({ isAuthenticated: true, tier: 'free_member' }));
        const { unmount } = render(<BillingPage />);
        vi.advanceTimersByTime(60_000);
        expect(mockRenewSession).toHaveBeenCalledTimes(5);
        vi.advanceTimersByTime(600_000);
        expect(mockRenewSession).toHaveBeenCalledTimes(5);
        unmount();
        vi.useRealTimers();
    });
});
