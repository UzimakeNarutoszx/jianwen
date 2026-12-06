<template>
  <view :class="['page with-tabbar profile-page', settingValues.darkMode ? 'dark-mode' : '', `font-${settingValues.fontSize}`]">
    <view class="topbar profile-topbar">
      <view>
        <text class="topbar-eyebrow">个人书签</text>
        <text class="page-title">我的</text>
        <text class="subtle">个人资产、兴趣主题和阅读偏好</text>
      </view>
      <image class="profile-bookmark-3d" src="/static/3d/profile-bookmark.webp" mode="aspectFit" />
    </view>

    <view class="identity-card card">
      <image class="identity-card-ambient" src="/static/illustrations/app-profile-bg.webp" mode="aspectFill" />
      <view class="identity-main">
        <view class="avatar-shell" @click="chooseAvatar">
          <image class="avatar-image" :src="avatarImage" mode="aspectFill" />
          <view class="avatar-ring"></view>
        </view>
        <view class="account-copy">
          <view class="account-title-row">
            <text class="account-title">{{ accountTitle }}</text>
            <text class="account-badge">{{ accountStatusLabel }}</text>
          </view>
          <text class="account-desc">{{ accountDesc }}</text>
          <view class="sync-row">
            <text class="sync-dot"></text>
            <text class="sync-text">{{ syncStatusText }}</text>
          </view>
        </view>
        <button class="login-button" @click="handleAccountAction">{{ accountActionText }}</button>
      </view>

      <view class="identity-stats">
        <view v-for="item in profileStats" :key="item.label" class="identity-stat">
          <text class="stat-value">{{ item.value }}</text>
          <text class="stat-label">{{ item.label }}</text>
        </view>
      </view>
    </view>

    <view v-if="showProfileEditor" class="edit-card card">
      <view class="field-group">
        <text class="field-label">昵称</text>
        <input v-model.trim="profileForm.nickname" class="field-input" maxlength="16" placeholder="请输入昵称" />
      </view>
      <view class="field-group">
        <text class="field-label">简介</text>
        <textarea v-model.trim="profileForm.bio" class="field-textarea" maxlength="160" placeholder="写一句个人简介" />
      </view>
      <view class="edit-actions">
        <button class="text-button" @click="showProfileEditor = false">取消</button>
        <button class="primary-button save-button" :disabled="profileSaving" @click="saveProfile">
          {{ profileSaving ? '保存中...' : '保存' }}
        </button>
      </view>
    </view>

    <view class="section-head">
      <text class="section-title inline-title">功能</text>
      <text class="section-note">常用入口</text>
    </view>
    <view class="function-row">
      <view v-for="item in menus" :key="item.label" class="function-item" @click="openFeature(item)">
        <view class="function-icon-wrap">
          <image class="function-icon" :src="item.icon" mode="aspectFit" />
        </view>
        <text class="function-label">{{ item.label }}</text>
        <image class="function-arrow" src="/static/icons/icon-arrow-right.png" mode="aspectFit" />
      </view>
    </view>

    <view class="section-head">
      <text class="section-title inline-title">关注主题</text>
      <text class="section-note">{{ selectedTopics.length }} 个已关注</text>
    </view>
    <view class="topic-cloud card">
      <button
        v-for="(topic, index) in topics"
        :key="topic"
        :class="['topic-pill', topicTone(index), selectedTopics.includes(topic) ? 'selected' : '']"
        hover-class="none"
        @click="toggleTopic(topic)"
      >
        <text>{{ topic }}</text>
      </button>
    </view>

    <view class="section-head">
      <text class="section-title inline-title">设置</text>
      <text class="section-note">阅读 / AI / 合规 / 账号</text>
    </view>
    <view class="settings-stack">
      <view v-for="group in groupedSettings" :key="group.title" class="menu-card card">
        <view class="group-head">
          <text class="group-title">{{ group.title }}</text>
          <text class="group-desc">{{ group.desc }}</text>
        </view>
        <view v-for="item in group.items" :key="item.key" class="menu-item" @click="openSetting(item)">
          <view class="menu-copy">
            <text class="menu-label">{{ item.label }}</text>
            <text v-if="item.desc" class="menu-desc">{{ item.desc }}</text>
          </view>
          <switch v-if="item.type === 'switch'" class="setting-switch" :checked="settingValues[item.key]" color="#1F5F7A" @change="changeSwitch(item.key, $event)" @click.stop="noop" />
          <view v-else-if="item.value" class="setting-value-wrap">
            <text class="setting-value">{{ item.value }}</text>
            <image class="menu-arrow" src="/static/icons/icon-arrow-right.png" mode="aspectFit" />
          </view>
          <image v-else class="menu-arrow" src="/static/icons/icon-arrow-right.png" mode="aspectFit" />
        </view>
      </view>
    </view>
  </view>
