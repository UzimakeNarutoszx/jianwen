export function isDarkMode() {
  return !!uni.getStorageSync('jianwen_dark_mode')
}

export function applyStatusBarTheme(darkMode = isDarkMode()) {
  // #ifdef APP-PLUS
  if (typeof plus !== 'undefined' && plus.navigator && typeof plus.navigator.setStatusBarStyle === 'function') {
    plus.navigator.setStatusBarStyle(darkMode ? 'light' : 'dark')
  }
  // #endif
  if (typeof uni !== 'undefined' && typeof uni.setNavigationBarColor === 'function') {
    uni.setNavigationBarColor({
      frontColor: darkMode ? '#ffffff' : '#000000',
      backgroundColor: darkMode ? '#111B20' : '#F2F3EE',
      fail() {}
    })
  }
}

export function applyTabBarTheme(darkMode = isDarkMode()) {
  applyStatusBarTheme(darkMode)
  if (typeof uni.setTabBarStyle !== 'function') {
    return
  }

  // 非 tabBar 页面（分类、搜索、收藏等）调用会失败，静默忽略即可
  uni.setTabBarStyle({
    color: darkMode ? '#8FA2B2' : '#8A949E',
    selectedColor: darkMode ? '#84B8C4' : '#1F5F7A',
    backgroundColor: darkMode ? '#162228' : '#FFFFFF',
    borderStyle: darkMode ? 'black' : 'white',
    fail() {}
  })
}
