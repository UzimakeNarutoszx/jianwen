import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// 今日朗读由服务器异步生成（06:20 之后的定时任务）。页面常驻时清单可能还是空的，
// 这里锁住「下拉刷新 / 回到前台要补拉清单」，否则文章更新了朗读卡片还停在「生成中」。
const component = await readFile(new URL('../components/TodayAudioPlayer.vue', import.meta.url), 'utf8')
const page = await readFile(new URL('../pages/today/today.vue', import.meta.url), 'utf8')

test('播放器暴露 reloadManifest：强制刷新走 loadManifest，自动刷新有 60 秒节流', () => {
  assert.match(component, /reloadManifest\(options = \{\}\)/, '需要 reloadManifest 入口供页面调用')
  assert.match(component, /MANIFEST_RETRY_MS = 60 \* 1000/, '自动补拉要节流，避免切页反复请求')
  assert.match(component, /if \(!force && this\.state && this\.state\.ready\) return/, '已就绪就不用再拉')
  assert.match(component, /this\.loadManifest\(\)/, '最终复用 loadManifest')
  assert.match(component, /lastManifestAt = Date\.now\(\)/, '记录上次拉取时间')
})

test('下拉刷新强制重拉朗读清单，回到前台自动补拉', () => {
  const refreshAt = page.indexOf('onPullDownRefresh()')
  assert.ok(refreshAt > 0, '今日页缺少 onPullDownRefresh')
  const refresh = page.slice(refreshAt, refreshAt + 600)
  assert.match(refresh, /reloadManifest\(\{ force: true \}\)/, '用户主动下拉应无条件重拉')

  const showAt = page.indexOf('onShow()')
  assert.ok(showAt > 0, '今日页缺少 onShow')
  const show = page.slice(showAt, showAt + 800)
  assert.match(show, /reloadManifest\(\)/, '回到前台要补一次清单')
})
