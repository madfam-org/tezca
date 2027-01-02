import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { mockAuth } from '../helpers/auth-mock';
import { langState, makeLangMock } from '../helpers/lang-mock';

const mockUseLang = makeLangMock();
vi.mock('@/components/providers/LanguageContext', () => ({ useLang: () => mockUseLang() }));
vi.mock('@/components/providers/AuthContext', () => ({
    useAuth: () => mockAuth({ isAuthenticated: true, tier: 'academic' }),
}));
vi.mock('@/lib/auth-token', () => ({ getAuthToken: () => 'a-token' }));
vi.mock('@/components/InterestGate', () => ({ InterestGate: () => null }));

const api = vi.hoisted(() => ({
    getAnnotations: vi.fn(),
    createAnnotation: vi.fn(),
    deleteAnnotation: vi.fn(),
    getAlerts: vi.fn(),
    createAlert: vi.fn(),
    deleteAlert: vi.fn(),
    getStates: vi.fn(),
    getUserApiKeys: vi.fn(),
    revokeUserApiKey: vi.fn(),
}));
vi.mock('@/lib/api', () => ({ api }));

import AlertasPage from '@/app/cuenta/alertas/page';
import ApiKeysPage from '@/app/cuenta/apikeys/page';
import NotasPage from '@/app/cuenta/notas/page';
import { AlertButton } from '@/components/laws/AlertButton';
import { AnnotationPanel } from '@/components/laws/AnnotationPanel';

const NOTE = { id: 7, law_id: 'cpeum', article_id: '1', text: 'Mi nota', color: 'yellow', created_at: '2027-01-02T00:00:00Z' };
const ALERT = { id: 9, law_id: 'cpeum', alert_type: 'law_updated', delivery: 'in_app', created_at: '2027-01-02T00:00:00Z' };
const KEY = { prefix: 'abcd', name: 'Una llave', tier: 'academic', scopes: ['read'], is_active: true, created_at: '2027-01-02T00:00:00Z', last_used_at: null };
const KEY_QUESTION = '¿Revocar esta llave? Los programas que la usan dejarán de funcionar. No se puede deshacer.';
const NOTE_QUESTION = '¿Eliminar esta nota? No se puede deshacer.';

const confirm = vi.fn(() => true);
const failed = new Error('no');

beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, 'error').mockImplementation(() => {});
    window.confirm = confirm;
    confirm.mockReturnValue(true);
    mockUseLang.mockReturnValue(langState('es'));
    api.getAnnotations.mockResolvedValue({ annotations: [NOTE] });
    api.getAlerts.mockResolvedValue({ alerts: [ALERT] });
    api.getUserApiKeys.mockResolvedValue({ keys: [KEY] });
});

const panel = <AnnotationPanel lawId="cpeum" open onClose={() => {}} />;

describe.each([
    ['an API key', <ApiKeysPage key="k" />, 'Revocar', KEY_QUESTION, api.revokeUserApiKey, 'No se pudo revocar la llave. Intenta de nuevo.'],
    ['a note', <NotasPage key="n" />, 'Eliminar', NOTE_QUESTION, api.deleteAnnotation, 'No se pudo eliminar la nota. Intenta de nuevo.'],
    ['a note, beside the law', panel, 'Eliminar', NOTE_QUESTION, api.deleteAnnotation, 'No se pudo eliminar la nota. Intenta de nuevo.'],
])('before %s is gone', (_what, page, button, question, call, failure) => {
    it('asks, and does nothing on a no', async () => {
        confirm.mockReturnValue(false);
        render(page);
        fireEvent.click(await screen.findByRole('button', { name: button }));
        expect(confirm).toHaveBeenCalledWith(question);
        expect(call).not.toHaveBeenCalled();
    });

    it('goes on with a yes, and says when it failed', async () => {
        call.mockRejectedValueOnce(failed);
        render(page);
        fireEvent.click(await screen.findByRole('button', { name: button }));
        expect((await screen.findByRole('alert')).textContent).toBe(failure);

        call.mockResolvedValueOnce({});
        fireEvent.click(screen.getByRole('button', { name: button }));
        await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
    });
});

