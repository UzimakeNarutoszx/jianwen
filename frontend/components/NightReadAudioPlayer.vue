<template>
  <view :class="['night-audio', darkMode ? 'is-dark' : '']">
    <view class="audio-head">
      <view class="audio-head-brand">
        <image :class="['audio-disc-3d', playing ? 'is-spinning' : '']" src="/static/3d/today-audio-disc.webp" mode="aspectFit" />
        <view class="audio-head-copy">
          <text class="audio-eyebrow">夜读音频</text>
          <text v-if="statusText" class="audio-status">{{ statusText }}</text>
        </view>
      </view>
      <picker
        v-if="selectableVoices.length > 1"
        class="audio-voice-picker"
        mode="selector"
        :range="voiceLabels"
        :value="voiceIndex"
        :disabled="!ready"
        @change="onVoiceChange"
      >
        <view :class="['audio-voice-trigger', !ready ? 'is-locked' : '']" :aria-label="`朗读声音：${voiceLabel}`">
          <text class="audio-voice-name">{{ voiceLabel }}</text>
          <text class="audio-caret"></text>
        </view>
      </picker>
    </view>

    <view class="audio-player-row">
      <button
        :class="['audio-play', !ready ? 'is-disabled' : '']"
        :disabled="!ready"
        :aria-label="playing ? '暂停夜读' : '播放夜读'"
        @click="togglePlay"
      >
        <text :class="['audio-play-icon', playing ? 'is-pause' : 'is-play']">{{ playing ? '❚❚' : '▶' }}</text>
      </button>

      <view class="audio-progress">
        <slider
          class="audio-slider"
          :value="sliderValue"
          :min="0"
          :max="1000"
          :step="1"
          :disabled="!ready"
          :active-color="darkMode ? '#D4B475' : '#1F5F62'"
          :background-color="darkMode ? 'rgba(212,180,117,0.2)' : 'rgba(31,95,98,0.16)'"
          block-size="14"
          :aria-label="`播放进度 ${currentLabel} / ${durationLabel}`"
          @changing="onSeeking"
          @change="onSeek"
        />
        <view class="audio-times">
          <text class="audio-time">{{ currentLabel }}</text>
          <text class="audio-time">{{ durationLabel }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script>
import { startPlaybackService, updatePlaybackService, stopPlaybackService } from '@/utils/keepalive.js'
import { VOICE_STORAGE_KEY, formatTime } from '@/utils/today-audio-state.js'

export default {
  name: 'NightReadAudioPlayer',
  props: {
    title: { type: String, default: '' },
    audioInfo: { type: Object, default: () => ({ ready: false, voices: [], audio: {} }) },
    darkMode: { type: Boolean, default: false }
  },
  data() {
    return {
      voiceId: '',
      playing: false,
      loading: false,
      currentTime: 0,
      knownDuration: 0,
      sliderValue: 0,
      seeking: false,
      playError: ''
    }
  },
  computed: {
    allVoices() {
      const list = (this.audioInfo && Array.isArray(this.audioInfo.voices)) ? this.audioInfo.voices : []
      return list.length ? list : [{ id: 'jianwen', label: '见闻' }, { id: 'dylan', label: '男声' }]
    },
    audioMap() {
      return (this.audioInfo && this.audioInfo.audio) || {}
    },
    selectableVoices() {
      const available = this.allVoices.filter(v => this.audioMap[v.id] && this.audioMap[v.id].url)
      return available.length ? available : this.allVoices
    },
    activeVoiceId() {
      if (this.voiceId && this.audioMap[this.voiceId] && this.audioMap[this.voiceId].url) return this.voiceId
      const first = this.selectableVoices[0]
      return first ? first.id : ''
    },
    currentTrack() {
      return this.activeVoiceId ? (this.audioMap[this.activeVoiceId] || null) : null
    },
    ready() {
      return !!(this.audioInfo && this.audioInfo.ready && this.currentTrack && this.currentTrack.url)
    },
    voiceLabels() {
      return this.selectableVoices.map(v => v.label)
    },
    voiceIndex() {
      const idx = this.selectableVoices.findIndex(v => v.id === this.activeVoiceId)
      return idx < 0 ? 0 : idx
    },
    voiceLabel() {
      const found = this.selectableVoices[this.voiceIndex]
      return found ? found.label : '见闻'
    },
    duration() {
      const trackDur = this.currentTrack ? Number(this.currentTrack.duration) || 0 : 0
      return this.knownDuration > 0 ? this.knownDuration : trackDur
    },
    currentLabel() {
      return formatTime(this.currentTime)
    },
    durationLabel() {
      return formatTime(this.duration)
    },
    statusText() {
      if (this.playError) return this.playError
      if (!this.ready) return '夜读音频正在生成，可先阅读下方文稿'
      if (this.loading) return '正在缓冲音频…'
      if (this.playing) return '正在收听'
      return '点击播放，静心听读'
    }
  },
  watch: {
    audioInfo: {
      immediate: true,
      handler() {
        this.initVoice()
        if (!this.ready) {
          this.stopPlayback(false)
        } else if (this.audio && this.currentTrack && this.loadedUrl && this.loadedUrl !== this.currentTrack.url) {
          this.loadTrack(this.playing)
        }
      }
    }
  },
  created() {
    this.audio = null
    this.isAppAudio = false
    this.pendingPlay = false
    this.loadedUrl = ''
    this.initVoice()
  },
  beforeUnmount() {
    this.destroyAudio()
  },
  methods: {
    initVoice() {
      const saved = uni.getStorageSync(VOICE_STORAGE_KEY) || ''
      if (saved && this.audioMap[saved] && this.audioMap[saved].url) {
        this.voiceId = saved
        return
      }
      const first = this.selectableVoices[0]
      if (first) this.voiceId = first.id
    },
    ensureAudio() {
      if (this.audio) return this.audio
      let ctx = null
      // #ifdef APP-PLUS
      if (typeof uni.getBackgroundAudioManager === 'function') {
        ctx = uni.getBackgroundAudioManager()
        this.isAppAudio = true
        try { ctx.stop() } catch (e) {}
      }
      // #endif
      if (!ctx) {
        ctx = uni.createInnerAudioContext()
        ctx.autoplay = false
        ctx.obeyMuteSwitch = false
        this.isAppAudio = false
      }
      if (typeof ctx.onCanplay === 'function') {
        ctx.onCanplay(() => {
          this.loading = false
          if (this.pendingPlay && !this.isAppAudio) {
            this.pendingPlay = false
            try { ctx.play() } catch (e) {}
          }
        })
      }
      if (typeof ctx.onWaiting === 'function') {
        ctx.onWaiting(() => {
          if (this.playing || this.pendingPlay) this.loading = true
        })
      }
      ctx.onPlay(() => {
        this.loading = false
        this.pendingPlay = false
        this.playing = true
        this.playError = ''
        startPlaybackService(this.title || '人民日报夜读', '见闻 · 夜读')
      })
      ctx.onPause(() => {
        this.loading = false
        this.pendingPlay = false
        this.playing = false
        stopPlaybackService()
      })
      ctx.onStop(() => {
        this.loading = false
        this.pendingPlay = false
        this.playing = false
        stopPlaybackService()
      })
      ctx.onEnded(() => {
        this.loading = false
        this.pendingPlay = false
        this.playing = false
        this.currentTime = this.duration
        this.sliderValue = 1000
        stopPlaybackService()
      })
      ctx.onTimeUpdate(() => {
        if (this.seeking) return
        const cur = Number(ctx.currentTime) || 0
        const dur = Number(ctx.duration) || this.duration
        if (dur > 0) this.knownDuration = dur
        this.currentTime = cur
        this.sliderValue = dur > 0 ? Math.min(1000, Math.max(0, Math.round((cur / dur) * 1000))) : 0
      })
      ctx.onError((err) => {
        this.loading = false
        this.pendingPlay = false
        this.playing = false
        const detail = err && (err.errMsg || err.message) ? String(err.errMsg || err.message) : ''
        this.playError = detail ? '音频加载失败，请检查网络后重试' : '音频加载失败，请稍后重试'
        stopPlaybackService()
      })
      this.audio = ctx
      return ctx
    },
    loadTrack(autoplay) {
      if (!this.ready || !this.currentTrack) return
      const ctx = this.ensureAudio()
      this.playError = ''
      this.currentTime = 0
      this.knownDuration = Number(this.currentTrack.duration) || 0
      this.sliderValue = 0
      this.loadedUrl = this.currentTrack.url
      if (this.isAppAudio) {
        if (!autoplay) {
          this.loadedUrl = ''
          return
        }
        this.loading = true
        this.pendingPlay = true
        ctx.title = this.title || '人民日报夜读'
        ctx.singer = '见闻'
        ctx.epname = '人民日报夜读'
        startPlaybackService(this.title || '人民日报夜读', `声音：${this.voiceLabel}`)
        ctx.src = this.currentTrack.url
        try { ctx.play() } catch (e) {}
        return
      }
      ctx.autoplay = !!autoplay
      this.loading = !!autoplay
      this.pendingPlay = !!autoplay
      ctx.src = this.currentTrack.url
      if (autoplay) {
        updatePlaybackService(this.title || '人民日报夜读', `声音：${this.voiceLabel}`)
        try { ctx.play() } catch (e) {}
      }
    },
    togglePlay() {
      if (!this.ready) return
      const ctx = this.ensureAudio()
      if (this.playing) {
        try { ctx.pause() } catch (e) {}
        return
      }
      if (!this.loadedUrl || this.loadedUrl !== this.currentTrack.url) {
        this.loadTrack(true)
        return
      }
      if (this.duration > 0 && this.currentTime >= this.duration - 0.5) {
        if (this.isAppAudio) {
          this.loadTrack(true)
          return
        }
        try { ctx.seek(0) } catch (e) {}
        this.currentTime = 0
        this.sliderValue = 0
      }
      this.loading = true
      this.pendingPlay = true
      try { ctx.play() } catch (e) { this.loadTrack(true) }
    },
    onVoiceChange(event) {
      const idx = Number(event && event.detail ? event.detail.value : -1)
      const picked = this.selectableVoices[idx]
      if (!picked || picked.id === this.activeVoiceId) return
      const wasPlaying = this.playing
      this.voiceId = picked.id
      uni.setStorageSync(VOICE_STORAGE_KEY, picked.id)
      this.loadTrack(wasPlaying)
    },
    onSeeking(event) {
      if (!this.ready) return
      this.seeking = true
      const val = Number(event && event.detail ? event.detail.value : 0)
      this.sliderValue = val
      if (this.duration > 0) {
        this.currentTime = (val / 1000) * this.duration
      }
    },
    onSeek(event) {
      this.seeking = false
      if (!this.ready || !this.duration) return
      const val = Number(event && event.detail ? event.detail.value : 0)
      const target = (val / 1000) * this.duration
      this.sliderValue = val
      this.currentTime = target
      const ctx = this.ensureAudio()
      if (!this.loadedUrl || this.loadedUrl !== this.currentTrack.url) {
        this.loadTrack(false)
      }
      ctx.seek(target)
    },
    stopPlayback(clearError = true) {
      if (this.audio) {
        try { this.audio.stop() } catch (e) {}
      }
      this.loading = false
      this.pendingPlay = false
      this.playing = false
      if (clearError) this.playError = ''
      stopPlaybackService()
    },
    destroyAudio() {
      stopPlaybackService()
      if (!this.audio) return
      try { this.audio.stop() } catch (e) {}
      if (!this.isAppAudio && typeof this.audio.destroy === 'function') {
        try { this.audio.destroy() } catch (e) {}
      }
      this.audio = null
      this.loadedUrl = ''
      this.loading = false
      this.pendingPlay = false
      this.playing = false
    }
  }
}
</script>

<style scoped>
.night-audio {
  display: flex;
  flex-direction: column;
  gap: 24rpx;
  padding: 28rpx 30rpx;
  border-radius: 26rpx;
  border: 1rpx solid rgba(31, 95, 98, 0.12);
  background: #FFFFFF;
  box-shadow: 0 12rpx 32rpx rgba(24, 42, 44, 0.06);
}

.audio-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
}

