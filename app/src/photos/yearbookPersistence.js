import { blankYearbook } from './yearbookBook.js';

const prefix = 'ouryear.yearbook.v1.';

function ownerPrefix(owner) {
  return `${prefix}${encodeURIComponent(owner)}:`;
}

export function yearbookKey(owner, year, roomId) {
  return `${ownerPrefix(owner)}${year}:${roomId ? `room:${encodeURIComponent(roomId)}` : 'personal'}`;
}

export function createYearbookPersistence(storage) {
  let pending = Promise.resolve();

  async function get(key) {
    const raw = await storage.getItem(key);
    if (!raw) return null;
    try {
      const book = JSON.parse(raw);
      return book?.months && book?.dismissed ? book : null;
    } catch {
      return null;
    }
  }

  function serialize(work) {
    const result = pending.then(work);
    pending = result.catch(() => {});
    return result;
  }

  return {
    loadYearbook: (key) => serialize(() => get(key)),
    updateYearbook: (key, edit) => serialize(async () => {
      const current = await get(key);
      const book = edit(current ?? blankYearbook());
      if (current && JSON.stringify(current.months) === JSON.stringify(book.months)
        && JSON.stringify(current.dismissed) === JSON.stringify(book.dismissed)) return current;
      const saved = { months: book.months, dismissed: book.dismissed, updatedAt: Date.now() };
      await storage.setItem(key, JSON.stringify(saved));
      return saved;
    }),
    clearYearbooks: (owner) => serialize(async () => {
      const keys = (await storage.getAllKeys()).filter((key) => key.startsWith(ownerPrefix(owner)));
      if (keys.length) await storage.multiRemove(keys);
    }),
  };
}
