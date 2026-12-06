<script>
import { installReadingActivity, readingActivity, resumeReadingActivity } from '@/utils/reading-activity.js'
import { checkForAppUpdate } from '@/utils/app-updater.js'
import { clearAuthSession, getAuthToken } from '@/utils/api.js'
import { applyStatusBarTheme } from '@/utils/theme.js'

const LOGIN_EXPIRES_AT_KEY = 'jianwen_login_expires_at'

// Mirrors the website: an expired local session is cleared on launch so the
// app does not look signed in until the first authed request fails.
function dropExpiredSession() {
  if (!getAuthToken()) return
  const expiresAt = Number(uni.getStorageSync(LOGIN_EXPIRES_AT_KEY) || 0)
  if (expiresAt && expiresAt <= Date.now()) clearAuthSession()
}

export default {
  onLaunch() {
    dropExpiredSession()
    applyStatusBarTheme()
    installReadingActivity()
    checkForAppUpdate()
    console.log('Jianwen launched')
  },
  onShow() { applyStatusBarTheme(); resumeReadingActivity(); checkForAppUpdate() },
  onHide() { readingActivity.pause() }
}
</script>

<style>
page {
  min-height: 100%;
  background: #F2F3EE;
  color: #182A2C;
  font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Helvetica, Arial, sans-serif;
}

view,
text,
button,
input,
textarea {
  box-sizing: border-box;
}

button {
  margin: 0;
  padding: 0;
  background: transparent;
  line-height: 1.4;
}

button::after {
  border: none;
}

.page {
  min-height: 100vh;
  padding: calc(96rpx + constant(safe-area-inset-top)) 48rpx calc(92rpx + constant(safe-area-inset-bottom));
  padding: calc(96rpx + env(safe-area-inset-top)) 48rpx calc(92rpx + env(safe-area-inset-bottom));
  background:
    radial-gradient(ellipse 90% 340rpx at 50% 0%, rgba(198, 166, 110, 0.03) 0%, rgba(198, 166, 110, 0) 100%),
    #F2F3EE;
}

/* #ifdef APP-PLUS */
.page {
  padding-top: calc(96rpx + var(--status-bar-height));
}

/* 状态栏是沉浸式的（plus.statusbar.immersed: supportedDevice），页面往下滚时
   正文会滑到时间、电量底下。这一层固定白条只盖住状态栏那一条，滚到顶的内容
   停在白条下面，状态栏永远是一块干净的白底。 */
.page::before {
  content: '';
  position: fixed;
  z-index: 100;
  top: 0;
  left: 0;
  right: 0;
  height: var(--status-bar-height);
  background: #F2F3EE;
  pointer-events: none;
}

.page.dark-mode::before {
  background: #111B20;
}
/* #endif */

.index-page,
.redirect-page,
.discover-page,
.profile-page,
.category-page,
.search-page,
.auth-page,
.article-page,
.classics-detail-page,
.settings-page,
.list-page,
.record-page {
  background:
    radial-gradient(ellipse 90% 340rpx at 50% 0%, rgba(198, 166, 110, 0.03) 0%, rgba(198, 166, 110, 0) 100%),
    #F2F3EE !important;
}

.page.with-tabbar {
  padding-bottom: calc(220rpx + constant(safe-area-inset-bottom));
  padding-bottom: calc(220rpx + env(safe-area-inset-bottom));
}

.topbar {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 144rpx;
  padding: 28rpx 32rpx;
  margin: -18rpx -14rpx 48rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 28rpx;
  overflow: hidden;
  background: #F7F8F4;
  box-shadow: 0 14rpx 38rpx rgba(24, 42, 44, 0.05);
}

.topbar::after {
  display: none;
}

.brand-title {
  position: relative;
  z-index: 1;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 48rpx;
  line-height: 1.18;
  font-weight: 700;
  color: #162628;
}

.page-title {
  position: relative;
  z-index: 1;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 46rpx;
  line-height: 1.22;
  font-weight: 700;
  color: #162628;
}

.subtle {
  position: relative;
  z-index: 1;
  color: #5F7072;
  font-size: 26rpx;
  line-height: 1.6;
}

.card {
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 26rpx;
  background: #F7F8F4;
  box-shadow: 0 16rpx 42rpx rgba(24, 42, 44, 0.05);
}

