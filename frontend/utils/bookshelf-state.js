export const LAST_READ_BOOK_KEY = 'jianwen_last_read_book'

function getStorage() {
  if (typeof uni === 'undefined' || !uni) return null
  if (typeof uni.getStorageSync !== 'function' || typeof uni.setStorageSync !== 'function') return null
  return uni
}

function toTimestamp(value) {
  if (typeof value === 'number') return Number.isFinite(value) && value > 0 ? value : 0
  if (typeof value === 'string' && value.trim()) {
    const parsed = Date.parse(value)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : 0
  }
  return 0
}

function getBookId(book) {
  if (!book || typeof book !== 'object') return ''
  return String(book.bookId || book.book_id || book.id || '').trim()
}

function normalizeRemotePosition(record) {
  if (!record || typeof record !== 'object') return null
  const bookId = String(record.bookId || record.book_id || '').trim()
  if (!bookId) return null
  return {
    bookId,
    chapterId: Number(record.chapterId ?? record.chapter_id ?? 0) || 0,
    scrollProgress: Number(record.scrollProgress ?? record.scroll_progress ?? 0) || 0,
    updatedAt: toTimestamp(record.updatedAt ?? record.updated_at)
  }
}

/**
 * Clamp a bookshelf index strictly within [0, total - 1] (non-looping).
 */
export function clampShelfIndex(index, total) {
  const count = Number(total)
  if (!Number.isFinite(count) || count <= 0) return 0
  const max = Math.floor(count) - 1
  const numeric = Number(index)
  if (!Number.isFinite(numeric)) return 0
  const rounded = Math.round(numeric)
  if (rounded < 0) return 0
  if (rounded > max) return max
  return rounded
}

/**
 * Persist the last read/selected classic book to local storage.
 */
export function saveLocalLastRead(bookId, title = '', storage = getStorage()) {
  const id = String(bookId || '').trim()
  if (!id) return null
  const record = {
    bookId: id,
    title: String(title || '').trim(),
    updatedAt: Date.now()
  }
  if (storage && typeof storage.setStorageSync === 'function') {
    try {
      storage.setStorageSync(LAST_READ_BOOK_KEY, record)
    } catch {}
  }
  return record
}

/**
 * Load the last read classic book record from local storage.
 */
export function loadLocalLastRead(storage = getStorage()) {
  if (!storage || typeof storage.getStorageSync !== 'function') return null
  try {
    const raw = storage.getStorageSync(LAST_READ_BOOK_KEY)
    if (!raw || typeof raw !== 'object') return null
    const bookId = String(raw.bookId || raw.book_id || '').trim()
    if (!bookId) return null
    return {
      bookId,
      title: String(raw.title || '').trim(),
      updatedAt: toTimestamp(raw.updatedAt ?? raw.updated_at)
    }
  } catch {
    return null
  }
}

/**
 * Resolve the newest matching book and its index from local and remote reading history.
 */
export function resolveLastReadBook(books, localLastRead, remotePositions) {
  const list = Array.isArray(books) ? books : []
  if (!list.length) return null

  const indexById = new Map()
  list.forEach((book, idx) => {
    const id = getBookId(book)
    if (id && !indexById.has(id)) indexById.set(id, idx)
  })

  const localId = localLastRead && typeof localLastRead === 'object'
    ? String(localLastRead.bookId || localLastRead.book_id || '').trim()
    : ''
  const localIndex = localId && indexById.has(localId) ? indexById.get(localId) : -1
  const localTs = localIndex >= 0 ? toTimestamp(localLastRead.updatedAt ?? localLastRead.updated_at) : -1

  let bestRemote = null
  let bestRemoteIndex = -1
  const positions = Array.isArray(remotePositions) ? remotePositions : []
  for (const item of positions) {
    const pos = normalizeRemotePosition(item)
    if (!pos) continue
    const idx = indexById.get(pos.bookId)
    if (idx === undefined) continue
    if (!bestRemote || pos.updatedAt > bestRemote.updatedAt) {
      bestRemote = pos
      bestRemoteIndex = idx
    }
  }

  if (localIndex >= 0 && bestRemoteIndex >= 0) {
    const useRemote = bestRemote.updatedAt > localTs
    const index = useRemote ? bestRemoteIndex : localIndex
    return {
      index,
      book: list[index],
      title: list[index].title || (useRemote ? '' : String(localLastRead?.title || '')),
      source: useRemote ? 'remote' : 'local'
    }
  }

  if (bestRemoteIndex >= 0) {
    return {
      index: bestRemoteIndex,
      book: list[bestRemoteIndex],
      title: list[bestRemoteIndex].title || '',
      source: 'remote'
    }
  }

  if (localIndex >= 0) {
    return {
      index: localIndex,
      book: list[localIndex],
      title: list[localIndex].title || String(localLastRead?.title || ''),
      source: 'local'
    }
  }

  return null
}

/**
 * Determine initial active book index on the bookshelf, defaulting to 0.
 */
export function resolveInitialBookIndex(books, localLastRead, remotePositions) {
  const match = resolveLastReadBook(books, localLastRead, remotePositions)
  return match ? match.index : 0
}
