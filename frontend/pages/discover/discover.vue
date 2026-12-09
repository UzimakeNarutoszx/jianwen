<template>
  <view :class="['page with-tabbar discover-page', darkMode ? 'dark-mode' : '', `font-${fontSize}`]">
    <view class="discover-hero">
      <image class="hero-ambient-bg" src="/static/illustrations/app-discover-bg.webp" mode="aspectFill" />
      <view class="hero-head">
        <view class="hero-title-block">
          <text class="hero-kicker">发现频道</text>
          <text class="page-title">发现</text>
          <text class="subtle">按兴趣继续看懂公共议题</text>
        </view>
        <view class="hero-visual">
          <image class="discover-compass-3d" src="/static/3d/discover-compass.webp" mode="aspectFit" />
          <view class="hero-badge">
            <text class="hero-badge-number">{{ totalEntryCount }}</text>
            <text class="hero-badge-label">个入口</text>
          </view>
        </view>
      </view>

      <view class="search-dock" @click="openSearch">
        <view class="search-icon-wrap">
          <image class="search-icon" src="/static/icons/icon-search.png" mode="aspectFit" />
        </view>
        <view class="search-copy">
          <text class="search-input">搜政策、新闻、话题</text>
          <text class="search-hint">热词：就业补贴、党章、AI技能、住房保障</text>
        </view>
        <image class="search-arrow" src="/static/icons/icon-arrow-right.png" mode="aspectFit" />
      </view>
    </view>

    <view v-if="nightRead && nightRead.title" class="night-read-entry card" @click="openNightRead">
      <view class="night-read-glow"></view>
      <view class="night-read-head">
        <view class="night-read-brand">
          <text class="night-read-badge">人民日报夜读</text>
          <text v-if="nightRead.dateLabel" class="night-read-date">{{ nightRead.dateLabel }}</text>
        </view>
        <text class="night-read-audio-pill">{{ nightReadAudioLabel }}</text>
      </view>
      <text class="night-read-title">{{ nightRead.title }}</text>
      <text v-if="nightRead.summary" class="night-read-summary">{{ nightRead.summary }}</text>
      <view class="night-read-foot">
        <text class="night-read-source">{{ nightRead.sourceName || '人民日报夜读' }} · 昨日更新</text>
        <view class="night-read-action">
          <text class="night-read-cta">进入听读</text>
          <image class="night-read-arrow" src="/static/icons/icon-arrow-right.png" mode="aspectFit" />
        </view>
      </view>
    </view>

    <view class="section-head first-section">
      <view class="section-copy">
        <text class="section-eyebrow">按议题浏览</text>
        <text class="section-title inline-title">主题频道</text>
      </view>
      <text class="section-note">分类导览</text>
    </view>
    <view class="topic-grid">
      <view v-for="(topic, index) in topics" :key="topic.name" class="topic-card card" @click="openCategory(topic.name)">
        <view class="topic-icon-wrap">
          <image v-if="topic.image" class="topic-image" :src="topic.image" mode="aspectFill" lazy-load />
          <text v-else class="topic-initial">{{ topicInitial(topic.name) }}</text>
        </view>
        <view class="topic-copy">
          <text class="topic-name">{{ topic.name }}</text>
        </view>
        <text v-if="topic.isPriority" class="topic-priority">重点</text>
      </view>
    </view>

    <view class="section-head">
      <view class="section-copy">
        <text class="section-eyebrow">典籍馆藏</text>
        <text class="section-title inline-title">经典书架</text>
      </view>
      <text class="section-note">3D 沉浸浏览</text>
    </view>
    <view class="bookshelf-entry card" @click="openBookshelf">
      <image class="bookshelf-entry-ambient" src="/static/illustrations/app-shelf-entry-bg.webp" mode="aspectFill" lazy-load />
      <view class="bookshelf-entry-scrim"></view>
      <view class="bookshelf-entry-bg"></view>
      <view class="bookshelf-entry-copy">
        <view class="bookshelf-entry-head">
          <text class="bookshelf-entry-badge">3D 书架</text>
          <text class="bookshelf-entry-count">{{ classicCountLabel }}</text>
        </view>
        <text class="bookshelf-entry-title">经典书架</text>
        <text class="bookshelf-entry-subtitle">{{ bookshelfSubtitle }}</text>
        <view class="bookshelf-entry-foot">
          <text class="bookshelf-entry-last">{{ lastReadHint }}</text>
          <view class="bookshelf-entry-action">
            <text class="bookshelf-entry-cta">进入</text>
            <image class="bookshelf-entry-arrow" src="/static/icons/icon-arrow-right.png" mode="aspectFit" />
          </view>
        </view>
      </view>

      <view class="bookshelf-entry-covers">
        <view
          v-for="(book, idx) in bookshelfPreviewBooks"
          :key="book.bookId || idx"
          :class="['bookshelf-cover-item', `is-slot-${idx}`]"
        >
          <image v-if="book.coverImage" class="bookshelf-cover-img" :src="book.coverImage" mode="aspectFill" lazy-load />
          <view v-else class="bookshelf-cover-fallback">
            <text class="bookshelf-cover-fallback-text">{{ book.title }}</text>
          </view>
        </view>
        <view v-if="!bookshelfPreviewBooks.length" class="bookshelf-cover-item is-slot-0">
          <view class="bookshelf-cover-fallback">
            <text class="bookshelf-cover-fallback-text">经典文献</text>
          </view>
        </view>
      </view>
    </view>

    <view class="section-head">
      <view class="section-copy">
        <text class="section-eyebrow">专题合辑</text>
        <text class="section-title inline-title">专题</text>
      </view>
      <text class="section-note">成组理解</text>
    </view>
    <view class="feature-list">
      <view v-for="feature in features" :key="feature.id" class="feature-card card" @click="openCategory(feature.categoryName)">
        <image class="card-bg-image" :src="feature.image" mode="aspectFill" lazy-load />
        <view class="image-gradient"></view>
        <view class="feature-copy">
          <text class="feature-kicker">{{ feature.categoryName || '专题' }}</text>
          <text class="feature-title">{{ feature.title }}</text>
          <text class="feature-desc">{{ feature.desc }}</text>
          <text class="feature-tags">{{ feature.tags }}</text>
        </view>
      </view>
    </view>

    <view class="section-head">
      <view class="section-copy">
        <text class="section-eyebrow">近期更新</text>
        <text class="section-title inline-title">最近更新</text>
      </view>
      <text class="section-note">刚更新 / 官方来源</text>
    </view>
    <view class="update-list">
      <StateView
        v-if="loadState !== 'ready' || !updates.length"
        :state="loadState === 'ready' ? 'empty' : loadState"
        :message="stateMessage"
        :dark-mode="darkMode"
        @retry="loadContent()"
      />
      <view v-for="(item, index) in updates" :key="item.id" class="update-item card" @click="openArticle(item.articleId)">
        <view class="update-rank">
          <text>{{ updateRank(index) }}</text>
        </view>
        <view class="update-copy">
          <view class="update-meta">
            <text class="update-chip fresh">刚更新</text>
            <text class="update-chip">{{ item.topic || item.category || '公共议题' }}</text>
          </view>
          <text class="update-title">{{ item.title }}</text>
          <view class="update-foot">
            <text class="source-line">{{ item.source }}</text>
            <text v-if="item.updateLabel" class="update-date">{{ item.updateLabel }}</text>
          </view>
        </view>
        <image class="update-thumb" :src="item.image" mode="aspectFill" lazy-load />
      </view>
    </view>

    <text class="page-end">资源有限，学习无止境</text>
  </view>