.section-title {
  display: block;
  margin: 70rpx 0 34rpx;
  color: #182A2C;
  font-family: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
  font-size: 34rpx;
  line-height: 1.35;
  font-weight: 700;
}

.tag {
  display: inline-flex;
  align-items: center;
  min-height: 40rpx;
  padding: 0 16rpx;
  border-radius: 999rpx;
  background: rgba(31, 95, 98, 0.09);
  color: #1F5F62;
  font-size: 22rpx;
  font-weight: 600;
}

.source-line {
  color: #708082;
  font-size: 24rpx;
  line-height: 1.5;
}

.article-update-date {
  display: block;
  margin-top: 12rpx;
  color: #708082;
  font-size: 23rpx;
  line-height: 1.4;
  font-variant-numeric: tabular-nums;
}

.dark-mode .article-update-date {
  color: #A8B7BC;
}

.primary-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 90rpx;
  border-radius: 999rpx;
  background: linear-gradient(135deg, #246467, #164446);
  color: #FCFDFB;
  font-size: 28rpx;
  line-height: 1;
  font-weight: 600;
  box-shadow: 0 14rpx 34rpx rgba(22, 68, 70, 0.18);
}

.ghost-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 82rpx;
  padding: 0 34rpx;
  border: 1rpx solid rgba(31, 95, 98, 0.18);
  border-radius: 999rpx;
  color: #164446;
  font-size: 26rpx;
  line-height: 1;
  background: #FCFDFB;
  box-shadow: 0 10rpx 26rpx rgba(24, 42, 44, 0.05);
}

.detail-nav,
.settings-nav,
.search-nav,
.auth-nav,
.classics-nav {
  position: relative;
  min-height: 56rpx;
}

.back-button {
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  position: relative !important;
  flex: 0 0 56rpx !important;
  width: 56rpx !important;
  height: 56rpx !important;
  min-width: 56rpx !important;
  max-width: 56rpx !important;
  min-height: 56rpx !important;
  max-height: 56rpx !important;
  box-sizing: border-box !important;
  margin: 0 !important;
  padding: 0 !important;
  border: 1rpx solid rgba(31,95,122,0.14) !important;
  border-radius: 999rpx !important;
  background: rgba(255,255,255,0.72) !important;
  color: #1F5F7A !important;
  box-shadow: 0 12rpx 32rpx rgba(20, 33, 43, 0.08) !important;
  line-height: 1 !important;
  text-align: center !important;
  overflow: visible !important;
}

button.back-button::after {
  border: 0 !important;
}

/* 56rpx visual size kept; a transparent pad lifts the tap target to 88rpx. */
.back-button::before {
  content: '';
  position: absolute;
  top: -16rpx;
  right: -16rpx;
  bottom: -16rpx;
  left: -16rpx;
}

.back-symbol {
  display: inline-block !important;
  flex: 0 0 14rpx !important;
  width: 14rpx !important;
  height: 14rpx !important;
  box-sizing: border-box !important;
  border-left: 4rpx solid currentColor !important;
  border-bottom: 4rpx solid currentColor !important;
  border-radius: 2rpx !important;
  transform: rotate(45deg) translate(2rpx, -2rpx) !important;
}

.detail-nav .back-button,
.settings-nav .back-button,
.auth-nav .back-button,
.classics-nav .back-button {
  position: absolute !important;
  left: 0 !important;
  top: 0 !important;
  right: auto !important;
  bottom: auto !important;
}

.detail-nav .article-back-button {
  position: relative !important;
  left: auto !important;
  top: auto !important;
  right: auto !important;
  bottom: auto !important;
}

.channel-topbar .back-button,
.search-toolbar .back-button {
  position: relative !important;
  left: auto !important;
  top: auto !important;
  right: auto !important;
  bottom: auto !important;
}

.channel-topbar .back-button {
  align-self: flex-start !important;
  margin-right: auto !important;
}

.reader-topbar .reader-back-button {
  position: absolute !important;
  left: 28rpx !important;
  bottom: 16rpx !important;
}

.dark-mode .back-button {
  border-color: rgba(132, 184, 196, 0.16) !important;
  background: #1C2A31 !important;
  color: #84B8C4 !important;
}

