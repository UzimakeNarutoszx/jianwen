<template>
  <view :class="['page shelf-page', darkMode ? 'dark-mode' : '', `font-${fontSize}`]">
    <view class="shelf-topbar">
      <button class="back-button" @click="goBack">
        <text class="back-symbol"></text>
      </button>

      <view v-if="activeBook" class="shelf-title-pill">
        <text class="shelf-title-text">{{ activeBook.title }}</text>
        <text class="shelf-index-text">{{ activeCounter }}</text>
      </view>
    </view>

    <view v-if="loading && !books.length" class="shelf-state-wrap">
      <view class="shelf-state-card card">
        <text class="shelf-state-title">正在整理经典书架</text>
        <text class="shelf-state-desc">即将呈现全部经典文献封面与书脊</text>
      </view>
    </view>

    <view v-else-if="!books.length" class="shelf-state-wrap">
      <view class="shelf-state-card card">
        <text class="shelf-state-title">{{ loadError ? '书架暂时加载失败' : '书架还没有收录文献' }}</text>
        <text class="shelf-state-desc">{{ loadError || '请稍后重试或返回发现页浏览其他内容。' }}</text>
        <button class="primary-button shelf-retry-btn" @click="loadBooks">重新加载</button>
      </view>
    </view>

    <view
      v-else
      class="shelf-stage"
      @touchstart="onStageTouchStart"
      @touchmove.stop.prevent="onStageTouchMove"
      @touchend="onStageTouchEnd"
      @touchcancel="onStageTouchCancel"
    >
      <view class="shelf-ambient-glow"></view>

      <view
        v-for="(book, index) in books"
        :key="book.bookId || index"
        :class="['shelf-book-slot', index === displayIndex ? 'is-active' : '', dragging ? 'is-dragging' : '']"
        :style="bookStyle(index)"
        @click="onBookTap(index)"
      >
        <view class="book-3d" :style="book3dStyle(index)">
          <view class="book-face-spine">
            <view class="spine-band-top"></view>
            <text class="spine-title">{{ book.title }}</text>
            <view class="spine-band-bottom">
              <text class="spine-no">{{ formatIndex(index) }}</text>
            </view>
          </view>

          <view class="book-face-front">
            <image
              v-if="book.coverImage"
              class="book-cover-img"
              :src="book.coverImage"
              mode="aspectFill"
            />
            <view v-else class="book-cover-fallback">
              <text class="fallback-category">{{ book.category || '经典文献' }}</text>
              <text class="fallback-title">{{ book.title }}</text>
              <text class="fallback-author">{{ book.author }}</text>
            </view>
            <view class="book-cover-hinge"></view>
            <view class="book-cover-sheen"></view>
          </view>

          <view class="book-face-pages"></view>
        </view>
        <view class="book-floor-shadow"></view>
      </view>

      <view class="shelf-ledge"></view>
    </view>

    <view v-if="books.length" class="shelf-bottom">
      <view v-if="activeBook" class="shelf-meta">
        <view class="shelf-meta-tags">
          <text class="shelf-meta-tag">{{ activeBook.category || '经典文献' }}</text>
          <text class="shelf-meta-author">{{ activeBook.author || activeBook.sourceOrg || '权威文献' }}</text>
        </view>
        <text class="shelf-meta-hint">点击当前封面进入目录与阅读</text>
      </view>

      <view class="shelf-slider-card card">
        <slider
          class="shelf-slider"
          :min="0"
          :max="Math.max((books.length - 1) * 100, 0)"
          :step="1"
          :value="sliderValue"
          :disabled="books.length <= 1"
          :active-color="darkMode ? '#7EB8D1' : '#1F5F7A'"
          :background-color="darkMode ? 'rgba(126, 184, 209, 0.2)' : 'rgba(31, 95, 122, 0.14)'"
          :block-color="darkMode ? '#D4AA4E' : '#1F5F7A'"
          block-size="22"
          @changing="onSliderChanging"
          @change="onSliderChange"
        />
        <view class="shelf-slider-ticks">
          <text class="slider-tick-num">01</text>
          <text class="slider-tick-hint">左右滑动或拖动滑块切换典籍</text>
          <text class="slider-tick-num">{{ formatIndex(books.length - 1) }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script>
import { getAuthToken, getClassicBooks, getReadingPositions } from '@/utils/api.js'
import {
  applyShelfRubberBand,
  clampScrollPos,
  clampShelfIndex,
  computeShelfBookTransform,
  loadLocalLastRead,
  resolveInitialBookIndex,
  resolveSnapTarget,
  saveLocalLastRead
} from '@/utils/bookshelf-state.js'

const DRAG_PIXELS_PER_BOOK = 150

export default {
  data() {
    return {
      books: [],
      activeIndex: 0,
      scrollPos: 0,
      dragging: false,
      loading: true,
      loadError: '',
      darkMode: false,
      fontSize: 'standard'
    }
  },
  computed: {
    displayIndex() {
      return clampShelfIndex(Math.round(this.scrollPos), this.books.length)
    },
    activeBook() {
      return this.books[this.displayIndex] || null
    },
    activeCounter() {
      if (!this.books.length) return '00 / 00'
      return `${this.formatIndex(this.displayIndex)} / ${this.formatIndex(this.books.length - 1)}`
    },
    sliderValue() {
      return Math.round(clampScrollPos(this.scrollPos, this.books.length) * 100)
    }
  },
  onLoad() {
    this.darkMode = !!uni.getStorageSync('jianwen_dark_mode')
    this.fontSize = uni.getStorageSync('jianwen_font_size') || 'standard'
    this.loadBooks()
  },
  onShow() {
    this.darkMode = !!uni.getStorageSync('jianwen_dark_mode')
    this.fontSize = uni.getStorageSync('jianwen_font_size') || 'standard'
  },
  methods: {
    async loadBooks() {
      this.loading = true
      this.loadError = ''
      try {
        const [books, remotePositions] = await Promise.all([
          getClassicBooks(),
          getAuthToken() ? getReadingPositions().catch(() => []) : Promise.resolve([])
        ])
        this.books = Array.isArray(books) ? books : []
        const localLastRead = loadLocalLastRead()
        const initialIndex = clampShelfIndex(
          resolveInitialBookIndex(this.books, localLastRead, remotePositions),
          this.books.length
        )
        this.dragging = false
        this.activeIndex = initialIndex
        this.scrollPos = initialIndex
      } catch (error) {
        this.loadError = error.message || '请检查网络后重试'
      } finally {
        this.loading = false
      }
    },
    formatIndex(index) {
      const num = Math.max(1, Number(index) + 1)
      return String(num).padStart(2, '0')
    },
    bookStyle(index) {
      const t = computeShelfBookTransform(index, this.scrollPos)
      return {
        transform: `translate3d(${t.x.toFixed(2)}px, 0, ${t.z.toFixed(2)}px) scale(${t.scale.toFixed(4)})`,
        opacity: t.opacity.toFixed(3),
        zIndex: t.zIndex,
        visibility: t.visible ? 'visible' : 'hidden',
        pointerEvents: t.visible ? 'auto' : 'none'
      }
    },
    book3dStyle(index) {
      const t = computeShelfBookTransform(index, this.scrollPos)
      return {
        transform: `rotateY(${t.rotY.toFixed(2)}deg)`
      }
    },
    onSliderChanging(event) {
      const raw = Number(event?.detail?.value)
      if (!Number.isFinite(raw)) return
      this.dragging = true
      this.scrollPos = clampScrollPos(raw / 100, this.books.length)
      this.activeIndex = clampShelfIndex(Math.round(this.scrollPos), this.books.length)
    },
    onSliderChange(event) {
      const raw = Number(event?.detail?.value)
      const next = Number.isFinite(raw) ? raw / 100 : this.scrollPos
      const target = clampShelfIndex(Math.round(next), this.books.length)
      this.dragging = false
      this.scrollPos = target
      this.activeIndex = target
    },
    onStageTouchStart(event) {
      const touch = event?.touches?.[0] || event?.changedTouches?.[0]
      if (!touch) return
      this._touchStartX = touch.clientX
      this._touchStartY = touch.clientY
      this._startScrollPos = this.scrollPos
      this._lastTouchX = touch.clientX
      this._lastTouchTime = Date.now()
      this._velocity = 0
      this._gestureLock = ''
      this._moved = false
    },
    onStageTouchMove(event) {
      if (typeof this._touchStartX !== 'number' || this.books.length <= 1) return
      const touch = event?.touches?.[0] || event?.changedTouches?.[0]
      if (!touch) return
      const totalDx = touch.clientX - this._touchStartX
      const totalDy = touch.clientY - (this._touchStartY || 0)

      if (!this._gestureLock) {
        if (Math.abs(totalDx) < 6 && Math.abs(totalDy) < 6) return
        if (Math.abs(totalDx) >= Math.abs(totalDy) * 0.9) {
          this._gestureLock = 'horizontal'
          this.dragging = true
          this._moved = true
        } else {
          this._gestureLock = 'vertical'
          return
        }
      }

      if (this._gestureLock !== 'horizontal') return

      const now = Date.now()
      const dt = now - (this._lastTouchTime || now)
      const stepDx = touch.clientX - (this._lastTouchX ?? touch.clientX)
      if (dt > 0) {
        const instVelocity = (-stepDx / DRAG_PIXELS_PER_BOOK) / dt
        this._velocity = (this._velocity || 0) * 0.55 + instVelocity * 0.45
      }
      this._lastTouchX = touch.clientX
      this._lastTouchTime = now

      const rawPos = this._startScrollPos - totalDx / DRAG_PIXELS_PER_BOOK
      this.scrollPos = applyShelfRubberBand(rawPos, this.books.length)
      this.activeIndex = clampShelfIndex(Math.round(this.scrollPos), this.books.length)
    },
    finishStageDrag() {
      if (typeof this._touchStartX !== 'number') return
      const wasMoved = this._moved
      const idleMs = Date.now() - (this._lastTouchTime || 0)
      const velocity = idleMs > 90 ? 0 : (this._velocity || 0)

      this._touchStartX = null
      this._touchStartY = null
      this._gestureLock = ''
      this._moved = false
      this._velocity = 0

      if (!wasMoved) {
        this.dragging = false
        return
      }

      this._justSwiped = true
      setTimeout(() => {
        this._justSwiped = false
      }, 120)

      const target = resolveSnapTarget(this.scrollPos, velocity, this.books.length)
      this.dragging = false
      this.scrollPos = target
      this.activeIndex = target
    },
    onStageTouchEnd() {
      this.finishStageDrag()
    },
    onStageTouchCancel() {
      this.finishStageDrag()
    },
    onBookTap(index) {
      if (this._justSwiped) return
      const targetIndex = clampShelfIndex(index, this.books.length)
      const currentIndex = this.displayIndex
      if (targetIndex !== currentIndex || Math.abs(this.scrollPos - currentIndex) > 0.08) {
        this.dragging = false
        this.scrollPos = targetIndex
        this.activeIndex = targetIndex
        return
      }
      const book = this.books[targetIndex]
      if (!book || !book.bookId) return
      saveLocalLastRead(book.bookId, book.title || '')
      uni.navigateTo({
        url: `/pages/classics/detail?id=${encodeURIComponent(book.bookId)}`
      })
    },
    goBack() {
      uni.navigateBack({
        fail: () => uni.switchTab({ url: '/pages/discover/discover' })
      })
    }
  }
}
</script>

<style scoped>
.shelf-page {
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100vh;
  min-height: 100vh;
  padding: calc(28rpx + constant(safe-area-inset-top)) 0 calc(32rpx + constant(safe-area-inset-bottom));
  padding: calc(28rpx + env(safe-area-inset-top)) 0 calc(32rpx + env(safe-area-inset-bottom));
  overflow: hidden;
  background:
    radial-gradient(ellipse 90% 340rpx at 50% 0%, rgba(198, 166, 110, 0.03) 0%, rgba(198, 166, 110, 0) 100%),
    #F2F3EE !important;
}

/* #ifdef APP-PLUS */
.shelf-page {
  padding-top: calc(28rpx + var(--status-bar-height));
}
/* #endif */

.shelf-topbar {
  position: relative;
  z-index: 12;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24rpx;
  padding: 0 36rpx;
  min-height: 76rpx;
}

.shelf-title-pill {
  display: flex;
  align-items: center;
  gap: 16rpx;
  max-width: calc(100% - 96rpx);
  min-width: 0;
  padding: 12rpx 22rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 999rpx;
  background: #FCFDFB;
  box-shadow: 0 8rpx 22rpx rgba(24, 42, 44, 0.06);
}

.shelf-title-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 26rpx;
  font-weight: 700;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shelf-index-text {
  flex: 0 0 auto;
  padding: 4rpx 12rpx;
  border-radius: 999rpx;
  background: rgba(31, 95, 98, 0.09);
  color: #1F5F62;
  font-size: 22rpx;
  font-weight: 700;
  line-height: 1.25;
  font-variant-numeric: tabular-nums;
}

.shelf-state-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48rpx;
}