describe('a list that did not load', () => {
    it.each([
        [<NotasPage key="n" />, api.getAnnotations, 'No se pudieron cargar las notas. Intenta de nuevo.', /Aún no tienes notas/],
        [panel, api.getAnnotations, 'No se pudieron cargar las notas. Intenta de nuevo.', /No hay notas/],
        [<AlertasPage key="a" />, api.getAlerts, 'No se pudieron cargar las alertas. Intenta de nuevo.', /No tienes alertas/],
        [<ApiKeysPage key="k" />, api.getUserApiKeys, 'No se pudieron cargar las llaves.', /No tienes llaves/],
    ])('says so, and not that it is empty', async (page, call, text, empty) => {
        call.mockRejectedValueOnce(failed);
        render(page);
        expect((await screen.findByRole('alert')).textContent).toBe(text);
        expect(screen.queryByText(empty)).toBeNull();
    });
});

describe('an alert', () => {
    it('says when it could not be deleted or saved', async () => {
        api.deleteAlert.mockRejectedValueOnce(failed);
        api.createAlert.mockRejectedValueOnce(failed);
        render(<AlertasPage />);
        fireEvent.click(await screen.findByRole('button', { name: 'Eliminar' }));
        expect((await screen.findByRole('alert')).textContent).toBe('No se pudo eliminar la alerta. Intenta de nuevo.');
        fireEvent.click(screen.getByRole('button', { name: 'Agregar alerta' }));
        fireEvent.change(screen.getByLabelText('ID de ley'), { target: { value: 'cpeum' } });
        fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));
        expect(await screen.findByText('No se pudo guardar la alerta. Intenta de nuevo.')).toBeDefined();
    });

    it('of a new law follows a subject or a state, and asks for one of them', async () => {
        api.getStates.mockResolvedValue({ states: ['Jalisco', 'Oaxaca'] });
        api.createAlert.mockResolvedValue({ ...ALERT, id: 10, law_id: '', category: 'labor', state: 'Jalisco', alert_type: 'new_law' });
        render(<AlertasPage />);
        fireEvent.click(await screen.findByRole('button', { name: 'Agregar alerta' }));
        const save = screen.getByRole('button', { name: 'Guardar' }) as HTMLButtonElement;
        expect(save.disabled).toBe(true);
        fireEvent.change(screen.getByLabelText('Tipo de alerta'), { target: { value: 'new_law' } });
        expect(screen.queryByLabelText('ID de ley')).toBeNull();
        await screen.findByRole('option', { name: 'Jalisco' });
        fireEvent.change(screen.getByLabelText('Estado'), { target: { value: 'Jalisco' } });
        fireEvent.change(screen.getByLabelText('Categoría'), { target: { value: 'labor' } });
        fireEvent.click(save);
        await screen.findByText('Categoría: Laboral');
        expect(api.createAlert).toHaveBeenCalledWith('a-token', { alert_type: 'new_law', category: 'labor', state: 'Jalisco' });
    });

    it('says it beside the law too', async () => {
        api.getAlerts.mockResolvedValue({ alerts: [] });
        api.createAlert.mockRejectedValueOnce(failed);
        render(<AlertButton lawId="cpeum" />);
        fireEvent.click(screen.getByRole('button', { name: 'Seguir esta ley' }));
        expect((await screen.findByRole('alert')).textContent).toBe('No se pudo guardar la alerta. Intenta de nuevo.');
    });
});

it('speaks English, and marks the Spanish shown on a Náhuatl page', async () => {
    api.getAnnotations.mockRejectedValue(failed);
    mockUseLang.mockReturnValue(langState('en'));
    const { unmount } = render(<NotasPage />);
    expect((await screen.findByRole('alert')).textContent).toBe('Could not load the notes. Try again.');
    unmount();

    mockUseLang.mockReturnValue(langState('nah'));
    render(<NotasPage />);
    const alert = await screen.findByRole('alert');
    expect([alert.lang, alert.textContent]).toEqual(['es', 'No se pudieron cargar las notas. Intenta de nuevo.']);
});
