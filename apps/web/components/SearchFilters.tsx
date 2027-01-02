'use client';

import { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle, Label, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, Badge, Button, Input } from "@tezca/ui";
import { X, Filter, BookOpen } from 'lucide-react';
import { api } from '@/lib/api';
import { FILTER_TYPING_PAUSE_MS } from '@/lib/constants';
import { useLang, type Lang } from '@/components/providers/LanguageContext';

export interface SearchFilterState {
    jurisdiction: string[];
    category: string | null;
    state: string | null;
    municipality: string | null;
    status: string;
    law_type: string;
    sort: string;
    date_range?: string;
    title?: string;
    chapter?: string;
}

interface FacetBucket {
    key: string;
    count: number;
}

interface SearchFiltersProps {
    filters: SearchFilterState;
    onFiltersChange: (filters: SearchFilterState) => void;
    resultCount?: number;
    facets?: Record<string, FacetBucket[]>;
}

const content = {
    es: {
        filters: 'Filtros',
        activeSingular: 'activo',
        activePlural: 'activos',
        clear: 'Limpiar',
        resultSingular: 'resultado',
        resultPlural: 'resultados',
        foundSingular: 'encontrado',
        foundPlural: 'encontrados',
        jurisdiction: 'Jurisdicci\u00f3n',
        stateLabel: 'Estado',
        allStates: 'Todos los estados',
        municipality: 'Municipio',
        allMunicipalities: 'Todos los municipios',
        category: 'Categor\u00eda',
        selectCategory: 'Selecciona una categor\u00eda',
        statusValidity: 'Estado (Vigencia)',
        structure: 'Estructura',
        titleLabel: 'T\u00edtulo (ej. "T\u00cdTULO I")',
        titlePlaceholder: 'Filtrar por t\u00edtulo...',
        chapterLabel: 'Cap\u00edtulo (ej. "CAP\u00cdTULO I")',
        chapterPlaceholder: 'Filtrar por cap\u00edtulo...',
        publicationDate: 'Fecha de publicaci\u00f3n',
        anyDate: 'Cualquier fecha',
        thisYear: 'Este a\u00f1o',
        lastYear: 'A\u00f1o pasado',
        last5Years: '\u00daltimos 5 a\u00f1os',
        older: 'M\u00e1s antiguos',
        lawType: 'Tipo de Ley',
        allTypes: 'Todas',
        legislative: 'Legislativas',
        nonLegislative: 'No Legislativas',
        sortBy: 'Ordenar por',
    },
    en: {
        filters: 'Filters',
        activeSingular: 'active',
        activePlural: 'active',
        clear: 'Clear',
        resultSingular: 'result',
        resultPlural: 'results',
        foundSingular: 'found',
        foundPlural: 'found',
        jurisdiction: 'Jurisdiction',
        stateLabel: 'State',
        allStates: 'All states',
        municipality: 'Municipality',
        allMunicipalities: 'All municipalities',
        category: 'Category',
        selectCategory: 'Select a category',
        statusValidity: 'Status (Validity)',
        structure: 'Structure',
        titleLabel: 'Title (e.g. "TITULO I")',
        titlePlaceholder: 'Filter by title...',
        chapterLabel: 'Chapter (e.g. "CAPITULO I")',
        chapterPlaceholder: 'Filter by chapter...',
        publicationDate: 'Publication date',
        anyDate: 'Any date',
        thisYear: 'This year',
        lastYear: 'Last year',
        last5Years: 'Last 5 years',
        older: 'Older',
        lawType: 'Law Type',
        allTypes: 'All',
        legislative: 'Legislative',
        nonLegislative: 'Non-Legislative',
        sortBy: 'Sort by',
    },
    nah: {
        filters: 'Tlachiyaliztli',
        activeSingular: 'mochihua',
        activePlural: 'mochihua',
        clear: 'Xicchīpahua',
        resultSingular: 'tlanextīliztli',
        resultPlural: 'tlanextīliztli',
        foundSingular: 'monextia',
        foundPlural: 'monextia',
        jurisdiction: 'Tenahuatilizpan',
        stateLabel: 'Altepetl',
        allStates: 'Mochi altepetl',
        municipality: 'Calpulli',
        allMunicipalities: 'Mochi calpulli',
        category: 'Tlamantli',
        selectCategory: 'Xicpēpena cē tlamantli',
        statusValidity: 'Tlaneltilīliztli',
        structure: 'Tlachihualiztli',
        titleLabel: 'Tōcāitl',
        titlePlaceholder: 'Xictlatemo tōcāitl...',
        chapterLabel: 'Capitulo',
        chapterPlaceholder: 'Xictlatemo capitulo...',
        publicationDate: 'Tlanextīliliztli',
        anyDate: 'Mochi tōnalli',
        thisYear: 'Inīn xihuitl',
        lastYear: 'Achtopa xihuitl',
        last5Years: 'Tlāmian 5 xihuitl',
        older: 'Huēhcāuh',
        lawType: 'Tenahuatilli tlamantli',
        allTypes: 'Mochi',
        legislative: 'Tenahuatīlli',
        nonLegislative: 'Ahmo Tenahuatīlli',
        sortBy: 'Xictlalia ic',
    },
} as const;

