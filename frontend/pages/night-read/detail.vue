<template>
  <view :class="['page night-read-page', darkMode ? 'dark-mode' : '', `font-${fontSize}`]">
    <view class="detail-nav">
      <view class="back-button" role="button" aria-label="返回" @click.stop="goBack">
        <text class="back-symbol"></text>
      </view>
      <text class="nav-title">人民日报夜读</text>
    </view>

    <StateView
      v-if="loadState !== 'ready'"
      :state="loadState"
      :message="stateMessage"
      :dark-mode="darkMode"
      @retry="loadData()"
    />

    <template v-else-if="nightRead">
      <view class="night-hero">
        <view class="hero-meta-row">
          <text class="hero-tag">{{ nightRead.sourceName || '人民日报夜读' }}</text>
          <text v-if="nightRead.dateLabel" class="hero-date">{{ nightRead.dateLabel }}</text>
        </view>
        <text class="hero-title">{{ nightRead.title }}</text>
        <text v-if="nightRead.author" class="hero-author">{{ nightRead.author }}</text>
      </view>

      <view class="player-wrap">
        <NightReadAudioPlayer
          ref="audioPlayer"
          :title="nightRead.title"
          :audio-info="nightRead.audioInfo"
          :dark-mode="darkMode"
        />
      </view>

      <view class="transcript-card card">
        <view class="transcript-head">
          <text class="transcript-label">夜读文稿</text>
          <text v-if="nightRead.dateLabel" class="transcript-sub">昨日夜读 · {{ nightRead.dateLabel }}</text>
        </view>
        <view class="transcript-body">
          <text
            v-for="(paragraph, idx) in nightRead.paragraphs"
            :key="idx"
            class="transcript-paragraph"
            selectable
          >{{ paragraph }}</text>
        </view>
        <view class="transcript-foot">
          <text class="foot-note">来源：{{ nightRead.sourceName || '人民日报夜读' }}</text>
          <text v-if="nightRead.sourceMode === 'ai_digest'" class="foot-hint">未接入公众号 RSS 时由见闻自动整理精读</text>
        </view>
      </view>
    </template>
  </view>
</template>

<script>
import { getNightRead } from '@/utils/api.js'
import StateView from '@/components/StateView.vue'
import NightReadAudioPlayer from '@/components/NightReadAudioPlayer.vue'

export default {
  components: { StateView, NightReadAudioPlayer },
  data() {
    return {
      darkMode: false,
      fontSize: 'standard',
      nightRead: null,
      loadState: 'loading',
      loadError: ''
    }
  },
  computed: {
    stateMessage() {
      if (this.loadState === 'loading') return '正在加载昨日夜读'
      if (this.loadState === 'error') return this.loadError || '夜读暂时加载失败，请稍后重试'
      return '暂无夜读内容'
    }
  },
  onShow() {
    this.darkMode = !!uni.getStorageSync('jianwen_dark_mode')
    this.fontSize = uni.getStorageSync('jianwen_font_size') || 'standard'
    this.loadData()
  },
  onPullDownRefresh() {
    this.loadData(true).finally(() => uni.stopPullDownRefresh())
  },
  onUnload() {
    if (this.$refs.audioPlayer && typeof this.$refs.audioPlayer.destroyAudio === 'function') {
      this.$refs.audioPlayer.destroyAudio()
    }
  },
  methods: {
    async loadData(silent = false) {
      if (!silent && !this.nightRead) {
        this.loadState = 'loading'
        this.loadError = ''
      }
      try {
        const data = await getNightRead()
        this.nightRead = data
        this.loadState = data && data.title ? 'ready' : 'empty'
      } catch (error) {
        if (this.nightRead) {
          uni.showToast({ title: error.message || '刷新失败，稍后再试', icon: 'none' })
          return
        }
        this.loadState = 'error'
        this.loadError = error.message || '夜读加载失败，请稍后重试'
      }
    },
    goBack() {
      if (this.$refs.audioPlayer && typeof this.$refs.audioPlayer.stopPlayback === 'function') {
        this.$refs.audioPlayer.stopPlayback()
      }
      const pages = typeof getCurrentPages === 'function' ? getCurrentPages() : []
      if (pages.length > 1) {
        uni.navigateBack()
      } else {
        uni.switchTab({ url: '/pages/discover/discover' })
      }
    }
  }
}
</script>

