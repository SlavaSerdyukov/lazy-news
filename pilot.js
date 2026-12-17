const feed = document.querySelector('section')
const end = document.querySelector('footer')
const buttons = document.querySelectorAll('button')
let ru = true
let generation = 0
let expiry
let previous = ''
let snapshot
let deadline = 0

function node(tag, text) {
  const el = document.createElement(tag)
  el.textContent = text
  return el
}

function link(label, url) {
  const el = node('a', label + ' ↗')
  el.href = url
  el.rel = 'noreferrer noopener'
  return el
}

function card(item, fixture) {
  const source = fixture ? /^https:\/\/fixture\.invalid\/releases\/demo[0-9]{4}\/$/
    : /^https:\/\/www\.eso\.org\/public\/news\/eso[0-9]{4}\/$/
  const license = fixture ? 'https://fixture.invalid/license' : 'https://creativecommons.org/licenses/by/4.0/'
  if (typeof item.source !== 'string' || !source.test(item.source) || item.license !== license ||
      typeof item.assisted !== 'boolean' ||
      ![item.ru, item.en, item.credit, item.author, item.published].every(v => typeof v === 'string' && v.trim())) {
    throw Error()
  }
  const article = document.createElement('article')
  const art = node('div', '')
  art.className = 'sky'
  art.setAttribute('aria-hidden', 'true')
  const figure = document.createElement('figure')
  figure.append(art, node('figcaption', ru ? 'Иллюстрация · не фото события'
    : 'Illustration · not a news photograph'))
  const date = node('time', (ru ? 'Опубликовано ' : 'Published ') + item.published)
  date.dateTime = item.published
  const changes = ru ? 'Сокращено и переведено' : 'Abridged and translated'
  const ai = ru ? ' · С помощью ИИ' : ' · AI-assisted'
  const by = item.author === item.credit ? item.credit : item.credit + ' · ' + item.author
  const links = document.createElement('nav')
  links.append(link(ru ? 'Источник' : 'Source', item.source),
    link(fixture ? (ru ? 'Тестовая лицензия' : 'Test license') : 'CC BY 4.0', license))
  article.append(figure, node('strong', by), date, node('p', ru ? item.ru : item.en),
    node('small', changes + (item.assisted ? ai : '')), links)
  return article
}

function clearEdition() {
  clearTimeout(expiry)
  previous = ''
  snapshot = null
  feed.replaceChildren()
  end.textContent = ru ? 'Выпуск недоступен' : 'Edition unavailable'
}

function render({date, synthetic, cards}) {
  const key = JSON.stringify([ru, date, synthetic, cards])
  if (key !== previous) {
    const label = synthetic ? (ru ? 'Вымысел · ' : 'Fiction · ') : ''
    feed.replaceChildren(node('time', label + date), ...cards.map(c => card(c, synthetic)))
    end.textContent = ru ? 'На этом всё' : 'End of briefing'
    previous = key
  }
}

async function refresh() {
  const request = ++generation
  if (document.hidden) return clearEdition()
  const start = performance.now()
  try {
    const response = await fetch('/api/pilot', {cache: 'no-store', signal: AbortSignal.timeout(3000)})
    if (!response.ok) throw Error()
    const data = await response.json()
    if (request !== generation) return
    const {date, synthetic, cards, ttl_ms: ttl} = data
    if (typeof synthetic !== 'boolean' || !Array.isArray(cards) || !cards.length || cards.length > 8 ||
        !Number.isInteger(ttl) || ttl < 1 || ttl > 6000 || !/^\d{4}-\d{2}-\d{2}$/.test(date)) throw Error()
    deadline = start + ttl
    snapshot = data
    render(data)
    const remaining = ttl - (performance.now() - start)
    if (remaining <= 0) throw Error()
    clearTimeout(expiry)
    expiry = setTimeout(clearEdition, remaining)
  } catch {
    if (request === generation) clearEdition()
  }
}

function language(lang) {
  ru = lang === 'ru'
  document.documentElement.lang = lang
  buttons.forEach(b => b.setAttribute('aria-pressed', b.lang === lang))
  document.querySelector('h1').textContent = ru ? 'Выпуск дня' : 'Daily briefing'
  document.querySelector('aside').textContent = ru
    ? 'Закрытый пилот · Ограниченный выбор источников, без полного обзора мировых новостей'
    : 'Private pilot · Limited sources, not a complete world news roundup'
  if (snapshot && performance.now() < deadline) {
    render(snapshot)
  } else {
    clearEdition()
    end.textContent = '…'
  }
  refresh()
}

buttons.forEach(b => b.onclick = () => language(b.lang))
document.addEventListener('visibilitychange', refresh)
window.addEventListener('pagehide', () => { ++generation; clearEdition() })
window.addEventListener('pageshow', event => { if (event.persisted) refresh() })
setInterval(refresh, 3500)
language('ru')
