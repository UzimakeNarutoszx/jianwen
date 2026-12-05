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
 * Clamp continuous scrollPos to [0, total - 1] with optional rubber-band overscroll.
 */
export function clampScrollPos(scrollPos, total) {
  const count = Number(total)
  if (!Number.isFinite(count) || count <= 1) return 0
  const max = Math.floor(count) - 1
  const numeric = Number(scrollPos)
  if (!Number.isFinite(numeric)) return 0
  if (numeric < 0) return 0
  if (numeric > max) return max
  return numeric
}

/**
 * Apply subtle non-looping rubber-band resistance past the first/last book during drag.
 */
export function applyShelfRubberBand(rawPos, total, maxOverscroll = 0.28) {
  const count = Number(total)
  if (!Number.isFinite(count) || count <= 1) return 0
  const numeric = Number(rawPos)
  if (!Number.isFinite(numeric)) return 0
  const max = Math.floor(count) - 1
  if (numeric < 0) return Math.max(-maxOverscroll, numeric * 0.25)
  if (numeric > max) return max + Math.min(maxOverscroll, (numeric - max) * 0.25)
  return numeric
}

/**
 * Interpolate GPU-composited 3D transform and opacity for a book slot at continuous scrollPos.
 */
export function computeShelfBookTransform(index, scrollPos) {
  const pos = Number.isFinite(Number(scrollPos)) ? Number(scrollPos) : 0
  const offset = Number(index) - pos
  const abs = Math.abs(offset)
  const focus = Math.max(0, 1 - abs)
  const sign = offset === 0 ? 0 : (offset > 0 ? 1 : -1)
  const x = sign * (Math.min(abs, 1) * 148 + Math.max(0, abs - 1) * 62)
  const z = -55 + focus * 105
  const rotY = offset === 0 ? 0 : (offset > 0 ? Math.min(54, abs * 52) : -Math.min(54, abs * 52))
  const scale = 0.8 + focus * 0.24
  const visible = abs <= 3.2
  const opacity = visible ? Math.max(0.35, 1 - abs * 0.22) : 0
  const zIndex = Math.round(100 - abs * 10)
  return { offset, abs, focus, x, z, rotY, scale, opacity, visible, zIndex }
}

/**
 * Compute target integer book index from current scrollPos and release velocity (books/ms).
 */
export function resolveSnapTarget(scrollPos, velocity, total) {
  const count = Number(total)
  if (!Number.isFinite(count) || count <= 0) return 0
  const pos = Number.isFinite(Number(scrollPos)) ? Number(scrollPos) : 0
  const v = Number.isFinite(Number(velocity)) ? Number(velocity) : 0
  const momentum = Math.max(-1.5, Math.min(1.5, v * 140))
  return clampShelfIndex(Math.round(pos + momentum), count)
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