.page-head,
.settings-head,
.category-head,
.auth-head {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 18rpx;
  padding: 34rpx;
  margin: 0 0 44rpx;
  border: 1rpx solid rgba(24, 42, 44, 0.06);
  border-radius: 28rpx;
  overflow: hidden;
  background: #F7F8F4;
  box-shadow: 0 16rpx 44rpx rgba(24, 42, 44, 0.05);
}

.page-head::after,
.settings-head::after,
.category-head::after,
.auth-head::after {
  display: none;
}

.article-card,
.record-card,
.content-card,
.option-card,
.preview-card,
.auth-panel,
.mode-switch,
.search-box,
.source-card,
.impact-card,
.timeline-card,
.ask-card,
.body-card,
.empty-card,
.hero-card,
.edit-card,
.account-card,
.function-row,
.follow-card,
.menu-card {
  border-color: rgba(24, 42, 44, 0.06) !important;
  border-radius: 26rpx !important;
  background: #F7F8F4 !important;
  box-shadow: 0 14rpx 38rpx rgba(24, 42, 44, 0.05) !important;
}

.field-input,
.field-textarea,
.composer-input,
.ask-input,
.search-input {
  color: #182A2C;
}

.article-card:active,
.record-card:active,
.topic-card:active,
.classic-card:active,
.feature-card:active,
.update-item:active,
.menu-item:active,
.function-item:active,
.font-option:active,
.primary-button:active,
.ghost-button:active,
.login-button:active,
.send-button:active {
  transform: scale(0.985);
  opacity: 0.92;
}

.dark-mode .ghost-button {
  border-color: rgba(132, 184, 196, 0.16);
  background: #1C2A31;
  color: #D7E4E8;
}

.dark-mode .page-head,
.dark-mode .settings-head,
.dark-mode .category-head,
.dark-mode .auth-head,
.dark-mode .article-card,
.dark-mode .record-card,
.dark-mode .content-card,
.dark-mode .option-card,
.dark-mode .preview-card,
.dark-mode .auth-panel,
.dark-mode .mode-switch,
.dark-mode .search-box,
.dark-mode .source-card,
.dark-mode .impact-card,
.dark-mode .timeline-card,
.dark-mode .ask-card,
.dark-mode .body-card,
.dark-mode .empty-card,
.dark-mode .hero-card,
.dark-mode .edit-card,
.dark-mode .account-card,
.dark-mode .function-row,
.dark-mode .follow-card,
.dark-mode .menu-card {
  border-color: rgba(132, 184, 196, 0.1) !important;
  background: #162228 !important;
  box-shadow: 0 16rpx 42rpx rgba(10, 18, 22, 0.24) !important;
}

.dark-mode .tag {
  background: rgba(132, 184, 196, 0.14);
  color: #84B8C4;
}

.dark-mode,
.dark-mode.page,
.dark-mode.ask-page,
.dark-mode.settings-page {
  background:
    radial-gradient(ellipse 90% 320rpx at 50% 0%, rgba(132, 184, 196, 0.03) 0%, rgba(132, 184, 196, 0) 100%),
    #111B20 !important;
  color: #ECF2F4 !important;
}

.dark-mode.index-page,
.dark-mode.redirect-page,
.dark-mode.discover-page,
.dark-mode.profile-page,
.dark-mode.category-page,
.dark-mode.search-page,
.dark-mode.auth-page,
.dark-mode.article-page,
.dark-mode.classics-detail-page,
.dark-mode.settings-page,
.dark-mode.list-page,
.dark-mode.record-page {
  background:
    radial-gradient(ellipse 90% 320rpx at 50% 0%, rgba(132, 184, 196, 0.03) 0%, rgba(132, 184, 196, 0) 100%),
    #111B20 !important;
}

.dark-mode .topbar {
  border-color: rgba(132, 184, 196, 0.1) !important;
  background: #162228 !important;
  box-shadow: 0 18rpx 46rpx rgba(10, 18, 22, 0.26) !important;
}

.dark-mode .brand-title,
.dark-mode .page-title,
.dark-mode .section-title,
.dark-mode .content-title,
.dark-mode .content-heading,
.dark-mode .option-title,
.dark-mode .preview-title,
.dark-mode .account-title,
.dark-mode .function-label,
.dark-mode .menu-label,
.dark-mode .feature-title,
.dark-mode .update-title,
.dark-mode .followup-title,
.dark-mode .block-title,
.dark-mode .mini-title,
.dark-mode .section-heading,
.dark-mode .answer-title {
  color: #ECF2F4 !important;
}