</template>

<script>
import {
  buildFileUrl,
  getCategories,
  getMyProfile,
  getRemoteFollowTopics,
  isUnauthorized,
  saveRemoteFollowTopics,
  updateMyProfile,
  uploadMyAvatar
} from '@/utils/api.js'
import { applyTabBarTheme } from '@/utils/theme.js'
import { checkForAppUpdate } from '@/utils/app-updater.js'

const LOCAL_TOPICS_KEY = 'jianwen_follow_topics'

export default {
  data() {
    return {
      menus: [
        { label: '我的收藏', icon: '/static/icons/func-favorite.png', url: '/pages/profile/favorites' },
        { label: '最近看过', icon: '/static/icons/func-history.png', url: '/pages/profile/history' },
        { label: '问问记录', icon: '/static/icons/func-chat.png', url: '/pages/profile/ask-records' }
      ],
      topics: [],
      selectedTopics: [],
      authUser: null,
      showProfileEditor: false,
      profileSaving: false,
      topicSaving: false,
      profileForm: { nickname: '', bio: '' },
      settingValues: { darkMode: false, showSources: true, fontSize: 'standard' }
    }
  },
  computed: {
    fontSizeLabel() {
      const labels = { small: '小字', standard: '标准', large: '大字' }
      return labels[this.settingValues.fontSize] || labels.standard
    },
    accountStatusLabel() { return this.authUser ? '已登录' : '未登录' },
    syncStatusText() {
      if (!this.authUser) return '本机保存，登录后开启云端同步'
      return this.topicSaving ? '关注主题同步中' : '收藏、历史和主题已连接云端'
    },
    profileStats() {
      return [
        { label: '关注主题', value: this.selectedTopics.length || 0 },
        { label: '阅读字号', value: this.fontSizeLabel },
        { label: '资料状态', value: this.authUser ? '云端' : '本机' }
      ]
    },
    accountTitle() { return this.authUser ? this.authUser.nickname : '未登录' },
    accountDesc() {
      if (!this.authUser) return '登录后可同步收藏、阅读历史、关注主题和对话记录。'
      return this.authUser.bio || `手机号 ${this.authUser.phone}`
    },
    accountActionText() { return this.authUser ? '编辑' : '登录' },
    avatarImage() {
      return this.authUser && this.authUser.avatar_path ? buildFileUrl(this.authUser.avatar_path) : '/static/brand-icon.png'
    },
    groupedSettings() {
      const groups = [
        {
          title: '阅读',
          desc: '字号和夜间阅读',
          items: [
            { key: 'fontSize', label: '字号', type: 'select', value: this.fontSizeLabel },
            { key: 'darkMode', label: '深色模式', type: 'switch', desc: '切换为低亮度深蓝黑界面' }
          ]
        },
        {
          title: 'AI',
          desc: '回答展示偏好',
          items: [
            { key: 'showSources', label: 'AI回答默认显示来源', type: 'switch', desc: '保留依据与出处，方便核对' }
          ]
        },
        {
          title: '合规',
          desc: '来源和协议',
          items: [
            { key: 'legal', label: '隐私政策与用户协议', type: 'link' },
            { key: 'sources', label: '内容来源说明', type: 'link' }
          ]
        }
      ]
      groups.push({ title: '关于见闻', desc: '产品动态', items: [
        { key: 'checkUpdate', label: '检查更新', type: 'link', desc: '检查是否有新的 App 安装包' },
        { key: 'changelog', label: '更新日志', type: 'link' }
      ] })
      groups.push({
        title: '账号',
        desc: this.authUser ? '登录状态' : '云端同步',
        items: this.authUser
          ? [{ key: 'logout', label: '退出登录', type: 'link' }]
          : [{ key: 'login', label: '登录 / 同步资料', type: 'link', desc: '同步收藏、历史、关注主题和问问记录' }]
      })
      return groups
    }
  },
  onShow() {
    this.loadSettings()
    this.loadAuthUser()
    this.loadTopics()
    applyTabBarTheme(this.settingValues.darkMode)
  },
  methods: {
    loadAuthUser() {
      this.authUser = uni.getStorageSync('jianwen_auth_user') || null
      if (this.authUser) {
        this.profileForm.nickname = this.authUser.nickname || ''
        this.profileForm.bio = this.authUser.bio || ''
        this.refreshProfile()
      }
    },
    async loadTopics() {
      try {
        const categories = await getCategories()
        this.topics = categories.map(item => item.name)
      } catch (error) {
        this.topics = ['党和国家', '共产党', '时政大事', '就业', '住房', '科技']
      }

      const localTopics = uni.getStorageSync(LOCAL_TOPICS_KEY)
      if (Array.isArray(localTopics) && localTopics.length) {
        this.selectedTopics = localTopics
      } else if (!this.selectedTopics.length) {
        this.selectedTopics = this.topics.slice(0, 3)
      }

      if (this.authUser) {
        try {
          const remoteTopics = await getRemoteFollowTopics()
          if (Array.isArray(remoteTopics) && remoteTopics.length) {
            this.selectedTopics = remoteTopics
            uni.setStorageSync(LOCAL_TOPICS_KEY, remoteTopics)
          } else {
            await this.persistTopics()
          }
        } catch (error) {}
      }
    },
    async refreshProfile() {
      try {
        const profile = await getMyProfile()
        this.authUser = profile
        uni.setStorageSync('jianwen_auth_user', profile)
        this.profileForm.nickname = profile.nickname || ''
        this.profileForm.bio = profile.bio || ''
        if (Array.isArray(profile.followed_topics) && profile.followed_topics.length) {
          this.selectedTopics = profile.followed_topics
          uni.setStorageSync(LOCAL_TOPICS_KEY, profile.followed_topics)
        }
      } catch (error) {
        // Only a real 401 means the session is gone. A timeout or a 5xx must
        // keep the cached user so a flaky network cannot sign people out.
        if (isUnauthorized(error)) {
          uni.removeStorageSync('jianwen_auth_token')
          uni.removeStorageSync('jianwen_auth_user')
          uni.removeStorageSync('jianwen_login_expires_at')
          this.authUser = null
        }
      }
    },
    loadSettings() {
      const showSources = uni.getStorageSync('jianwen_show_sources')
      this.settingValues.darkMode = !!uni.getStorageSync('jianwen_dark_mode')
      this.settingValues.showSources = showSources === '' ? true : showSources !== false
      this.settingValues.fontSize = uni.getStorageSync('jianwen_font_size') || 'standard'
    },
    handleAccountAction() {
      if (this.authUser) {
        this.profileForm.nickname = this.authUser.nickname || ''
        this.profileForm.bio = this.authUser.bio || ''
        this.showProfileEditor = !this.showProfileEditor
        return
      }
      uni.navigateTo({ url: '/pages/auth/login' })
    },
    async saveProfile() {
      if (!this.profileForm.nickname) {
        uni.showToast({ title: '请填写昵称', icon: 'none' })
        return
      }
      this.profileSaving = true
      try {
        const profile = await updateMyProfile({ nickname: this.profileForm.nickname, bio: this.profileForm.bio })
        this.authUser = profile
        uni.setStorageSync('jianwen_auth_user', profile)
        this.showProfileEditor = false
        uni.showToast({ title: '已保存', icon: 'success' })
      } catch (error) {
        uni.showToast({ title: error.message || '保存失败', icon: 'none' })
      } finally {
        this.profileSaving = false
      }
    },
    chooseAvatar() {
      if (!this.authUser) {
        this.handleAccountAction()
        return
      }
      uni.chooseImage({
        count: 1,
        sizeType: ['compressed'],
        sourceType: ['album', 'camera'],
        success: async result => {
          const filePath = result.tempFilePaths && result.tempFilePaths[0]
          if (!filePath) return
          try {
            const profile = await uploadMyAvatar(filePath)
            this.authUser = profile
            uni.setStorageSync('jianwen_auth_user', profile)
            uni.showToast({ title: '头像已更新', icon: 'success' })
          } catch (error) {
            uni.showToast({ title: error.message || '头像上传失败', icon: 'none' })
          }
        }
      })
    },
    async toggleTopic(topic) {
      this.selectedTopics = this.selectedTopics.includes(topic)
        ? this.selectedTopics.filter(item => item !== topic)
        : this.selectedTopics.concat(topic)
      await this.persistTopics()
    },
    async persistTopics() {
      uni.setStorageSync(LOCAL_TOPICS_KEY, this.selectedTopics)
      if (!this.authUser || this.topicSaving) return

      this.topicSaving = true
      try {
        const saved = await saveRemoteFollowTopics(this.selectedTopics)
        uni.setStorageSync(LOCAL_TOPICS_KEY, saved)
      } catch (error) {
        uni.showToast({ title: '关注主题暂未同步，已保存在本机', icon: 'none' })
      } finally {
        this.topicSaving = false
      }
    },
    topicTone(index) {
      return `tone-${index % 5}`
    },
    openFeature(item) { uni.navigateTo({ url: item.url }) },
    changeSwitch(key, event) {
      this.settingValues[key] = event.detail.value
      this.saveSwitch(key)
    },
    noop() {},
    saveSwitch(key) {
      const storageKeys = { darkMode: 'jianwen_dark_mode', showSources: 'jianwen_show_sources' }
      if (storageKeys[key]) uni.setStorageSync(storageKeys[key], this.settingValues[key])
      if (key === 'darkMode') applyTabBarTheme(this.settingValues.darkMode)
    },
    openSetting(item) {
      if (item.type === 'switch') {
        this.settingValues[item.key] = !this.settingValues[item.key]
        this.saveSwitch(item.key)
        return
      }
      const pageMap = { changelog: '/pages/settings/changelog', fontSize: '/pages/settings/font-size', legal: '/pages/settings/legal', sources: '/pages/settings/sources' }
      if (item.key === 'checkUpdate') {
        checkForAppUpdate({ force: true, manual: true })
        return
      }
      if (item.key === 'login') {
        uni.navigateTo({ url: '/pages/auth/login' })
        return
      }
      if (item.key === 'logout') {
        uni.removeStorageSync('jianwen_auth_token')
        uni.removeStorageSync('jianwen_auth_user')
        uni.removeStorageSync('jianwen_login_expires_at')
        this.authUser = null
        this.showProfileEditor = false
        uni.showToast({ title: '已退出登录', icon: 'none' })
        return
      }
      if (pageMap[item.key]) uni.navigateTo({ url: pageMap[item.key] })
    }
  }
}
</script>

