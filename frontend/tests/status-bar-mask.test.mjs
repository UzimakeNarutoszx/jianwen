import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

// App 的状态栏是沉浸式的（构建产物 plus.statusbar.immersed = supportedDevice），
// 页面往下滚时正文会滑到时间、电量底下。这里锁住两层约定：
// 1. App.vue 在 APP-PLUS 条件编译里给 .page 加一层固定白条，盖住状态栏那一条；
// 2. 每个页面根节点要么带 .page（吃全局白条），要么自己处理 --status-bar-height。
const appSrc = await readFile(new URL('../App.vue', import.meta.url), 'utf8')

function appPlusBlock() {
  const start = appSrc.indexOf('/* #ifdef APP-PLUS */')
  assert.ok(start >= 0, 'App.vue 缺少 APP-PLUS 条件编译块')
  const end = appSrc.indexOf('/* #endif */', start)
  assert.ok(end > start, 'App.vue 的 APP-PLUS 条件编译块没有闭合')
  return appSrc.slice(start, end)
}

function ruleOf(block, selector) {
  const at = block.indexOf(selector)
  assert.ok(at >= 0, `缺少 ${selector} 规则`)
  const open = block.indexOf('{', at)
  const close = block.indexOf('}', open)
  return block.slice(open, close)
}

async function pageFiles() {
  const pagesDir = fileURLToPath(new URL('../pages/', import.meta.url))
  const found = []
  async function walk(dir) {
    for (const entry of await readdir(dir, { withFileTypes: true })) {
      const full = `${dir}/${entry.name}`
      if (entry.isDirectory()) await walk(full)
      else if (entry.name.endsWith('.vue')) found.push(full)
    }
  }
  await walk(pagesDir)
  return found.sort()
}

test('App 端给 .page 盖一层固定白条，正文不再压到状态栏', () => {
  const rule = ruleOf(appPlusBlock(), '.page::before')
  assert.match(rule, /position:\s*fixed/, '白条要固定，滚动内容才会被挡住')
  assert.match(rule, /top:\s*0/, '白条贴住屏幕顶部')
  assert.match(rule, /left:\s*0/, '白条横向铺满')
  assert.match(rule, /right:\s*0/, '白条横向铺满')
  assert.match(rule, /height:\s*var\(--status-bar-height\)/, '白条高度等于状态栏高度')
  assert.match(rule, /background:\s*#F2F3EE\b/i, '白条与页面顶部纸面底色一致')
  assert.match(rule, /pointer-events:\s*none/, '白条不能挡住页面点击')
  assert.match(rule, /z-index:\s*\d+/, '白条要压在正文上面')
})

test('深色模式白条换深底，夜里不留一条白边', () => {
  const rule = ruleOf(appPlusBlock(), '.page.dark-mode::before')
  assert.match(rule, /background:\s*#111B20\b/i, '深色模式用页面顶部的深色，保持一致')
})

test('白条只在 App 端生效，H5 不加', () => {
  const block = appPlusBlock()
  const maskAt = appSrc.indexOf('.page::before')
  const blockStart = appSrc.indexOf(block)
  assert.ok(maskAt > blockStart && maskAt < blockStart + block.length, '白条必须写在 APP-PLUS 条件编译里')
  assert.doesNotMatch(appSrc.slice(0, blockStart), /\.page::before/, 'APP-PLUS 块外不应出现白条')
})

test('每个页面根节点要么带 .page，要么自己处理状态栏高度', async () => {
  const files = await pageFiles()
  assert.ok(files.length >= 15, `页面数量异常：${files.length}`)
  const missing = []
  for (const file of files) {
    const src = await readFile(file, 'utf8')
    const root = src.match(/<view[^>]*:class="\[([^\]]*)\]"/)
    assert.ok(root, `${file} 根节点不是 :class="[...]" 形式，测试需要同步更新`)
    const first = root[1].match(/'([^']*)'/)
    assert.ok(first, `${file} 根节点 class 数组第一项不是字符串`)
    const classes = first[1].split(/\s+/).filter(Boolean)
    const handlesOwnStatusBar = /--status-bar-height/.test(src)
    if (!classes.includes('page') && !handlesOwnStatusBar) missing.push(file)
  }
  assert.deepEqual(missing, [], '这些页面既没有 .page 也没有 --status-bar-height，顶部会被状态栏压住')
})
