export const isMac =
  typeof navigator !== 'undefined' && /mac/i.test(navigator.platform || navigator.userAgent);

export const modKey = isMac ? '⌘' : 'Ctrl+';

export const revealLabel = isMac ? 'Reveal in Finder' : 'Show in file manager';
