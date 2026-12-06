<template>
  <view :class="['page with-tabbar today-page', darkMode ? 'dark-mode' : '', `font-${fontSize}`]">
    <view class="hero">
      <image class="hero-ambient-bg" src="/static/illustrations/app-today-bg.webp" mode="aspectFill" />
      <view class="topbar">
        <view class="brand-lockup">
          <image class="brand-mark" src="/static/brand-icon.png" mode="aspectFit" />
          <view>
            <text class="brand-title">见闻</text>
            <text class="date-text">{{ todayText }}</text>
          </view>
        </view>
        <view class="today-pill">
          <text class="today-pill-dot"></text>
          <text class="today-pill-text">今日刊印</text>
        </view>
      </view>

      <!-- 离线提示压成一行，不弹窗、不占阅读主流程。 -->
      <view v-if="offlineNotice" class="offline-banner" role="status" aria-live="polite">
        <text class="offline-dot"></text>
        <text class="offline-text">{{ offlineNotice }}</text>
        <text class="offline-retry" @click="loadContent()">重试</text>
      </view>

      <view class="hero-copy-block">
        <text class="hero-kicker">今日简报</text>
        <text class="hero-title">今天和你有关的几件事</text>
        <text class="hero-copy">用几分钟，看懂今天值得知道的公共变化。</text>
      </view>

      <view class="hero-stats">
        <view class="stat-chip primary">
          <text class="stat-value">{{ articles.length }}</text>
          <text class="stat-label">今日事项</text>
        </view>
        <view class="stat-chip">
          <text class="stat-value">{{ readCount }}</text>
          <text class="stat-label">已经读懂</text>
        </view>
        <view class="stat-chip">
          <text class="stat-value">{{ progressPercent }}%</text>
          <text class="stat-label">理解进度</text>
        </view>
      </view>

      <view v-if="majorEvent" class="major-event card" @click="openMajorEvent">
        <image class="major-event-image" :src="majorEventImage" mode="aspectFill" />
        <view class="major-event-body">
          <view class="major-event-eyebrow">
            <text>大事报道</text>
            <text :class="['major-event-badge', majorEvent.status === '已闭幕' ? 'is-closed' : '']">{{ majorEvent.status || '进行中' }}</text>
          </view>
          <text class="major-event-title">{{ majorEvent.event_name || majorEvent.title }}</text>
          <text class="major-event-summary">{{ majorEvent.summary }}</text>
          <text class="major-event-meta">{{ majorEventDates }} · {{ majorEvent.source_name }}</text>
        </view>
      </view>
      <swiper
        v-if="bannerItems.length"
        class="banner-swiper"
        indicator-dots
        indicator-color="rgba(255, 255, 255, 0.36)"
        indicator-active-color="#D4AF6A"
        circular
        autoplay
        interval="4200"
        duration="420"
      >
        <swiper-item v-for="item in bannerItems" :key="item.id">
          <view class="banner-card" @click="openBanner(item)">
            <image class="banner-image" :src="item.image" mode="aspectFill" lazy-load />
            <view class="banner-overlay"></view>
            <view class="banner-content">
              <view class="banner-meta">
                <text class="banner-badge">重点简报</text>
                <image class="banner-arrow" src="/static/icons/icon-arrow-right.png" mode="aspectFit" />
              </view>
              <text class="banner-title">{{ item.title }}</text>
              <text class="banner-desc">{{ item.desc }}</text>
            </view>
          </view>
        </swiper-item>
      </swiper>
    </view>

    <view class="briefing-panel">
      <view v-if="dailyQuote" class="quote-card card">
        <view class="quote-accent"></view>
        <image class="quote-seal-3d" src="/static/3d/today-quote-seal.webp" mode="aspectFit" />
        <text class="quote-mark">“</text>
        <view class="quote-head">
          <view class="quote-head-meta">
            <text class="quote-label">今日金句</text>
            <text class="quote-source">{{ quoteSource }}</text>
          </view>
          <view class="quote-tags">
            <text class="quote-type">{{ quoteTypeLabel }}</text>
            <text class="quote-theme">{{ dailyQuote.theme }}</text>
          </view>
        </view>
        <text class="quote-text">{{ dailyQuote.text }}</text>
        <view class="quote-explain">
          <text class="quote-subtitle">白话解释</text>
          <text class="quote-body">{{ dailyQuote.plainExplanation }}</text>
        </view>
        <view class="quote-explain">
          <text class="quote-subtitle">今日关联</text>
          <text class="quote-body">{{ dailyQuote.todayConnection }}</text>
        </view>
      </view>

      <view class="progress-card card">
        <view class="progress-orb" :style="progressOrbStyle">
          <image class="progress-icon" src="/static/icons/func-topic.png" mode="aspectFit" />
          <text class="progress-number">{{ progressPercent }}%</text>
        </view>
        <view class="progress-content">
          <view class="progress-title-row">
            <text class="progress-title">今日理解清单</text>
            <image class="progress-state-icon" src="/static/icons/func-history.png" mode="aspectFit" />
          </view>
          <text class="progress-desc">{{ progressDesc }}</text>
          <view class="progress-track">
            <view class="progress-fill" :style="progressFillStyle"></view>
          </view>
          <view class="progress-dots">
            <text v-for="item in articles" :key="item.id" :class="['progress-dot', item.viewed ? 'done' : '']"></text>
          </view>
        </view>
      </view>
    </view>

    <TodayAudioPlayer ref="todayAudio" class="today-audio-slot" :dark-mode="darkMode" @listened="onAudioListened" />

    <view class="article-list">
      <view class="article-section-head">
        <text class="section-eyebrow">今日必读</text>
        <text class="section-heading">今日要闻导读</text>
      </view>

      <StateView
        v-if="loadState !== 'ready' || !articles.length"
        :state="loadState === 'ready' ? 'empty' : loadState"
        :message="stateMessage"
        :dark-mode="darkMode"
        @retry="loadContent()"
      />

      <view
        v-for="(item, index) in articles"
        :key="item.id"
        :class="['article-card card', index === 0 ? 'is-lead' : '']"
        @click="openArticle(item.id)"
      >
        <view class="article-media">
          <image class="article-image" :src="item.image" mode="aspectFill" lazy-load />
          <view class="article-image-overlay"></view>
          <view class="article-rank">
            <text>{{ articleRank(index) }}</text>
          </view>
          <view class="article-topic">
            <text>{{ item.topic }}</text>
          </view>
        </view>
        <view class="card-head">
          <view class="card-head-tags">
            <text class="tag">和我有关</text>
            <text v-if="index === 0" class="lead-badge">头版导读</text>
          </view>
          <text :class="['read-state', item.viewed ? 'viewed' : '']">{{ item.viewed ? '已读' : '未读' }}</text>
        </view>
        <text class="article-title">{{ item.title }}</text>
        <view class="relation-row">
          <text class="relation-label">关联</text>
          <text class="relation-text">{{ item.relation }}</text>
        </view>
        <view class="card-foot">
          <text class="source-line">{{ item.sources }}</text>
          <view class="read-time-wrap">
            <text class="read-time">{{ item.readTime }}</text>
            <image class="foot-arrow" src="/static/icons/icon-arrow-right.png" mode="aspectFit" />
          </view>
        </view>
        <view v-if="item.updateLabel" class="article-update-row"><text class="article-update-date">{{ item.updateLabel }}</text></view>
      </view>
    </view>

    <view class="today-end">
      <text class="subtle">今天就这些，明天再来。</text>
      <button class="ghost-button" @click="goDiscover">去发现看看更多</button>
    </view>
  </view>
