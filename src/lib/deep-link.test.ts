import { describe, expect, it } from 'vitest';
import {
  buildDeepLinkUrl,
  buildSyncedLocationUrl,
  parseDeepLink,
  parseHashTarget,
  resolveDeepLinkPath,
} from './deep-link';

describe('parseHashTarget', () => {
  it('parses line and column fragments', () => {
    expect(parseHashTarget('#L42')).toEqual({ line: 42 });
    expect(parseHashTarget('#l12c5')).toEqual({ line: 12, column: 5 });
    expect(parseHashTarget('#L0')).toEqual({ anchor: 'L0' });
  });

  it('parses heading and block-id fragments', () => {
    expect(parseHashTarget('#Architecture')).toEqual({ anchor: 'Architecture' });
    expect(parseHashTarget('#%5Etask-1')).toEqual({ anchor: '^task-1' });
    expect(parseHashTarget('#My%20Heading')).toEqual({ anchor: 'My Heading' });
    expect(parseHashTarget('')).toEqual({});
  });
});

describe('parseDeepLink', () => {
  it('returns null when no open or file parameter is present', () => {
    expect(parseDeepLink('')).toBeNull();
    expect(parseDeepLink('?vault=personal')).toBeNull();
    expect(parseDeepLink('?open=   ')).toBeNull();
  });

  it('parses file:line and file:line:col in open and file parameters', () => {
    expect(parseDeepLink('?open=projects/telar.md:42')).toEqual({
      path: 'projects/telar.md',
      line: 42,
    });
    expect(parseDeepLink('?file=projects/telar.md:42:8')).toEqual({
      path: 'projects/telar.md',
      line: 42,
      column: 8,
    });
  });

  it('parses explicit query parameters for line, column, heading, block, anchor, and mode', () => {
    expect(parseDeepLink('?open=notes/a.md&line=10&col=3&mode=read')).toEqual({
      path: 'notes/a.md',
      line: 10,
      column: 3,
      mode: 'read',
    });
    expect(parseDeepLink('?open=notes/a.md&column=7&line=2&mode=edit')).toEqual({
      path: 'notes/a.md',
      line: 2,
      column: 7,
      mode: 'edit',
    });
    expect(parseDeepLink('?open=notes/a.md&heading=Overview')).toEqual({
      path: 'notes/a.md',
      anchor: 'Overview',
    });
    expect(parseDeepLink('?open=notes/a.md&block=abc123')).toEqual({
      path: 'notes/a.md',
      anchor: '^abc123',
    });
    expect(parseDeepLink('?open=notes/a.md&block=%5Eabc123')).toEqual({
      path: 'notes/a.md',
      anchor: '^abc123',
    });
  });

  it('supports embedded #anchor inside open and falls back to URL hash', () => {
    expect(parseDeepLink('?open=notes/a.md%23Setup')).toEqual({
      path: 'notes/a.md',
      anchor: 'Setup',
    });
    expect(parseDeepLink('?open=notes/a.md', '#L25')).toEqual({
      path: 'notes/a.md',
      line: 25,
    });
    expect(parseDeepLink('?open=notes/a.md', '#^block-4')).toEqual({
      path: 'notes/a.md',
      anchor: '^block-4',
    });
  });

  it('gives explicit query params precedence over inline and hash targets', () => {
    expect(parseDeepLink('?open=notes/a.md:10&line=20', '#L30')).toEqual({
      path: 'notes/a.md',
      line: 20,
    });
    expect(parseDeepLink('?open=notes/a.md&heading=Explicit', '#Fallback')).toEqual({
      path: 'notes/a.md',
      anchor: 'Explicit',
    });
  });

  it('ignores invalid line numbers, columns, and modes', () => {
    expect(parseDeepLink('?open=notes/a.md&line=-5&col=abc&mode=other')).toEqual({
      path: 'notes/a.md',
    });
    expect(parseDeepLink('?open=notes/a.md:0')).toEqual({
      path: 'notes/a.md:0',
    });
  });
});

describe('resolveDeepLinkPath', () => {
  const files = new Set(['Home.md', 'projects/telar.md', 'daily/2026-12-14.md']);

  it('returns exact, extensionless, and suffix-matched vault paths', () => {
    expect(resolveDeepLinkPath('projects/telar.md', files)).toBe('projects/telar.md');
    expect(resolveDeepLinkPath('/projects/telar', files)).toBe('projects/telar.md');
    expect(resolveDeepLinkPath('telar', files)).toBe('projects/telar.md');
  });

  it('returns normalized path when the target does not exist', () => {
    expect(resolveDeepLinkPath('./missing/note.md', files)).toBe('missing/note.md');
  });
});

describe('buildDeepLinkUrl and buildSyncedLocationUrl', () => {
  it('builds shareable URLs with optional vault, line, column, anchor, and mode', () => {
    expect(buildDeepLinkUrl('http://127.0.0.1:7731', {
      path: 'projects/telar.md',
      vault: 'personal',
      line: 42,
    })).toBe('http://127.0.0.1:7731/?vault=personal&open=projects%2Ftelar.md%3A42');

    expect(buildDeepLinkUrl('http://127.0.0.1:7731', {
      path: 'Home.md',
      anchor: 'Overview',
      mode: 'read',
    })).toBe('http://127.0.0.1:7731/?open=Home.md&mode=read#Overview');
  });

  it('syncs the browser URL while preserving ?vault and clearing one-shot params', () => {
    expect(
      buildSyncedLocationUrl('http://127.0.0.1:7731/?vault=personal&file=old.md:10&line=10#L10', 'projects/telar.md'),
    ).toBe('/?vault=personal&open=projects%2Ftelar.md');

    expect(
      buildSyncedLocationUrl('http://127.0.0.1:7731/?open=old.md', null),
    ).toBe('/');
  });
});