<style scoped>
.profile-page {
  overflow: hidden;
  background:
    radial-gradient(ellipse 90% 340rpx at 50% 0%, rgba(198, 166, 110, 0.03) 0%, rgba(198, 166, 110, 0) 100%),
    #F2F3EE;
}

.topbar > view,
.account-copy,
.edit-card,
.field-group,
.menu-copy,
.identity-card,
.settings-stack,
.group-head {
  display: flex;
  flex-direction: column;
}

.profile-topbar {
  gap: 24rpx;
}

.topbar > view {
  flex: 1;
  min-width: 0;
  gap: 10rpx;
}

.topbar-eyebrow {
  color: #8E6D2F;
  font-size: 22rpx;
  line-height: 1.25;
  font-weight: 600;
  letter-spacing: 3rpx;
}

.profile-bookmark-3d {
  flex: 0 0 auto;
  width: 100rpx;
  height: 100rpx;
}

.topbar-status,
.account-title-row,
.sync-row,
.identity-main,
.identity-stats,
.section-head,
.function-row,
.function-item,
.function-icon-wrap,
.setting-value-wrap,
.menu-item {
  display: flex;
  align-items: center;
}

.topbar-status {
  display: inline-flex;
  align-items: center;
  position: relative;
  z-index: 1;
  flex: 0 0 auto;
  flex-wrap: nowrap;
  gap: 10rpx;
  min-height: 52rpx;
  padding: 0 18rpx;
  border: 1rpx solid rgba(184, 147, 82, 0.28);
  border-radius: 999rpx;
  background: #FCFDFB;
  color: #826227;
  font-size: 22rpx;
  font-weight: 600;
  word-break: keep-all;
  overflow-wrap: normal;
  white-space: nowrap;
}

