import type { Lang } from '@/lib/lang';

/**
 * What a signed-in person is told when something of theirs could not be done,
 * and what they are asked before something is gone for good.
 *
 * No speaker has checked a Náhuatl version, so those pages show the Spanish.
 */
const es = {
    notes: {
        confirmDelete: '¿Eliminar esta nota? No se puede deshacer.',
        loadFailed: 'No se pudieron cargar las notas. Intenta de nuevo.',
        saveFailed: 'No se pudo guardar la nota. Intenta de nuevo.',
        deleteFailed: 'No se pudo eliminar la nota. Intenta de nuevo.',
    },
    alerts: {
        loadFailed: 'No se pudieron cargar las alertas. Intenta de nuevo.',
        saveFailed: 'No se pudo guardar la alerta. Intenta de nuevo.',
        deleteFailed: 'No se pudo eliminar la alerta. Intenta de nuevo.',
    },
    keys: {
        confirmRevoke: '¿Revocar esta llave? Los programas que la usan dejarán de funcionar. No se puede deshacer.',
        revokeFailed: 'No se pudo revocar la llave. Intenta de nuevo.',
    },
    plan: {
        justPaid: 'Si acabas de pagar, tu plan aparece aquí en cuanto se confirme el pago. Puede tardar unos minutos.',
    },
};

const en: typeof es = {
    notes: {
        confirmDelete: 'Delete this note? This cannot be undone.',
        loadFailed: 'Could not load the notes. Try again.',
        saveFailed: 'Could not save the note. Try again.',
        deleteFailed: 'Could not delete the note. Try again.',
    },
    alerts: {
        loadFailed: 'Could not load the alerts. Try again.',
        saveFailed: 'Could not save the alert. Try again.',
        deleteFailed: 'Could not delete the alert. Try again.',
    },
    keys: {
        confirmRevoke: 'Revoke this key? Programs that use it will stop working. This cannot be undone.',
        revokeFailed: 'Could not revoke the key. Try again.',
    },
    plan: {
        justPaid: 'If you have just paid, your plan appears here as soon as the payment is confirmed. It can take a few minutes.',
    },
};

export function accountMessages(lang: Lang): typeof es {
    return lang === 'en' ? en : es;
}
