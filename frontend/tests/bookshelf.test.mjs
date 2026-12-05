import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const stateSource = await readFile(new URL('../utils/bookshelf-state.js', import.meta.url), 'utf8')
const state = await import(`data:text/javascript;base64,${Buffer.from(stateSource).toString('base64')}`)

const shelfSrc = await readFile(new URL('../pages/classics/shelf.vue', import.meta.url), 'utf8')
const shelfTemplate = shelfSrc.slice(shelfSrc.indexOf('<template>'), shelfSrc.indexOf('</template>'))
const shelfScript = shelfSrc.slice(shelfSrc.indexOf('<script>'), shelfSrc.indexOf('</script>'))
const shelfStyle = shelfSrc.slice(shelfSrc.indexOf('<style'), shelfSrc.indexOf('</style>'))

const discoverSrc = await readFile(new URL('../pages/discover/discover.vue', import.meta.url), 'utf8')
const readerSrc = await readFile(new URL('../pages/classics/reader.vue', import.meta.url), 'utf8')
const pagesJson = JSON.parse(await readFile(new URL('../pages.json', import.meta.url), 'utf8'))

const BOOKS = [
  { bookId: 'book-a', title: '文献甲' },
  { bookId: 'book-b', title: '文献乙' },
  { bookId: 'book-c', title: '文献丙' },
  { bookId: 'book-d', title: '文献丁' }
]

test('clampShelfIndex 严格非循环收敛到 0..total-1', () => {
  assert.equal(state.clampShelfIndex(-1, 4), 0)
  assert.equal(state.clampShelfIndex(-99, 4), 0)
  assert.equal(state.clampShelfIndex(0, 4), 0)
  assert.equal(state.clampShelfIndex(2, 4), 2)
  assert.equal(state.clampShelfIndex(4, 4), 3)
  assert.equal(state.clampShelfIndex(100, 4), 3)
  assert.equal(state.clampShelfIndex(1.6, 4), 2)
  assert.equal(state.clampShelfIndex(Number.NaN, 4), 0)
  assert.equal(state.clampShelfIndex(2, 0), 0)
  assert.equal(state.clampShelfIndex(2, -3), 0)
})

test('连续滑动进度、阻尼、3D 插值与松手吸附目标计算正确', () => {
  assert.equal(state.clampScrollPos(-0.5, 4), 0)
  assert.equal(state.clampScrollPos(1.37, 4), 1.37)
  assert.equal(state.clampScrollPos(3.8, 4), 3)
  assert.equal(state.clampScrollPos(2, 1), 0)

  assert.equal(state.applyShelfRubberBand(-0.4, 4), -0.1)
  assert.equal(state.applyShelfRubberBand(-2, 4, 0.28), -0.28)
  assert.equal(state.applyShelfRubberBand(3.4, 4), 3.1)
  assert.equal(state.applyShelfRubberBand(1.5, 4), 1.5)

  const center = state.computeShelfBookTransform(2, 2)
  assert.equal(center.x, 0)
  assert.equal(center.z, 50)
  assert.equal(center.rotY, 0)
  assert.ok(Math.abs(center.scale - 1.04) < 1e-6)
  assert.equal(center.opacity, 1)
  assert.equal(center.visible, true)

  const right = state.computeShelfBookTransform(3, 2)
  assert.equal(right.x, 148)
  assert.equal(right.z, -55)
  assert.equal(right.rotY, 52)
  assert.ok(Math.abs(right.scale - 0.8) < 1e-6)
  assert.ok(Math.abs(right.opacity - 0.78) < 1e-6)
  assert.equal(right.visible, true)

  const left = state.computeShelfBookTransform(1, 2)
  assert.equal(left.x, -148)
  assert.equal(left.rotY, -52)

  const far = state.computeShelfBookTransform(6, 2)
  assert.equal(far.visible, false)
  assert.equal(far.opacity, 0)

  assert.equal(state.resolveSnapTarget(1.4, 0, 4), 1)
  assert.equal(state.resolveSnapTarget(1.6, 0, 4), 2)
  assert.equal(state.resolveSnapTarget(1.2, 0.008, 4), 2)
  assert.equal(state.resolveSnapTarget(0.1, -0.02, 4), 0)
  assert.equal(state.resolveSnapTarget(2.9, 0.02, 4), 3)
})

