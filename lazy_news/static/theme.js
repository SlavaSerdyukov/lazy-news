// Preferences are local to this origin. The reader also works without storage.
function localizeTheme(lang) {
  const control = document.querySelector('#theme')
  const ru = lang === 'ru'
  control.setAttribute('aria-label', ru ? 'Тема' : 'Theme')
  const labels = ru ? ['Системная', 'Светлая', 'Тёмная'] : ['System', 'Light', 'Dark']
  labels.forEach((label, i) => { control.options[i].textContent = label })
}

{
  const control = document.querySelector('#theme')
  const system = matchMedia('(prefers-color-scheme: dark)')
  const key = 'lazy-news-theme'
  try {
    const saved = localStorage.getItem(key)
    if (saved === 'dark' || saved === 'light') control.value = saved
  } catch { /* Use system colors when storage is blocked. */ }

  function applyTheme() {
    const dark = control.value === 'dark' || (control.value === 'system' && system.matches)
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  }
  control.addEventListener('change', () => {
    applyTheme()
    try {
      if (control.value === 'system') localStorage.removeItem(key)
      else localStorage.setItem(key, control.value)
    } catch { /* Keep the choice for this page. */ }
  })
  system.addEventListener('change', applyTheme)
  applyTheme()
}