.status-dot,
.sync-dot {
  flex: 0 0 10rpx;
  width: 10rpx;
  height: 10rpx;
  border-radius: 999rpx;
  background: #B89352;
}

.identity-card {
  position: relative;
  gap: 32rpx;
  padding: 34rpx;
  overflow: hidden;
  background: #F7F8F4;
}

.identity-card-ambient {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 0;
  width: 100%;
  height: 100%;
  opacity: 0.28;
  pointer-events: none;
}

.identity-main {
  display: grid;
  grid-template-columns: 116rpx minmax(0, 1fr);
  position: relative;
  z-index: 1;
  gap: 28rpx;
  width: 100%;
}

.avatar-shell {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 116rpx;
  width: 116rpx;
  height: 116rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.08);
  border-radius: 28rpx;
  background: #FCFDFB;
  box-shadow: 0 10rpx 26rpx rgba(24, 42, 44, 0.06);
  overflow: hidden;
}

.avatar-image {
  width: 98rpx;
  height: 98rpx;
  border-radius: 22rpx;
}

.avatar-ring {
  position: absolute;
  top: 8rpx;
  right: 8rpx;
  bottom: 8rpx;
  left: 8rpx;
  border: 2rpx solid rgba(184, 147, 82, 0.34);
  border-radius: 22rpx;
  pointer-events: none;
}

