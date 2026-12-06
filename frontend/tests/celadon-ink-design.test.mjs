import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const read = rel => readFile(new URL(`../${rel}`, import.meta.url), 'utf8')

const UPGRADED_FILES = [
  'App.vue',
  'pages/today/today.vue',
  'pages/discover/discover.vue',
  'pages/ask/ask.vue',
  'pages/weekly/weekly.vue',
  'pages/profile/profile.vue',
  'pages/auth/login.vue',
  'pages/classics/shelf.vue',
  'components/StateView.vue',
  'components/TodayAudioPlayer.vue'
]

test('青墨刊印（Celadon & Ink Press）四层明度系统与无纯黑约束', async () => {
  const app = await read('App.vue')
  for (const token of ['#F2F3EE', '#F7F8F4', '#FCFDFB', '#FFFFFF', '#111B20', '#162228', '#1C2A31', '#22333B']) {
    assert.match(app, new RegExp(token, 'i'), `App.vue 应包含四层明度色阶 ${token}`)
  }

  for (const rel of UPGRADED_FILES) {
    const src = await read(rel)
    assert.doesNotMatch(src, /#000(?:000)?\b/i, `${rel} 禁止使用纯黑 #000`)
    assert.doesNotMatch(src, /rgba\(\s*0,\s*0,\s*0\s*,/i, `${rel} 禁止使用纯黑 rgba(0,0,0,...) 阴影`)
  }
})

test('排版：衬线标题栈、tabular-nums 与去全大写英文眉标', async () => {
  const today = await read('pages/today/today.vue')
  const discover = await read('pages/discover/discover.vue')
  const ask = await read('pages/ask/ask.vue')
  const weekly = await read('pages/weekly/weekly.vue')
  const profile = await read('pages/profile/profile.vue')

  for (const [name, src] of [['today.vue', today], ['discover.vue', discover], ['ask.vue', ask], ['weekly.vue', weekly]]) {
    assert.match(src, /Noto Serif SC/, `${name} 应引入中文衬线字体栈`)
    assert.match(src, /font-variant-numeric:\s*tabular-nums/, `${name} 应对动态数字启用 tabular-nums`)
  }
  assert.match(profile, /font-variant-numeric:\s*tabular-nums/, 'profile.vue 应对动态数字启用 tabular-nums')

  assert.doesNotMatch(today, /\b(DAILY BRIEFING|TODAY FILES)\b/)
  assert.doesNotMatch(discover, /\b(DISCOVER|TOPIC HALL|BOOKSHELF|SPECIAL FILES|LIVE UPDATE)\b/)
  assert.doesNotMatch(ask, /\b(AI RESEARCH DESK|PROMPTS|CONVERSATION)\b/)

  assert.match(today, /今日简报/)
  assert.match(today, /今日必读/)
  assert.match(discover, /主题频道/)
  assert.match(discover, /经典书架/)
  assert.match(discover, /专题/)
  assert.match(discover, /最近更新/)
})

test('各页面轻量 3D 资产接入、头版分层、唱盘旋转与空状态预留插画位', async () => {
  const checks = [
    ['pages/today/today.vue', '/static/3d/today-quote-seal.webp'],
    ['components/TodayAudioPlayer.vue', '/static/3d/today-audio-disc.webp'],
    ['pages/discover/discover.vue', '/static/3d/discover-compass.webp'],
    ['pages/ask/ask.vue', '/static/3d/ask-prism.webp'],
    ['pages/weekly/weekly.vue', '/static/3d/weekly-orbit.webp'],
    ['pages/profile/profile.vue', '/static/3d/profile-bookmark.webp'],
    ['pages/auth/login.vue', '/static/3d/auth-emblem.webp']
  ]
  for (const [rel, asset] of checks) {
    const src = await read(rel)
    assert.ok(src.includes(asset), `${rel} 应接入 ${asset}`)
  }

  const today = await read('pages/today/today.vue')
  assert.match(today, /index === 0 \? 'is-lead' : ''/, '今日页首篇应标记 .is-lead 头版分层')
  assert.match(today, /\.article-card\.is-lead \.article-media[\s\S]*aspect-ratio:\s*16\s*\/\s*10/, '头版大图使用 16:10 比例')

  const player = await read('components/TodayAudioPlayer.vue')
  assert.match(player, /audio-disc-3d[\s\S]*playing \? 'is-spinning' : ''/, '播放时旋转唱片')
  assert.match(player, /@keyframes audio-disc-spin/, '定义唱片缓慢旋转动画')

  const stateView = await read('components/StateView.vue')
  assert.match(stateView, /name="illustration"/, 'StateView 应预留插画插槽')
  assert.match(stateView, /illustration:\s*\{/, 'StateView 应支持 illustration prop')
})
