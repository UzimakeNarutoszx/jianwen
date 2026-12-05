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
      @touchend="onStageTouchEnd"
    >
      <view class="shelf-ambient-glow"></view>

      <view class="shelf-track" :style="trackStyle">
        <view
          v-for="(book, index) in books"
          :key="book.bookId || index"
          :class="['shelf-book-slot', index === activeIndex ? 'is-active' : '']"
          @click="onBookTap(index)"
        >
          <view class="book-3d">
            <view :class="['book-face-spine', spineThemeClass(index)]">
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
              <view v-else :class="['book-cover-fallback', spineThemeClass(index)]">
                <text class="fallback-category">{{ book.category || '经典文献' }}</text>
                <text class="fallback-title">{{ book.title }}</text>
                <text class="fallback-author">{{ book.author }}</text>
              </view>
              <view class="book-cover-hinge"></view>
              <view class="book-cover-sheen"></view>
              <view v-if="index !== activeIndex" class="book-cover-dim"></view>
            </view>

            <view class="book-face-pages"></view>
          </view>
          <view class="book-floor-shadow"></view>
        </view>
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
          :max="Math.max(books.length - 1, 0)"
          :step="1"
          :value="activeIndex"
          :disabled="books.length <= 1"
          :active-color="darkMode ? '#7EB8D1' : '#1F5F7A'"
          :background-color="darkMode ? 'rgba(126, 184, 209, 0.2)' : 'rgba(31, 95, 122, 0.14)'"
          :block-color="darkMode ? '#D4AA4E' : '#1F5F7A'"
          block-size="22"
          @changing="onSliderChange"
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
import { clampShelfIndex, loadLocalLastRead, resolveInitialBookIndex, saveLocalLastRead } from '@/utils/bookshelf-state.js'

const SLOT_WIDTH = 82
const SLOT_GAP = 10
const ACTIVE_SLOT_WIDTH = 216
const SWIPE_THRESHOLD_PX = 36

