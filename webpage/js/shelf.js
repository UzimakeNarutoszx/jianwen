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

  const RANGE_SCALE = 100
  const MAX_VISIBLE_OFFSET = 3.5
  const SNAP_DURATION_MS = 260
  const reducedMotionQuery = typeof window.matchMedia === 'function'
    ? window.matchMedia('(prefers-reduced-motion: reduce)')
    : null

  let books = []
  let bookNodes = []
  let scrollPos = 0
  let activeInt = -1
  let dragState = null
  let isScrubbingRange = false
  let suppressClickUntil = 0
  let renderRaf = 0
  let snapRaf = 0
  let snapState = null
  let wheelSnapTimer = 0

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
    const version = encodeURIComponent(window.jianwenSite?.SITE_VERSION || '20261206-3')
    location.href = `reader.html?book=${encodeURIComponent(book.book_id)}&v=${version}`
  }

  function clampPos(pos) {
    if (!books.length) return 0
    return Math.max(0, Math.min(books.length - 1, Number(pos) || 0))
  }

  function getMetrics() {
    const compact = window.innerWidth <= 680 || (viewportEl && viewportEl.clientWidth <= 620)
    if (compact) {
      return { stepX: 56, extraGap: 80, pullZ: 92, pullY: -8, dragPxPerBook: 76 }
    }
    return { stepX: 74, extraGap: 108, pullZ: 118, pullY: -12, dragPxPerBook: 92 }
  }

  // Exact cubic-bezier(0.22, 1, 0.36, 1) easing
  function sampleBezierX(t) {
    const u = 1 - t
    return 3 * u * u * t * 0.22 + 3 * u * t * t * 0.36 + t * t * t
  }

  function sampleBezierDX(t) {
    const u = 1 - t
    return 3 * u * u * 0.22 + 6 * u * t * (0.36 - 0.22) + 3 * t * t * (1 - 0.36)
  }

  function easeSnap(progress) {
    if (progress <= 0) return 0
    if (progress >= 1) return 1
    let t = progress
    for (let i = 0; i < 5; i++) {
      const err = sampleBezierX(t) - progress
      if (Math.abs(err) < 1e-4) break
      const dx = sampleBezierDX(t)
      if (Math.abs(dx) < 1e-5) break
      t -= err / dx
    }
    t = Math.max(0, Math.min(1, t))
    const u = 1 - t
    return 3 * u * u * t + 3 * u * t * t + t * t * t
  }

  function updateUIState() {
    if (!books.length) return
    const nearest = Math.max(0, Math.min(books.length - 1, Math.round(scrollPos)))

    if (!isScrubbingRange) {
      const sliderVal = Math.round(scrollPos * RANGE_SCALE)
      if (rangeEl.value !== String(sliderVal)) rangeEl.value = String(sliderVal)
    }
    const pct = books.length > 1 ? (scrollPos / (books.length - 1)) * 100 : 0
    rangeEl.style.setProperty('--range-pct', `${pct.toFixed(2)}%`)

    if (nearest !== activeInt) {
      if (activeInt >= 0 && bookNodes[activeInt]) {
        bookNodes[activeInt].el.classList.remove('is-active')
        bookNodes[activeInt].el.setAttribute('aria-pressed', 'false')
      }
      activeInt = nearest
      if (bookNodes[activeInt]) {
        bookNodes[activeInt].el.classList.add('is-active')
        bookNodes[activeInt].el.setAttribute('aria-pressed', 'true')
      }

      const book = books[activeInt]
      const total = String(books.length).padStart(2, '0')
      const current = String(activeInt + 1).padStart(2, '0')
      indexEl.textContent = `${current} / ${total}`
      titleEl.textContent = book.title || '经典原典'
      const parts = [book.author, book.category, '点击封面开始阅读'].filter(Boolean)
      captionEl.textContent = parts.join(' · ')
    }
  }

  function applyShelfFrame() {
    renderRaf = 0
    if (!books.length) return

    const m = getMetrics()
    for (let i = 0; i < bookNodes.length; i++) {
      const node = bookNodes[i]
      const offset = i - scrollPos
      const absOffset = Math.abs(offset)

      if (absOffset > MAX_VISIBLE_OFFSET) {
        if (node.visible) {
          node.el.style.visibility = 'hidden'
          node.el.style.pointerEvents = 'none'
          node.visible = false
        }
        continue
      }

      if (!node.visible) {
        node.el.style.visibility = 'visible'
        node.el.style.pointerEvents = 'auto'
        node.visible = true
      }

      const t = Math.min(1, absOffset)
      const pull = 1 - t * t * (3 - 2 * t)
      const tx = offset * m.stepX + Math.tanh(offset * 1.55) * m.extraGap
      const recedeZ = Math.max(0, absOffset - 1) * 18
      const tz = pull * m.pullZ - recedeZ
      const ty = pull * m.pullY
      const ry = 66 - pull * 52
      const scale = Math.max(0.8, 0.94 + pull * 0.06 - Math.max(0, absOffset - 1) * 0.035)
      const opacity = absOffset <= 2.4 ? 1 : Math.max(0, 1 - (absOffset - 2.4) / 1.1)

      node.el.style.transform = `translate3d(${tx.toFixed(2)}px, 0, ${tz.toFixed(2)}px)`
      node.boxEl.style.transform = `translate3d(0, ${ty.toFixed(2)}px, 0) rotateY(${ry.toFixed(2)}deg) scale(${scale.toFixed(4)})`
      node.el.style.setProperty('--book-opacity', opacity.toFixed(3))

      const shadowOpacity = (0.45 + pull * 0.45) * opacity
      const shadowScale = 0.44 + pull * 0.66
      node.shadowEl.style.transform = `translate3d(-50%, 0, 0) scaleX(${shadowScale.toFixed(3)})`
      node.shadowEl.style.opacity = shadowOpacity.toFixed(3)

      const zIndex = 50 - Math.round(absOffset * 10)
      if (zIndex !== node.zIndex) {
        node.el.style.zIndex = String(zIndex)
        node.zIndex = zIndex
      }
    }

    updateUIState()
  }

  function scheduleRender() {
    if (!renderRaf) {
      renderRaf = requestAnimationFrame(applyShelfFrame)
    }
  }

  function cancelSnap() {
    if (snapRaf) {
      cancelAnimationFrame(snapRaf)
      snapRaf = 0
    }
    snapState = null
  }

  function setScrollPos(pos, immediate) {
    scrollPos = clampPos(pos)
    updateUIState()
    if (immediate) {
      if (renderRaf) {
        cancelAnimationFrame(renderRaf)
        renderRaf = 0
      }
      applyShelfFrame()
    } else {
      scheduleRender()
    }
  }

  function stepSnap(now) {
    if (!snapState) {
      snapRaf = 0
      return
    }
    const elapsed = now - snapState.startTime
    const rawProgress = snapState.duration > 0 ? Math.min(1, elapsed / snapState.duration) : 1
    const eased = easeSnap(rawProgress)
    scrollPos = snapState.startPos + (snapState.targetPos - snapState.startPos) * eased
    applyShelfFrame()

    if (rawProgress < 1) {
      snapRaf = requestAnimationFrame(stepSnap)
    } else {
      scrollPos = snapState.targetPos
      snapState = null
      snapRaf = 0
      applyShelfFrame()
    }
  }

  function snapTo(targetIndex, options = {}) {
    if (!books.length) return
    cancelSnap()
    const target = Math.max(0, Math.min(books.length - 1, Math.round(targetIndex)))
    const instant = Boolean(options.instant) || (reducedMotionQuery && reducedMotionQuery.matches)
    if (instant || Math.abs(target - scrollPos) < 0.002) {
      setScrollPos(target, true)
      return
    }
    snapState = {
      startPos: scrollPos,
      targetPos: target,
      startTime: performance.now(),
      duration: SNAP_DURATION_MS
    }
    snapRaf = requestAnimationFrame(stepSnap)
  }

  function renderBooks() {
    const fragment = document.createDocumentFragment()
    bookNodes = []

    books.forEach((book, index) => {
      const button = document.createElement('button')
      button.type = 'button'
      button.className = 'shelf-book'
      button.dataset.index = String(index)
      button.setAttribute('aria-pressed', 'false')
      button.setAttribute('aria-label', `${book.title || '经典书籍'}，点击选择或打开阅读`)

      const src = imageUrl(book.cover_image)
      const numLabel = String(index + 1).padStart(2, '0')
      const fallbackHtml = `<div class="shelf-cover-fallback"><span class="cover-cat">${escapeHtml(book.category || '经典原典')}</span><strong class="cover-title">${escapeHtml(book.title)}</strong><span class="cover-author">${escapeHtml(book.author || '')}</span></div>`
      const frontMedia = src
        ? `<img src="${escapeHtml(src)}" alt="${escapeHtml(book.title)}" decoding="async" onerror="this.hidden=true;this.nextElementSibling.hidden=false"><div class="shelf-cover-fallback" hidden><span class="cover-cat">${escapeHtml(book.category || '经典原典')}</span><strong class="cover-title">${escapeHtml(book.title)}</strong><span class="cover-author">${escapeHtml(book.author || '')}</span></div>`
        : fallbackHtml

      button.innerHTML = `<span class="shelf-book-shadow" aria-hidden="true"></span><span class="shelf-book-box"><span class="shelf-face shelf-face-front">${frontMedia}</span><span class="shelf-face shelf-face-spine" aria-hidden="true"><span class="shelf-spine-band"></span><span class="shelf-spine-title">${escapeHtml(book.title)}</span><span class="shelf-spine-num">${numLabel}</span></span><span class="shelf-face shelf-face-pages" aria-hidden="true"></span><span class="shelf-face shelf-face-back" aria-hidden="true"></span></span>`

      const shadowEl = button.querySelector('.shelf-book-shadow')
      const boxEl = button.querySelector('.shelf-book-box')
      bookNodes.push({
        el: button,
        boxEl,
        shadowEl,
        visible: true,
        zIndex: -1
      })
      fragment.append(button)
    })

    trackEl.replaceChildren(fragment)
    rangeEl.min = '0'
    rangeEl.max = String(Math.max(0, (books.length - 1) * RANGE_SCALE))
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
    cancelSnap()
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

      const initialIndex = await resolveInitialIndex(books)
      activeInt = -1
      renderBooks()
      statusEl.hidden = true
      viewportEl.hidden = false
      controlsEl.hidden = false
      setScrollPos(initialIndex, true)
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
    const currentCenter = Math.round(scrollPos)
    if (index === currentCenter && Math.abs(scrollPos - index) < 0.25) {
      openReader(books[index])
    } else {
      snapTo(index)
    }
  })

  rangeEl.addEventListener('input', () => {
    if (!books.length) return
    cancelSnap()
    isScrubbingRange = true
    setScrollPos(Number(rangeEl.value) / RANGE_SCALE)
  })

  function finishRangeScrub() {
    if (!books.length || !isScrubbingRange) return
    isScrubbingRange = false
    snapTo(Math.round(scrollPos))
  }

  rangeEl.addEventListener('change', finishRangeScrub)
  rangeEl.addEventListener('pointerup', finishRangeScrub)

  rangeEl.addEventListener('keydown', event => {
    if (!books.length) return
    const current = Math.round(scrollPos)
    if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') {
      event.preventDefault()
      snapTo(current - 1)
    } else if (event.key === 'ArrowRight' || event.key === 'ArrowUp') {
      event.preventDefault()
      snapTo(current + 1)
    } else if (event.key === 'Home') {
      event.preventDefault()
      snapTo(0)
    } else if (event.key === 'End') {
      event.preventDefault()
      snapTo(books.length - 1)
    }
  })

  viewportEl.addEventListener('pointerdown', event => {
    if (event.pointerType === 'mouse' && event.button !== 0) return
    if (!books.length) return
    cancelSnap()
    dragState = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      lastX: event.clientX,
      lastTime: performance.now(),
      velocity: 0,
      startPos: scrollPos,
      moved: false
    }
  })

  viewportEl.addEventListener('pointermove', event => {
    if (!dragState || event.pointerId !== dragState.pointerId) return
    const dx = event.clientX - dragState.startX
    const dy = event.clientY - dragState.startY

    if (!dragState.moved) {
      if (Math.abs(dy) > Math.abs(dx) * 1.25 && Math.abs(dy) >= 8) {
        dragState = null
        return
      }
      if (Math.abs(dx) < 6) return
      dragState.moved = true
      viewportEl.classList.add('is-dragging')
      try { viewportEl.setPointerCapture(event.pointerId) } catch {}
    }

    const now = performance.now()
    const dt = Math.max(1, now - dragState.lastTime)
    const instantVelocity = (event.clientX - dragState.lastX) / dt
    dragState.velocity = dragState.velocity * 0.65 + instantVelocity * 0.35
    dragState.lastX = event.clientX
    dragState.lastTime = now

    const { dragPxPerBook } = getMetrics()
    setScrollPos(dragState.startPos - dx / dragPxPerBook)
  })

  function finishDrag(event) {
    if (!dragState || event.pointerId !== dragState.pointerId) return
    const wasMoved = dragState.moved
    const velocity = performance.now() - dragState.lastTime > 80 ? 0 : dragState.velocity
    viewportEl.classList.remove('is-dragging')
    dragState = null

    if (wasMoved) {
      suppressClickUntil = Date.now() + 220
      const { dragPxPerBook } = getMetrics()
      const momentumBooks = Math.max(-1.2, Math.min(1.2, -(velocity * 120) / dragPxPerBook))
      snapTo(Math.round(scrollPos + momentumBooks))
    }
  }

  viewportEl.addEventListener('pointerup', finishDrag)
  viewportEl.addEventListener('pointercancel', finishDrag)

  viewportEl.addEventListener('wheel', event => {
    if (!books.length) return
    if (Math.abs(event.deltaX) <= Math.abs(event.deltaY) || Math.abs(event.deltaX) < 2) return
    event.preventDefault()
    cancelSnap()
    const { dragPxPerBook } = getMetrics()
    setScrollPos(scrollPos + event.deltaX / (dragPxPerBook * 1.35))
    clearTimeout(wheelSnapTimer)
    wheelSnapTimer = setTimeout(() => {
      snapTo(Math.round(scrollPos))
    }, 140)
  }, { passive: false })

  window.addEventListener('resize', scheduleRender)
  if (typeof ResizeObserver === 'function' && stageEl) {
    new ResizeObserver(scheduleRender).observe(stageEl)
  }

  init()
})()