<style scoped>
.night-read-page {
  min-height: 100vh;
  padding-bottom: calc(92rpx + env(safe-area-inset-bottom));
  background: #F2F3EE;
}

.detail-nav {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 56rpx;
  min-height: 56rpx;
  padding: 0 88rpx;
  margin-bottom: 32rpx;
  box-sizing: border-box;
}

.nav-title {
  display: block;
  width: 100%;
  color: #1A2B2F;
  font-size: 32rpx;
  line-height: 56rpx;
  font-weight: 600;
  letter-spacing: 1rpx;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.night-hero {
  display: flex;
  flex-direction: column;
  gap: 16rpx;
  padding: 34rpx 32rpx;
  margin-bottom: 28rpx;
  border-radius: 28rpx;
  background: linear-gradient(135deg, #163038 0%, #1D3E47 58%, #25383E 100%);
  box-shadow: 0 16rpx 38rpx rgba(22, 48, 56, 0.16);
}

.hero-meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
}

.hero-tag {
  padding: 6rpx 16rpx;
  border-radius: 999rpx;
  background: rgba(212, 180, 117, 0.18);
  color: #EBD5A7;
  font-size: 22rpx;
  font-weight: 600;
}

.hero-date {
  color: rgba(235, 242, 244, 0.78);
  font-size: 24rpx;
  font-variant-numeric: tabular-nums;
}

.hero-title {
  color: #F7F5EF;
  font-size: 42rpx;
  line-height: 1.36;
  font-weight: 600;
}

.hero-author {
  color: rgba(235, 242, 244, 0.72);
  font-size: 24rpx;
}

.player-wrap {
  margin-bottom: 30rpx;
}

.transcript-card {
  padding: 40rpx 36rpx;
  border-radius: 28rpx;
  background: #FFFFFF;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  box-shadow: 0 12rpx 32rpx rgba(24, 42, 44, 0.04);
}

.transcript-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 32rpx;
  padding-bottom: 20rpx;
  border-bottom: 1rpx solid rgba(24, 42, 44, 0.08);
}

.transcript-label {
  color: #1F5F62;
  font-size: 28rpx;
  font-weight: 600;
}

.transcript-sub {
  color: #7A868A;
  font-size: 23rpx;
  font-variant-numeric: tabular-nums;
}

.transcript-body {
  display: flex;
  flex-direction: column;
  gap: 30rpx;
}

.transcript-paragraph {
  color: #1E2C30;
  font-size: 32rpx;
  line-height: 1.88;
  text-align: justify;
}

.font-large .transcript-paragraph {
  font-size: 36rpx;
  line-height: 1.9;
}

.font-xlarge .transcript-paragraph {
  font-size: 40rpx;
  line-height: 1.92;
}

.transcript-foot {
  display: flex;
  flex-direction: column;
  gap: 8rpx;
  margin-top: 40rpx;
  padding-top: 24rpx;
  border-top: 1rpx solid rgba(24, 42, 44, 0.08);
}

.foot-note {
  color: #6B787C;
  font-size: 24rpx;
}

.foot-hint {
  color: #8E9A9E;
  font-size: 22rpx;
}

.dark-mode.night-read-page {
  background: #111B20 !important;
}

.dark-mode .nav-title {
  color: #ECF2F4;
}

.dark-mode .night-hero {
  background: linear-gradient(135deg, #16262C 0%, #1B3138 58%, #202C32 100%);
  box-shadow: 0 18rpx 42rpx rgba(8, 14, 18, 0.34);
}

.dark-mode .transcript-card {
  background: #162228 !important;
  border-color: rgba(132, 184, 196, 0.1) !important;
  box-shadow: 0 14rpx 36rpx rgba(8, 14, 18, 0.24);
}

.dark-mode .transcript-head,
.dark-mode .transcript-foot {
  border-color: rgba(132, 184, 196, 0.12);
}

.dark-mode .transcript-label {
  color: #E6CFA0;
}

.dark-mode .transcript-sub,
.dark-mode .foot-note,
.dark-mode .foot-hint {
  color: #9FB0B6;
}

.dark-mode .transcript-paragraph {
  color: #E3ECEF;
  font-weight: 300;
}
</style>
