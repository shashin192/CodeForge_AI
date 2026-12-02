/** Local storage for non-secret viewer preferences only. Never store tokens or server data here. */
export function readPreference(key, fallback) {
  try {
    const stored = window.localStorage.getItem(`codeforge.${key}`);
    return stored === null ? fallback : JSON.parse(stored);
  } catch {
    return fallback;
  }
}

export function writePreference(key, value) {
  try {
    window.localStorage.setItem(`codeforge.${key}`, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}