export default {
  data() {
    return {
      books: [],
      activeIndex: 0,
      loading: true,
      loadError: '',
      darkMode: false,
      fontSize: 'standard'
    }
  },
  computed: {
    activeBook() {
      return this.books[this.activeIndex] || null
    },
    activeCounter() {
      if (!this.books.length) return '00 / 00'
      return `${this.formatIndex(this.activeIndex)} / ${this.formatIndex(this.books.length - 1)}`
    },
    trackStyle() {
      const centerOffset = this.activeIndex * (SLOT_WIDTH + SLOT_GAP) + ACTIVE_SLOT_WIDTH / 2
      return {
        transform: `translate3d(${-centerOffset}px, -50%, 0)`
      }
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
        this.activeIndex = clampShelfIndex(
          resolveInitialBookIndex(this.books, localLastRead, remotePositions),
          this.books.length
        )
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
    spineThemeClass(index) {
      return `spine-theme-${index % 6}`
    },
    onSliderChange(event) {
      const next = clampShelfIndex(event?.detail?.value, this.books.length)
      if (next !== this.activeIndex) {
        this.activeIndex = next
      }
    },
    onStageTouchStart(event) {
      const touch = event?.touches?.[0] || event?.changedTouches?.[0]
      if (!touch) return
      this._touchStartX = touch.clientX
      this._touchStartY = touch.clientY
      this._justSwiped = false
    },
    onStageTouchEnd(event) {
      if (typeof this._touchStartX !== 'number') return
      const touch = event?.changedTouches?.[0]
      if (!touch) return
      const dx = touch.clientX - this._touchStartX
      const dy = touch.clientY - (this._touchStartY || 0)
      this._touchStartX = null
      this._touchStartY = null
      if (Math.abs(dx) < SWIPE_THRESHOLD_PX || Math.abs(dx) <= Math.abs(dy) * 1.15) return

      this._justSwiped = true
      setTimeout(() => {
        this._justSwiped = false
      }, 120)

      const delta = dx < 0 ? 1 : -1
      const next = clampShelfIndex(this.activeIndex + delta, this.books.length)
      if (next !== this.activeIndex) {
        this.activeIndex = next
      }
    },
    onBookTap(index) {
      if (this._justSwiped) return
      const targetIndex = clampShelfIndex(index, this.books.length)
      if (targetIndex !== this.activeIndex) {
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
    radial-gradient(circle at 18% 8%, rgba(214, 184, 112, 0.3) 0, rgba(214, 184, 112, 0) 320rpx),
    radial-gradient(circle at 86% 18%, rgba(31, 95, 122, 0.2) 0, rgba(31, 95, 122, 0) 360rpx),
    linear-gradient(180deg, #F8F5EC 0%, #EDF5F7 54%, #F4EFE4 100%) !important;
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
  border: 1rpx solid rgba(255, 255, 255, 0.88);
  border-radius: 999rpx;
  background: rgba(255, 255, 255, 0.82);
  box-shadow: 0 14rpx 34rpx rgba(20, 33, 43, 0.08);
  backdrop-filter: blur(12rpx);
}

.shelf-title-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: #14212B;
  font-size: 26rpx;
  font-weight: 800;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shelf-index-text {
  flex: 0 0 auto;
  padding: 4rpx 12rpx;
  border-radius: 999rpx;
  background: rgba(31, 95, 122, 0.1);
  color: #1F5F7A;
  font-size: 22rpx;
  font-weight: 800;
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
}

.shelf-ambient-glow {
  position: absolute;
  left: 50%;
  top: 48%;
  width: 520rpx;
  height: 520rpx;
  border-radius: 999rpx;
  transform: translate(-50%, -50%);
  background: radial-gradient(circle, rgba(212, 170, 78, 0.22) 0%, rgba(31, 95, 122, 0.1) 46%, rgba(31, 95, 122, 0) 72%);
  pointer-events: none;
}

.shelf-track {
  position: absolute;
  top: 49%;
  left: 50%;
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 10px;
  width: max-content;
  transform-style: preserve-3d;
  transition: transform 420ms cubic-bezier(0.22, 1, 0.36, 1);
}

.shelf-book-slot {
  position: relative;
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 82px;
  height: 274px;
  transform-style: preserve-3d;
  transition: width 420ms cubic-bezier(0.22, 1, 0.36, 1);
  z-index: 2;
}

.shelf-book-slot.is-active {
  width: 216px;
  z-index: 20;
}

.book-3d {
  position: relative;
  width: 168px;
  height: 244px;
  transform-style: preserve-3d;
  transform: translateZ(-70px) rotateY(66deg) scale(0.86);
  opacity: 0.88;
  transition: transform 420ms cubic-bezier(0.22, 1, 0.36, 1), opacity 320ms ease;
  will-change: transform;
}

.shelf-book-slot.is-active .book-3d {
  transform: translateZ(60px) rotateY(14deg) scale(1.04);
  opacity: 1;
}

.book-face-front {
  position: absolute;
  inset: 0;
  border-radius: 4px 10px 10px 4px;
  overflow: hidden;
  background: #E9E2D2;
  transform: translateZ(20px);
  box-shadow:
    0 18px 36px rgba(18, 32, 43, 0.24),
    inset 0 0 0 1px rgba(255, 255, 255, 0.32);
  backface-visibility: hidden;
}

.shelf-book-slot.is-active .book-face-front {
  box-shadow:
    0 26px 56px rgba(16, 36, 48, 0.34),
    0 8px 18px rgba(16, 36, 48, 0.16),
    inset 0 0 0 1px rgba(255, 255, 255, 0.44);
}

.book-cover-img {
  width: 100%;
  height: 100%;
  display: block;
}

.book-cover-fallback {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  width: 100%;
  height: 100%;
  padding: 20px 16px;
}

.fallback-category {
  align-self: flex-start;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.2);
  color: #F4EFE4;
  font-size: 11px;
  font-weight: 700;
}

.fallback-title {
  color: #FFFFFF;
  font-size: 17px;
  line-height: 1.35;
  font-weight: 800;
}

.fallback-author {
  color: rgba(244, 239, 228, 0.85);
  font-size: 12px;
}

.book-cover-hinge {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 12px;
  background: linear-gradient(90deg, rgba(16, 29, 40, 0.28), rgba(255, 255, 255, 0.26) 45%, rgba(16, 29, 40, 0));
  pointer-events: none;
}

.book-cover-sheen {
  position: absolute;
  inset: 0;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.18) 0%, rgba(255, 255, 255, 0) 45%, rgba(16, 29, 40, 0.16) 100%);
  pointer-events: none;
}

.book-cover-dim {
  position: absolute;
  inset: 0;
  background: rgba(16, 29, 40, 0.22);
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
  transform-origin: left center;
  transform: translateZ(20px) rotateY(-90deg);
  box-shadow:
    inset -3px 0 8px rgba(12, 24, 34, 0.28),
    inset 2px 0 4px rgba(255, 255, 255, 0.18);
  backface-visibility: hidden;
}

.spine-theme-0 {
  background: linear-gradient(180deg, #246A87 0%, #17495E 100%);
}

.spine-theme-1 {
  background: linear-gradient(180deg, #A3762A 0%, #7B571B 100%);
}

.spine-theme-2 {
  background: linear-gradient(180deg, #325878 0%, #203A52 100%);
}

.spine-theme-3 {
  background: linear-gradient(180deg, #2F685E 0%, #1E4740 100%);
}

.spine-theme-4 {
  background: linear-gradient(180deg, #7B3B3F 0%, #58272A 100%);
}

.spine-theme-5 {
  background: linear-gradient(180deg, #7A5A3B 0%, #563E26 100%);
}

.spine-band-top {
  width: 24px;
  height: 3px;
  border-radius: 2px;
  background: rgba(244, 224, 174, 0.72);
}

.spine-title {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  max-height: 170px;
  overflow: hidden;
  padding: 8px 0;
  color: #F7F2E7;
  font-size: 13px;
  line-height: 1.25;
  font-weight: 700;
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
  width: 24px;
  height: 2px;
  border-radius: 2px;
  background: rgba(244, 224, 174, 0.56);
}

.spine-no {
  color: rgba(247, 242, 231, 0.84);
  font-size: 10px;
  font-weight: 700;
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
      #F4EEE1 0px,
      #F4EEE1 2px,
      #E4DAC6 2px,
      #E4DAC6 3px
    );
  box-shadow: inset 0 0 8px rgba(79, 58, 34, 0.16);
  backface-visibility: hidden;
}

.book-floor-shadow {
  position: absolute;
  bottom: 4px;
  width: 72px;
  height: 14px;
  border-radius: 999px;
  background: radial-gradient(ellipse at center, rgba(20, 33, 43, 0.24) 0%, rgba(20, 33, 43, 0) 72%);
  transform: translateZ(-60px);
  transition: width 420ms cubic-bezier(0.22, 1, 0.36, 1), opacity 320ms ease;
  pointer-events: none;
}

.shelf-book-slot.is-active .book-floor-shadow {
  width: 176px;
  background: radial-gradient(ellipse at center, rgba(16, 36, 48, 0.32) 0%, rgba(16, 36, 48, 0) 72%);
}

.shelf-ledge {
  position: absolute;
  left: 40rpx;
  right: 40rpx;
  top: calc(49% + 132px);
  height: 14rpx;
  border-radius: 999rpx;
  background: linear-gradient(90deg, rgba(31, 95, 122, 0.04), rgba(31, 95, 122, 0.16) 24%, rgba(212, 170, 78, 0.24) 50%, rgba(31, 95, 122, 0.16) 76%, rgba(31, 95, 122, 0.04));
  box-shadow: 0 12rpx 28rpx rgba(20, 33, 43, 0.1);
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

/* 暗色模式：温润深青夜读氛围，禁用纯黑底色 */
.dark-mode.shelf-page {
  background:
    radial-gradient(circle at 18% 8%, rgba(187, 141, 45, 0.16) 0, rgba(187, 141, 45, 0) 320rpx),
    radial-gradient(circle at 86% 18%, rgba(75, 154, 187, 0.16) 0, rgba(75, 154, 187, 0) 360rpx),
    linear-gradient(180deg, #0E1720 0%, #101A25 56%, #0D151E 100%) !important;
}

.dark-mode .shelf-title-pill,
.dark-mode .shelf-state-card,
.dark-mode .shelf-slider-card {
  border-color: rgba(126, 184, 209, 0.16);
  background: rgba(23, 35, 49, 0.86);
  box-shadow: 0 20rpx 52rpx rgba(8, 16, 24, 0.36);
}

.dark-mode .shelf-title-text,
.dark-mode .shelf-state-title {
  color: #F4F7FA;
  font-weight: 360;
}

.dark-mode .shelf-index-text,
.dark-mode .shelf-meta-tag,
.dark-mode .slider-tick-num {
  background: rgba(126, 184, 209, 0.14);
  color: #7EB8D1;
}

.dark-mode .slider-tick-num {
  background: transparent;
}

.dark-mode .shelf-state-desc,
.dark-mode .shelf-meta-author,
.dark-mode .shelf-meta-hint,
.dark-mode .slider-tick-hint {
  color: #B6C2CC;
}

.dark-mode .shelf-ambient-glow {
  background: radial-gradient(circle, rgba(212, 170, 78, 0.16) 0%, rgba(126, 184, 209, 0.12) 46%, rgba(14, 23, 32, 0) 72%);
}

.dark-mode .book-face-front {
  background: #1B2735;
  box-shadow:
    0 18px 36px rgba(8, 16, 24, 0.44),
    inset 0 0 0 1px rgba(126, 184, 209, 0.22);
}

.dark-mode .shelf-book-slot.is-active .book-face-front {
  box-shadow:
    0 28px 60px rgba(8, 16, 24, 0.56),
    0 8px 20px rgba(8, 16, 24, 0.36),
    inset 0 0 0 1px rgba(212, 170, 78, 0.34);
}

.dark-mode .book-cover-dim {
  background: rgba(10, 18, 26, 0.36);
}

.dark-mode .shelf-ledge {
  background: linear-gradient(90deg, rgba(126, 184, 209, 0.04), rgba(126, 184, 209, 0.2) 24%, rgba(212, 170, 78, 0.22) 50%, rgba(126, 184, 209, 0.2) 76%, rgba(126, 184, 209, 0.04));
  box-shadow: 0 12rpx 32rpx rgba(8, 16, 24, 0.42);
}
</style>