.account-copy {
  flex: 1;
  min-width: 0;
  gap: 12rpx;
}

.account-title-row {
  flex-wrap: nowrap;
  gap: 12rpx;
  min-width: 0;
}

.account-title {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #162628;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 36rpx;
  line-height: 1.2;
  font-weight: 700;
}

.account-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  min-width: 76rpx;
  height: 38rpx;
  min-height: 38rpx;
  padding: 0 14rpx;
  border: 1rpx solid rgba(31, 95, 98, 0.14);
  border-radius: 999rpx;
  background: rgba(31, 95, 98, 0.08);
  color: #1F5F62;
  font-size: 21rpx;
  line-height: 1;
  font-weight: 600;
  word-break: keep-all;
  overflow-wrap: normal;
  white-space: nowrap;
}

.status-text {
  display: block;
  flex: 0 0 auto;
  word-break: keep-all;
  overflow-wrap: normal;
  white-space: nowrap;
}

.account-desc {
  color: #526466;
  font-size: 24rpx;
  line-height: 1.55;
}

.sync-row {
  flex-wrap: nowrap;
  gap: 10rpx;
  min-width: 0;
  max-width: 100%;
  color: #6E7E80;
  font-size: 22rpx;
  line-height: 1.35;
  font-weight: 500;
  word-break: keep-all;
  overflow-wrap: normal;
  white-space: normal;
}

.sync-text {
  display: block;
  flex: 1;
  min-width: 0;
  word-break: normal;
  overflow-wrap: anywhere;
  white-space: normal;
}

.login-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  grid-column: 2;
  justify-self: start;
  min-width: 112rpx;
  min-height: 66rpx;
  padding: 0 24rpx;
  border-radius: 999rpx;
  background: linear-gradient(135deg, #246467, #164446);
  color: #FCFDFB;
  font-size: 26rpx;
  line-height: 1;
  font-weight: 600;
  box-shadow: 0 12rpx 28rpx rgba(22, 68, 70, 0.18);
}

.identity-stats {
  position: relative;
  z-index: 1;
  gap: 16rpx;
}

.identity-stat {
  display: flex;
  flex: 1;
  min-width: 0;
  flex-direction: column;
  gap: 8rpx;
  padding: 22rpx 18rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 20rpx;
  background: #FCFDFB;
  box-shadow: 0 8rpx 20rpx rgba(24, 42, 44, 0.04);
}

