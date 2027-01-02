'use client';

import { useState, useEffect, useRef } from 'react';
import { useRouter } from 'next/navigation';
import { Input } from '@tezca/ui';
import { Badge } from '@tezca/ui';
import { api } from '@/lib/api';
import { useLang } from '@/components/providers/LanguageContext';
import type { Lang } from '@/components/providers/LanguageContext';
import { useDebounce } from '@/hooks/useDebounce';
import { SEARCH_DEBOUNCE_MS } from '@/lib/constants';

interface Suggestion {
    id: string;
    name: string;
    tier: string;
}

interface SearchAutocompleteProps {
    onSearch: (query: string) => void;
    /** Each change that the reader types, for a search button outside the box. */
    onQueryChange?: (query: string) => void;
    placeholder?: string;
    className?: string;
    defaultValue?: string;
}

const TIER_LABELS: Record<Lang, Record<string, string>> = {
    es: { federal: 'Federal', state: 'Estatal', municipal: 'Municipal' },
    en: { federal: 'Federal', state: 'State', municipal: 'Municipal' },
    nah: { federal: 'Federal', state: 'Altepetl', municipal: 'Calpulli' },
};

export function SearchAutocomplete({ onSearch, onQueryChange, placeholder, className, defaultValue = '' }: SearchAutocompleteProps) {
    const { lang } = useLang();
    const tierLabels = TIER_LABELS[lang];
    const router = useRouter();
    const [query, setQuery] = useState(defaultValue);
    const [shownDefault, setShownDefault] = useState(defaultValue);
    // Suggestions are for a reader who is typing: not for the words that a page
    // opens with, nor over the results of a search already made.
    const [typing, setTyping] = useState(false);
    if (defaultValue !== shownDefault) {
        setShownDefault(defaultValue);
        if (!typing) setQuery(defaultValue);
    }
    const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
    const [isOpen, setIsOpen] = useState(false);
    const [activeIndex, setActiveIndex] = useState(-1);
    const debouncedQuery = useDebounce(query, SEARCH_DEBOUNCE_MS);
    const containerRef = useRef<HTMLDivElement>(null);
    const listboxId = 'search-autocomplete-listbox';

    useEffect(() => {
        if (!typing || debouncedQuery !== query) return;
        let current = true;
        const show = (found: Suggestion[]) => {
            if (!current) return;
            setSuggestions(found);
            setIsOpen(found.length > 0);
            setActiveIndex(-1);
        };
        if (debouncedQuery.length < 2) show([]);
        else api.suggest(debouncedQuery).then(show, () => show([]));
        return () => { current = false; };
    }, [debouncedQuery, query, typing]);

    const search = () => {
        setTyping(false);
        setIsOpen(false);
        onSearch(query);
    };

    // Close on outside click
    useEffect(() => {
        function handleClickOutside(e: MouseEvent) {
            if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
                setIsOpen(false);
            }
        }
        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, []);

    const handleKeyDown = (e: React.KeyboardEvent) => {
        if (!isOpen) {
            if (e.key === 'Enter') {
                e.preventDefault();
                search();
            }
            return;
        }

        switch (e.key) {
            case 'ArrowDown':
                e.preventDefault();
                setActiveIndex(prev => (prev < suggestions.length - 1 ? prev + 1 : 0));
                break;
            case 'ArrowUp':
                e.preventDefault();
                setActiveIndex(prev => (prev > 0 ? prev - 1 : suggestions.length - 1));
                break;
            case 'Enter':
                e.preventDefault();
                if (activeIndex >= 0 && activeIndex < suggestions.length) {
                    router.push(`/leyes/${suggestions[activeIndex].id}`);
                    setIsOpen(false);
                } else {
                    search();
                }
                break;
            case 'Escape':
                setIsOpen(false);
                setActiveIndex(-1);
                break;
        }
    };

    const handleSuggestionClick = (suggestion: Suggestion) => {
        setIsOpen(false);
        router.push(`/leyes/${suggestion.id}`);
    };

    return (
        <div ref={containerRef} className="relative">
            <Input
                type="text"
                value={query}
                onChange={(e) => {
                    setTyping(true);
                    setQuery(e.target.value);
                    onQueryChange?.(e.target.value);
                }}
                onKeyDown={handleKeyDown}
                onFocus={() => { if (suggestions.length > 0) setIsOpen(true); }}
                placeholder={placeholder}
                className={className}
                role="combobox"
                aria-expanded={isOpen}
                aria-controls={listboxId}
                aria-activedescendant={activeIndex >= 0 ? `suggestion-${activeIndex}` : undefined}
                aria-autocomplete="list"
            />
            {isOpen && suggestions.length > 0 && (
                <ul
                    id={listboxId}
                    role="listbox"
                    className="absolute z-50 mt-1 w-full max-w-[calc(100vw-2rem)] rounded-lg border border-border bg-popover shadow-lg backdrop-blur-sm max-h-80 overflow-y-auto"
                >
                    {suggestions.map((suggestion, index) => (
                        <li
                            key={suggestion.id}
                            id={`suggestion-${index}`}
                            role="option"
                            aria-selected={index === activeIndex}
                            className={`flex items-center justify-between gap-2 px-3 py-2.5 cursor-pointer text-sm transition-colors ${
                                index === activeIndex ? 'bg-accent text-accent-foreground' : 'hover:bg-muted'
                            }`}
                            onMouseDown={(e) => { e.preventDefault(); handleSuggestionClick(suggestion); }}
                            onMouseEnter={() => setActiveIndex(index)}
                        >
                            <span className="truncate text-foreground">{suggestion.name}</span>
                            <Badge variant="secondary" className="text-xs flex-shrink-0">
                                {tierLabels[suggestion.tier] || suggestion.tier}
                            </Badge>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    );
}