function getJurisdictions(lang: Lang) {
    const names: Record<Lang, Record<string, string>> = {
        es: { federal: 'Federal', state: 'Estatal', municipal: 'Municipal' },
        en: { federal: 'Federal', state: 'State', municipal: 'Municipal' },
        nah: { federal: 'Federal', state: 'Altepetl', municipal: 'Calpulli' },
    };
    return [
        { id: 'federal', name: names[lang].federal, icon: '\u{1F3DB}\uFE0F' },
        { id: 'state', name: names[lang].state, icon: '\u{1F3E2}' },
        { id: 'municipal', name: names[lang].municipal, icon: '\u{1F3D8}\uFE0F' },
    ];
}

export function getCategories(lang: Lang) {
    const labels: Record<Lang, Record<string, string>> = {
        es: { all: 'Todas las categor\u00edas', criminal: 'Penal', commercial: 'Mercantil', fiscal: 'Fiscal', labor: 'Laboral', administrative: 'Administrativo', constitutional: 'Constitucional' },
        en: { all: 'All categories', criminal: 'Criminal', commercial: 'Commercial', fiscal: 'Tax', labor: 'Labor', administrative: 'Administrative', constitutional: 'Constitutional' },
        nah: { all: 'Mochi tlamantli', criminal: 'Tēīxnāmiquiliztli', commercial: 'Tlanāmacaliztli', fiscal: 'Tequitl', labor: 'Tequipanōliztli', administrative: 'Tēuctlahtoāni', constitutional: 'Tenahuatilli' },
    };
    const l = labels[lang];
    return [
        { value: 'all', label: l.all },
        { value: 'civil', label: 'Civil' },
        { value: 'criminal', label: l.criminal },
        { value: 'commercial', label: l.commercial },
        { value: 'fiscal', label: l.fiscal },
        { value: 'labor', label: l.labor },
        { value: 'administrative', label: l.administrative },
        { value: 'constitutional', label: l.constitutional },
    ];
}

function getStatusOptions(lang: Lang) {
    const labels: Record<Lang, Record<string, string>> = {
        es: { all: 'Todos', vigente: 'Vigente', abrogada: 'Abrogada' },
        en: { all: 'All', vigente: 'In force', abrogada: 'Repealed' },
        nah: { all: 'Mochi', vigente: 'Mochihua', abrogada: 'Ōmopōuh' },
    };
    const l = labels[lang];
    return [
        { value: 'all', label: l.all },
        { value: 'vigente', label: l.vigente },
        { value: 'abrogada', label: l.abrogada },
    ];
}

function getSortOptions(lang: Lang) {
    const labels: Record<Lang, Record<string, string>> = {
        es: { relevance: 'Relevancia', date_desc: 'M\u00e1s recientes', date_asc: 'M\u00e1s antiguos', name: 'Nombre (A-Z)' },
        en: { relevance: 'Relevance', date_desc: 'Most recent', date_asc: 'Oldest', name: 'Name (A-Z)' },
        nah: { relevance: 'Tlaiyōcāyōtl', date_desc: 'Yancuīc', date_asc: 'Huēhcāuh', name: 'Tōcāitl (A-Z)' },
    };
    const l = labels[lang];
    return [
        { value: 'relevance', label: l.relevance },
        { value: 'date_desc', label: l.date_desc },
        { value: 'date_asc', label: l.date_asc },
        { value: 'name', label: l.name },
    ];
}

/**
 * How many results a choice has, or null when the search did not look at it: with
 * «Federal» chosen, the other levels have no count, which is not a count of zero.
 */
function getFacetCount(facets: Record<string, FacetBucket[]> | undefined, facetKey: string, value: string, chosen: string[]): number | null {
    if (!facets?.[facetKey]) return null;
    if (chosen.length > 0 && !chosen.includes(value)) return null;
    const bucket = facets[facetKey].find(b => b.key === value);
    return bucket ? bucket.count : 0;
}

