const DB_NAME = 'pawlens_studio';
const DB_VERSION = 1;
const STORE_NAME = 'shots';

const LOOK_KEY = 'pawlens_look';
const THEME_KEY = 'pawlens_theme';

export function getStoredLook() {
  try {
    return localStorage.getItem(LOOK_KEY) === 'cute' ? 'cute' : 'pro';
  } catch {
    return 'pro';
  }
}

export function setStoredLook(look) {
  try {
    localStorage.setItem(LOOK_KEY, look === 'cute' ? 'cute' : 'pro');
  } catch {
    // ignore
  }
}

export function getStoredTheme() {
  try {
    return localStorage.getItem(THEME_KEY) === 'light' ? 'light' : 'dark';
  } catch {
    return 'dark';
  }
}

export function setStoredTheme(theme) {
  try {
    localStorage.setItem(THEME_KEY, theme === 'light' ? 'light' : 'dark');
  } catch {
    // ignore
  }
}

function openDb() {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    try {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = (e) => {
        const db = e.target.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          const store = db.createObjectStore(STORE_NAME, { keyPath: 'id' });
          store.createIndex('createdAt', 'createdAt', { unique: false });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error || new Error('IndexedDB open failed'));
    } catch (err) {
      reject(err);
    }
  });
}

export async function getAllShots() {
  try {
    const db = await openDb();
    return await new Promise((resolve) => {
      const tx = db.transaction(STORE_NAME, 'readonly');
      const store = tx.objectStore(STORE_NAME);
      const req = store.getAll();
      req.onsuccess = () => {
        const list = Array.isArray(req.result) ? req.result : [];
        list.sort((a, b) => (b.createdAt || 0) - (a.createdAt || 0));
        resolve(list);
      };
      req.onerror = () => resolve([]);
    });
  } catch {
    return [];
  }
}

export async function saveShot(record) {
  try {
    const db = await openDb();
    return await new Promise((resolve) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      const store = tx.objectStore(STORE_NAME);
      const item = {
        id: record.id || `shot_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        createdAt: record.createdAt || Date.now(),
        ...record
      };
      const req = store.put(item);
      req.onsuccess = () => resolve({ ok: true, id: item.id });
      req.onerror = () => {
        const err = req.error;
        const isQuota = err && (err.name === 'QuotaExceededError' || err.code === 22);
        resolve({ ok: false, quotaExceeded: Boolean(isQuota), error: err?.message || 'Save failed' });
      };
      tx.onabort = () => {
        const err = tx.error;
        const isQuota = err && (err.name === 'QuotaExceededError' || err.code === 22);
        resolve({ ok: false, quotaExceeded: Boolean(isQuota), error: err?.message || 'Transaction aborted' });
      };
    });
  } catch (err) {
    const isQuota = err && (err.name === 'QuotaExceededError' || err.code === 22);
    return { ok: false, quotaExceeded: Boolean(isQuota), error: err?.message || 'IndexedDB error' };
  }
}

export async function deleteShot(id) {
  try {
    const db = await openDb();
    return await new Promise((resolve) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      const req = tx.objectStore(STORE_NAME).delete(id);
      req.onsuccess = () => resolve(true);
      req.onerror = () => resolve(false);
    });
  } catch {
    return false;
  }
}

export async function clearAllShots() {
  try {
    const db = await openDb();
    return await new Promise((resolve) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      const req = tx.objectStore(STORE_NAME).clear();
      req.onsuccess = () => resolve(true);
      req.onerror = () => resolve(false);
    });
  } catch {
    return false;
  }
}