</template>

<script>
import { getAuthToken, getClassicBooks, getDiscoverContent, getReadingPositions } from '@/utils/api.js'
import { loadLocalLastRead, resolveLastReadBook } from '@/utils/bookshelf-state.js'
import { applyTabBarTheme } from '@/utils/theme.js'
import StateView from '@/components/StateView.vue'

export default {
  components: { StateView },
  data() {
    return {
      topics: [],
      darkMode: false,
      fontSize: 'standard',
      features: [],
      updates: [],
      nightRead: null,
      classicBooks: [],
      localLastRead: null,
      remotePositions: [],
      loadState: 'loading',
      loadError: '',
      loadVersion: 0
    }
  },
  computed: {
    stateMessage() {
      if (this.loadState === 'loading') return '正在加载主题、经典与最新更新'
      if (this.loadState === 'error') return this.loadError || '发现内容暂时加载失败，请稍后重试'
      return '最近还没有新的更新，稍后再来看看'
    },
    totalEntryCount() {
      return this.topics.length + this.features.length + this.classicBooks.length
    },
    nightReadAudioLabel() {
      if (!this.nightRead) return ''
      if (this.nightRead.audioReady && this.nightRead.duration > 0) {
        const mins = Math.max(1, Math.round(this.nightRead.duration / 60))
        return `可收听 · 约 ${mins} 分钟`
      }
      if (this.nightRead.audioReady) return '可收听 · 音频就绪'
      return '图文已更新'
    },
    classicCountLabel() {
      return this.classicBooks.length ? `共 ${this.classicBooks.length} 部` : '典籍馆藏'
    },
    bookshelfSubtitle() {
      return this.classicBooks.length
        ? `共 ${this.classicBooks.length} 部经典文献 · 3D 书架沉浸浏览`
        : '经典文献 · 3D 书架沉浸浏览'
    },
    lastReadMatch() {
      return resolveLastReadBook(this.classicBooks, this.localLastRead, this.remotePositions)
    },
    lastReadHint() {
      const title = (this.lastReadMatch && this.lastReadMatch.title) || (this.localLastRead && this.localLastRead.title) || ''
      return title ? `上次读到：《${title}》` : '点击进入书架'
    },
    bookshelfPreviewBooks() {
      if (!this.classicBooks.length) return []
      const firstIdx = this.lastReadMatch ? this.lastReadMatch.index : 0
      const ordered = [this.classicBooks[firstIdx]].concat(
        this.classicBooks.filter((_, idx) => idx !== firstIdx)
      )
      return ordered.slice(0, 3)
    }
  },
  onShow() {
    this.darkMode = !!uni.getStorageSync('jianwen_dark_mode')
    this.fontSize = uni.getStorageSync('jianwen_font_size') || 'standard'
    this.localLastRead = loadLocalLastRead()
    this.loadContent()
    applyTabBarTheme(this.darkMode)
  },
  onPullDownRefresh() {
    this.loadContent().finally(() => uni.stopPullDownRefresh())
  },
  methods: {
    async loadContent() {
      const version = ++this.loadVersion
      // 有内容时不退回 loading 占位，下拉刷新只是静默重拉。
      const hasContent = this.updates.length > 0 || this.topics.length > 0
      if (!hasContent) {
        this.loadState = 'loading'
        this.loadError = ''
      }
      try {
        const [discover, books, positions] = await Promise.all([
          getDiscoverContent(),
          getClassicBooks(),
          getAuthToken() ? getReadingPositions().catch(() => []) : Promise.resolve([])
        ])
        if (version !== this.loadVersion) return
        this.topics = discover.topics || []
        this.features = discover.features || []
        this.updates = discover.updates || []
        this.nightRead = discover.nightRead || null
        this.classicBooks = books || []
        this.remotePositions = Array.isArray(positions) ? positions : []
        this.localLastRead = loadLocalLastRead()
        this.loadState = 'ready'
      } catch (error) {
        if (version !== this.loadVersion) return
        if (hasContent) {
          uni.showToast({ title: error.message || '刷新失败，稍后再试', icon: 'none' })
          return
        }
        this.loadState = 'error'
        this.loadError = error.message || '发现内容加载失败，请稍后重试'
      }
    },
    openArticle(id) {
      uni.navigateTo({ url: `/pages/article/detail?id=${encodeURIComponent(id)}` })
    },
    openNightRead() {
      uni.navigateTo({ url: '/pages/night-read/detail' })
    },
    openBookshelf() {
      uni.navigateTo({ url: '/pages/classics/shelf' })
    },
    openCategory(name) {
      uni.navigateTo({ url: `/pages/category/category?name=${encodeURIComponent(name || '')}` })
    },
    openSearch() {
      uni.navigateTo({ url: '/pages/search/search' })
    },
    topicInitial(name) {
      return (name || '议').slice(0, 1)
    },
    topicDesc(topic, index) {
      if (topic.isPriority) return '优先理解的公共议题'
      const labels = ['政策脉络', '民生入口', '产业变化', '办事线索']
      return labels[index % labels.length]
    },
    updateRank(index) {
      return String(index + 1).padStart(2, '0')
    }
  }
}
</script>

