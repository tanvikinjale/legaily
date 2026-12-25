// PDFs attached to diary matters stay in this browser (IndexedDB), because
// Firebase Storage isn't enabled. Each is kept under the account that added
// it, so another account signed in here doesn't see it in the diary.

const DB = "legaily-diary";
const STORE = "files";

const openDb = () =>
  new Promise((resolve, reject) => {
    const request = indexedDB.open(DB, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });

const run = async (mode, action) => {
  const db = await openDb();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction(STORE, mode);
      const request = action(transaction.objectStore(STORE));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    db.close();
  }
};

const key = (userId, matterId) => [userId, matterId];

export const saveFile = (userId, matterId, name, blob) =>
  run("readwrite", (store) => store.put({ name, blob }, key(userId, matterId)));

export const readFile = (userId, matterId) =>
  run("readonly", (store) => store.get(key(userId, matterId)));

export const removeFile = (userId, matterId) =>
  run("readwrite", (store) => store.delete(key(userId, matterId)));

/** The ids of this account's matters that have a PDF in this browser. */
export const listFiles = async (userId) => {
  const keys = await run("readonly", (store) => store.getAllKeys());
  return keys.filter(([owner]) => owner === userId).map(([, matterId]) => matterId);
};

/** The base64 data URL the old diary stored, as a Blob. */
export const fromDataUrl = (url) => {
  const bytes = atob(url.split(",")[1]);
  const buffer = new Uint8Array(bytes.length);
  for (let i = 0; i < bytes.length; i++) buffer[i] = bytes.charCodeAt(i);
  return new Blob([buffer], { type: "application/pdf" });
};