test('resolveInitialBookIndex 比较本地与远端 updatedAt 定位上次阅读书籍', () => {
  const t1 = Date.parse('2026-12-01T10:00:00+08:00')
  const t2 = Date.parse('2026-12-02T10:00:00+08:00')

  // 无记录或找不到返回 0
  assert.equal(state.resolveInitialBookIndex(BOOKS, null, []), 0)
  assert.equal(state.resolveInitialBookIndex(BOOKS, { bookId: 'missing', updatedAt: t2 }, []), 0)
  assert.equal(state.resolveInitialBookIndex([], { bookId: 'book-b', updatedAt: t2 }, []), 0)

  // 仅有本地记录
  assert.equal(state.resolveInitialBookIndex(BOOKS, { bookId: 'book-c', updatedAt: t1 }, []), 2)

  // 仅有远端记录（支持 snake_case 与 ISO 时间字符串）
  assert.equal(
    state.resolveInitialBookIndex(BOOKS, null, [
      { book_id: 'book-b', updated_at: '2026-12-01T08:00:00+08:00' },
      { book_id: 'book-d', updated_at: '2026-12-03T08:00:00+08:00' }
    ]),
    3
  )

  // 本地更新于远端 -> 用本地
  assert.equal(
    state.resolveInitialBookIndex(
      BOOKS,
      { bookId: 'book-b', updatedAt: t2 },
      [{ bookId: 'book-d', updatedAt: t1 }]
    ),
    1
  )

  // 远端更新于本地 -> 用远端
  assert.equal(
    state.resolveInitialBookIndex(
      BOOKS,
      { bookId: 'book-b', updatedAt: t1 },
      [{ bookId: 'book-d', updatedAt: t2 }]
    ),
    3
  )
})

test('saveLocalLastRead 与 loadLocalLastRead 读写往返', () => {
  const store = new Map()
  const mockStorage = {
    getStorageSync: key => store.get(key),
    setStorageSync: (key, val) => store.set(key, val)
  }

  assert.equal(state.saveLocalLastRead('', '空书名', mockStorage), null)
  const saved = state.saveLocalLastRead('book-c', '文献丙', mockStorage)
  assert.equal(saved.bookId, 'book-c')
  assert.equal(saved.title, '文献丙')
  assert.ok(saved.updatedAt > 0)

  const loaded = state.loadLocalLastRead(mockStorage)
  assert.equal(loaded.bookId, 'book-c')
  assert.equal(loaded.title, '文献丙')
  assert.equal(loaded.updatedAt, saved.updatedAt)
})

test('api.js 阅读位置接口与路径、载荷一致', async () => {
  const apiSource = (await readFile(new URL('../utils/api.js', import.meta.url), 'utf8'))
    .replace('import.meta.env.VITE_API_BASE_URL', "'http://8.147.110.194'")
  const calls = []
  const prior = globalThis.uni
  globalThis.uni = {
    getStorageSync(key) {
      return key === 'jianwen_auth_token' ? 'tok-1' : ''
    },
    request({ url, method, data, header, success }) {
      calls.push({ url, method, data, header })
      if (method === 'GET' && url.endsWith('/reading-positions')) {
        success({
          statusCode: 200,
          data: [{ book_id: 'book-b', chapter_id: 12, scroll_progress: 45, updated_at: '2026-12-04T09:00:00+08:00' }]
        })
        return
      }
      success({
        statusCode: 200,
        data: { book_id: 'book-b', chapter_id: 12, scroll_progress: 80, updated_at: '2026-12-04T09:10:00+08:00' }
      })
    }
  }

  try {
    const api = await import(`data:text/javascript;base64,${Buffer.from(apiSource).toString('base64')}`)
    const list = await api.getReadingPositions()
    assert.equal(list.length, 1)
    assert.equal(list[0].bookId, 'book-b')
    assert.equal(list[0].chapterId, 12)
    assert.ok(list[0].updatedAt > 0)

    const one = await api.getReadingPosition('book-b')
    assert.equal(one.bookId, 'book-b')

    const saved = await api.saveReadingPosition('book-b', { chapter_id: 12, scroll_progress: 80 })
    assert.equal(saved.scrollProgress, 80)
    assert.equal(calls[2].method, 'PUT')
    assert.match(calls[2].url, /\/api\/v1\/profile\/reading-positions\/book-b$/)
    assert.deepEqual(calls[2].data, { chapter_id: 12, scroll_progress: 80 })
  } finally {
    globalThis.uni = prior
  }
})