.dark-mode .subtle,
.dark-mode .date-text,
.dark-mode .source-line,
.dark-mode .content-body,
.dark-mode .option-desc,
.dark-mode .preview-body,
.dark-mode .account-desc,
.dark-mode .menu-desc,
.dark-mode .setting-value,
.dark-mode .feature-desc,
.dark-mode .feature-tags,
.dark-mode .message-label,
.dark-mode .message-source,
.dark-mode .summary-text,
.dark-mode .section-body,
.dark-mode .answer-text {
  color: #A8B7BC !important;
}

.dark-mode .card,
.dark-mode .search-box,
.dark-mode .prompt-card,
.dark-mode .followup-card,
.dark-mode .composer,
.dark-mode .composer-input,
.dark-mode .summary-card,
.dark-mode .answer-box,
.dark-mode .ask-input-row {
  border-color: rgba(132, 184, 196, 0.12) !important;
  background: #1C2A31 !important;
}

.dark-mode .ask-input {
  color: #F4F7FA !important;
}

.dark-mode .composer-input {
  color: #ECF2F4 !important;
}

.dark-mode .topic-pill,
.dark-mode .function-icon-wrap,
.dark-mode .followup-chip,
.dark-mode .tool-button,
.dark-mode .impact-tag,
.dark-mode .question-chip,
.dark-mode .source-level {
  background: #22333B !important;
  color: #84B8C4 !important;
}

/* Font enlargement pass: auxiliary text only. Titles, pills, cards, eyebrows and buttons keep their UI sizing. */
.subtle,
.date-text,
.source-line,
.section-note,
.page-end,
.meta,
.read-time,
.hero-copy,
.hero-desc,
.hero-foot-item,
.console-desc,
.search-hint,
.banner-desc,
.topic-desc,
.quote-source,
.quote-subtitle,
.quote-body,
.progress-desc,
.relation-label,
.relation-text,
.summary-note,
.summary-text,
.ask-desc,
.timeline-step,
.classic-desc,
.classic-meta,
.classic-source,
.feature-desc,
.feature-tags,
.article-desc,
.book-desc,
.block-body,
.block-label,
.chapter-summary,
.paragraph,
.content-body,
.option-desc,
.option-meta,
.preview-body,
.preview-status,
.sample-small,
.account-desc,
.ask-input,
.sync-row,
.field-label,
.chat-state,
.group-desc,
.group-count,
.menu-desc,
.setting-value,
.agree-text,
.security-line,
.channel-label,
.catalog-count,
.cover-imprint,
.page-label,
.read-meta,
.source-label,
.source-link,
.read-date,
.result-note,
.meta-label,
.meta-value,
.message-label,
.message-source,
.message-thinking,
.message.context .message-text,
.prompt-text,
.source-head,
.source-text,
.answer-text,
.empty-desc,
.step-desc,
.level-desc,
.record-time,
.top-state,
.paper-header,
.paper-footer,
.progress-chapter,
.progress-text {
  font-size: 28rpx !important;
}

.source-line,
.date-text,
.section-note,
.read-time,
.meta,
.search-hint,
.topic-desc,
.quote-source,
.quote-subtitle,
.relation-label,
.summary-note,
.ask-desc,
.classic-meta,
.classic-source,
.option-meta,
.preview-status,
.ask-input,
.field-label,
.chat-state,
.group-count,
.agree-text,
.security-line,
.channel-label,
.catalog-count,
.cover-imprint,
.page-label,
.read-meta,
.source-label,
.source-link,
.read-date,
.result-note,
.meta-label,
.meta-value,
.message-label,
.message-source,
.message-thinking,
.source-head,
.source-text,
.record-time,
.top-state,
.paper-header,
.paper-footer,
.progress-chapter,
.progress-text {
  font-size: 26rpx !important;
}

.content-body,
.section-body,
.summary-text,
.timeline-step,
.message.context .message-text,
.prompt-text,
.paragraph,
.preview-body,
.quote-body,
.block-body {
  font-size: 32rpx !important;
}

