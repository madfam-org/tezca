import { describe, expect, it } from 'vitest';
import { LAW_NOT_FOUND_PATH, lawIdOfPath } from '@/lib/law-route';

describe('lib/law-route', () => {
  it('names the law of its own page, with or without a trailing slash', () => {
    expect(lawIdOfPath('/leyes/cpeum')).toBe('cpeum');
    expect(lawIdOfPath('/leyes/30_75167/')).toBe('30_75167');
  });

  it('decodes the id, and keeps a malformed escape as it came', () => {
    expect(lawIdOfPath(`/leyes/${encodeURIComponent('ley federal del trabajo')}`)).toBe('ley federal del trabajo');
    expect(lawIdOfPath('/leyes/%E0%A4%A')).toBe('%E0%A4%A');
  });

  it.each(['/', '/leyes', '/leyes/', '/leyes/cpeum/opengraph-image', '/leyesx/cpeum', '/estados/leyes/cpeum', '/api/leyes/cpeum'])(
    'names no law for %s',
    (path) => {
      expect(lawIdOfPath(path)).toBeNull();
    },
  );

  it('rewrites a missing law to a path the law route itself would not take for a law', () => {
    expect(lawIdOfPath(LAW_NOT_FOUND_PATH)).toBeNull();
  });
});