<style scoped>
.discover-page {
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(ellipse 90% 340rpx at 50% 0%, rgba(198, 166, 110, 0.03) 0%, rgba(198, 166, 110, 0) 100%),
    #F2F3EE;
}

.discover-hero {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 28rpx;
  padding: 32rpx;
  margin: -18rpx -14rpx 48rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 30rpx;
  overflow: hidden;
  background: #F7F8F4;
  box-shadow: 0 18rpx 44rpx rgba(24, 42, 44, 0.05);
}

.hero-ambient-bg {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 0;
  width: 100%;
  height: 100%;
  opacity: 0.45;
  pointer-events: none;
}

.hero-head,
.hero-visual,
.search-dock,
.topic-card,
.section-head,
.update-item,
.update-rank,
.update-meta,
.hero-badge,
.search-icon-wrap,
.topic-icon-wrap {
  display: flex;
}

.hero-head {
  position: relative;
  z-index: 1;
  align-items: center;
  justify-content: space-between;
  gap: 20rpx;
}

.hero-visual {
  flex: 0 0 auto;
  align-items: center;
  gap: 14rpx;
}

.discover-compass-3d {
  flex: 0 0 auto;
  width: 112rpx;
  height: 112rpx;
}

.hero-title-block,
.search-copy,
.topic-copy,
.feature-copy,
.update-copy,
.section-copy {
  display: flex;
  flex-direction: column;
}