.font-small .subtle,
.font-small .date-text,
.font-small .source-line,
.font-small .section-note,
.font-small .page-end,
.font-small .meta,
.font-small .read-time,
.font-small .hero-copy,
.font-small .hero-desc,
.font-small .hero-foot-item,
.font-small .console-desc,
.font-small .search-hint,
.font-small .banner-desc,
.font-small .topic-desc,
.font-small .quote-source,
.font-small .quote-subtitle,
.font-small .quote-body,
.font-small .progress-desc,
.font-small .relation-label,
.font-small .relation-text,
.font-small .summary-note,
.font-small .summary-text,
.font-small .ask-desc,
.font-small .timeline-step,
.font-small .classic-desc,
.font-small .classic-meta,
.font-small .classic-source,
.font-small .feature-desc,
.font-small .feature-tags,
.font-small .article-desc,
.font-small .book-desc,
.font-small .block-body,
.font-small .block-label,
.font-small .chapter-summary,
.font-small .paragraph,
.font-small .content-body,
.font-small .option-desc,
.font-small .option-meta,
.font-small .preview-body,
.font-small .preview-status,
.font-small .sample-small,
.font-small .account-desc,
.font-small .ask-input,
.font-small .sync-row,
.font-small .field-label,
.font-small .chat-state,
.font-small .group-desc,
.font-small .group-count,
.font-small .menu-desc,
.font-small .setting-value,
.font-small .agree-text,
.font-small .security-line,
.font-small .channel-label,
.font-small .catalog-count,
.font-small .cover-imprint,
.font-small .page-label,
.font-small .read-meta,
.font-small .source-label,
.font-small .source-link,
.font-small .read-date,
.font-small .result-note,
.font-small .meta-label,
.font-small .meta-value,
.font-small .message-label,
.font-small .message-source,
.font-small .message-thinking,
.font-small .message.context .message-text,
.font-small .prompt-text,
.font-small .source-head,
.font-small .source-text,
.font-small .answer-text,
.font-small .empty-desc,
.font-small .step-desc,
.font-small .level-desc,
.font-small .record-time,
.font-small .top-state,
.font-small .paper-header,
.font-small .paper-footer,
.font-small .progress-chapter,
.font-small .progress-text {
  font-size: 26rpx !important;
}

.font-large .subtle,
.font-large .date-text,
.font-large .source-line,
.font-large .section-note,
.font-large .page-end,
.font-large .meta,
.font-large .read-time,
.font-large .hero-copy,
.font-large .hero-desc,
.font-large .hero-foot-item,
.font-large .console-desc,
.font-large .search-hint,
.font-large .banner-desc,
.font-large .topic-desc,
.font-large .quote-source,
.font-large .quote-subtitle,
.font-large .quote-body,
.font-large .progress-desc,
.font-large .relation-label,
.font-large .relation-text,
.font-large .summary-note,
.font-large .summary-text,
.font-large .ask-desc,
.font-large .timeline-step,
.font-large .classic-desc,
.font-large .classic-meta,
.font-large .classic-source,
.font-large .feature-desc,
.font-large .feature-tags,
.font-large .article-desc,
.font-large .book-desc,
.font-large .block-body,
.font-large .block-label,
.font-large .chapter-summary,
.font-large .paragraph,
.font-large .content-body,
.font-large .option-desc,
.font-large .option-meta,
.font-large .preview-body,
.font-large .preview-status,
.font-large .sample-small,
.font-large .account-desc,
.font-large .ask-input,
.font-large .sync-row,
.font-large .field-label,
.font-large .chat-state,
.font-large .group-desc,
.font-large .group-count,
.font-large .menu-desc,
.font-large .setting-value,
.font-large .agree-text,
.font-large .security-line,
.font-large .channel-label,
.font-large .catalog-count,
.font-large .cover-imprint,
.font-large .page-label,
.font-large .read-meta,
.font-large .source-label,
.font-large .source-link,
.font-large .read-date,
.font-large .result-note,
.font-large .meta-label,
.font-large .meta-value,
.font-large .message-label,
.font-large .message-source,
.font-large .message-thinking,
.font-large .message.context .message-text,
.font-large .prompt-text,
.font-large .source-head,
.font-large .source-text,
.font-large .answer-text,
.font-large .empty-desc,
.font-large .step-desc,
.font-large .level-desc,
.font-large .record-time,
.font-large .top-state,
.font-large .paper-header,
.font-large .paper-footer,
.font-large .progress-chapter,
.font-large .progress-text {
  font-size: 30rpx !important;
}