.audio-head-brand {
  display: flex;
  align-items: center;
  gap: 16rpx;
  min-width: 0;
  flex: 1;
}

.audio-disc-3d {
  width: 68rpx;
  height: 68rpx;
  flex: 0 0 auto;
  border-radius: 50%;
}

.audio-disc-3d.is-spinning {
  animation: night-disc-spin 12s linear infinite;
}

@keyframes night-disc-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.audio-head-copy {
  display: flex;
  flex-direction: column;
  gap: 4rpx;
  min-width: 0;
}

.audio-eyebrow {
  color: #1F5F62;
  font-size: 26rpx;
  font-weight: 600;
}

.audio-status {
  color: #6B787C;
  font-size: 22rpx;
  line-height: 1.4;
}

.audio-voice-trigger {
  display: flex;
  align-items: center;
  gap: 12rpx;
  padding: 10rpx 22rpx;
  border-radius: 999rpx;
  background: #F2F5F4;
  color: #1B3034;
  font-size: 24rpx;
}

.audio-voice-trigger.is-locked {
  opacity: 0.5;
}

.audio-caret {
  display: inline-block;
  width: 11rpx;
  height: 11rpx;
  margin-top: -4rpx;
  border-right: 3rpx solid #5B6B70;
  border-bottom: 3rpx solid #5B6B70;
  transform: rotate(45deg);
}