.shelf-state-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18rpx;
  width: 100%;
  max-width: 560rpx;
  padding: 48rpx 36rpx;
  text-align: center;
}

.shelf-state-title {
  color: #14212B;
  font-size: 32rpx;
  font-weight: 800;
}

.shelf-state-desc {
  color: #66737B;
  font-size: 25rpx;
  line-height: 1.55;
}

.shelf-retry-btn {
  margin-top: 10rpx;
  padding: 0 44rpx;
}

.shelf-stage {
  position: relative;
  flex: 1;
  min-height: 300px;
  overflow: hidden;
  perspective: 1120px;
  perspective-origin: 50% 48%;
  touch-action: pan-y;
}

.shelf-ambient-glow {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 480rpx;
  height: 480rpx;
  border-radius: 999rpx;
  transform: translate(-50%, -50%);
  background: radial-gradient(circle, rgba(212, 170, 78, 0.16) 0%, rgba(212, 170, 78, 0) 70%);
  pointer-events: none;
}

.shelf-book-slot {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 168px;
  height: 244px;
  margin-left: -84px;
  margin-top: -122px;
  perspective: 1120px;
  perspective-origin: 50% 50%;
  transition: transform 260ms cubic-bezier(0.22, 1, 0.36, 1), opacity 220ms ease;
  will-change: transform, opacity;
}