.font-large .content-body,
.font-large .section-body,
.font-large .summary-text,
.font-large .timeline-step,
.font-large .message.context .message-text,
.font-large .prompt-text,
.font-large .paragraph,
.font-large .preview-body,
.font-large .quote-body,
.font-large .block-body {
  font-size: 34rpx !important;
}

/* Shared mobile design tokens and cross-page interaction polish (Celadon & Ink Press). */
:root {
  --jw-ink: #182A2C;
  --jw-muted: #5F7072;
  --jw-blue: #1F5F62;
  --jw-blue-dark: #154547;
  --jw-gold: #B89352;
  --jw-paper: #F2F3EE;
  --jw-mist: #E7ECE8;
  --jw-line: rgba(24, 42, 44, 0.07);
  --jw-focus: rgba(31, 95, 98, .18);
  --jw-focus-strong: rgba(31, 95, 98, .22);
  --jw-focus-halo: rgba(31, 95, 98, .08);
  --jw-surface-page: #F2F3EE;
  --jw-surface-card: #F7F8F4;
  --jw-surface-float: #FCFDFB;
  --jw-surface-overlay: #FFFFFF;
  --jw-serif: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
}

page {
  text-wrap: pretty;
  font-variant-numeric: tabular-nums;
  overflow-x: hidden;
  overflow-x: clip;
}

.page,
.card,
.topbar,
.page-head,
.settings-head,
.category-head,
.auth-head {
  min-width: 0;
}

.page {
  overflow-wrap: anywhere;
}

.brand-title,
.page-title,
.section-title,
.content-title,
.content-heading,
.option-title,
.preview-title,
.account-title,
.feature-title,
.update-title,
.block-title,
.mini-title,
.answer-title,
.section-heading {
  text-wrap: balance;
}

input:focus,
textarea:focus,
.composer-input:focus,
.ask-input:focus,
.search-box:focus,
input:focus-visible,
textarea:focus-visible,
.composer-input:focus-visible,
.ask-input:focus-visible,
.search-box:focus-visible {
  outline: 0;
  border-color: transparent;
  box-shadow: 0 0 0 2rpx var(--jw-focus), 0 0 0 8rpx var(--jw-focus-halo);
  transition: background-color .14s ease, box-shadow .14s ease;
}

button:focus-visible,
[role="button"]:focus-visible,
[tabindex]:focus-visible {
  outline: 0;
  box-shadow: 0 0 0 2rpx var(--jw-focus-strong), 0 0 0 8rpx var(--jw-focus-halo);
}

.icon,
[class$="-icon"],
[class*="-icon-"] { vertical-align: -.125em; }

.dark-mode {
  --jw-surface-page: #111B20;
  --jw-surface-card: #162228;
  --jw-surface-float: #1C2A31;
  --jw-surface-overlay: #22333B;
}

.dark-mode .brand-title,
.dark-mode .page-title,
.dark-mode .section-title,
.dark-mode .content-title,
.dark-mode .content-heading,
.dark-mode .option-title,
.dark-mode .preview-title,
.dark-mode .account-title,
.dark-mode .function-label,
.dark-mode .menu-label,
.dark-mode .feature-title,
.dark-mode .update-title,
.dark-mode .followup-title,
.dark-mode .block-title,
.dark-mode .mini-title,
.dark-mode .section-heading,
.dark-mode .answer-title,
.dark-mode .article-title,
.dark-mode .archive-title {
  font-weight: 500;
}

.dark-mode strong,
.dark-mode b,
.dark-mode .metric-value,
.dark-mode .read-state,
.dark-mode .favorite-text,
.dark-mode .message-label,
.dark-mode .option-value {
  font-weight: 400;
}

.dark-mode {
  font-weight: 300;
}

.dark-mode .card,
.dark-mode .search-box,
.dark-mode .prompt-card,
.dark-mode .followup-card,
.dark-mode .composer,
.dark-mode .composer-input,
.dark-mode .summary-card,
.dark-mode .answer-box,
.dark-mode .ask-input-row {
  border-color: rgba(132, 184, 196, 0.1);
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: .01ms !important;
    animation-iteration-count: 1 !important;
    scroll-behavior: auto !important;
    transition-duration: .01ms !important;
  }
}
</style>
