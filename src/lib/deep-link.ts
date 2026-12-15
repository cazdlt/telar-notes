import { normalizeVaultPath, resolveNotePath } from './paths';

export interface DeepLinkTarget {
  path: string;
  line?: number;
  column?: number;
  anchor?: string;
  mode?: 'read' | 'edit';
}

export interface HashTarget {
  line?: number;
  column?: number;
  anchor?: string;
}

export interface DeepLinkUrlOptions {
  path: string;
  vault?: string | null;
  line?: number;
  column?: number;
  anchor?: string;
  mode?: 'read' | 'edit';
}

const DEEP_LINK_PARAMS = ['open', 'file', 'line', 'col', 'column', 'heading', 'block', 'anchor', 'mode'] as const;

function parsePositiveInt(raw: string | null | undefined): number | undefined {
  if (!raw || !/^\d+$/.test(raw.trim())) return undefined;
  const parsed = Number.parseInt(raw.trim(), 10);
  return Number.isSafeInteger(parsed) && parsed >= 1 ? parsed : undefined;
}

function safeDecode(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

/** Parse a URL fragment such as `#L42`, `#L42C8`, `#Heading`, or `#^block-id`. */
export function parseHashTarget(hash: string): HashTarget {
  const raw = hash.replace(/^#/, '').trim();
  if (!raw) return {};

  const lineMatch = /^L(\d+)(?:C(\d+))?$/i.exec(raw);
  if (lineMatch) {
    const line = parsePositiveInt(lineMatch[1]);
    const column = parsePositiveInt(lineMatch[2]);
    if (line !== undefined) {
      return column !== undefined ? { line, column } : { line };
    }
  }

  const decoded = safeDecode(raw).trim();
  return decoded ? { anchor: decoded } : {};
}

/**
 * Parse a Telar Notes deep link from `location.search` and `location.hash`.
 *
 * Supported formats:
 * - `?open=notes/foo.md:42` or `?open=notes/foo.md:42:8` (also `?file=...`)
 * - `?open=notes/foo.md&line=42&col=8` (or `column=8`)
 * - `?open=notes/foo.md#Heading`, `?open=notes/foo.md#^block-id`
 * - `?open=notes/foo.md&heading=Heading`, `&block=block-id`, `&anchor=...`
 * - URL hash fallbacks: `#L42`, `#L42C8`, `#Heading`, `#^block-id`
 * - Optional `&mode=read` or `&mode=edit`
 */
export function parseDeepLink(search: string, hash = ''): DeepLinkTarget | null {
  const params = new URLSearchParams(search);
  const rawTarget = (params.get('open') ?? params.get('file') ?? '').trim();
  if (!rawTarget) return null;

  let pathPart = rawTarget;
  let inlineAnchor: string | undefined;
  const hashIndex = pathPart.indexOf('#');
  if (hashIndex >= 0) {
    const fragment = pathPart.slice(hashIndex + 1).trim();
    pathPart = pathPart.slice(0, hashIndex);
    if (fragment) inlineAnchor = fragment;
  }

  let inlineLine: number | undefined;
  let inlineColumn: number | undefined;
  const lineColMatch = /:(\d+)(?::(\d+))?$/.exec(pathPart);
  if (lineColMatch) {
    const candidateLine = parsePositiveInt(lineColMatch[1]);
    const candidateColumn = parsePositiveInt(lineColMatch[2]);
    if (candidateLine !== undefined) {
      inlineLine = candidateLine;
      inlineColumn = candidateColumn;
      pathPart = pathPart.slice(0, lineColMatch.index);
    }
  }

  const path = pathPart.trim();
  if (!path) return null;

  const explicitLine = parsePositiveInt(params.get('line'));
  const explicitColumn = parsePositiveInt(params.get('col') ?? params.get('column'));
  const explicitHeading = params.get('heading')?.trim() || undefined;
  const explicitBlockRaw = params.get('block')?.trim() || undefined;
  const explicitBlock = explicitBlockRaw
    ? (explicitBlockRaw.startsWith('^') ? explicitBlockRaw : `^${explicitBlockRaw}`)
    : undefined;
  const explicitAnchor = params.get('anchor')?.trim() || undefined;

  const hashTarget = parseHashTarget(hash);

  const line = explicitLine ?? inlineLine ?? (explicitHeading || explicitBlock || explicitAnchor || inlineAnchor ? undefined : hashTarget.line);
  const column = line !== undefined
    ? (explicitColumn ?? (explicitLine === undefined ? inlineColumn : undefined) ?? (explicitLine === undefined && inlineLine === undefined ? hashTarget.column : undefined))
    : undefined;
  const anchor = explicitBlock ?? explicitHeading ?? explicitAnchor ?? inlineAnchor ?? (line === undefined ? hashTarget.anchor : undefined);

  const rawMode = params.get('mode')?.trim().toLowerCase();
  const mode = rawMode === 'read' || rawMode === 'edit' ? rawMode : undefined;

  const result: DeepLinkTarget = { path };
  if (line !== undefined) result.line = line;
  if (column !== undefined) result.column = column;
  if (anchor !== undefined) result.anchor = anchor;
  if (mode !== undefined) result.mode = mode;
  return result;
}

/** Resolve a deep-link path against the vault file set, supporting missing `.md` and unique suffix matches. */
export function resolveDeepLinkPath(rawPath: string, files: ReadonlySet<string>): string {
  const normalized = normalizeVaultPath(rawPath);
  if (!normalized) return '';
  if (files.has(normalized)) return normalized;
  const resolved = resolveNotePath(normalized, '', files);
  return resolved.exists ? resolved.path : normalized;
}

/** Build a shareable Telar Notes deep-link URL for a file and optional location. */
export function buildDeepLinkUrl(origin: string, options: DeepLinkUrlOptions): string {
  const url = new URL('/', origin);
  if (options.vault) url.searchParams.set('vault', options.vault);

  let openValue = options.path;
  if (options.line !== undefined && Number.isInteger(options.line) && options.line >= 1) {
    openValue += `:${options.line}`;
    if (options.column !== undefined && Number.isInteger(options.column) && options.column >= 1) {
      openValue += `:${options.column}`;
    }
  }
  url.searchParams.set('open', openValue);

  if (options.mode) url.searchParams.set('mode', options.mode);
  if (options.anchor) url.hash = encodeURIComponent(options.anchor);
  return url.toString();
}

/**
 * Build a synced browser URL for the currently open file while preserving `?vault=...`
 * and clearing one-shot deep-link parameters (`line`, `heading`, `block`, etc.).
 */
export function buildSyncedLocationUrl(currentHref: string, path: string | null): string {
  const url = new URL(currentHref);
  for (const key of DEEP_LINK_PARAMS) url.searchParams.delete(key);
  if (path) url.searchParams.set('open', path);
  url.hash = '';
  const search = url.searchParams.toString();
  return `${url.pathname}${search ? `?${search}` : ''}`;
}
