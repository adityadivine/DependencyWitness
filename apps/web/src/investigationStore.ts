import {
  serializeInvestigation,
  verifyInvestigation,
  type Investigation,
} from './investigations';

export interface SavedInvestigation {
  id: string;
  title: string;
  data: Investigation;
}

const databaseName = 'dependencywitness-investigations';
const storeName = 'investigations';
const capacity = 25;

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(databaseName, 1);
    request.onupgradeneeded = () =>
      request.result.createObjectStore(storeName, { keyPath: 'id' });
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close();
      resolve(request.result);
    };
    request.onerror = () => reject(request.error);
    request.onblocked = () =>
      reject(new Error('Close other DependencyWitness tabs and try again.'));
  });
}

async function transact<T>(
  mode: IDBTransactionMode,
  work: (
    store: IDBObjectStore,
    done: (value: T) => void,
    fail: (message: string) => void,
  ) => void,
): Promise<T> {
  const database = await openDatabase();
  try {
    return await new Promise<T>((resolve, reject) => {
      const transaction = database.transaction(storeName, mode);
      let result: T;
      let message: string | undefined;
      transaction.oncomplete = () => resolve(result);
      transaction.onabort = () =>
        reject(
          message
            ? new Error(message)
            : (transaction.error ??
                new Error('Investigation storage was interrupted.')),
        );
      try {
        work(
        transaction.objectStore(storeName),
        (value) => {
          result = value;
        },
        (error) => {
          message = error;
          transaction.abort();
        },
        );
      } catch (error) {
        message = error instanceof Error ? error.message : 'Investigation storage failed.';
        transaction.abort();
      }
    });
  } finally {
    database.close();
  }
}

export async function listInvestigations() {
  const records = await transact<SavedInvestigation[]>(
    'readonly',
    (store, done) => {
      const request = store.getAll(undefined, capacity);
      request.onsuccess = () => done(request.result as SavedInvestigation[]);
    },
  );
  return records
    .map((record) => ({ ...record, data: verifyInvestigation(record.data) }))
    .sort((a, b) => b.data.createdAt.localeCompare(a.data.createdAt));
}

export async function saveInvestigation(data: Investigation) {
  serializeInvestigation(data);
  await transact<void>('readwrite', (store, done, fail) => {
    const exists = store.getKey(data.id);
    exists.onsuccess = () => {
      if (exists.result !== undefined) {
        fail('This investigation is already saved.');
        return;
      }
      const count = store.count();
      count.onsuccess = () => {
        if (count.result >= capacity) {
          fail(
            'The library is full. Delete an investigation before adding another.',
          );
          return;
        }
        try {
          store.add({
            id: data.id,
            title: data.package.name,
            data,
          } satisfies SavedInvestigation);
          done(undefined);
        } catch (error) {
          fail(error instanceof Error ? error.message : 'Investigation storage failed.');
        }
      };
    };
  });
}

export async function renameInvestigation(id: string, title: string) {
  const value = title.trim();
  if (!value || value.length > 100)
    throw new Error('Enter a name between 1 and 100 characters.');
  await transact<void>('readwrite', (store, done, fail) => {
    const request = store.get(id);
    request.onsuccess = () => {
      const record = request.result as SavedInvestigation | undefined;
      if (!record) {
        fail('This investigation no longer exists.');
        return;
      }
      store.put({ ...record, title: value });
      done(undefined);
    };
  });
}

export async function deleteInvestigation(id: string) {
  await transact<void>('readwrite', (store, done) => {
    store.delete(id);
    done(undefined);
  });
}
