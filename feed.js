const select = s => document.querySelector(s)
const buttons = document.querySelectorAll('button')
const feed = select('section')
let version = 0

function element(tag, text) {
  const node = document.createElement(tag)
  node.textContent = text
  return node
}

async function show(lang) {
  const request = ++version
  const ru = lang === 'ru'
  document.documentElement.lang = lang
  localizeTheme(lang)
  buttons.forEach(b => b.setAttribute('aria-pressed', b.lang === lang))
  select('h1').textContent = ru ? 'Мир за день' : 'World briefing'
  select('aside').textContent = ru ? 'Демо · Все события вымышлены' : 'Demo · All events are fictional'
  feed.replaceChildren()
  const end = select('footer')
  end.textContent = '…'
  try {
    const response = await fetch('/api/day?lang=' + lang)
    const data = await response.json()
    if (request !== version) return
    if (!response.ok || data.demo !== true || data.language !== lang) throw Error()
    const cards = data.events.map((event, i) => {
      if (!['rail', 'sea', 'sky'].includes(event.id) || event.source !== '/source/' + event.id) throw Error()
      const card = element('article', '')
      const art = element('div', '')
      art.className = event.id
      art.setAttribute('aria-hidden', 'true')
      const figure = document.createElement('figure')
      figure.append(art, element('figcaption', ru ? 'Иллюстрация · не фото события'
        : 'Illustration · not a news photograph'))
      const time = element('time', event.published.slice(0, 16).replace('T', ' · ') + ' UTC')
      time.dateTime = event.published
      const link = element('a', ru ? 'Демо-источник ↗' : 'Demo source ↗')
      link.href = event.source
      const bar = element('small', '')
      bar.append(time, element('span', (ru ? 'Вымысел' : 'Fiction') + ' · 0' + (i + 1)))
      card.append(figure, bar, element('p', event.summary), link)
      return card
    })
    feed.replaceChildren(...cards)
    end.textContent = ru ? 'На этом всё' : 'End of briefing'
  } catch {
    if (request === version) end.textContent = ru ? 'Ошибка загрузки. Нажмите RU.' : 'Load failed. Tap EN.'
  }
}

buttons.forEach(b => b.onclick = () => show(b.lang))
show('ru')
