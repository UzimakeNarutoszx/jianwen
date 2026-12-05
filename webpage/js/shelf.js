(function () {
  'use strict'

  const api = window.jianwenApi
  const stageEl = document.querySelector('.shelf-stage')
  const statusEl = document.getElementById('shelf-status')
  const viewportEl = document.getElementById('shelf-viewport')
  const trackEl = document.getElementById('shelf-track')
  const controlsEl = document.getElementById('shelf-controls')
  const rangeEl = document.getElementById('shelf-range')
  const titleEl = document.getElementById('shelf-active-title')
  const indexEl = document.getElementById('shelf-active-index')
  const captionEl = document.getElementById('shelf-active-caption')

  const SPINE_PALETTES = [
    { bg: '#7f2c28', deep: '#531b18', accent: '#d8b26e', ink: '#fbf7ef' },
    { bg: '#1f5f7a', deep: '#143e52', accent: '#d4aa4e', ink: '#f5f8f6' },
    { bg: '#264d42', deep: '#17322a', accent: '#c8a86d', ink: '#f3f7f4' },
    { bg: '#30465c', deep: '#1d2d3d', accent: '#d7b46a', ink: '#f4f7fa' },
    { bg: '#6c4928', deep: '#462e18', accent: '#e0c078', ink: '#faf6ee' },
    { bg: '#4e3c57', deep: '#322539', accent: '#d6b672', ink: '#f8f5fa' }
  ]

  let books = []
  let activeIndex = 0
  let dragState = null
  let suppressClickUntil = 0
  let wheelCooldown = 0

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    }[char]))
  }

  function readJson(key) {
    try { return JSON.parse(localStorage.getItem(key) || 'null') } catch { return null }
  }

  function writeJson(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)) } catch {}
  }

  function parseRemoteTime(value) {
    if (!value) return 0
    const raw = String(value)
    return Date.parse(/Z$|[+-]\d{2}:\d{2}$/.test(raw) ? raw : `${raw}Z`) || 0
  }

  function imageUrl(value) {
    if (!value) return ''
    const raw = String(value).trim()
    if (/^https?:\/\//i.test(raw)) return raw
    if (!raw.startsWith('/static/images/')) return ''
    const parts = raw
      .slice('/static/images/'.length)
      .split('/')
      .filter(p => p && p !== '.' && p !== '..')
      .map(p => encodeURIComponent(decodeURIComponent(p)))
    return parts.length ? `${api.baseUrl()}/static/images/${parts.join('/')}` : ''
  }

  function paletteFor(book, index) {
    const key = String(book.category || '')
    if (key.includes('党章') || key.includes('团章')) return SPINE_PALETTES[0]
    if (key.includes('思想') || key.includes('党史')) return SPINE_PALETTES[1]
    if (key.includes('原典') || key.includes('文选')) return SPINE_PALETTES[2]
    return SPINE_PALETTES[index % SPINE_PALETTES.length]
  }

  function saveLastReadBook(book) {
    if (!book || !book.book_id) return
    writeJson('jianwen_last_read_book', {
      bookId: book.book_id,
      title: book.title || '',
      updatedAt: Date.now()
    })
  }

  function openReader(book) {
    if (!book || !book.book_id) return
    saveLastReadBook(book)
    location.href = `reader.html?book=${encodeURIComponent(book.book_id)}&v=20261122-3`
  }

  function layoutMetrics() {
    const styles = getComputedStyle(document.querySelector('.shelf-page'))
    const num = (name, fallback) => parseFloat(styles.getPropertyValue(name)) || fallback
    return {
      slotW: num('--slot-w', 62),
      activeW: num('--slot-active-w', 272),
      gap: num('--slot-gap', 10)
    }
  }

  function centerTrack(instant) {
    if (!books.length || !viewportEl) return
    const { slotW, activeW, gap } = layoutMetrics()
    const viewportWidth = viewportEl.clientWidth
    const activeCenter = activeIndex * (slotW + gap) + activeW / 2
    const offset = viewportWidth / 2 - activeCenter
    if (instant) trackEl.classList.add('is-instant')
    trackEl.style.transform = `translate3d(${Math.round(offset)}px, 0, 0)`
    if (instant) {
      void trackEl.offsetWidth
      trackEl.classList.remove('is-instant')
    }
  }

  function updateRangeVisual() {
    const max = Math.max(1, books.length - 1)
    const pct = books.length > 1 ? (activeIndex / max) * 100 : 0
    rangeEl.style.setProperty('--range-pct', `${pct.toFixed(2)}%`)
  }

  function updateHeaderAndCaption() {
    const book = books[activeIndex]
    if (!book) return
    const total = String(books.length).padStart(2, '0')
    const current = String(activeIndex + 1).padStart(2, '0')
    indexEl.textContent = `${current} / ${total}`
    titleEl.textContent = book.title || '经典原典'
    const parts = [book.author, book.category, '点击封面开始阅读'].filter(Boolean)
    captionEl.textContent = parts.join(' · ')
  }

  function setActiveIndex(nextIndex, options = {}) {
    if (!books.length) return
    const clamped = Math.max(0, Math.min(books.length - 1, Number(nextIndex) || 0))
    const changed = clamped !== activeIndex || options.force
    activeIndex = clamped

    if (rangeEl.value !== String(activeIndex)) rangeEl.value = String(activeIndex)
    updateRangeVisual()
    updateHeaderAndCaption()

    if (changed) {
      const items = trackEl.children
      for (let i = 0; i < items.length; i++) {
        const isCurrent = i === activeIndex
        items[i].classList.toggle('is-active', isCurrent)
        items[i].setAttribute('aria-pressed', String(isCurrent))
      }
    }
    centerTrack(Boolean(options.instant))
  }

  function renderBooks() {
    const fragment = document.createDocumentFragment()
    books.forEach((book, index) => {
      const palette = paletteFor(book, index)
      const button = document.createElement('button')
      button.type = 'button'
      button.className = 'shelf-book'
      button.dataset.index = String(index)
      button.setAttribute('aria-pressed', String(index === activeIndex))
      button.setAttribute('aria-label', `${book.title || '经典书籍'}，点击选择或打开阅读`)
      button.style.setProperty('--spine-bg', palette.bg)
      button.style.setProperty('--spine-deep', palette.deep)
      button.style.setProperty('--spine-accent', palette.accent)
      button.style.setProperty('--spine-ink', palette.ink)

      const src = imageUrl(book.cover_image)
      const numLabel = String(index + 1).padStart(2, '0')
      const fallbackHtml = `<div class="shelf-cover-fallback"><span class="cover-cat">${escapeHtml(book.category || '经典原典')}</span><strong class="cover-title">${escapeHtml(book.title)}</strong><span class="cover-author">${escapeHtml(book.author || '')}</span></div>`
      const frontMedia = src
        ? `<img src="${escapeHtml(src)}" alt="${escapeHtml(book.title)}" decoding="async" onerror="this.hidden=true;this.nextElementSibling.hidden=false"><div class="shelf-cover-fallback" hidden><span class="cover-cat">${escapeHtml(book.category || '经典原典')}</span><strong class="cover-title">${escapeHtml(book.title)}</strong><span class="cover-author">${escapeHtml(book.author || '')}</span></div>`
        : fallbackHtml

      button.innerHTML = `<span class="shelf-book-shadow" aria-hidden="true"></span><span class="shelf-book-box"><span class="shelf-face shelf-face-front">${frontMedia}</span><span class="shelf-face shelf-face-spine" aria-hidden="true"><span class="shelf-spine-band"></span><span class="shelf-spine-title">${escapeHtml(book.title)}</span><span class="shelf-spine-num">${numLabel}</span></span><span class="shelf-face shelf-face-pages" aria-hidden="true"></span><span class="shelf-face shelf-face-back" aria-hidden="true"></span></span>`
      fragment.append(button)
    })

    trackEl.replaceChildren(fragment)
    rangeEl.min = '0'
    rangeEl.max = String(Math.max(0, books.length - 1))
    rangeEl.step = '1'
    rangeEl.disabled = books.length <= 1
  }

  async function resolveInitialIndex(list) {
    if (!list.length) return 0
    const candidates = []

    const last = readJson('jianwen_last_read_book')
    if (last && last.bookId) {
      candidates.push({ bookId: String(last.bookId), updatedAt: Number(last.updatedAt) || 1 })
    }

    try {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i)
        if (!key || !key.startsWith('jianwen_web_reader_') || key === 'jianwen_web_reader_font') continue
        const item = readJson(key)
        if (!item) continue
        const bookId = item.bookId || decodeURIComponent(key.slice('jianwen_web_reader_'.length))
        if (bookId) candidates.push({ bookId: String(bookId), updatedAt: Number(item.updatedAt) || 1 })
      }
    } catch {}

    if (typeof window.getToken === 'function' && window.getToken() && typeof api.readingPositions === 'function') {
      let timeoutId
      try {
        const remote = await Promise.race([
          api.readingPositions(),
          new Promise(resolve => { timeoutId = setTimeout(() => resolve([]), 2500) })
        ])
        if (Array.isArray(remote)) {
          remote.forEach(item => {
            if (item && item.book_id) {
              candidates.push({
                bookId: String(item.book_id),
                updatedAt: parseRemoteTime(item.updated_at) || 1
              })
            }
          })
        }
      } catch { /* Keep shelf available offline or when auth sync fails. */ }
      finally { clearTimeout(timeoutId) }
    }

    let bestIndex = 0
    let bestTime = -1
    for (const candidate of candidates) {
      const idx = list.findIndex(book => String(book.book_id) === candidate.bookId)
      if (idx >= 0 && candidate.updatedAt > bestTime) {
        bestTime = candidate.updatedAt
        bestIndex = idx
      }
    }
    return bestIndex
  }

  function showStatus(title, message, withRetry) {
    statusEl.hidden = false
    viewportEl.hidden = true
    controlsEl.hidden = true
    statusEl.innerHTML = `<strong>${escapeHtml(title)}</strong><span>${escapeHtml(message)}</span>`
    if (withRetry) {
      const button = document.createElement('button')
      button.type = 'button'
      button.className = 'button button-primary'
      button.textContent = '重新加载'
      button.addEventListener('click', init)
      statusEl.append(document.createElement('br'), button)
    }
  }

  async function init() {
    statusEl.hidden = false
    statusEl.textContent = '正在陈列经典原典…'
    viewportEl.hidden = true
    controlsEl.hidden = true
    titleEl.textContent = '正在整理书架…'
    indexEl.textContent = '-- / --'

    try {
      const data = await api.classicBooks()
      books = Array.isArray(data) ? data : []
      if (!books.length) {
        showStatus('书架暂空', '经典文献准备好后会陈列在这里。', false)
        titleEl.textContent = '经典书架'
        indexEl.textContent = '00 / 00'
        return
      }

      activeIndex = await resolveInitialIndex(books)
      renderBooks()
      statusEl.hidden = true
      viewportEl.hidden = false
      controlsEl.hidden = false
      setActiveIndex(activeIndex, { force: true, instant: true })
    } catch (error) {
      titleEl.textContent = '加载失败'
      showStatus('经典书架暂时无法打开', error?.message || '请检查网络后重试。', true)
    }
  }

  trackEl.addEventListener('click', event => {
    if (Date.now() < suppressClickUntil) return
    const item = event.target.closest('.shelf-book')
    if (!item) return
    const index = Number(item.dataset.index)
    if (!Number.isInteger(index) || index < 0 || index >= books.length) return
    if (index === activeIndex) openReader(books[index])
    else setActiveIndex(index)
  })

  rangeEl.addEventListener('input', () => {
    setActiveIndex(Number(rangeEl.value))
  })

  viewportEl.addEventListener('pointerdown', event => {
    if (event.button && event.button !== 0) return
    if (!books.length) return
    dragState = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      startIndex: activeIndex,
      moved: false
    }
  })

  viewportEl.addEventListener('pointermove', event => {
    if (!dragState || event.pointerId !== dragState.pointerId) return
    const dx = event.clientX - dragState.startX
    const dy = event.clientY - dragState.startY
    if (!dragState.moved) {
      if (Math.abs(dx) < 8 || Math.abs(dy) > Math.abs(dx) * 1.2) return
      dragState.moved = true
      viewportEl.classList.add('is-dragging')
      try { viewportEl.setPointerCapture(event.pointerId) } catch {}
    }
    const step = Math.round(-dx / 64)
    const target = Math.max(0, Math.min(books.length - 1, dragState.startIndex + step))
    if (target !== activeIndex) setActiveIndex(target)
  })

  function finishDrag(event) {
    if (!dragState || event.pointerId !== dragState.pointerId) return
    if (dragState.moved) suppressClickUntil = Date.now() + 180
    viewportEl.classList.remove('is-dragging')
    dragState = null
  }

  viewportEl.addEventListener('pointerup', finishDrag)
  viewportEl.addEventListener('pointercancel', finishDrag)

  viewportEl.addEventListener('wheel', event => {
    if (!books.length) return
    if (Math.abs(event.deltaX) <= Math.abs(event.deltaY) || Math.abs(event.deltaX) < 12) return
    event.preventDefault()
    const now = Date.now()
    if (now < wheelCooldown) return
    wheelCooldown = now + 180
    const delta = event.deltaX > 0 ? 1 : -1
    setActiveIndex(activeIndex + delta)
  }, { passive: false })

  window.addEventListener('resize', () => centerTrack(true))
  if (typeof ResizeObserver === 'function' && stageEl) {
    new ResizeObserver(() => centerTrack(true)).observe(stageEl)
  }

  init()
})()