.shelf-book-slot.is-dragging,
.shelf-book-slot.is-dragging .book-3d {
  transition: none !important;
}

.book-3d {
  position: relative;
  width: 168px;
  height: 244px;
  transform-style: preserve-3d;
  transition: transform 260ms cubic-bezier(0.22, 1, 0.36, 1);
  will-change: transform;
}

.book-face-front {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  border-radius: 4px 10px 10px 4px;
  overflow: hidden;
  background: #F7F5F0;
  border: 1px solid rgba(212, 205, 192, 0.72);
  transform: translateZ(20px);
  box-shadow: 0 10px 22px rgba(24, 30, 36, 0.14);
  backface-visibility: hidden;
}

.book-cover-img {
  width: 100%;
  height: 100%;
  display: block;
  background: #F7F5F0;
}

.book-cover-fallback {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  width: 100%;
  height: 100%;
  padding: 20px 16px;
  background: #F7F5F0;
}

.fallback-category {
  align-self: flex-start;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(74, 78, 84, 0.08);
  color: #5C626B;
  font-size: 11px;
  font-weight: 600;
}

.fallback-title {
  color: #1F2429;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 17px;
  line-height: 1.35;
  font-weight: 700;
}

.fallback-author {
  color: #6E737B;
  font-size: 12px;
}