.hero-title-block {
  flex: 1;
  gap: 10rpx;
  min-width: 0;
}

.hero-kicker,
.section-eyebrow,
.feature-kicker {
  color: #8E6D2F;
  font-size: 22rpx;
  line-height: 1.25;
  font-weight: 600;
  letter-spacing: 3rpx;
}

.hero-badge {
  flex: 0 0 auto;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 108rpx;
  height: 108rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 24rpx;
  background: #FCFDFB;
  box-shadow: 0 10rpx 24rpx rgba(24, 42, 44, 0.05);
}

.hero-badge-number {
  color: #164446;
  font-size: 36rpx;
  line-height: 1;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.hero-badge-label {
  margin-top: 8rpx;
  color: #5F7072;
  font-size: 21rpx;
  line-height: 1.2;
  font-weight: 500;
}

.search-dock {
  position: relative;
  z-index: 1;
  align-items: center;
  gap: 22rpx;
  min-height: 122rpx;
  padding: 22rpx 26rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 24rpx;
  background: #FCFDFB;
  box-shadow: 0 10rpx 26rpx rgba(24, 42, 44, 0.04);
}

.search-icon-wrap {
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 72rpx;
  height: 72rpx;
  border-radius: 20rpx;
  background: linear-gradient(135deg, #246467, #164446);
}

.search-icon {
  width: 34rpx;
  height: 34rpx;
  filter: brightness(0) invert(1);
}

.search-copy {
  flex: 1;
  min-width: 0;
  gap: 8rpx;
}

.search-input {
  color: #162628;
  font-size: 29rpx;
  line-height: 1.35;
  font-weight: 700;
}

.search-hint {
  color: #6B7C7E;
  font-size: 22rpx;
  line-height: 1.45;
}

.search-arrow {
  flex: 0 0 auto;
  width: 30rpx;
  height: 30rpx;
  opacity: 0.58;
}

.first-section {
  margin-top: 0;
}

.section-head {
  align-items: flex-end;
  justify-content: space-between;
  gap: 24rpx;
  margin: 64rpx 0 28rpx;
}

.section-copy {
  gap: 8rpx;
  min-width: 0;
}

.inline-title {
  margin: 0;
}

.section-note {
  flex: 0 0 auto;
  color: #708082;
  font-size: 23rpx;
  line-height: 1.35;
}

.topic-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 22rpx;
}

.topic-card {
  position: relative;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 18rpx;
  min-height: 164rpx;
  padding: 26rpx;
  overflow: hidden;
  text-align: center;
}

.topic-card:active,
.bookshelf-entry:active,
.feature-card:active,
.update-item:active,
.search-dock:active {
  transform: scale(0.985);
  opacity: 0.92;
}

.topic-icon-wrap {
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 72rpx;
  height: 72rpx;
  border-radius: 20rpx;
  overflow: hidden;
  background: rgba(31, 95, 98, 0.09);
}

.topic-image {
  width: 100%;
  height: 100%;
}

.topic-initial {
  color: #1F5F62;
  font-size: 28rpx;
  line-height: 1;
  font-weight: 700;
}

.topic-copy {
  align-items: center;
  width: 100%;
  min-width: 0;
  gap: 10rpx;
}

.topic-name {
  display: block;
  width: 100%;
  color: #162628;
  font-size: 28rpx;
  line-height: 1.3;
  font-weight: 700;
  text-align: center;
}

.topic-desc {
  color: #5F7072;
  font-size: 22rpx;
  line-height: 1.4;
}

.topic-priority {
  position: absolute;
  right: 18rpx;
  bottom: 18rpx;
  padding: 5rpx 12rpx;
  border-radius: 999rpx;
  background: rgba(184, 147, 82, 0.14);
  color: #826227;
  font-size: 20rpx;
  line-height: 1.2;
  font-weight: 600;
}

/* 经典书架入口：深胡桃木与青墨书房质感，与 3D 实体书封呼应 */
.bookshelf-entry {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24rpx;
  min-height: 236rpx;
  padding: 30rpx 28rpx 30rpx 32rpx;
  overflow: hidden;
  border: 1rpx solid rgba(216, 185, 121, 0.22) !important;
  background:
    linear-gradient(135deg, #243432 0%, #1A2624 54%, #2B2018 100%) !important;
  box-shadow: 0 22rpx 52rpx rgba(22, 30, 28, 0.2) !important;
}

.bookshelf-entry-ambient {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 0;
  width: 100%;
  height: 100%;
  opacity: 0.1;
  pointer-events: none;
}

.bookshelf-entry-scrim {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 0;
  background: linear-gradient(90deg, rgba(22, 34, 34, 0.88) 0%, rgba(22, 34, 34, 0.56) 56%, rgba(22, 34, 34, 0.06) 100%);
  pointer-events: none;
}

.bookshelf-entry-bg {
  position: absolute;
  top: -70rpx;
  right: 110rpx;
  width: 240rpx;
  height: 240rpx;
  border-radius: 999rpx;
  background: radial-gradient(circle, rgba(216, 185, 121, 0.14), rgba(216, 185, 121, 0) 70%);
  pointer-events: none;
}

.bookshelf-entry-copy {
  position: relative;
  z-index: 1;
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 10rpx;
  min-width: 0;
}

.bookshelf-entry-head {
  display: flex;
  align-items: center;
  gap: 12rpx;
}

.bookshelf-entry-badge {
  padding: 5rpx 14rpx;
  border-radius: 999rpx;
  background: rgba(216, 185, 121, 0.16);
  color: #E6CFA0;
  font-size: 20rpx;
  line-height: 1.25;
  font-weight: 600;
}

.bookshelf-entry-count {
  color: #D2B783;
  font-size: 21rpx;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.bookshelf-entry-title {
  color: #F4EFE4;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 36rpx;
  line-height: 1.28;
  font-weight: 700;
}

.bookshelf-entry-subtitle {
  color: #B9C4C0;
  font-size: 23rpx;
  line-height: 1.45;
}

.bookshelf-entry-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14rpx;
  margin-top: 6rpx;
}

.bookshelf-entry-last {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: #E6CFA0;
  font-size: 22rpx;
  line-height: 1.35;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bookshelf-entry-action {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 6rpx;
  padding: 6rpx 16rpx;
  border-radius: 999rpx;
  background: rgba(244, 239, 228, 0.12);
  border: 1rpx solid rgba(244, 239, 228, 0.22);
}

.bookshelf-entry-cta {
  color: #F4EFE4;
  font-size: 21rpx;
  font-weight: 600;
}

.bookshelf-entry-arrow {
  width: 22rpx;
  height: 22rpx;
  filter: brightness(0) invert(0.92);
  opacity: 0.85;
}

.bookshelf-entry-covers {
  position: relative;
  z-index: 1;
  flex: 0 0 auto;
  width: 216rpx;
  height: 184rpx;
}

.bookshelf-cover-item {
  position: absolute;
  right: 8rpx;
  bottom: 8rpx;
  width: 112rpx;
  height: 158rpx;
  border-radius: 12rpx;
  overflow: hidden;
  border: 2rpx solid rgba(244, 239, 228, 0.72);
  background: #2C2119;
  box-shadow: 0 14rpx 28rpx rgba(12, 18, 16, 0.36);
  transform-origin: center bottom;
}

.bookshelf-cover-item.is-slot-0 {
  z-index: 3;
  right: 16rpx;
  transform: rotate(3deg);
}

.bookshelf-cover-item.is-slot-1 {
  z-index: 2;
  right: 46rpx;
  bottom: 14rpx;
  transform: rotate(-7deg) scale(0.94);
  opacity: 0.94;
}

.bookshelf-cover-item.is-slot-2 {
  z-index: 1;
  right: 62rpx;
  bottom: 20rpx;
  transform: rotate(-12deg) scale(0.88);
  opacity: 0.86;
}

.bookshelf-cover-img {
  width: 100%;
  height: 100%;
  display: block;
}

.bookshelf-cover-fallback {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  padding: 12rpx;
  background: linear-gradient(155deg, #246467, #164446);
}

.bookshelf-cover-fallback-text {
  color: #F4EFE4;
  font-size: 20rpx;
  line-height: 1.3;
  font-weight: 600;
  text-align: center;
}

.feature-list {
  display: flex;
  flex-direction: column;
  gap: 24rpx;
}

.feature-card {
  position: relative;
  min-height: 248rpx;
  padding: 36rpx;
  overflow: hidden;
}

.card-bg-image,
.image-gradient {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  width: 100%;
  height: 100%;
}

.image-gradient {
  background:
    linear-gradient(90deg, rgba(247, 248, 244, 0.98), rgba(247, 248, 244, 0.46) 58%, rgba(247, 248, 244, 0.14)),
    linear-gradient(180deg, rgba(22, 68, 70, 0.04), rgba(22, 68, 70, 0.1));
}

.feature-copy {
  position: relative;
  z-index: 1;
  gap: 14rpx;
  max-width: 76%;
}

.feature-title {
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 34rpx;
  line-height: 1.32;
  font-weight: 700;
}

.feature-desc,
.feature-tags {
  color: #425355;
  font-size: 25rpx;
  line-height: 1.58;
}

.update-list {
  display: flex;
  flex-direction: column;
  gap: 20rpx;
}

.update-item {
  align-items: center;
  gap: 22rpx;
  min-height: 164rpx;
  padding: 24rpx;
}

.update-rank {
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 58rpx;
  height: 58rpx;
  border-radius: 16rpx;
  background: rgba(31, 95, 98, 0.09);
}

.update-rank text {
  color: #1F5F62;
  font-size: 24rpx;
  line-height: 1;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.update-copy {
  flex: 1;
  min-width: 0;
  gap: 12rpx;
}

.update-meta {
  flex-wrap: wrap;
  gap: 10rpx;
}

.update-chip {
  padding: 5rpx 12rpx;
  border-radius: 999rpx;
  background: rgba(31, 95, 98, 0.08);
  color: #1F5F62;
  font-size: 20rpx;
  line-height: 1.25;
  font-weight: 600;
}

.update-chip.fresh {
  background: rgba(184, 147, 82, 0.14);
  color: #826227;
}

.update-title {
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 28rpx;
  line-height: 1.42;
  font-weight: 700;
}

/* 发布日期来自接口的 published_date；缺失时整行不渲染。 */
.update-foot {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16rpx;
  min-width: 0;
}

.update-date {
  flex: 0 0 auto;
  color: #6E7E80;
  font-size: 22rpx;
  line-height: 1.4;
  font-variant-numeric: tabular-nums;
}

.update-thumb {
  flex: 0 0 auto;
  width: 118rpx;
  height: 118rpx;
  border-radius: 20rpx;
  background: #DCE4DF;
}

.page-end {
  display: block;
  margin-top: 54rpx;
  color: #708082;
  font-size: 24rpx;
  text-align: center;
}

.font-large .page-title {
  font-size: 50rpx;
}

.font-large .feature-title {
  font-size: 38rpx;
}

.font-large .topic-name,
.font-large .update-title {
  font-size: 31rpx;
}

.font-large .bookshelf-entry-title {
  font-size: 38rpx;
}

.font-small .page-title {
  font-size: 42rpx;
}

.font-small .feature-title {
  font-size: 31rpx;
}

.font-small .topic-name,
.font-small .update-title {
  font-size: 26rpx;
}

.font-small .bookshelf-entry-title {
  font-size: 31rpx;
}

.dark-mode.discover-page {
  background:
    radial-gradient(ellipse 90% 320rpx at 50% 0%, rgba(132, 184, 196, 0.03) 0%, rgba(132, 184, 196, 0) 100%),
    #111B20 !important;
}

.dark-mode .discover-hero {
  border-color: rgba(132, 184, 196, 0.1);
  background: #162228;
  box-shadow: 0 18rpx 44rpx rgba(10, 18, 22, 0.24);
}

.dark-mode .hero-ambient-bg {
  opacity: 0.08;
}

.dark-mode .bookshelf-entry-ambient,
.is-dark .bookshelf-entry-ambient {
  opacity: 0.1;
}

.dark-mode .search-arrow {
  filter: brightness(0) invert(0.86);
}

.dark-mode .search-dock,
.dark-mode .hero-badge {
  border-color: rgba(132, 184, 196, 0.12) !important;
  background: #1C2A31 !important;
}

.dark-mode .topic-card,
.dark-mode .feature-card,
.dark-mode .update-item {
  border-color: rgba(132, 184, 196, 0.1) !important;
  background: #162228 !important;
}

.dark-mode .bookshelf-entry,
.is-dark .bookshelf-entry {
  border-color: rgba(212, 180, 117, 0.2) !important;
  background: linear-gradient(135deg, #1E2C2A 0%, #172220 55%, #241C16 100%) !important;
  box-shadow: 0 22rpx 52rpx rgba(10, 18, 22, 0.34) !important;
}

.dark-mode .page-title,
.dark-mode .search-input,
.dark-mode .topic-name,
.dark-mode .feature-title,
.dark-mode .update-title {
  color: #ECF2F4 !important;
  font-weight: 500;
}

.dark-mode .bookshelf-entry-title,
.is-dark .bookshelf-entry-title {
  color: #F4EFE4 !important;
  font-weight: 500;
}

.dark-mode .subtle,
.dark-mode .hero-badge-label,
.dark-mode .search-hint,
.dark-mode .topic-desc,
.dark-mode .section-note,
.dark-mode .feature-desc,
.dark-mode .feature-tags,
.dark-mode .source-line,
.dark-mode .update-date,
.dark-mode .page-end {
  color: #A8B7BC !important;
  font-weight: 300;
}

.dark-mode .bookshelf-entry-subtitle,
.is-dark .bookshelf-entry-subtitle {
  color: #B9C4C0 !important;
  font-weight: 300;
}

.dark-mode .hero-kicker,
.dark-mode .section-eyebrow,
.dark-mode .feature-kicker,
.dark-mode .topic-priority,
.dark-mode .update-chip.fresh {
  color: #D4B475 !important;
}

.dark-mode .bookshelf-entry-count,
.is-dark .bookshelf-entry-count,
.dark-mode .bookshelf-entry-last,
.is-dark .bookshelf-entry-last {
  color: #E6CFA0 !important;
}

.dark-mode .hero-badge-number,
.dark-mode .topic-initial,
.dark-mode .update-rank text,
.dark-mode .update-chip {
  color: #84B8C4 !important;
}

.dark-mode .bookshelf-entry-badge,
.is-dark .bookshelf-entry-badge {
  background: rgba(212, 180, 117, 0.14) !important;
  color: #E6CFA0 !important;
}

.dark-mode .bookshelf-entry-cta,
.is-dark .bookshelf-entry-cta {
  color: #F4EFE4 !important;
}

.dark-mode .topic-icon-wrap,
.dark-mode .update-rank,
.dark-mode .update-chip {
  background: rgba(132, 184, 196, 0.12) !important;
}

.dark-mode .bookshelf-entry-action,
.is-dark .bookshelf-entry-action {
  border-color: rgba(244, 239, 228, 0.18) !important;
  background: rgba(244, 239, 228, 0.1) !important;
}

.dark-mode .bookshelf-cover-item,
.is-dark .bookshelf-cover-item {
  border-color: rgba(244, 239, 228, 0.48) !important;
  background: #241C16 !important;
  box-shadow: 0 14rpx 30rpx rgba(10, 18, 22, 0.42) !important;
}

.dark-mode .topic-priority,
.dark-mode .update-chip.fresh {
  background: rgba(212, 180, 117, 0.14) !important;
}

.dark-mode .image-gradient {
  background:
    linear-gradient(90deg, rgba(17, 27, 32, 0.94), rgba(17, 27, 32, 0.62) 58%, rgba(17, 27, 32, 0.18)),
    linear-gradient(180deg, rgba(132, 184, 196, 0.06), rgba(132, 184, 196, 0.12));
}

.night-read-entry {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 16rpx;
  padding: 30rpx 32rpx;
  margin-bottom: 48rpx;
  border: 1rpx solid rgba(212, 180, 117, 0.24);
  border-radius: 28rpx;
  overflow: hidden;
  background: linear-gradient(135deg, #163038 0%, #1D3E47 56%, #24373D 100%);
  box-shadow: 0 18rpx 42rpx rgba(22, 48, 56, 0.16);
}

.night-read-glow {
  position: absolute;
  top: -80rpx;
  right: -60rpx;
  width: 280rpx;
  height: 280rpx;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(212, 180, 117, 0.22) 0%, rgba(212, 180, 117, 0) 72%);
  pointer-events: none;
}

.night-read-head,
.night-read-brand,
.night-read-foot,
.night-read-action {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
}

.night-read-head,
.night-read-foot {
  justify-content: space-between;
  gap: 16rpx;
}

.night-read-brand {
  gap: 14rpx;
}

.night-read-badge {
  padding: 6rpx 16rpx;
  border-radius: 999rpx;
  background: rgba(212, 180, 117, 0.18);
  color: #EBD5A7;
  font-size: 22rpx;
  font-weight: 600;
  letter-spacing: 1rpx;
}

.night-read-date {
  color: rgba(235, 242, 244, 0.72);
  font-size: 23rpx;
  font-variant-numeric: tabular-nums;
}

.night-read-audio-pill {
  padding: 6rpx 16rpx;
  border-radius: 999rpx;
  background: rgba(255, 255, 255, 0.1);
  color: #D9ECEF;
  font-size: 22rpx;
  font-variant-numeric: tabular-nums;
}

.night-read-title {
  position: relative;
  z-index: 1;
  color: #F7F5EF;
  font-size: 36rpx;
  line-height: 1.38;
  font-weight: 600;
}

.night-read-summary {
  position: relative;
  z-index: 1;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  color: rgba(236, 242, 244, 0.78);
  font-size: 26rpx;
  line-height: 1.58;
}

.night-read-foot {
  margin-top: 6rpx;
  padding-top: 18rpx;
  border-top: 1rpx solid rgba(255, 255, 255, 0.1);
}

.night-read-source {
  color: rgba(235, 213, 167, 0.84);
  font-size: 23rpx;
}

.night-read-action {
  gap: 8rpx;
  padding: 8rpx 20rpx;
  border-radius: 999rpx;
  border: 1rpx solid rgba(235, 213, 167, 0.28);
  background: rgba(235, 213, 167, 0.14);
}

.night-read-cta {
  color: #F7F5EF;
  font-size: 24rpx;
  font-weight: 600;
}

.night-read-arrow {
  width: 22rpx;
  height: 22rpx;
  filter: brightness(0) invert(0.95);
}

.dark-mode .night-read-entry {
  border-color: rgba(212, 180, 117, 0.22) !important;
  background: linear-gradient(135deg, #16262C 0%, #1B3138 56%, #202C32 100%) !important;
  box-shadow: 0 20rpx 46rpx rgba(8, 14, 18, 0.36) !important;
}
</style>