/** The one choice of a filter, or none when it is open. */
function chosenIn(value?: string | null): string[] {
    return value && value !== 'all' ? [value] : [];
}

interface TypedFilterProps {
    id: string;
    value: string;
    placeholder: string;
    onCommit: (value: string) => void;
}

/** A filter that is typed: it searches when the typing stops, not on every key. */
function TypedFilter({ id, value, placeholder, onCommit }: TypedFilterProps) {
    const [text, setText] = useState(value);
    const [shownValue, setShownValue] = useState(value);
    if (value !== shownValue) {
        setShownValue(value);
        setText(value);
    }

    useEffect(() => {
        if (text === value) return;
        const timer = setTimeout(() => onCommit(text), FILTER_TYPING_PAUSE_MS);
        return () => clearTimeout(timer);
    }, [text, value, onCommit]);

    return (
        <Input
            id={id}
            placeholder={placeholder}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && text !== value) onCommit(text); }}
            className="h-8 text-sm"
        />
    );
}

export function SearchFilters({ filters, onFiltersChange, resultCount, facets }: SearchFiltersProps) {
    const { lang } = useLang();
    const t = content[lang];

    const JURISDICTIONS = getJurisdictions(lang);
    const CATEGORIES = getCategories(lang);
    const STATUS_OPTIONS = getStatusOptions(lang);
    const SORT_OPTIONS = getSortOptions(lang);

    const [states, setStates] = useState<string[]>([]);
    const [municipalities, setMunicipalities] = useState<{ municipality: string; state: string; count: number }[]>([]);

    const showStateSelector = filters.jurisdiction.includes('state');

    useEffect(() => {
        if (showStateSelector) {
            api.getStates().then(data => setStates(data.states)).catch(console.error);
        }
    }, [showStateSelector]);

    const showMunicipalitySelector = filters.jurisdiction.includes('municipal');

    useEffect(() => {
        if (showMunicipalitySelector) {
            api.getMunicipalities(filters.state || undefined)
                .then(setMunicipalities)
                .catch(() => setMunicipalities([]));
        }
    }, [showMunicipalitySelector, filters.state]);

    const toggleJurisdiction = (jurisdictionId: string) => {
        const newJurisdictions = filters.jurisdiction.includes(jurisdictionId)
            ? filters.jurisdiction.filter(j => j !== jurisdictionId)
            : [...filters.jurisdiction, jurisdictionId];

        // If removing state, clear state selection
        const newState = (!newJurisdictions.includes('state')) ? null : filters.state;

        onFiltersChange({ ...filters, jurisdiction: newJurisdictions, state: newState });
    };

    const clearFilters = () => {
        onFiltersChange({
            jurisdiction: ['federal'], // Default to federal
            category: null,
            state: null,
            municipality: null,
            status: 'all',
            law_type: 'all',
            sort: 'relevance',
            title: '',
            chapter: '',
        });
    };

    const activeFilterCount = () => {
        let count = 0;
        if (filters.jurisdiction.length !== 1 || !filters.jurisdiction.includes('federal')) count++;
        if (filters.category && filters.category !== 'all') count++;
        if (filters.state && filters.state !== 'all') count++;
        if (filters.municipality && filters.municipality !== 'all') count++;
        if (filters.status !== 'all') count++;
        if (filters.law_type && filters.law_type !== 'all') count++;
        if (filters.sort !== 'relevance') count++;
        if (filters.title) count++;
        if (filters.chapter) count++;
        return count;
    };

    const activeCount = activeFilterCount();

    return (
        <Card className="mb-6" role="search" aria-label={t.filters}>
            <CardHeader className="pb-4">
                <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                        <CardTitle className="text-lg">
                            <Filter aria-hidden="true" className="inline h-5 w-5 mr-2" />
                            {t.filters}
                        </CardTitle>
                        {activeCount > 0 && (
                            <Badge variant="secondary" className="text-xs">
                                {activeCount} {activeCount !== 1 ? t.activePlural : t.activeSingular}
                            </Badge>
                        )}
                    </div>

                    {activeCount > 0 && (
                        <Button
                            variant="ghost"
                            size="sm"
                            onClick={clearFilters}
                            className="h-8"
                        >
                            <X className="mr-1 h-4 w-4" />
                            {t.clear}
                        </Button>
                    )}
                </div>

                {resultCount !== undefined && (
                    <p className="text-sm text-muted-foreground mt-2" aria-live="polite">
                        {resultCount} {resultCount !== 1 ? t.resultPlural : t.resultSingular} {resultCount !== 1 ? t.foundPlural : t.foundSingular}
                    </p>
                )}
            </CardHeader>

            <CardContent className="space-y-6">
                {/* Jurisdiction */}
                <div>
                    <Label className="mb-3 block text-sm font-medium">{t.jurisdiction}</Label>
                    <div className="flex flex-wrap gap-2">
                        {JURISDICTIONS.map((jurisdiction) => {
                            // Municipal laws are stored without their state, so a search by
                            // state does not look at them.
                            const unseen = jurisdiction.id === 'municipal' && chosenIn(filters.state).length > 0;
                            const count = unseen ? null : getFacetCount(facets, 'by_tier', jurisdiction.id, filters.jurisdiction);
                            return (
                                <Button
                                    key={jurisdiction.id}
                                    variant={filters.jurisdiction.includes(jurisdiction.id) ? 'default' : 'outline'}
                                    size="sm"
                                    onClick={() => toggleJurisdiction(jurisdiction.id)}
                                    aria-pressed={filters.jurisdiction.includes(jurisdiction.id)}
                                    className={`transition-all ${count === 0 ? 'opacity-50' : ''}`}
                                >
                                    <span className="mr-1.5">{jurisdiction.icon}</span>
                                    {jurisdiction.name}
                                    {count !== null && (
                                        <span className="ml-1.5 text-xs opacity-80">({count.toLocaleString()})</span>
                                    )}
                                </Button>
                            );
                        })}
                    </div>
                </div>

                {/* State Selector - Conditional */}
                {showStateSelector && (
                    <div className="animate-in fade-in slide-in-from-top-2 duration-200">
                        <Label htmlFor="state" className="mb-2 block text-sm font-medium">
                            {t.stateLabel}
                        </Label>
                        <Select
                            value={filters.state || 'all'}
                            onValueChange={(value: string) =>
                                onFiltersChange({ ...filters, state: value === 'all' ? null : value })
                            }
                        >
                            <SelectTrigger id="state">
                                <SelectValue placeholder={t.allStates} />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem value="all">{t.allStates}</SelectItem>
                                {states.map((state) => (
                                    <SelectItem key={state} value={state}>
                                        {state}
                                    </SelectItem>
                                ))}
                            </SelectContent>
                        </Select>
                    </div>
                )}

                {/* Municipality Selector - Conditional */}
                {showMunicipalitySelector && (
                    <div className="animate-in fade-in slide-in-from-top-2 duration-200">
                        <Label htmlFor="municipality" className="mb-2 block text-sm font-medium">
                            {t.municipality}
                        </Label>
                        <Select
                            value={filters.municipality || 'all'}
                            onValueChange={(value: string) =>
                                onFiltersChange({ ...filters, municipality: value === 'all' ? null : value })
                            }
                        >
                            <SelectTrigger id="municipality">
                                <SelectValue placeholder={t.allMunicipalities} />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem value="all">{t.allMunicipalities}</SelectItem>
                                {municipalities.map((m) => (
                                    <SelectItem key={m.municipality} value={m.municipality}>
                                        {m.municipality} ({m.count})
                                    </SelectItem>
                                ))}
                            </SelectContent>
                        </Select>
                    </div>
                )}

                {/* Category */}
                <div>
                    <Label htmlFor="category" className="mb-2 block text-sm font-medium">
                        {t.category}
                    </Label>
                    <Select
                        value={filters.category || 'all'}
                        onValueChange={(value: string) =>
                            onFiltersChange({ ...filters, category: value === 'all' ? null : value })
                        }
                    >
                        <SelectTrigger id="category">
                            <SelectValue placeholder={t.selectCategory} />
                        </SelectTrigger>
                        <SelectContent>
                            {CATEGORIES.map((cat) => {
                                const count = cat.value !== 'all' ? getFacetCount(facets, 'by_category', cat.value, chosenIn(filters.category)) : null;
                                return (
                                    <SelectItem key={cat.value} value={cat.value} className={count === 0 ? 'opacity-50' : ''}>
                                        {cat.label}{count !== null ? ` (${count.toLocaleString()})` : ''}
                                    </SelectItem>
                                );
                            })}
                        </SelectContent>
                    </Select>
                </div>

                {/* Status */}
                <div>
                    <Label htmlFor="status" className="mb-2 block text-sm font-medium">
                        {t.statusValidity}
                    </Label>
                    <Select
                        value={filters.status}
                        onValueChange={(value: string) => onFiltersChange({ ...filters, status: value })}
                    >
                        <SelectTrigger id="status">
                            <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                            {STATUS_OPTIONS.map((opt) => {
                                const count = opt.value !== 'all' ? getFacetCount(facets, 'by_status', opt.value, chosenIn(filters.status)) : null;
                                return (
                                    <SelectItem key={opt.value} value={opt.value} className={count === 0 ? 'opacity-50' : ''}>
                                        {opt.label}{count !== null ? ` (${count.toLocaleString()})` : ''}
                                    </SelectItem>
                                );
                            })}
                        </SelectContent>
                    </Select>
                </div>

                {/* Law Type */}
                <div>
                    <Label htmlFor="law_type" className="mb-2 block text-sm font-medium">
                        {t.lawType}
                    </Label>
                    <Select
                        value={filters.law_type || 'all'}
                        onValueChange={(value: string) => onFiltersChange({ ...filters, law_type: value })}
                    >
                        <SelectTrigger id="law_type">
                            <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                            <SelectItem value="all">{t.allTypes}</SelectItem>
                            {(['legislative', 'non_legislative'] as const).map((val) => {
                                const count = getFacetCount(facets, 'by_law_type', val, chosenIn(filters.law_type));
                                const label = val === 'legislative' ? t.legislative : t.nonLegislative;
                                return (
                                    <SelectItem key={val} value={val} className={count === 0 ? 'opacity-50' : ''}>
                                        {label}{count !== null ? ` (${count.toLocaleString()})` : ''}
                                    </SelectItem>
                                );
                            })}
                        </SelectContent>
                    </Select>
                </div>

                {/* Structure Filters (New) */}
                <div>
                    <h3 className="mb-3 text-sm font-medium flex items-center gap-2 text-muted-foreground border-t pt-4">
                        <BookOpen aria-hidden="true" className="h-4 w-4" />
                        {t.structure}
                    </h3>

                    <div className="space-y-3">
                        <div>
                            <Label htmlFor="title_filter" className="mb-2 block text-xs font-medium text-muted-foreground">
                                {t.titleLabel}
                            </Label>
                            <TypedFilter
                                id="title_filter"
                                placeholder={t.titlePlaceholder}
                                value={filters.title || ''}
                                onCommit={(title) => onFiltersChange({ ...filters, title })}
                            />
                        </div>

                        <div>
                            <Label htmlFor="chapter_filter" className="mb-2 block text-xs font-medium text-muted-foreground">
                                {t.chapterLabel}
                            </Label>
                            <TypedFilter
                                id="chapter_filter"
                                placeholder={t.chapterPlaceholder}
                                value={filters.chapter || ''}
                                onCommit={(chapter) => onFiltersChange({ ...filters, chapter })}
                            />
                        </div>
                    </div>
                </div>

                <div>
                    <Label htmlFor="date_range" className="mb-2 block text-sm font-medium">
                        {t.publicationDate}
                    </Label>
                    <Select
                        value={filters.date_range || 'all'}
                        onValueChange={(value: string) => onFiltersChange({ ...filters, date_range: value })}
                    >
                        <SelectTrigger id="date_range">
                            <SelectValue placeholder={t.anyDate} />
                        </SelectTrigger>
                        <SelectContent>
                            <SelectItem value="all">{t.anyDate}</SelectItem>
                            <SelectItem value="this_year">{t.thisYear}</SelectItem>
                            <SelectItem value="last_year">{t.lastYear}</SelectItem>
                            <SelectItem value="last_5_years">{t.last5Years}</SelectItem>
                            <SelectItem value="older">{t.older}</SelectItem>
                        </SelectContent>
                    </Select>
                </div>

                {/* Sort */}
                <div>
                    <Label htmlFor="sort" className="mb-2 block text-sm font-medium">
                        {t.sortBy}
                    </Label>
                    <Select
                        value={filters.sort}
                        onValueChange={(value: string) => onFiltersChange({ ...filters, sort: value })}
                    >
                        <SelectTrigger id="sort">
                            <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                            {SORT_OPTIONS.map((opt) => (
                                <SelectItem key={opt.value} value={opt.value}>
                                    {opt.label}
                                </SelectItem>
                            ))}
                        </SelectContent>
                    </Select>
                </div>
            </CardContent>
        </Card>
    );
}