</template>

<script>
import { buildFileUrl, getDailyQuote, getMajorEvents, getRemoteTodayChecklist, getTodayContent, saveRemoteHistory } from '@/utils/api.js'
import { formatDateTime, formatToday } from '@/utils/date.js'
import { FALLBACK_MAX_AGE_DAYS, dateKey, getOfflineCache } from '@/utils/offline.js'
import { applyTabBarTheme } from '@/utils/theme.js'
import { addArticleHistory, getReadArticleIds, markArticleRead } from '@/utils/user-data.js'
import StateView from '@/components/StateView.vue'
import TodayAudioPlayer from '@/components/TodayAudioPlayer.vue'

// 60 秒内回到页面不重拉，避免 tab 切换反复打接口。
const RELOAD_INTERVAL_MS = 60000

export default {
  components: { StateView, TodayAudioPlayer },
  data() {
    return {
      majorEvent: null,
      todayText: '',
      darkMode: false,
      fontSize: 'standard',
      articles: [],
      banners: [],
      dailyQuote: null,
      loadState: 'loading',
      loadError: '',
      lastLoadedAt: 0,
      loadVersion: 0,
      streakDays: 0,
      // 非空表示当前列表来自离线缓存：{ date, savedAt }。
      offlineInfo: null
    }
  },
  computed: {
    stateMessage() {
      if (this.loadState === 'loading') return '正在整理今天值得知道的事'
      if (this.loadState === 'error') return this.loadError || '今日内容暂时加载失败，请稍后重试'
      return '今天还没有新内容，晚点再来看看'
    },
    offlineNotice() {
      const info = this.offlineInfo
      if (!info) return ''
      const savedAt = info.savedAt ? formatDateTime(info.savedAt) : ''
      return savedAt ? `离线内容 · 缓存于 ${savedAt}` : '离线内容 · 正在显示上次缓存的清单'
    },
    majorEventImage() {
      return buildFileUrl((this.majorEvent && this.majorEvent.image) || '/static/images/topic-default.jpg')
    },
    majorEventDates() {
      const item = this.majorEvent || {}
      if (item.start_date && item.end_date && item.start_date !== item.end_date) {
        return `${item.start_date} 至 ${item.end_date}`
      }
      return item.start_date || item.end_date || ''
    },
    readCount() { return this.articles.filter(item => item.viewed).length },
    isComplete() { return this.articles.length > 0 && this.readCount === this.articles.length },
    progressPercent() {
      if (!this.articles.length) return 0
      return Math.round((this.readCount / this.articles.length) * 100)
    },
    progressOrbStyle() {
      const degrees = Math.round((this.progressPercent / 100) * 360)
      const center = this.darkMode ? '#162228' : '#FCFDFB'
      const accent = this.darkMode ? '#84B8C4' : '#1F5F62'
      const track = this.darkMode ? 'rgba(132,184,196,0.16)' : 'rgba(31,95,98,0.12)'
      return {
        background: `radial-gradient(circle at 50% 50%, ${center} 0, ${center} 44rpx, transparent 46rpx), conic-gradient(#B89352 0deg, ${accent} ${degrees}deg, ${track} ${degrees}deg)`
      }
    },
    progressFillStyle() {
      return { width: `${this.progressPercent}%` }
    },
    progressDesc() {
      const streak = this.streakDays > 0 ? ` · 连续 ${this.streakDays} 天` : ''
      if (this.isComplete) return `今日清单已完成${streak}`
      return `今日 ${this.articles.length} 件事 · 已读 ${this.readCount} 件${streak}`
    },
    bannerItems() { return this.banners },
    quoteSource() {
      if (!this.dailyQuote) return ''
      return this.dailyQuote.sourceAuthor
        ? `${this.dailyQuote.sourceTitle} / ${this.dailyQuote.sourceAuthor}`
        : this.dailyQuote.sourceTitle
    },
    quoteTypeLabel() {
      const labels = {
        classical: '四书五经',
        ancient: '古代名言',
        red: '红色文献',
        manifesto: '共产党宣言'
      }
      return labels[this.dailyQuote?.sourceType] || '有出处'
    }
  },
  onShow() {
    const player = this.$refs.todayAudio
    if (player && typeof player.enforceSilence === 'function') player.enforceSilence()
    if (player && typeof player.syncFromAudio === 'function') player.syncFromAudio()
    // 朗读是异步生成的：回到前台时如果还没拿到清单，补一次（组件内 60 秒节流）。
    if (player && typeof player.reloadManifest === 'function') player.reloadManifest()
    this.todayText = formatToday()
    this.darkMode = !!uni.getStorageSync('jianwen_dark_mode')
    this.fontSize = uni.getStorageSync('jianwen_font_size') || 'standard'
    // 60s 内刚成功加载过就不重拉；失败或过期才重新请求。
    const fresh = this.loadState === 'ready' && Date.now() - this.lastLoadedAt < RELOAD_INTERVAL_MS
    if (!fresh) this.loadContent()
    applyTabBarTheme(this.darkMode)
  },
  onPullDownRefresh() {
    // 用户主动下拉：文章和朗读清单一起重拉，避免文章更新了朗读还停在「生成中」。
    const player = this.$refs.todayAudio
    if (player && typeof player.reloadManifest === 'function') player.reloadManifest({ force: true })
    this.loadContent().finally(() => uni.stopPullDownRefresh())
  },
  // 页面隐藏/卸载时朗读必须停掉：子组件里的 onHide/onUnload 不会被 uni 调用到。
  onHide() {
    // #ifdef APP-PLUS
    // 切后台/锁屏继续播放，由后台音频管理器接管；页面卸载时才停。
    // #endif
    // #ifndef APP-PLUS
    const player = this.$refs.todayAudio
    if (player && typeof player.stopAudio === 'function') player.stopAudio()
    // #endif
  },
  onUnload() {
    const player = this.$refs.todayAudio
    if (player && typeof player.stopAudio === 'function') player.stopAudio()
  },
  methods: {
    // 听完今日朗读的一篇 = 读完：与打开详情页同样记已读、写本地/远端阅读历史。
    onAudioListened({ articleId }) {
      const article = this.articles.find(item => String(item.articleId || item.id) === String(articleId))
      if (!article || article.viewed) return
      markArticleRead(article.id)
      if (String(article.articleId) !== String(article.id)) markArticleRead(article.articleId)
      addArticleHistory(article.id, article)
      if (uni.getStorageSync('jianwen_auth_token')) saveRemoteHistory(article.articleId || article.id, article).catch(() => {})
      article.viewed = true
    },
    // 大事报道：失败就不显示，不影响今日内容。
    loadMajorEvent() {
      getMajorEvents()
        .then(items => { this.majorEvent = items[0] || null })
        .catch(() => { this.majorEvent = null })
    },
    // 打开官方原文：H5 新窗口；App 内用系统浏览器。
    openMajorEvent() {
      const url = this.majorEvent && this.majorEvent.source_url
      if (!url || !/^https:\/\//.test(url)) return
      // #ifdef H5
      window.open(url, '_blank', 'noopener')
      // #endif
      // #ifdef APP-PLUS
      plus.runtime.openURL(url)
      // #endif
      // #ifdef MP
      uni.setClipboardData({ data: url })
      uni.showToast({ title: '原文链接已复制', icon: 'none' })
      // #endif
    },
    async loadContent() {
      const version = ++this.loadVersion
      // 已有内容时刷新不退回 loading 占位，避免列表整块闪一下。
      const hasContent = this.articles.length > 0
      // 已知断网就别等接口超时：直接读当天缓存。
      const cache = getOfflineCache()
      let network = ''
      if (!hasContent && cache.supported()) {
        network = await cache.networkType()
        if (version !== this.loadVersion) return
      }
      this.loadMajorEvent()
      if (!hasContent) {
        this.loadState = 'loading'
        this.loadError = ''
      }
      this.loadDailyQuote()
      if (!hasContent && network === 'none') {
        const restored = await this.restoreOfflineContent()
        if (version !== this.loadVersion) return
        if (restored) return
        this.loadState = 'error'
        this.loadError = '当前没有网络，也没有可用的离线缓存'
        return
      }
      const fallback = async () => {
        const data = await getTodayContent()
        const readIds = getReadArticleIds()
        return {
          articles: (data.articles || []).map(item => Object.assign({}, item, { viewed: readIds.includes(item.id) })),
          banners: data.banners || []
        }
      }
      try {
        let result
        if (uni.getStorageSync('jianwen_auth_token')) {
          try {
            result = await getRemoteTodayChecklist()
          } catch (error) {
            result = await fallback()
          }
        } else {
          result = await fallback()
        }
        if (version !== this.loadVersion) return
        // 本地已读但服务端没记录（当时断网/后端维护）：补一次历史，避免任务统计丢篇。
        const readIds = getReadArticleIds()
        const loggedIn = Boolean(uni.getStorageSync('jianwen_auth_token'))
        this.streakDays = Number(result.streak_days || 0)
        this.articles = (result.articles || []).map(item => {
          const localRead = readIds.includes(item.id)
          if (!item.viewed && localRead && loggedIn) saveRemoteHistory(item.articleId || item.id, item).catch(() => {})
          return Object.assign({}, item, { viewed: Boolean(item.viewed || localRead) })
        })
        this.banners = result.banners || []
        this.loadState = 'ready'
        this.lastLoadedAt = Date.now()
        this.offlineInfo = null
        // 在线成功是唯一的缓存时机：拿到的是服务端当天最终的 5 篇清单。
        this.cacheTodayContentOffline()
      } catch (error) {
        if (version !== this.loadVersion) return
        // 接口失败/离线：先用当日缓存把 5 篇顶上，缓存也没有才落到错误页。
        if (!hasContent) {
          const restored = await this.restoreOfflineContent()
          if (version !== this.loadVersion) return
          if (restored) return
        }
        // 已有内容时刷新失败保留旧列表，只提示。
        if (hasContent) {
          uni.showToast({ title: error.message || '刷新失败，稍后再试', icon: 'none' })
          return
        }
        this.loadState = 'error'
        this.loadError = error.message || '今日内容加载失败，请稍后重试'
      }
    },
    // 后台把在线清单落到 _doc/jianwen/offline/<date>/today.json；失败不打扰阅读。
    cacheTodayContentOffline() {
      if (!this.articles.length) return
      const cache = getOfflineCache()
      if (!cache.supported()) return
      cache.saveChecklist({
        date: dateKey(),
        articles: this.articles,
        banners: this.banners
      }).catch(() => {})
    },
    // 离线回退：读“今天或之前最近一天”的缓存清单，跨零点也能读到内容。
    async restoreOfflineContent() {
      const cache = getOfflineCache()
      if (!cache.supported()) return false
      const result = await cache
        .readLatestChecklist({ today: dateKey(), maxAgeDays: FALLBACK_MAX_AGE_DAYS })
        .catch(() => null)
      if (!result || !result.checklist || !result.checklist.articles.length) return false
      const readIds = getReadArticleIds()
      this.articles = result.checklist.articles.map(item =>
        Object.assign({}, item, { viewed: Boolean(item.viewed || readIds.includes(item.id)) })
      )
      // 横幅大图没有单独缓存，离线时先不渲染，避免整块空白。
      this.banners = []
      this.loadState = 'ready'
      this.loadError = ''
      // 0 表示离线结果不参与 60s 节流，下次 onShow 仍会尝试联网刷新。
      this.lastLoadedAt = 0
      this.offlineInfo = {
        date: result.checklist.date || result.date,
        savedAt: result.checklist.savedAt || 0
      }
      return true
    },
    async loadDailyQuote() {
      try {
        this.dailyQuote = await getDailyQuote()
      } catch (error) {
        this.dailyQuote = null
      }
    },
    openArticle(id) {
      uni.navigateTo({ url: `/pages/article/detail?id=${id}` })
    },
    openBanner(item) {
      if (item.type === 'article') this.openArticle(item.articleId)
    },
    articleRank(index) {
      return String(index + 1).padStart(2, '0')
    },
    goDiscover() {
      uni.switchTab({ url: '/pages/discover/discover' })
    }
  }
}
</script>

<style scoped>
.today-page {
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(ellipse 90% 340rpx at 50% 0%, rgba(198, 166, 110, 0.03) 0%, rgba(198, 166, 110, 0) 100%),
    #F2F3EE;
}

.hero,
.briefing-panel,
.article-list,
.today-end,
.brand-lockup,
.hero-copy-block {
  display: flex;
  flex-direction: column;
}

.hero {
  position: relative;
  gap: 32rpx;
  padding: 30rpx 30rpx 34rpx;
  margin: -18rpx -14rpx 44rpx;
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
  opacity: 0.48;
  pointer-events: none;
}

.topbar {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24rpx;
  min-height: 0;
  padding: 0 0 24rpx;
  margin: 0;
  border: 0;
  border-bottom: 1rpx solid rgba(24, 42, 44, 0.07);
  border-radius: 0;
  overflow: visible;
  background: transparent;
  box-shadow: none;
}

.topbar::after {
  display: none;
}

.brand-lockup {
  flex-direction: row;
  align-items: center;
  gap: 18rpx;
  min-width: 0;
}

.brand-mark {
  flex: 0 0 auto;
  width: 56rpx;
  height: 56rpx;
  padding: 10rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 16rpx;
  background: #FCFDFB;
  box-shadow: 0 8rpx 20rpx rgba(24, 42, 44, 0.05);
}

.brand-title {
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 44rpx;
  line-height: 1.12;
  font-weight: 700;
}

.date-text {
  display: block;
  margin-top: 6rpx;
  color: #5F7072;
  font-size: 23rpx;
  line-height: 1.35;
  font-variant-numeric: tabular-nums;
}

.today-pill {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 10rpx;
  min-height: 50rpx;
  padding: 0 18rpx;
  border: 1rpx solid rgba(184, 147, 82, 0.28);
  border-radius: 999rpx;
  background: #FCFDFB;
  box-shadow: 0 6rpx 16rpx rgba(24, 42, 44, 0.04);
}

.today-pill-dot {
  width: 10rpx;
  height: 10rpx;
  border-radius: 999rpx;
  background: #B89352;
}

.today-pill-text {
  color: #826227;
  font-size: 22rpx;
  line-height: 1.3;
  font-weight: 600;
}

/* 离线提示：靠 1~3% 明度差分层，不用黑框；一行文字，不打断阅读。 */
.offline-banner {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 14rpx;
  padding: 16rpx 22rpx;
  border-radius: 18rpx;
  background: rgba(184, 147, 82, 0.1);
}

.offline-dot {
  flex: 0 0 auto;
  width: 12rpx;
  height: 12rpx;
  border-radius: 999rpx;
  background: #B89352;
}

.offline-text {
  flex: 1;
  min-width: 0;
  color: #7D5E24;
  font-size: 23rpx;
  line-height: 1.4;
  font-variant-numeric: tabular-nums;
}

.offline-retry {
  flex: 0 0 auto;
  padding: 6rpx 10rpx;
  color: #1F5F62;
  font-size: 23rpx;
  font-weight: 600;
  line-height: 1.2;
}

.hero-copy-block {
  position: relative;
  z-index: 1;
  gap: 14rpx;
}

.hero-kicker {
  color: #8E6D2F;
  font-size: 22rpx;
  line-height: 1.25;
  font-weight: 600;
  letter-spacing: 3rpx;
}

.hero-title {
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 54rpx;
  line-height: 1.16;
  font-weight: 700;
}

.hero-copy {
  max-width: 560rpx;
  color: #526466;
  font-size: 27rpx;
  line-height: 1.62;
}

.hero-stats {
  position: relative;
  z-index: 1;
  display: flex;
  gap: 16rpx;
  width: 100%;
}

.stat-chip {
  display: flex;
  flex: 1;
  min-width: 0;
  flex-direction: column;
  gap: 8rpx;
  padding: 20rpx 18rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 20rpx;
  background: #FCFDFB;
  box-shadow: 0 8rpx 22rpx rgba(24, 42, 44, 0.04);
}

.stat-chip.primary {
  border-color: rgba(22, 68, 70, 0.2);
  background: linear-gradient(135deg, #246467, #164446);
}

.stat-value {
  color: #162628;
  font-size: 32rpx;
  line-height: 1;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.stat-label {
  color: #5F7072;
  font-size: 21rpx;
  line-height: 1.25;
  font-weight: 500;
}

.stat-chip.primary .stat-value,
.stat-chip.primary .stat-label {
  color: #FCFDFB;
}

.banner-swiper {
  position: relative;
  z-index: 1;
  height: 360rpx;
}

.banner-card {
  position: relative;
  height: 360rpx;
  padding: 34rpx;
  border: 1rpx solid rgba(255, 255, 255, 0.48);
  border-radius: 24rpx;
  overflow: hidden;
  background: #DCE4DF;
  box-shadow: 0 16rpx 38rpx rgba(24, 42, 44, 0.1);
}

.banner-card:active,
.article-card:active,
.ghost-button:active {
  transform: scale(0.985);
  opacity: 0.92;
}

.banner-image,
.banner-overlay {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  width: 100%;
  height: 100%;
}

.banner-overlay {
  background:
    linear-gradient(180deg, rgba(16, 28, 30, 0.08), rgba(16, 28, 30, 0.68)),
    linear-gradient(90deg, rgba(20, 48, 50, 0.78), rgba(20, 48, 50, 0.12));
}

.banner-content {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  height: 100%;
}

.banner-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: auto;
}

.banner-badge {
  padding: 8rpx 16rpx;
  border: 1rpx solid rgba(255, 255, 255, 0.36);
  border-radius: 999rpx;
  background: rgba(255, 255, 255, 0.18);
  color: #FFFFFF;
  font-size: 21rpx;
  line-height: 1.25;
  font-weight: 600;
}

.banner-arrow {
  width: 34rpx;
  height: 34rpx;
  padding: 10rpx;
  border-radius: 999rpx;
  background: rgba(255, 255, 255, 0.84);
}

.banner-title {
  color: #FFFFFF;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 36rpx;
  line-height: 1.28;
  font-weight: 700;
}

.banner-desc {
  margin-top: 14rpx;
  color: rgba(255, 255, 255, 0.86);
  font-size: 24rpx;
  line-height: 1.45;
}

.briefing-panel {
  gap: 28rpx;
  margin-bottom: 52rpx;
}

.quote-card,
.progress-card,
.article-card {
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 26rpx;
  background: #F7F8F4;
  box-shadow: 0 16rpx 40rpx rgba(24, 42, 44, 0.05);
}

.quote-card {
  position: relative;
  padding: 40rpx 38rpx 38rpx;
  overflow: hidden;
  background: #FCFDFB;
}

.quote-accent {
  position: absolute;
  top: 0;
  left: 0;
  width: 8rpx;
  height: 100%;
  background: linear-gradient(180deg, #B89352, #1F5F62);
}

.quote-seal-3d {
  position: absolute;
  top: 24rpx;
  right: 26rpx;
  z-index: 2;
  width: 92rpx;
  height: 92rpx;
  pointer-events: none;
}

.quote-mark {
  position: absolute;
  top: -12rpx;
  right: 120rpx;
  color: rgba(184, 147, 82, 0.12);
  font-family: Georgia, serif;
  font-size: 140rpx;
  line-height: 1;
  font-weight: 700;
  pointer-events: none;
}

.quote-head {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18rpx;
  min-height: 88rpx;
  padding-right: 108rpx;
  margin-bottom: 24rpx;
}

.quote-head-meta {
  flex: 1;
  min-width: 0;
}

.quote-label {
  display: block;
  color: #1F5F62;
  font-size: 24rpx;
  line-height: 1.35;
  font-weight: 600;
}

.quote-source {
  display: block;
  max-width: 340rpx;
  margin-top: 8rpx;
  color: #6B7C7E;
  font-size: 22rpx;
  line-height: 1.45;
}

.quote-tags {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8rpx;
  max-width: 220rpx;
}

.quote-type,
.quote-theme {
  padding: 6rpx 14rpx;
  border-radius: 999rpx;
  background: rgba(31, 95, 98, 0.08);
  color: #1F5F62;
  font-size: 21rpx;
  line-height: 1.3;
  font-weight: 600;
}

.quote-theme {
  background: rgba(184, 147, 82, 0.14);
  color: #826227;
}

.quote-text {
  position: relative;
  z-index: 1;
  display: block;
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 38rpx;
  line-height: 1.56;
  font-weight: 700;
}

.quote-explain {
  position: relative;
  z-index: 1;
  margin-top: 28rpx;
  padding-top: 24rpx;
  border-top: 1rpx solid rgba(24, 42, 44, 0.07);
}

.quote-subtitle {
  display: block;
  margin-bottom: 10rpx;
  color: #1A4E50;
  font-size: 23rpx;
  line-height: 1.35;
  font-weight: 600;
}

.quote-body {
  display: block;
  color: #4D5E60;
  font-size: 26rpx;
  line-height: 1.68;
}

.progress-card {
  display: flex;
  align-items: center;
  gap: 26rpx;
  padding: 32rpx;
  background: #F7F8F4;
}

.progress-orb {
  position: relative;
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 128rpx;
  height: 128rpx;
  border-radius: 999rpx;
  background-color: #E7ECE8;
  background:
    radial-gradient(circle at 50% 50%, #FCFDFB 0, #FCFDFB 44rpx, transparent 46rpx),
    conic-gradient(#B89352 0deg, #1F5F62 240deg, rgba(31, 95, 98, 0.12) 240deg);
  box-shadow: 0 12rpx 28rpx rgba(24, 42, 44, 0.09);
}

.progress-icon {
  position: absolute;
  top: 24rpx;
  width: 30rpx;
  height: 30rpx;
  opacity: 0.72;
}

.progress-number {
  margin-top: 28rpx;
  color: #164446;
  font-size: 28rpx;
  line-height: 1;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.progress-content {
  display: flex;
  flex: 1;
  min-width: 0;
  flex-direction: column;
  gap: 14rpx;
}

.progress-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18rpx;
  width: 100%;
}

.progress-title {
  color: #162628;
  font-size: 29rpx;
  line-height: 1.25;
  font-weight: 700;
}

.progress-state-icon {
  width: 34rpx;
  height: 34rpx;
  opacity: 0.72;
}

.progress-desc {
  color: #5F7072;
  font-size: 24rpx;
  line-height: 1.4;
  font-variant-numeric: tabular-nums;
}

.progress-track {
  position: relative;
  width: 100%;
  height: 12rpx;
  border-radius: 999rpx;
  overflow: hidden;
  background: rgba(31, 95, 98, 0.1);
}

.progress-fill {
  height: 100%;
  min-width: 10rpx;
  border-radius: 999rpx;
  background: linear-gradient(90deg, #B89352, #1F5F62);
}

.progress-dots {
  display: flex;
  align-items: center;
  flex-direction: row;
  flex-wrap: nowrap;
  gap: 12rpx;
  height: 24rpx;
}

.progress-dot {
  width: 14rpx;
  height: 14rpx;
  border-radius: 999rpx;
  background: rgba(31, 95, 98, 0.16);
}

.progress-dot.done {
  width: 32rpx;
  background: #1F5F62;
}

.article-list {
  gap: 30rpx;
}

.today-audio-slot {
  display: block;
  margin-bottom: 48rpx;
}

.article-section-head {
  display: flex;
  flex-direction: column;
  gap: 8rpx;
  margin-bottom: 4rpx;
}

.section-eyebrow {
  color: #8E6D2F;
  font-size: 22rpx;
  line-height: 1.25;
  font-weight: 600;
  letter-spacing: 3rpx;
}

.section-heading {
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 36rpx;
  line-height: 1.3;
  font-weight: 700;
}

.article-card {
  padding: 0 0 32rpx;
  overflow: hidden;
  background: #F7F8F4;
}

.article-card.is-lead {
  border-color: rgba(31, 95, 98, 0.12) !important;
  background: #FCFDFB !important;
  box-shadow: 0 22rpx 52rpx rgba(24, 42, 44, 0.1) !important;
}

.article-media {
  position: relative;
  height: 276rpx;
  overflow: hidden;
  background: #DCE4DF;
}

.article-card.is-lead .article-media {
  height: auto;
  aspect-ratio: 16 / 10;
  min-height: 380rpx;
}

.article-image,
.article-image-overlay {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  width: 100%;
  height: 100%;
}

.article-image-overlay {
  background:
    linear-gradient(180deg, rgba(16, 28, 30, 0.04), rgba(16, 28, 30, 0.56)),
    linear-gradient(90deg, rgba(16, 28, 30, 0.36), rgba(16, 28, 30, 0.04));
}

.article-rank {
  position: absolute;
  left: 28rpx;
  bottom: 22rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 80rpx;
  height: 66rpx;
  border: 1rpx solid rgba(255, 255, 255, 0.48);
  border-radius: 16rpx;
  background: rgba(24, 42, 44, 0.36);
}

.article-card.is-lead .article-rank {
  border-color: rgba(232, 206, 152, 0.58);
  background: rgba(22, 68, 70, 0.72);
}

.article-rank text {
  color: #FFFFFF;
  font-size: 30rpx;
  line-height: 1;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.article-topic {
  position: absolute;
  top: 22rpx;
  right: 22rpx;
  padding: 8rpx 16rpx;
  border: 1rpx solid rgba(255, 255, 255, 0.42);
  border-radius: 999rpx;
  background: rgba(24, 42, 44, 0.36);
}

.article-topic text {
  color: #FFFFFF;
  font-size: 22rpx;
  line-height: 1.25;
  font-weight: 600;
}

.card-head,
.card-head-tags,
.card-foot,
.relation-row,
.read-time-wrap {
  display: flex;
  align-items: center;
}

.card-head {
  justify-content: space-between;
  gap: 20rpx;
  padding: 30rpx 34rpx 0;
}

.card-head-tags {
  gap: 12rpx;
  flex-wrap: wrap;
}

.tag {
  background: rgba(31, 95, 98, 0.09);
  color: #1F5F62;
}

.lead-badge {
  display: inline-flex;
  align-items: center;
  min-height: 40rpx;
  padding: 0 14rpx;
  border-radius: 999rpx;
  background: rgba(184, 147, 82, 0.14);
  color: #826227;
  font-size: 21rpx;
  font-weight: 600;
}

.read-state,
.read-time {
  color: #6E7E80;
  font-size: 23rpx;
  line-height: 1.35;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.read-state {
  padding: 6rpx 14rpx;
  border-radius: 999rpx;
  background: rgba(24, 42, 44, 0.06);
}

.read-state.viewed {
  color: #1F5F62;
  background: rgba(31, 95, 98, 0.1);
}

.article-title {
  display: block;
  padding: 0 34rpx;
  margin-top: 24rpx;
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 35rpx;
  line-height: 1.38;
  font-weight: 700;
}

.article-card.is-lead .article-title {
  font-size: 42rpx;
  line-height: 1.32;
}

.relation-row {
  gap: 18rpx;
  padding: 0 34rpx;
  margin-top: 24rpx;
}

.relation-label {
  flex: 0 0 auto;
  padding: 6rpx 14rpx;
  border-radius: 10rpx;
  background: rgba(184, 147, 82, 0.14);
  color: #826227;
  font-size: 22rpx;
  font-weight: 600;
}

.relation-text {
  flex: 1;
  min-width: 0;
  color: #4D5E60;
  font-size: 24rpx;
  line-height: 1.5;
}

.card-foot {
  justify-content: space-between;
  gap: 22rpx;
  padding: 24rpx 34rpx 0;
  margin-top: 26rpx;
  border-top: 1rpx solid rgba(24, 42, 44, 0.07);
}

.article-update-row {
  padding: 0 34rpx;
}

.source-line {
  flex: 1;
  min-width: 0;
  color: #6E7E80;
  font-size: 23rpx;
  line-height: 1.45;
}

.read-time-wrap {
  flex: 0 0 auto;
  gap: 8rpx;
}

.foot-arrow {
  width: 24rpx;
  height: 24rpx;
  opacity: 0.54;
}

.today-end {
  display: flex;
  flex-direction: column;
  gap: 26rpx;
  align-items: center;
  margin-top: 60rpx;
}

.ghost-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 82rpx;
  border-color: rgba(31, 95, 98, 0.18);
  border-radius: 999rpx;
  background: #FCFDFB;
  box-shadow: 0 10rpx 26rpx rgba(24, 42, 44, 0.05);
  line-height: 1;
}

.font-large .hero-title {
  font-size: 58rpx;
}

.font-large .quote-text {
  font-size: 42rpx;
}

.font-large .quote-body,
.font-large .relation-text {
  font-size: 30rpx;
}

.font-large .article-title {
  font-size: 39rpx;
}

.font-large .article-card.is-lead .article-title {
  font-size: 46rpx;
}

.font-small .hero-title {
  font-size: 48rpx;
}

.font-small .quote-text {
  font-size: 34rpx;
}

.font-small .quote-body,
.font-small .relation-text {
  font-size: 24rpx;
}

.font-small .article-title {
  font-size: 31rpx;
}

.font-small .article-card.is-lead .article-title {
  font-size: 37rpx;
}

.dark-mode.today-page {
  background:
    radial-gradient(ellipse 90% 320rpx at 50% 0%, rgba(132, 184, 196, 0.03) 0%, rgba(132, 184, 196, 0) 100%),
    #111B20 !important;
}

.dark-mode .hero {
  border-color: rgba(132, 184, 196, 0.1);
  background: #162228;
  box-shadow: 0 18rpx 44rpx rgba(10, 18, 22, 0.24);
}

.dark-mode .hero-ambient-bg {
  opacity: 0.08;
}

.dark-mode .topbar {
  border: 0 !important;
  border-bottom: 1rpx solid rgba(132, 184, 196, 0.1) !important;
  border-radius: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
}

.dark-mode .banner-arrow {
  background: rgba(226, 236, 238, 0.72);
}

.dark-mode .brand-title,
.dark-mode .hero-title,
.dark-mode .section-heading,
.dark-mode .quote-text,
.dark-mode .progress-title,
.dark-mode .article-title {
  color: #ECF2F4 !important;
  font-weight: 500 !important;
}

.dark-mode .date-text,
.dark-mode .hero-copy,
.dark-mode .quote-source,
.dark-mode .quote-body,
.dark-mode .progress-desc,
.dark-mode .relation-text,
.dark-mode .source-line,
.dark-mode .read-time {
  color: #A8B7BC !important;
  font-weight: 300;
}

.dark-mode .brand-mark,
.dark-mode .today-pill,
.dark-mode .stat-chip {
  border-color: rgba(132, 184, 196, 0.14) !important;
  background: #1C2A31 !important;
}

.dark-mode .progress-card,
.dark-mode .article-card {
  border-color: rgba(132, 184, 196, 0.1) !important;
  background: #162228 !important;
}

.dark-mode .quote-card,
.dark-mode .article-card.is-lead {
  border-color: rgba(132, 184, 196, 0.14) !important;
  background: #1C2A31 !important;
  box-shadow: 0 22rpx 52rpx rgba(10, 18, 22, 0.32) !important;
}

.dark-mode .ghost-button {
  border-color: rgba(132, 184, 196, 0.14) !important;
  background: #1C2A31 !important;
}

.dark-mode .stat-chip.primary {
  background: linear-gradient(135deg, #215759, #153A3C) !important;
}

.dark-mode .stat-value,
.dark-mode .progress-number,
.dark-mode .quote-label,
.dark-mode .quote-subtitle,
.dark-mode .section-eyebrow,
.dark-mode .quote-type {
  color: #84B8C4 !important;
  font-weight: 500;
}

.dark-mode .stat-label,
.dark-mode .read-state {
  color: #A8B7BC !important;
  font-weight: 400;
}

.dark-mode .quote-theme,
.dark-mode .relation-label,
.dark-mode .lead-badge,
.dark-mode .today-pill-text,
.dark-mode .hero-kicker {
  color: #D4B475 !important;
  font-weight: 500;
}

.dark-mode .quote-type,
.dark-mode .tag,
.dark-mode .read-state.viewed {
  background: rgba(132, 184, 196, 0.12) !important;
  color: #84B8C4 !important;
}

.dark-mode .quote-theme,
.dark-mode .relation-label,
.dark-mode .lead-badge {
  background: rgba(212, 180, 117, 0.14) !important;
}

.dark-mode .offline-banner {
  background: rgba(212, 180, 117, 0.12) !important;
  box-shadow: 0 8rpx 22rpx rgba(10, 18, 22, 0.18);
}

.dark-mode .offline-text {
  color: #D4B475 !important;
  font-weight: 300;
}

.dark-mode .offline-retry {
  color: #84B8C4 !important;
  font-weight: 500;
}

.dark-mode .quote-explain,
.dark-mode .card-foot {
  border-top-color: rgba(132, 184, 196, 0.1) !important;
}

.dark-mode .progress-track {
  background: rgba(132, 184, 196, 0.14) !important;
}

.dark-mode .progress-orb {
  background-color: #1C2A31;
  background:
    radial-gradient(circle at 50% 50%, #162228 0, #162228 44rpx, transparent 46rpx),
    conic-gradient(#D4B475 0deg, #84B8C4 240deg, rgba(132, 184, 196, 0.16) 240deg);
}

.dark-mode .progress-icon,
.dark-mode .progress-state-icon,
.dark-mode .foot-arrow {
  filter: brightness(0) invert(0.86);
}

.major-event {
  position: relative;
  z-index: 1;
  display: flex;
  gap: 24rpx;
  align-items: center;
  margin: 20rpx 0 4rpx;
  padding: 24rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 24rpx;
  background: #FCFDFB;
}
.major-event-image {
  flex: 0 0 200rpx;
  width: 200rpx;
  height: 150rpx;
  border-radius: 16rpx;
}
.major-event-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}
.major-event-eyebrow {
  display: flex;
  align-items: center;
  gap: 14rpx;
  color: #B5413A;
  font-size: 24rpx;
  letter-spacing: 2rpx;
}
.major-event-badge {
  padding: 2rpx 14rpx;
  border-radius: 999rpx;
  background: #B5413A;
  color: #FFFFFF;
  font-size: 22rpx;
  letter-spacing: 0;
}
.major-event-badge.is-closed {
  background: #6C7880;
}
.major-event-title {
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 32rpx;
  font-weight: 700;
  line-height: 1.4;
}
.major-event-summary {
  color: #4D5E60;
  font-size: 26rpx;
  line-height: 1.65;
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}
.major-event-meta {
  color: #6E7E80;
  font-size: 22rpx;
  font-variant-numeric: tabular-nums;
}
.dark-mode .major-event {
  border-color: rgba(132, 184, 196, 0.1);
  background: #1C2A31;
}
.dark-mode .major-event-summary {
  color: #A8B7BC;
  font-weight: 300;
}
.dark-mode .major-event-meta {
  color: #84969C;
}
.dark-mode .major-event-eyebrow {
  color: #E08A82;
}
.dark-mode .major-event-title {
  color: #ECF2F4;
  font-weight: 500;
}
</style>
