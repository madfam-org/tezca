import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { defaultAuthState, mockAuth } from '../../helpers/auth-mock';

vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: vi.fn(() => ({ lang: 'es', setLang: vi.fn() })),
}));

vi.mock('@/components/providers/AuthContext', () => ({
    useAuth: vi.fn(() => defaultAuthState),
}));

vi.mock('@/lib/config', () => ({
    API_BASE_URL: 'http://localhost:8000',
    MONETIZATION_ENABLED: true,
}));

vi.mock('@/lib/billing', () => ({
    getCheckoutUrl: vi.fn(() => 'https://checkout.test/'),
}));

import { ExportDropdown } from '@/components/laws/ExportDropdown';
import { useAuth } from '@/components/providers/AuthContext';

describe('ExportDropdown', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(useAuth).mockReturnValue(defaultAuthState);
    });

    it('renders the download button', () => {
        render(<ExportDropdown lawId="cpeum" />);
        const btn = screen.getByRole('button', { expanded: false });
        expect(btn).toBeInTheDocument();
    });

    it('opens dropdown on click', () => {
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        expect(screen.getByText('Descargar TXT')).toBeInTheDocument();
        expect(screen.getByText('Descargar PDF')).toBeInTheDocument();
        expect(screen.getByText('Descargar LaTeX')).toBeInTheDocument();
        expect(screen.getByText('Descargar DOCX')).toBeInTheDocument();
        expect(screen.getByText('Descargar EPUB')).toBeInTheDocument();
        expect(screen.getByText('Descargar JSON')).toBeInTheDocument();
    });

    it('shows all 6 format buttons', () => {
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        // 6 format buttons + 1 toggle button = 7 buttons
        const buttons = screen.getAllByRole('button');
        expect(buttons).toHaveLength(7);
    });

    it('shows Cuenta badge on PDF and JSON', () => {
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        expect(screen.getAllByText('Cuenta')).toHaveLength(2);
    });

    it('shows Academic badge on LaTeX', () => {
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        expect(screen.getAllByText('Academic')).toHaveLength(1);
    });

    it('shows Institutional badges on DOCX and EPUB', () => {
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        expect(screen.getAllByText('Institutional')).toHaveLength(2);
    });

    it('shows tier gate when anon clicks PDF', () => {
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        fireEvent.click(screen.getByText('Descargar PDF'));
        // TierGate shows "Crea tu cuenta gratuita" for unauthenticated users
        expect(screen.getByText('Crea tu cuenta gratuita')).toBeInTheDocument();
        expect(screen.getByText('Empieza gratis')).toBeInTheDocument();
    });

    it('shows tier gate when anon clicks premium format', () => {
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        fireEvent.click(screen.getByText('Descargar LaTeX'));
        expect(screen.getByText('Crea tu cuenta gratuita')).toBeInTheDocument();
    });

    it('shows upgrade gate when essentials-tier clicks institutional format', () => {
        vi.mocked(useAuth).mockReturnValue(mockAuth({
            isAuthenticated: true,
            tier: 'essentials',
        }));
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        fireEvent.click(screen.getByText('Descargar DOCX'));
        // TierGate shows upgrade message for authenticated essentials users
        expect(screen.getByText('Acceso completo con Institutional')).toBeInTheDocument();
    });

    it('downloads TXT for anonymous users', async () => {
        const mockBlob = new Blob(['test content'], { type: 'text/plain' });
        const mockFetch = vi.fn().mockResolvedValue({
            ok: true,
            status: 200,
            blob: () => Promise.resolve(mockBlob),
        });
        global.fetch = mockFetch;
        global.URL.createObjectURL = vi.fn(() => 'blob:test');
        global.URL.revokeObjectURL = vi.fn();

        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        fireEvent.click(screen.getByText('Descargar TXT'));

        await waitFor(() => {
            expect(mockFetch).toHaveBeenCalledWith(
                'http://localhost:8000/laws/cpeum/export/txt/',
                expect.any(Object),
            );
        });
    });

    it('says when a download failed', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {});
        global.fetch = vi.fn().mockResolvedValue({ ok: false, status: 500 });
        render(<ExportDropdown lawId="amparo" />);
        fireEvent.click(screen.getByText('Descargar'));
        fireEvent.click(screen.getByText('Descargar TXT'));
        expect(await screen.findByRole('alert')).toHaveTextContent('Error al descargar');
    });

    it('allows PDF download for free-tier users', async () => {
        vi.mocked(useAuth).mockReturnValue(mockAuth({
            isAuthenticated: true,
            tier: 'essentials',
        }));
        const mockBlob = new Blob(['pdf'], { type: 'application/pdf' });
        const mockFetch = vi.fn().mockResolvedValue({
            ok: true,
            status: 200,
            blob: () => Promise.resolve(mockBlob),
        });
        global.fetch = mockFetch;
        global.URL.createObjectURL = vi.fn(() => 'blob:test');
        global.URL.revokeObjectURL = vi.fn();

        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        fireEvent.click(screen.getByText('Descargar PDF'));

        await waitFor(() => {
            expect(mockFetch).toHaveBeenCalledWith(
                'http://localhost:8000/laws/cpeum/export/pdf/',
                expect.any(Object),
            );
        });
    });

    it('allows all formats for institutional users', () => {
        vi.mocked(useAuth).mockReturnValue(mockAuth({
            isAuthenticated: true,
            tier: 'institutional',
        }));
        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        // No lock icons should be visible — all formats accessible
        // Click EPUB — should not show any message
        fireEvent.click(screen.getByText('Descargar EPUB'));
        expect(screen.queryByText('Inicia sesión para descargar en este formato')).not.toBeInTheDocument();
        expect(screen.queryByText('Formato Premium — Actualiza tu cuenta')).not.toBeInTheDocument();
    });

    it('shows tier gate with countdown on 429', async () => {
        vi.mocked(useAuth).mockReturnValue(defaultAuthState);
        const mockFetch = vi.fn().mockResolvedValue({
            ok: false,
            status: 429,
            json: () => Promise.resolve({ retry_after: 600 }),
        });
        global.fetch = mockFetch;

        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        fireEvent.click(screen.getByText('Descargar TXT'));

        await waitFor(() => {
            // TierGate inline shows countdown text
            expect(screen.getByText(/Tus consultas se renuevan en/)).toBeInTheDocument();
        });
    });

    it('shows tier gate on 403 from server for unauthenticated user', async () => {
        const mockFetch = vi.fn().mockResolvedValue({
            ok: false,
            status: 403,
            json: () => Promise.resolve({ error: 'Authentication required', required_tier: 'free' }),
        });
        global.fetch = mockFetch;

        render(<ExportDropdown lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { expanded: false }));
        // Manually force a fetch for TXT (anon should be allowed, but server returns 403)
        fireEvent.click(screen.getByText('Descargar TXT'));

        await waitFor(() => {
            // TierGate shows account creation CTA for unauthenticated users
            expect(screen.getByText('Crea tu cuenta gratuita')).toBeInTheDocument();
        });
    });
});