.book-cover-hinge {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 10px;
  background: linear-gradient(90deg, rgba(84, 76, 64, 0.12) 0%, rgba(255, 255, 255, 0.26) 48%, rgba(84, 76, 64, 0) 100%);
  pointer-events: none;
}

.book-cover-sheen {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.14) 0%, rgba(255, 255, 255, 0) 48%, rgba(40, 35, 28, 0.05) 100%);
  pointer-events: none;
}

.book-face-spine {
  position: absolute;
  top: 0;
  left: 0;
  width: 40px;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
  padding: 14px 4px 12px;
  border-radius: 4px 0 0 4px;
  border-left: 1px solid rgba(255, 255, 255, 0.68);
  background: linear-gradient(90deg, #EBE6DC 0%, #E5DFD3 52%, #DFD9CC 100%);
  transform-origin: left center;
  transform: translateZ(20px) rotateY(-90deg);
  box-shadow: inset -2px 0 5px rgba(56, 48, 38, 0.1);
  backface-visibility: hidden;
}

.spine-band-top {
  width: 20px;
  height: 2px;
  border-radius: 1px;
  background: rgba(74, 78, 84, 0.18);
}

.spine-title {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  max-height: 170px;
  overflow: hidden;
  padding: 8px 0;
  color: #4A4E54;
  font-size: 13px;
  line-height: 1.25;
  font-weight: 500;
  letter-spacing: 1px;
  writing-mode: vertical-rl;
  text-orientation: mixed;
  text-align: center;
}

.spine-band-bottom {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.spine-band-bottom::before {
  content: '';
  width: 20px;
  height: 1px;
  border-radius: 1px;
  background: rgba(74, 78, 84, 0.16);
}

.spine-no {
  color: #6E737B;
  font-size: 10px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.book-face-pages {
  position: absolute;
  top: 3px;
  right: 0;
  width: 36px;
  height: calc(100% - 6px);
  transform-origin: right center;
  transform: translateZ(18px) rotateY(90deg);
  background:
    repeating-linear-gradient(
      90deg,
      #F7F3EA 0px,
      #F7F3EA 2px,
      #EAE3D5 2px,
      #EAE3D5 3px
    );
  backface-visibility: hidden;
}

.book-floor-shadow {
  position: absolute;
  left: 50%;
  bottom: -18px;
  width: 152px;
  height: 12px;
  margin-left: -76px;
  border-radius: 999px;
  background: radial-gradient(ellipse at center, rgba(32, 36, 40, 0.2) 0%, rgba(32, 36, 40, 0) 72%);
  pointer-events: none;
}

.shelf-ledge {
  position: absolute;
  left: 56rpx;
  right: 56rpx;
  top: calc(50% + 132px);
  height: 6rpx;
  border-radius: 999rpx;
  background: linear-gradient(90deg, rgba(24, 42, 44, 0.02), rgba(24, 42, 44, 0.1) 24%, rgba(24, 42, 44, 0.12) 50%, rgba(24, 42, 44, 0.1) 76%, rgba(24, 42, 44, 0.02));
  box-shadow: 0 8rpx 18rpx rgba(24, 42, 44, 0.08);
  pointer-events: none;
}

.shelf-bottom {
  position: relative;
  z-index: 12;
  display: flex;
  flex-direction: column;
  gap: 20rpx;
  padding: 0 36rpx;
}

.shelf-meta {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
  text-align: center;
}

.shelf-meta-tags {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 12rpx;
}

.shelf-meta-tag {
  padding: 4rpx 14rpx;
  border-radius: 999rpx;
  background: rgba(31, 95, 122, 0.1);
  color: #1F5F7A;
  font-size: 21rpx;
  font-weight: 800;
}

.shelf-meta-author {
  color: #5C6873;
  font-size: 23rpx;
  font-weight: 700;
}

.shelf-meta-hint {
  color: #8A949E;
  font-size: 22rpx;
}

.shelf-slider-card {
  display: flex;
  flex-direction: column;
  gap: 6rpx;
  padding: 16rpx 28rpx 20rpx;
  box-shadow: 0 6rpx 18rpx rgba(20, 33, 43, 0.06);
}

.shelf-slider {
  margin: 0;
}

.shelf-slider-ticks {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
}

.slider-tick-num {
  color: #1F5F7A;
  font-size: 22rpx;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.slider-tick-hint {
  color: #7C8790;
  font-size: 21rpx;
}

/* 暗色模式：温润深色夜读氛围，禁用纯黑底色 */
.dark-mode.shelf-page {
  background:
    radial-gradient(ellipse 90% 320rpx at 50% 0%, rgba(132, 184, 196, 0.03) 0%, rgba(132, 184, 196, 0) 100%),
    #111B20 !important;
}

.dark-mode .shelf-title-pill {
  border-color: rgba(132, 184, 196, 0.12);
  background: #1C2A31;
  box-shadow: 0 8rpx 22rpx rgba(10, 18, 22, 0.26);
}

.dark-mode .shelf-state-card,
.dark-mode .shelf-slider-card {
  border-color: rgba(132, 184, 196, 0.1);
  background: #162228;
  box-shadow: 0 8rpx 22rpx rgba(10, 18, 22, 0.26);
}

.dark-mode .shelf-title-text,
.dark-mode .shelf-state-title {
  color: #ECF2F4;
  font-weight: 500;
}

.dark-mode .shelf-index-text,
.dark-mode .shelf-meta-tag,
.dark-mode .slider-tick-num {
  background: rgba(132, 184, 196, 0.14);
  color: #84B8C4;
}

.dark-mode .slider-tick-num {
  background: transparent;
}

.dark-mode .shelf-state-desc,
.dark-mode .shelf-meta-author,
.dark-mode .shelf-meta-hint,
.dark-mode .slider-tick-hint {
  color: #A8B7BC;
}

.dark-mode .shelf-ambient-glow {
  background: radial-gradient(circle, rgba(212, 180, 117, 0.1) 0%, rgba(17, 27, 32, 0) 70%);
}

.dark-mode .book-face-front,
.dark-mode .book-cover-img,
.dark-mode .book-cover-fallback {
  background: #1C252E;
}

.dark-mode .book-face-front {
  border-color: rgba(180, 196, 212, 0.16);
  box-shadow: 0 10px 22px rgba(8, 14, 20, 0.36);
}

.dark-mode .fallback-category {
  background: rgba(196, 204, 212, 0.12);
  color: #B6C2CC;
}

.dark-mode .fallback-title {
  color: #F4F7FA;
  font-weight: 400;
}

.dark-mode .fallback-author {
  color: #96A1AC;
}

.dark-mode .book-cover-hinge {
  background: linear-gradient(90deg, rgba(10, 16, 22, 0.24) 0%, rgba(255, 255, 255, 0.08) 48%, rgba(10, 16, 22, 0) 100%);
}

.dark-mode .book-face-spine {
  border-left-color: rgba(180, 196, 212, 0.12);
  background: linear-gradient(90deg, #2D3946 0%, #28333F 55%, #232D38 100%);
  box-shadow: inset -2px 0 6px rgba(8, 14, 20, 0.28);
}

.dark-mode .spine-band-top,
.dark-mode .spine-band-bottom::before {
  background: rgba(196, 204, 212, 0.2);
}

.dark-mode .spine-title {
  color: #C4CCD4;
  font-weight: 400;
}

.dark-mode .spine-no {
  color: #96A1AC;
  font-weight: 400;
}

.dark-mode .shelf-ledge {
  background: linear-gradient(90deg, rgba(132, 184, 196, 0.03), rgba(132, 184, 196, 0.12) 24%, rgba(132, 184, 196, 0.16) 50%, rgba(132, 184, 196, 0.12) 76%, rgba(132, 184, 196, 0.03));
  box-shadow: 0 6rpx 18rpx rgba(10, 18, 22, 0.3);
}
</style>