.audio-player-row {
  display: flex;
  align-items: center;
  gap: 22rpx;
}

.audio-play {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 88rpx;
  height: 88rpx;
  padding: 0;
  margin: 0;
  flex: 0 0 auto;
  border: none;
  border-radius: 50%;
  background: linear-gradient(135deg, #1F5F62, #17494D);
  color: #FFFFFF;
  box-shadow: 0 10rpx 22rpx rgba(31, 95, 98, 0.24);
}

.audio-play::after {
  border: none;
}

.audio-play.is-disabled {
  opacity: 0.45;
  box-shadow: none;
}

.audio-play-icon {
  display: inline-block;
  font-size: 30rpx;
  line-height: 1;
}

.audio-play-icon.is-play {
  padding-left: 5rpx;
}

.audio-play-icon.is-pause {
  font-size: 26rpx;
  letter-spacing: -2rpx;
}

.audio-progress {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}

.audio-slider {
  margin: 4rpx 0 8rpx;
}

.audio-times {
  display: flex;
  justify-content: space-between;
  padding: 0 2rpx;
}

.audio-time {
  color: #6B787C;
  font-size: 22rpx;
  font-variant-numeric: tabular-nums;
}

.night-audio.is-dark {
  border-color: rgba(132, 184, 196, 0.14);
  background: #18262D;
  box-shadow: 0 14rpx 36rpx rgba(8, 14, 18, 0.28);
}

.night-audio.is-dark .audio-eyebrow {
  color: #E6CFA0;
}

.night-audio.is-dark .audio-status,
.night-audio.is-dark .audio-time {
  color: #9FB0B6;
}

.night-audio.is-dark .audio-voice-trigger {
  background: #21323A;
  color: #ECF2F4;
}

.night-audio.is-dark .audio-caret {
  border-color: #9FB0B6;
}

.night-audio.is-dark .audio-play {
  background: linear-gradient(135deg, #C7A35D, #A8843F);
  color: #141E22;
  box-shadow: 0 10rpx 22rpx rgba(199, 163, 93, 0.24);
}

@media (prefers-reduced-motion: reduce) {
  .audio-disc-3d.is-spinning {
    animation: none;
  }
}
</style>
