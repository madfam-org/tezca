'use client';

import { useState, useEffect } from 'react';
import { Card } from '@tezca/ui';
import { Bell, Trash2, Plus } from 'lucide-react';
import { api, type AlertData } from '@/lib/api';
import { useAuth } from '@/components/providers/AuthContext';
import { useLang } from '@/components/providers/LanguageContext';
import { getAuthToken } from '@/lib/auth-token';
import { FailureNotice } from '@/components/FailureNotice';
import { accountMessages } from '@/lib/account-messages';
import { getCategories } from '@/components/SearchFilters';

const content = {
    es: {
        title: 'Mis alertas',
        subtitle: 'Recibe notificaciones cuando cambien las leyes que sigues.',
        empty: 'No tienes alertas activas. Sigue una ley para recibir notificaciones.',
        delete: 'Eliminar',
        loading: 'Cargando alertas...',
        alertTypes: { law_updated: 'Ley actualizada', new_version: 'Nueva versión', new_law: 'Nueva ley' } as Record<string, string>,
        delivery: { in_app: 'En la app', email: 'Correo' } as Record<string, string>,
        law: 'Ley',
        category: 'Categoría',
        state: 'Estado',
        type: 'Tipo',
        addAlert: 'Agregar alerta',
        newAlertType: 'Tipo de alerta',
        lawId: 'ID de ley',
        save: 'Guardar',
        cancel: 'Cancelar',
    },
    en: {
        title: 'My alerts',
        subtitle: 'Get notified when the laws you follow change.',
        empty: 'No active alerts. Watch a law to get notifications.',
        delete: 'Delete',
        loading: 'Loading alerts...',
        alertTypes: { law_updated: 'Law updated', new_version: 'New version', new_law: 'New law' } as Record<string, string>,
        delivery: { in_app: 'In-app', email: 'Email' } as Record<string, string>,
        law: 'Law',
        category: 'Category',
        state: 'State',
        type: 'Type',
        addAlert: 'Add alert',
        newAlertType: 'Alert type',
        lawId: 'Law ID',
        save: 'Save',
        cancel: 'Cancel',
    },
    nah: {
        title: 'Notēnahuatīlhuān',
        subtitle: 'Xicceliz tēnahuatīlmeh ihcuāc mopatlaz tenahuatīlmeh.',
        empty: 'Ahmo oncah tēnahuatīlmeh. Xictlachili cē tenahuatilli.',
        delete: 'Xicpoloa',
        loading: 'Motēmoa tēnahuatīlmeh...',
        alertTypes: { law_updated: 'Ōmopatlac', new_version: 'Yancuīc', new_law: 'Yancuīc tenahuatilli' } as Record<string, string>,
        delivery: { in_app: 'Nican', email: 'Correo' } as Record<string, string>,
        law: 'Tenahuatilli',
        category: 'Tlamantli',
        state: 'Altepetl',
        type: 'Tlamantli',
        addAlert: 'Xictlālia tēnahuatīlli',
        newAlertType: 'Tlamantli',
        lawId: 'Tenahuatilli ID',
        save: 'Xicpiya',
        cancel: 'Xictlacahua',
    },
};