test('shelf.vue 满足 .page 根类、3D 书架元素与严格精简约束', () => {
  // 根节点带 .page
  const rootMatch = shelfTemplate.match(/<view[^>]*:class="\[([^\]]*)\]"/)
  assert.ok(rootMatch, 'shelf.vue 根节点需使用 :class="[...]"')
  assert.match(rootMatch[1], /'page\b/, 'shelf.vue 根节点必须包含 .page')

  // 左上角返回键 + 右上角书名序号 + 连续精度底部滑块
  assert.match(shelfTemplate, /class="back-button"/)
  assert.match(shelfTemplate, /class="back-symbol"/)
  assert.match(shelfTemplate, /class="shelf-title-pill"[\s\S]*activeBook\.title[\s\S]*activeCounter/)
  assert.match(shelfTemplate, /<slider[\s\S]*:min="0"[\s\S]*:max="Math\.max\(\(books\.length - 1\) \* 100, 0\)"[\s\S]*:step="1"[\s\S]*:value="sliderValue"[\s\S]*@changing="onSliderChanging"[\s\S]*@change="onSliderChange"/)

  // 3D 书盒、纯合成层跟手拖拽、无绿边与无性能瓶颈样式
  assert.match(shelfTemplate, /book-face-front/)
  assert.match(shelfTemplate, /book-face-spine/)
  assert.match(shelfTemplate, /:src="book\.coverImage"/)
  assert.match(shelfTemplate, /:style="bookStyle\(index\)"/)
  assert.match(shelfTemplate, /@touchstart="onStageTouchStart"[\s\S]*@touchmove\.stop\.prevent="onStageTouchMove"[\s\S]*@touchend="onStageTouchEnd"[\s\S]*@touchcancel="onStageTouchCancel"/)
  assert.match(shelfScript, /clampShelfIndex\(/)
  assert.match(shelfScript, /computeShelfBookTransform\(/)
  assert.match(shelfStyle, /writing-mode:\s*vertical-rl/)
  assert.match(shelfStyle, /\.shelf-book-slot\s*\{[\s\S]*position:\s*absolute;[\s\S]*left:\s*50%;[\s\S]*top:\s*50%;/)
  assert.match(shelfStyle, /#F7F5F0/i)
  assert.match(shelfStyle, /#EBE6DC/i)
  assert.doesNotMatch(shelfSrc, /spine-theme-/, '彻底去除带绿/青色的 spine-theme 类')
  assert.doesNotMatch(shelfStyle, /backdrop-filter/, '去除消耗 WebView 性能的 backdrop-filter')
  assert.doesNotMatch(shelfStyle, /transition:\s*width/, '禁止对 width 做 transition 触发重排')
  assert.doesNotMatch(shelfSrc, /#000(?:000)?\b/i, '不使用纯黑 #000')

  // 严格排除：无分类 Tab、无左右箭头按钮、无任何音效
  assert.doesNotMatch(shelfSrc, /代理人秘闻/)
  assert.doesNotMatch(shelfTemplate, /tab-bar|shelf-tabs|category-tabs/)
  assert.doesNotMatch(shelfTemplate, /prev-btn|next-btn|arrow-left|arrow-right|goPrev|goNext/)
  assert.doesNotMatch(shelfSrc, /InnerAudioContext|createInnerAudioContext|<audio\b|playSound/i)
})

test('pages.json、discover.vue 与 reader.vue 完成书架接入', () => {
  const shelfPage = (pagesJson.pages || []).find(page => page.path === 'pages/classics/shelf')
  assert.ok(shelfPage, 'pages.json 需注册 pages/classics/shelf')
  assert.equal(shelfPage.style?.navigationStyle, 'custom')

  assert.doesNotMatch(discoverSrc, /class="classic-shelf"/)
  assert.match(discoverSrc, /class="bookshelf-entry card"[\s\S]*@click="openBookshelf"/)
  assert.match(discoverSrc, /\/pages\/classics\/shelf/)
  assert.match(discoverSrc, /bookshelf-cover-item/)
  assert.match(discoverSrc, /上次读到：|点击进入书架/)

  assert.match(readerSrc, /saveLocalLastRead/)
  assert.match(readerSrc, /saveReadingPosition\(this\.bookId/)
})
