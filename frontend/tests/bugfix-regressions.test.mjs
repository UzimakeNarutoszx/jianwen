import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const read = rel => readFile(new URL(`../${rel}`, import.meta.url), 'utf8')

test('api.js: buildFileUrl 规范化斜杠且 getRemoteTodayChecklist 返回 streak_days', async () => {
  const source = (await read('utils/api.js'))
    .replace('import.meta.env.VITE_API_BASE_URL', "'http://8.147.110.194/'")
  const prior = globalThis.uni
  const storage = { jianwen_auth_token: 'tok' }
  globalThis.uni = {
    getStorageSync(key) { return storage[key] ?? '' },
    request({ url, success }) {
      if (url.includes('/today/personalized')) {
        success({
          statusCode: 200,
          data: { articles: [], total_count: 3, read_count: 1, is_complete: false, streak_days: 7 }
        })
        return
      }
      success({ statusCode: 200, data: {} })
    }
  }
  try {
    const api = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
    assert.equal(api.buildFileUrl('/static/a.jpg'), 'http://8.147.110.194/static/a.jpg')
    assert.equal(api.buildFileUrl('static/a.jpg'), 'http://8.147.110.194/static/a.jpg')
    assert.equal(api.buildFileUrl('https://cdn.example.com/a.jpg'), 'https://cdn.example.com/a.jpg')
    assert.equal(api.buildFileUrl(''), '')
    const checklist = await api.getRemoteTodayChecklist()
    assert.equal(checklist.streak_days, 7)
  } finally {
    globalThis.uni = prior
  }
})

test('user-data.js: setArticleFavorite 幂等同步本地收藏状态', async () => {
  const source = await read('utils/user-data.js')
  const prior = globalThis.uni
  const store = {}
  globalThis.uni = {
    getStorageSync(key) { return store[key] },
    setStorageSync(key, value) { store[key] = value }
  }
  try {
    const userData = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
    assert.equal(userData.setArticleFavorite('art-1', true), true)
    assert.equal(userData.setArticleFavorite('art-1', true), true)
    assert.deepEqual(userData.getFavoriteIds(), ['art-1'])
    assert.equal(userData.setArticleFavorite('art-1', false), false)
    assert.deepEqual(userData.getFavoriteIds(), [])
    assert.equal(userData.toggleArticleFavorite('art-2'), true)
    assert.equal(userData.toggleArticleFavorite('art-2'), false)
  } finally {
    globalThis.uni = prior
  }
})

test('detail.vue: 云端收藏状态同步本地且首次点击可取消', async () => {
  const src = await read('pages/article/detail.vue')
  const appSrc = await read('App.vue')
  assert.match(src, /refreshFavoriteStatus\(\)[\s\S]*setArticleFavorite\(this\.articleId, favorite\)/)
  assert.match(src, /toggleFavorite\(\)[\s\S]*const targetFavorite = !this\.isFavorite[\s\S]*setArticleFavorite\(this\.articleId, targetFavorite\)/)
  assert.match(src, /\.dark-mode \.ask-input\s*\{[^}]*color:\s*#F4F7FA !important/)
  assert.match(appSrc, /\.dark-mode \.ask-input\s*\{[^}]*color:\s*#F4F7FA !important/)
})

test('reader.vue: 简介与无正文摘要按 SUMMARY_LIMIT 分页 push', async () => {
  const src = await read('pages/classics/reader.vue')
  assert.doesNotMatch(src, /paragraphs:\s*splitText\(/)
  assert.match(src, /splitText\(\s*`\$\{book\.description\}[\s\S]*SUMMARY_LIMIT\s*\)\.forEach/)
  assert.match(src, /splitText\(chapter\.summary \|\| '暂无章节摘要。', SUMMARY_LIMIT\)\.forEach/)
})

test('样式回归: login / profile / favorites / WeeklyReport 按钮对齐与暗色对比度', async () => {
  const login = await read('pages/auth/login.vue')
  assert.match(login, /\.sms-button\s*\{[^}]*display:\s*inline-flex[^}]*align-items:\s*center[^}]*justify-content:\s*center[^}]*line-height:\s*1/s)
  assert.match(login, /\.dark-mode \.link-button\s*\{[^}]*color:\s*#7EB8D1/)

  const profile = await read('pages/profile/profile.vue')
  assert.match(profile, /\.text-button\s*\{[^}]*display:\s*inline-flex[^}]*align-items:\s*center[^}]*justify-content:\s*center[^}]*line-height:\s*1/s)
  assert.match(profile, /\.dark-mode \.text-button\s*\{[^}]*color:\s*#7EB8D1/)

  const favorites = await read('pages/profile/favorites.vue')
  assert.match(favorites, /\.filter-pill\s*\{[^}]*display:\s*inline-flex[^}]*align-items:\s*center[^}]*justify-content:\s*center[^}]*line-height:\s*1/s)
  assert.match(favorites, /\.dark-mode \.sync-badge\s*\{[^}]*color:\s*#7EB8D1/)

  const weekly = await read('components/WeeklyReport.vue')
  assert.doesNotMatch(weekly, /#000(?:000)?\b/i)
  assert.match(weekly, /\.data-toggle\s*\{[^}]*display:\s*inline-flex[^}]*min-height:\s*56rpx/)
  assert.match(weekly, /\.data-toggle::after\s*\{\s*border:\s*0;?\s*\}/)
  assert.match(weekly, /\.report-dark \.data-toggle\s*\{[^}]*color:\s*#E4EFF5/)
})

test('search.vue / TodayAudioPlayer.vue / ask.vue: 竞态、定时器与生命周期清理', async () => {
  const search = await read('pages/search/search.vue')
  assert.match(search, /\.dark-mode \.search-input\s*\{[^}]*color:\s*#F4F7FA !important/)
  assert.match(search, /onUnload\(\)\s*\{[^}]*clearTimeout\(this\.searchTimer\)/)
  assert.match(search, /const version = \+\+this\.searchVersion[\s\S]*if \(version !== this\.searchVersion\) return/)
  assert.match(search, /goBack\(\)[\s\S]*pages\.length > 1[\s\S]*\/pages\/discover\/discover/)

  const player = await read('components/TodayAudioPlayer.vue')
  assert.doesNotMatch(player, /clearTimeout\(this\.playRetry\)/)
  assert.match(player, /stopAudio\(\)[\s\S]*clearTimeout\(this\.playRetryTimer\)\s*this\.playRetryTimer = null/)
  assert.match(player, /beforeUnmount\(\)[\s\S]*clearTimeout\(this\.playRetryTimer\)[\s\S]*stopWatchdog\(\)[\s\S]*stopKeepAlive\(\)[\s\S]*releaseWakeLock\(\)/)

  const ask = await read('pages/ask/ask.vue')
  assert.match(ask, /async sendMessage\(\)\s*\{\s*if \(this\.sending\) return/)
  assert.match(ask, /onHide\(\)[\s\S]*clearLoginRedirectTimer\(\)/)
  assert.match(ask, /onUnload\(\)[\s\S]*clearLoginRedirectTimer\(\)/)
  assert.match(ask, /backfillCitations\(\)[\s\S]*assistantIndex[\s\S]*for \(let i = assistantIndex - 1; i >= 0; i--\)/)
})
