/** IndexedDB persistence adapter with localStorage and in-memory fallback. */

import {
  createDefaultUserStore,
  normalizeUserStore,
  type CachedSourceRecord,
  type UserStoreV1,
} from "./schema";

const DEFAULT_DB_NAME = "umacompatcalc-pwa-db";
const DB_VERSION = 1;
const STORE_KV = "kv";
const KEY_USER_STORE = "user_store_v1";
const KEY_CACHED_SOURCE = "cached_source_v1";
const LS_PREFIX = "umacompatcalc_pwa:";

export interface PersistenceStatus {
  backend: "indexeddb" | "localstorage" | "memory";
  persisted: boolean | null;
}

function openDatabase(dbName: string): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(dbName, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_KV)) {
        db.createObjectStore(STORE_KV);
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error("Failed to open IndexedDB."));
  });
}

function idbGet<T>(db: IDBDatabase, key: string): Promise<T | undefined> {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_KV, "readonly");
    const store = tx.objectStore(STORE_KV);
    const req = store.get(key);
    req.onsuccess = () => resolve(req.result as T | undefined);
    req.onerror = () => reject(req.error ?? new Error("IndexedDB get failed."));
  });
}

function idbSet(db: IDBDatabase, key: string, value: unknown): Promise<void> {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_KV, "readwrite");
    const store = tx.objectStore(STORE_KV);
    const req = store.put(value, key);
    req.onerror = () => reject(req.error ?? new Error("IndexedDB put failed."));
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error ?? new Error("IndexedDB put transaction failed."));
    tx.onabort = () => reject(tx.error ?? new Error("IndexedDB put transaction aborted."));
  });
}

function idbDelete(db: IDBDatabase, key: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_KV, "readwrite");
    const store = tx.objectStore(STORE_KV);
    const req = store.delete(key);
    req.onerror = () => reject(req.error ?? new Error("IndexedDB delete failed."));
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error ?? new Error("IndexedDB delete transaction failed."));
    tx.onabort = () => reject(tx.error ?? new Error("IndexedDB delete transaction aborted."));
  });
}

export class StorageAdapter {
  private db: IDBDatabase | null = null;
  private backend: PersistenceStatus["backend"] = "memory";
  private memoryStore = new Map<string, unknown>();
  private initialized = false;

  constructor(private readonly dbName: string = DEFAULT_DB_NAME) {}

  async init(): Promise<PersistenceStatus> {
    if (this.initialized) {
      return { backend: this.backend, persisted: await this.checkPersisted() };
    }

    if (typeof indexedDB !== "undefined") {
      try {
        this.db = await openDatabase(this.dbName);
        this.backend = "indexeddb";
      } catch {
        this.db = null;
      }
    }

    if (!this.db && typeof localStorage !== "undefined") {
      try {
        const probeKey = `${LS_PREFIX}__probe__`;
        localStorage.setItem(probeKey, "1");
        localStorage.removeItem(probeKey);
        this.backend = "localstorage";
      } catch {
        this.backend = "memory";
      }
    }

    this.initialized = true;
    const persisted = await this.checkPersisted();
    return { backend: this.backend, persisted };
  }

  getBackend(): PersistenceStatus["backend"] {
    return this.backend;
  }

  async requestPersistentStorage(): Promise<boolean | null> {
    try {
      if (
        typeof navigator !== "undefined" &&
        navigator.storage &&
        typeof navigator.storage.persist === "function"
      ) {
        return await navigator.storage.persist();
      }
    } catch {
      return null;
    }
    return null;
  }

  async checkPersisted(): Promise<boolean | null> {
    try {
      if (
        typeof navigator !== "undefined" &&
        navigator.storage &&
        typeof navigator.storage.persisted === "function"
      ) {
        return await navigator.storage.persisted();
      }
    } catch {
      return null;
    }
    return null;
  }

  private async getRaw<T>(key: string): Promise<T | undefined> {
    await this.init();
    if (this.backend === "indexeddb" && this.db) {
      return await idbGet<T>(this.db, key);
    }
    if (this.backend === "localstorage") {
      const str = localStorage.getItem(`${LS_PREFIX}${key}`);
      if (str === null) return undefined;
      try {
        return JSON.parse(str) as T;
      } catch {
        return undefined;
      }
    }
    return this.memoryStore.get(key) as T | undefined;
  }

  private async setRaw(key: string, value: unknown): Promise<void> {
    await this.init();
    // Always deep-clone plain JSON data so IndexedDB structured clone never chokes on Svelte proxies
    const plain = JSON.parse(JSON.stringify(value));
    if (this.backend === "indexeddb" && this.db) {
      await idbSet(this.db, key, plain);
      return;
    }
    if (this.backend === "localstorage") {
      localStorage.setItem(`${LS_PREFIX}${key}`, JSON.stringify(plain));
      return;
    }
    this.memoryStore.set(key, plain);
  }

  private async deleteRaw(key: string): Promise<void> {
    await this.init();
    if (this.backend === "indexeddb" && this.db) {
      await idbDelete(this.db, key);
      return;
    }
    if (this.backend === "localstorage") {
      localStorage.removeItem(`${LS_PREFIX}${key}`);
      return;
    }
    this.memoryStore.delete(key);
  }

  async loadUserStore(): Promise<UserStoreV1> {
    const raw = await this.getRaw<unknown>(KEY_USER_STORE);
    if (raw === undefined) {
      const initial = createDefaultUserStore();
      await this.saveUserStore(initial);
      return initial;
    }
    return normalizeUserStore(raw);
  }

  async saveUserStore(store: UserStoreV1): Promise<void> {
    const updated: UserStoreV1 = {
      ...store,
      updatedAt: new Date().toISOString(),
    };
    await this.setRaw(KEY_USER_STORE, updated);
  }

  async loadCachedSource(): Promise<CachedSourceRecord | null> {
    const raw = await this.getRaw<CachedSourceRecord>(KEY_CACHED_SOURCE);
    if (!raw || typeof raw.content !== "string") return null;
    return raw;
  }

  async saveCachedSource(record: CachedSourceRecord): Promise<void> {
    await this.setRaw(KEY_CACHED_SOURCE, record);
  }

  async clearCachedSource(): Promise<void> {
    await this.deleteRaw(KEY_CACHED_SOURCE);
  }

  async resetAll(): Promise<UserStoreV1> {
    const fresh = createDefaultUserStore();
    await this.saveUserStore(fresh);
    return fresh;
  }

  close(): void {
    if (this.db) {
      this.db.close();
      this.db = null;
    }
    this.initialized = false;
  }
}
