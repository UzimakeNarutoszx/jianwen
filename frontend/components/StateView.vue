<template>
  <view :class="['state-view', `state-${state}`, darkMode ? 'dark-mode' : '']" role="status" aria-live="polite">
    <view v-if="illustration || $slots.illustration" class="state-illustration-slot">
      <slot name="illustration">
        <image v-if="illustration" class="state-illustration" :src="illustration" mode="aspectFit" />
      </slot>
    </view>
    <view v-if="state === 'loading'" class="state-loader" aria-hidden="true">
      <text class="state-dot"></text>
      <text class="state-dot"></text>
      <text class="state-dot"></text>
    </view>
    <view v-else :class="['state-mark', `mark-${state}`]" aria-hidden="true">
      <text class="state-mark-symbol">{{ state === 'error' ? '!' : '·' }}</text>
    </view>

    <text class="state-title">{{ state === 'error' ? '内容暂时未能加载' : (message || DEFAULT_TITLE[state]) }}</text>
    <text v-if="state === 'error'" class="state-description">{{ errorDescription }}</text>

    <button v-if="state === 'error'" class="state-retry" @click="$emit('retry')">
      <text class="state-retry-text">重新加载</text>
    </button>
  </view>
</template>

<script>
// 三态占位：loading / empty / error，调用方只负责传状态和文案。
const DEFAULT_TITLE = {
  loading: '正在加载',
  empty: '暂时没有内容',
  error: '加载失败'
}

export default {
  name: 'StateView',
  props: {
    state: {
      type: String,
      default: 'loading',
      validator: value => ['loading', 'empty', 'error'].indexOf(value) !== -1
    },
    message: { type: String, default: '' },
    illustration: { type: String, default: '' },
    darkMode: { type: Boolean, default: false }
  },
  emits: ['retry'],
  data() {
    return { DEFAULT_TITLE }
  },
  computed: {
    errorDescription() {
      const message = this.message || ''
      return !message || /request:|fetch|network|https?:|failed|error/i.test(message)
        ? '请检查网络连接，再试一次。'
        : message
    }
  }
}
</script>

<style scoped>
.state-view {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16rpx;
  padding: 44rpx 34rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 26rpx;
  background: var(--jw-surface-card, #F7F8F4);
  box-shadow: 0 14rpx 38rpx rgba(24, 42, 44, 0.05);
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.state-illustration-slot {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 6rpx;
}

.state-illustration {
  width: 140rpx;
  height: 140rpx;
}

.state-loader {
  display: flex;
  align-items: center;
  gap: 12rpx;
  height: 34rpx;
}

.state-dot {
  width: 12rpx;
  height: 12rpx;
  border-radius: 999rpx;
  background: var(--jw-blue, #1F5F62);
  opacity: 0.35;
  animation: state-pulse 1.05s ease-in-out infinite;
}

.state-dot:nth-child(2) { animation-delay: 0.15s; }
.state-dot:nth-child(3) { animation-delay: 0.3s; }

@keyframes state-pulse {
  0%, 100% { opacity: 0.28; transform: scale(0.86); }
  50% { opacity: 0.95; transform: scale(1); }
}

.state-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 68rpx;
  height: 68rpx;
  border-radius: 22rpx;
  background: var(--jw-mist, #E7ECE8);
  color: var(--jw-muted, #5F7072);
}

.mark-error {
  background: rgba(182, 93, 82, 0.12);
  color: #a8544a;
}

.state-mark-symbol {
  font-size: 34rpx;
  line-height: 1;
  font-weight: 600;
}

.state-title {
  color: var(--jw-ink, #182A2C);
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 30rpx;
  line-height: 1.4;
  font-weight: 600;
  text-wrap: balance;
}

.state-description {
  max-width: 100%;
  color: var(--jw-muted, #5F7072);
  font-size: 25rpx;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.state-retry {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 76rpx;
  margin: 8rpx 0 0;
  padding: 0 34rpx;
  border-radius: 999rpx;
  background: rgba(31, 95, 98, 0.09);
  color: var(--jw-blue, #1F5F62);
  line-height: 1;
}

.state-retry::after {
  border: 0;
}

.state-retry:active {
  opacity: 0.9;
}

.state-retry:focus-visible {
  outline: 0;
  box-shadow: 0 0 0 2rpx var(--jw-focus-strong), 0 0 0 8rpx var(--jw-focus-halo);
}

.state-retry-text {
  font-size: 27rpx;
  line-height: 1;
  font-weight: 600;
}

.dark-mode.state-view {
  border-color: rgba(132, 184, 196, 0.1);
  background: var(--jw-surface-card, #162228);
  box-shadow: 0 18rpx 44rpx rgba(10, 18, 22, 0.24);
}

.dark-mode .state-title {
  color: #ECF2F4;
  font-weight: 500;
}

.dark-mode .state-description {
  color: #A8B7BC;
  font-weight: 300;
}

.dark-mode .state-mark {
  background: #1C2A31;
  color: #84B8C4;
}

.dark-mode .mark-error {
  background: rgba(196, 116, 104, 0.16);
  color: #dba79f;
}

.dark-mode .state-retry {
  background: #1C2A31;
  color: #84B8C4;
}

.dark-mode .state-retry-text {
  font-weight: 400;
}

@media (prefers-reduced-motion: reduce) {
  .state-dot {
    animation: none;
    opacity: 0.6;
  }
}
</style>