.stat-value {
  color: #164446;
  font-size: 30rpx;
  line-height: 1;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.stat-label {
  color: #6E7E80;
  font-size: 21rpx;
  line-height: 1.25;
  font-weight: 500;
}

.edit-card {
  position: relative;
  gap: 28rpx;
  margin-top: 30rpx;
  padding: 36rpx;
  border-color: rgba(24, 42, 44, 0.06);
  background: #FCFDFB;
}

.field-group {
  gap: 12rpx;
}

.field-label {
  color: #162628;
  font-size: 25rpx;
  font-weight: 600;
}

.field-input,
.field-textarea {
  width: 100%;
  padding: 0 22rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.08);
  border-radius: 18rpx;
  background: #FFFFFF;
  color: #162628;
  font-size: 27rpx;
}

.field-input {
  height: 78rpx;
}

.field-textarea {
  min-height: 132rpx;
  padding-top: 18rpx;
}

.edit-actions {
  display: flex;
  justify-content: flex-end;
  gap: 16rpx;
}

.text-button,
.save-button {
  flex: 0 0 144rpx;
  min-height: 64rpx;
  border-radius: 999rpx;
  font-size: 25rpx;
  font-weight: 600;
}

.text-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1rpx solid rgba(31, 95, 98, 0.16);
  background: rgba(31, 95, 98, 0.08);
  color: #1F5F62;
  line-height: 1;
}

.section-head {
  justify-content: space-between;
  gap: 24rpx;
  margin: 64rpx 0 28rpx;
}

.inline-title {
  margin: 0;
}

.section-note {
  flex: 0 0 auto;
  color: #708082;
  font-size: 23rpx;
  line-height: 1.35;
  text-align: right;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.function-row {
  gap: 20rpx;
}

.function-item {
  position: relative;
  flex: 1;
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: 20rpx;
  min-height: 200rpx;
  padding: 26rpx 22rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 26rpx;
  background: #F7F8F4;
  box-shadow: 0 14rpx 36rpx rgba(24, 42, 44, 0.05);
  overflow: hidden;
}

.function-icon-wrap {
  justify-content: center;
  width: 92rpx;
  height: 92rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 22rpx;
  background: #FCFDFB;
}

.function-icon {
  width: 54rpx;
  height: 54rpx;
}

.function-label {
  position: relative;
  z-index: 1;
  color: #162628;
  font-size: 26rpx;
  line-height: 1.25;
  font-weight: 700;
}

.function-arrow {
  position: absolute;
  right: 20rpx;
  bottom: 22rpx;
  width: 28rpx;
  height: 28rpx;
  opacity: 0.5;
}

.topic-cloud {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16rpx 14rpx;
  min-height: 204rpx;
  padding: 32rpx;
  background: #F7F8F4;
}

.topic-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  min-width: 126rpx;
  height: 70rpx;
  min-height: 70rpx;
  padding: 0 24rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.07);
  border-radius: 999rpx;
  background: #FCFDFB;
  color: #4D5E60;
  font-size: 25rpx;
  line-height: 1;
  font-weight: 600;
  box-shadow: 0 6rpx 16rpx rgba(24, 42, 44, 0.04);
  white-space: nowrap;
}

.topic-pill.tone-1,
.topic-pill.tone-4 {
  font-size: 26rpx;
}

.topic-pill.tone-2 {
  min-width: 148rpx;
}

.topic-pill.tone-3 {
  border-color: rgba(184, 147, 82, 0.22);
  background: #FAF8F2;
}