export default function AlertasPage() {
    const { lang } = useLang();
    const t = content[lang];
    const messages = accountMessages(lang).alerts;
    const { isAuthenticated } = useAuth();
    const [alerts, setAlerts] = useState<AlertData[]>([]);
    const [loading, setLoading] = useState(true);
    const [failure, setFailure] = useState<keyof typeof messages | null>(null);
    const [adding, setAdding] = useState(false);
    const [newAlertType, setNewAlertType] = useState('law_updated');
    const [newLawId, setNewLawId] = useState('');
    const [newCategory, setNewCategory] = useState('');
    const [newState, setNewState] = useState('');
    const [states, setStates] = useState<string[]>([]);

    // A new law is followed by its subject or its state; a law we have, by its id.
    const isNewLaw = newAlertType === 'new_law';
    const canSave = isNewLaw ? Boolean(newCategory || newState) : Boolean(newLawId.trim());
    const subjects = getCategories(lang).filter((c) => c.value !== 'all');
    const subjectName = (id: string) => subjects.find((c) => c.value === id)?.label ?? id;

    useEffect(() => {
        if (adding && isNewLaw) {
            api.getStates().then((data) => setStates(data.states)).catch(console.error);
        }
    }, [adding, isNewLaw]);

    useEffect(() => {
        async function fetch() {
            const token = getAuthToken();
            if (!token) {
                setLoading(false);
                return;
            }
            try {
                const res = await api.getAlerts(token);
                setAlerts(res.alerts);
            } catch {
                setFailure('loadFailed');
            } finally {
                setLoading(false);
            }
        }
        if (isAuthenticated) fetch();
        else setLoading(false);
    }, [isAuthenticated]);

    const handleDelete = async (id: number) => {
        const token = getAuthToken();
        if (!token) return;
        setFailure(null);
        try {
            await api.deleteAlert(token, id);
            setAlerts((prev) => prev.filter((a) => a.id !== id));
        } catch {
            setFailure('deleteFailed');
        }
    };

    const handleCreate = async () => {
        const token = getAuthToken();
        if (!token) return;
        setFailure(null);
        try {
            const alert = await api.createAlert(token, {
                alert_type: newAlertType,
                ...(isNewLaw
                    ? { category: newCategory, state: newState }
                    : { law_id: newLawId.trim() }),
            });
            setAlerts((prev) => [...prev, alert]);
            setAdding(false);
            setNewLawId('');
            setNewCategory('');
            setNewState('');
        } catch {
            setFailure('saveFailed');
        }
    };

    return (
        <div className="max-w-3xl mx-auto">
            <div className="flex items-center justify-between mb-6">
                <div className="flex items-center gap-3">
                    <Bell className="h-6 w-6 text-primary" />
                    <div>
                        <h1 className="text-2xl font-bold text-foreground">{t.title}</h1>
                        <p className="text-sm text-muted-foreground">{t.subtitle}</p>
                    </div>
                </div>
                {isAuthenticated && !adding && (
                    <button
                        onClick={() => setAdding(true)}
                        className="flex items-center gap-1.5 px-3 py-1.5 text-sm bg-primary text-primary-foreground rounded-md hover:bg-primary/90 transition-colors"
                    >
                        <Plus className="h-4 w-4" /> {t.addAlert}
                    </button>
                )}
            </div>

            <FailureNotice message={failure && messages[failure]} className="mb-4" />

            {adding && (
                <Card className="p-4 mb-4 space-y-3">
                    <div>
                        <label htmlFor="alert-type" className="text-xs font-medium text-muted-foreground">{t.newAlertType}</label>
                        <select
                            id="alert-type"
                            value={newAlertType}
                            onChange={(e) => setNewAlertType(e.target.value)}
                            className="w-full mt-1 text-sm border rounded-md p-2 bg-transparent"
                        >
                            <option value="law_updated">{t.alertTypes.law_updated}</option>
                            <option value="new_version">{t.alertTypes.new_version}</option>
                            <option value="new_law">{t.alertTypes.new_law}</option>
                        </select>
                    </div>
                    {isNewLaw ? (
                        <>
                            <div>
                                <label htmlFor="alert-category" className="text-xs font-medium text-muted-foreground">{t.category}</label>
                                <select
                                    id="alert-category"
                                    value={newCategory}
                                    onChange={(e) => setNewCategory(e.target.value)}
                                    className="w-full mt-1 text-sm border rounded-md p-2 bg-transparent"
                                >
                                    <option value="">—</option>
                                    {subjects.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
                                </select>
                            </div>
                            <div>
                                <label htmlFor="alert-state" className="text-xs font-medium text-muted-foreground">{t.state}</label>
                                <select
                                    id="alert-state"
                                    value={newState}
                                    onChange={(e) => setNewState(e.target.value)}
                                    className="w-full mt-1 text-sm border rounded-md p-2 bg-transparent"
                                >
                                    <option value="">—</option>
                                    {states.map((s) => <option key={s} value={s}>{s}</option>)}
                                </select>
                            </div>
                        </>
                    ) : (
                        <div>
                            <label htmlFor="alert-law" className="text-xs font-medium text-muted-foreground">{t.lawId}</label>
                            <input
                                id="alert-law"
                                type="text"
                                value={newLawId}
                                onChange={(e) => setNewLawId(e.target.value)}
                                className="w-full mt-1 text-sm border rounded-md p-2 bg-transparent"
                                placeholder="cpeum"
                            />
                        </div>
                    )}
                    <div className="flex gap-2">
                        <button
                            onClick={handleCreate}
                            disabled={!canSave}
                            className="text-sm px-3 py-1.5 bg-primary text-primary-foreground rounded-md disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                            {t.save}
                        </button>
                        <button
                            onClick={() => setAdding(false)}
                            className="text-sm px-3 py-1.5 text-muted-foreground hover:text-foreground"
                        >
                            {t.cancel}
                        </button>
                    </div>
                </Card>
            )}

            {loading ? (
                <p className="text-sm text-muted-foreground text-center py-12">{t.loading}</p>
            ) : alerts.length === 0 ? failure !== 'loadFailed' && (
                <Card className="p-12 text-center text-muted-foreground">{t.empty}</Card>
            ) : (
                <div className="space-y-2">
                    {alerts.map((alert) => (
                        <Card key={alert.id} className="p-4 flex items-center justify-between">
                            <div className="min-w-0">
                                <div className="flex items-center gap-2 flex-wrap">
                                    <span className="text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary font-medium">
                                        {t.alertTypes[alert.alert_type] || alert.alert_type}
                                    </span>
                                    {alert.law_id && (
                                        <span className="text-xs text-muted-foreground">
                                            {t.law}: {alert.law_id}
                                        </span>
                                    )}
                                    {alert.category && (
                                        <span className="text-xs text-muted-foreground">
                                            {t.category}: {subjectName(alert.category)}
                                        </span>
                                    )}
                                    {alert.state && (
                                        <span className="text-xs text-muted-foreground">
                                            {t.state}: {alert.state}
                                        </span>
                                    )}
                                </div>
                                <p className="text-xs text-muted-foreground mt-1">
                                    {new Date(alert.created_at).toLocaleDateString()}
                                    {' · '}
                                    {t.delivery[alert.delivery] || alert.delivery}
                                </p>
                            </div>
                            <button
                                onClick={() => handleDelete(alert.id)}
                                className="p-2 rounded-md hover:bg-destructive/10 text-destructive flex-shrink-0"
                                aria-label={t.delete}
                            >
                                <Trash2 className="h-4 w-4" />
                            </button>
                        </Card>
                    ))}
                </div>
            )}
        </div>
    );
}