.topic-pill.selected {
  border-color: rgba(22, 68, 70, 0.25);
  background: linear-gradient(135deg, #246467, #164446);
  color: #FCFDFB;
  box-shadow: 0 10rpx 24rpx rgba(22, 68, 70, 0.18);
  transform: none;
}

.topic-pill text {
  white-space: nowrap;
}

.settings-stack {
  gap: 26rpx;
}

.menu-card {
  padding: 28rpx 32rpx 6rpx;
  overflow: hidden;
}

.group-head {
  gap: 8rpx;
  padding-bottom: 20rpx;
  border-bottom: 1rpx solid rgba(24, 42, 44, 0.07);
}

.group-title {
  color: #1F5F62;
  font-size: 25rpx;
  line-height: 1.35;
  font-weight: 700;
}

.group-desc {
  color: #708082;
  font-size: 22rpx;
  line-height: 1.35;
}

.menu-item {
  justify-content: space-between;
  gap: 24rpx;
  min-height: 102rpx;
  border-bottom: 1rpx solid rgba(24, 42, 44, 0.07);
}

.menu-item:last-child {
  border-bottom: none;
}

.menu-copy {
  flex: 1;
  gap: 6rpx;
  min-width: 0;
  padding: 20rpx 0;
}

.menu-label {
  color: #162628;
  font-size: 28rpx;
}

.menu-desc,
.setting-value {
  color: #708082;
  font-size: 24rpx;
}

.setting-value-wrap {
  gap: 10rpx;
}

.menu-arrow {
  width: 30rpx;
  height: 30rpx;
  opacity: 0.58;
}

.font-large .account-title {
  font-size: 40rpx;
}

.font-large .account-desc,
.font-large .menu-label,
.font-large .topic-pill,
.font-large .function-label {
  font-size: 29rpx;
}

.font-large .topic-pill {
  min-height: 72rpx;
  line-height: 1;
}

.font-small .account-title {
  font-size: 32rpx;
}

.font-small .account-desc,
.font-small .menu-label,
.font-small .topic-pill,
.font-small .function-label {
  font-size: 24rpx;
}

.dark-mode.profile-page {
  background:
    radial-gradient(ellipse 90% 320rpx at 50% 0%, rgba(132, 184, 196, 0.03) 0%, rgba(132, 184, 196, 0) 100%),
    #111B20 !important;
}

.dark-mode .topbar-eyebrow {
  color: #D4B475;
}

.dark-mode .topbar-status,
.dark-mode .identity-card,
.dark-mode .function-item,
.dark-mode .topic-cloud,
.dark-mode .menu-card {
  border-color: rgba(132, 184, 196, 0.1) !important;
  background: #162228 !important;
  box-shadow: 0 16rpx 40rpx rgba(10, 18, 22, 0.24) !important;
}

.dark-mode .identity-card-ambient {
  opacity: 0.07;
}

.dark-mode .edit-card,
.dark-mode .identity-stat {
  border-color: rgba(132, 184, 196, 0.12) !important;
  background: #1C2A31 !important;
  box-shadow: 0 12rpx 28rpx rgba(10, 18, 22, 0.22) !important;
}

.dark-mode .avatar-shell,
.dark-mode .function-icon-wrap,
.dark-mode .field-input,
.dark-mode .field-textarea,
.dark-mode .text-button {
  border-color: rgba(132, 184, 196, 0.14) !important;
  background: #22333B !important;
}

.dark-mode .text-button {
  color: #7EB8D1;
}

.dark-mode .account-badge,
.dark-mode .topic-pill {
  border-color: rgba(132, 184, 196, 0.16) !important;
  background: #1C2A31 !important;
  color: #84B8C4 !important;
}

.dark-mode .topic-pill.selected {
  border-color: rgba(212, 180, 117, 0.48) !important;
  background: linear-gradient(135deg, #215759, #153A3C) !important;
  color: #ECF2F4 !important;
}

.dark-mode .account-title,
.dark-mode .stat-value,
.dark-mode .field-label,
.dark-mode .function-label,
.dark-mode .menu-label {
  color: #ECF2F4 !important;
  font-weight: 500;
}

.dark-mode .account-desc,
.dark-mode .sync-row,
.dark-mode .stat-label,
.dark-mode .section-note,
.dark-mode .menu-desc,
.dark-mode .setting-value,
.dark-mode .group-desc {
  color: #A8B7BC !important;
  font-weight: 300;
}

.dark-mode .field-input,
.dark-mode .field-textarea {
  color: #ECF2F4 !important;
  font-weight: 400;
}

.dark-mode .function-icon,
.dark-mode .function-arrow,
.dark-mode .menu-arrow {
  filter: brightness(0) invert(0.86);
}

.dark-mode .group-title {
  color: #84B8C4 !important;
  font-weight: 500;
}

.dark-mode .topbar-status {
  color: #D4B475 !important;
}

.dark-mode .group-head,
.dark-mode .menu-item {
  border-bottom-color: rgba(132, 184, 196, 0.1) !important;
}
</style>
