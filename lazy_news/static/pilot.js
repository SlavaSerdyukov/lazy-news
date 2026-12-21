const feed = document.querySelector('section')
const end = document.querySelector('footer')
const buttons = document.querySelectorAll('button')
const days = document.documentElement.hasAttribute('data-fiction-days') ? node('div', '') : null
let yesterday = false
let ru = true
let generation = 0
let expiry
let previous = ''
let snapshot
let deadline = 0
let loadedAt = 0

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

const earth = /^https:\/\/science\.nasa\.gov\/earth\/earth-observatory\/[a-z0-9]+(?:-[a-z0-9]+)+\/$/

function attachImage(figure, item, fixture) {
  const image = item.image
  if (!image) return
  const nasa = !fixture && earth.test(item.source)
  const pattern = fixture ? /^https:\/\/fixture\.invalid\/images\/(demo[0-9]{4})[a-z]\/$/
    : /^https:\/\/www\.eso\.org\/public\/images\/(eso[0-9]{4})[a-z]\/$/
  if (typeof image.id !== 'string' || !/^[a-f0-9]{64}$/.test(image.id) ||
      typeof image.page !== 'string' || (nasa ? image.page !== item.source : pattern.exec(image.page)?.[1] !== item.source.split('/').at(-2)) ||
      !Number.isInteger(image.lifetime) || image.lifetime > 86400000 ||
      ![image.creator, image.credit, image.alt_ru, image.alt_en].every(v => typeof v === 'string' && v.trim())) return

  const fallback = Array.from(figure.children)
  const photo = document.createElement('img')
  photo.alt = ru ? image.alt_ru : image.alt_en
  const caption = document.createElement('figcaption')
  caption.append(node('b', image.credit))
  if (image.creator !== image.credit) caption.append(node('small', image.creator))
  if (nasa) caption.append(node('small', (ru ? 'Дата съёмки ' : 'Acquired ') + image.captured))
  const format = image.jpeg ? 'JPEG → PNG' : 'PNG'
  const resize = image.jpeg === 'half' ? (ru ? ' · уменьшено вдвое' : ' · half size') : ''
  const details = format + resize + (ru ? ' · без обрезки · метаданные удалены'
    : ' · uncropped · metadata removed')
  caption.append(node('small', details), link(ru ? 'Изображение' : 'Image', image.page),
    link(fixture ? (ru ? 'Тестовая лицензия' : 'Test license') : nasa ? 'NASA media terms' : 'CC BY 4.0', item.license))
  const until = loadedAt + image.lifetime
  photo.onload = () => {
    if (performance.now() < until && figure.isConnected) figure.replaceChildren(photo, caption)
  }
  photo.onerror = () => figure.replaceChildren(...fallback)
  if (until <= performance.now()) return
  if (image.lifetime <= 12000) setTimeout(() => figure.replaceChildren(...fallback), until - performance.now())
  photo.src = '/media/' + image.id
}

function evidence(article, item, fixture, trade) {
  if (!trade && !item.documents) return
  const refs = item.documents
  if ((!trade && !fixture) || !Array.isArray(refs) || !refs.length || refs.length > 2) throw Error()
  article.append(node('small', ru ? 'Документы участников · не независимая журналистика'
    : 'Institutional evidence · not independent reporting'))
  for (const ref of refs) {
    let label
    if (fixture && ref.kind === 'test' && /^https:\/\/registry\.invalid\/records\/[0-9]{4}$/.test(ref.url)) {
      label = 'Fixture'
    } else if (trade && ref.kind === 'receipt' &&
        /^https:\/\/data\.consilium\.europa\.eu\/doc\/document\/ST-[1-9][0-9]{3,4}-[0-9]{4}-INIT\/en\/pdf$/.test(ref.url)) {
      label = ru ? 'Получено · PDF' : 'Received · PDF'
    } else if (trade && ref.kind === 'procedure' &&
        /^https:\/\/www\.dfat\.gov\.au\/trade\/agreements\/not-yet-in-force\/[a-z0-9-]+\/next-steps$/.test(ref.url)) {
      label = ru ? 'Порядок действий · проверено' : 'Procedure · checked'
    } else throw Error()
    article.append(link(ref.issuer + ' · ' + label + ' ' + ref.date, ref.url))
  }
}

function card(item, fixture) {
  let source = fixture ? /^https:\/\/fixture\.invalid\/releases\/demo[0-9]{4}\/$/
    : /^https:\/\/www\.eso\.org\/public\/news\/eso[0-9]{4}\/$/
  let license = fixture ? 'https://fixture.invalid/license' : 'https://creativecommons.org/licenses/by/4.0/'
  const fed = /^https:\/\/www\.federalreserve\.gov\/newsevents\/pressreleases\/monetary[0-9]{8}a\.htm$/
  const bls = /^https:\/\/www\.bls\.gov\/news\.release\/archives\/empsit_[0-9]{8}\.htm$/
  const canada = /^https:\/\/www150\.statcan\.gc\.ca\/n1\/daily-quotidien\/([0-9]{6})\/dq\1[a-z]-eng\.htm$/
  const uk = /^https:\/\/www\.gov\.uk\/government\/statistics\/((?:energy-trends-and-prices-statistical-release-[0-9]{1,2}-[a-z]+|housing-supply-indicators-of-new-supply-england-[a-z]+-to-[a-z]+)-[0-9]{4})\/\1$/
  const daily = !fixture && (canada.test(item.source) || uk.test(item.source))
  const facts = !fixture && (fed.test(item.source) || bls.test(item.source))
  const nasa = !fixture && earth.test(item.source)
  const commission = /^https:\/\/policy\.trade\.ec\.europa\.eu\/news\/[a-z0-9]+(?:-[a-z0-9]+)*-[0-9]{4}-[0-9]{2}-[0-9]{2}_en$/
  const trade = !fixture && commission.test(item.source)
  const release = /^https:\/\/esawebb\.org\/news\/weic([0-9]{2})[0-9]{2}\/$/
  const webb = !fixture && release.test(item.source)
  if (webb) {
    if (item.credit !== 'ESA/Webb' || item.author !== item.credit || !item.event ||
        item.status !== 'preliminary' || 'image' in item || 'metric' in item ||
        release.exec(item.source)[1] !== item.published.slice(2, 4) ||
        !item.en.startsWith('ESA/Webb reports evidence consistent with ') ||
        !item.ru.startsWith('По данным ESA/Webb, наблюдения согласуются с гипотезой о ')) throw Error()
    source = release
  } else if (trade) {
    source = commission
  } else if (nasa) {
    source = earth
    license = 'https://www.nasa.gov/nasa-brand-center/images-and-media/'
  } else if (daily) {
    source = canada.test(item.source) ? canada : uk
    license = source === canada ? 'https://www.statcan.gc.ca/en/terms-conditions/open-licence'
      : 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
  } else if (facts) {
    source = fed.test(item.source) ? fed : bls
    license = source === fed ? 'https://www.federalreserve.gov/disclaimer.htm'
      : 'https://www.bls.gov/opub/copyright-information.htm'
  }
  if (typeof item.source !== 'string' || !source.test(item.source) || item.license !== license ||
      typeof item.assisted !== 'boolean' ||
      ![item.ru, item.en, item.credit, item.author, item.published].every(v => typeof v === 'string' && v.trim())) {
    throw Error()
  }
  const article = document.createElement('article')
  const art = node('div', '')
  // Fixed motifs only. No issuer text, URLs or claim values enter the artwork.
  if (daily || facts || trade || (fixture && item.metric)) art.className = 'exchange'
  else if (nasa || (fixture && item.event)) art.className = 'terrain'
  else art.className = 'orbit'
  art.setAttribute('aria-hidden', 'true')
  const figure = document.createElement('figure')
  figure.append(art, node('figcaption', ru ? 'Иллюстрация · не фото события'
    : 'Illustration · not a news photograph'))
  if (!webb && !trade && !facts && !daily) attachImage(figure, item, fixture)
  const date = node('time', (ru ? 'Опубликовано ' : 'Published ') + item.published)
  date.dateTime = item.published
  const changes = webb ? (ru ? 'Краткий пересказ и перевод' : 'Summarized and translated')
    : item.metric || item.event ? (ru ? 'Редакционная сводка по данным источника' : 'Original summary of source data') : ru ? 'Сокращено и переведено' : 'Abridged and translated'
  const ai = ru ? ' · С помощью ИИ' : ' · AI-assisted'
  const by = item.author === item.credit ? item.credit : item.credit + ' · ' + item.author
  const links = document.createElement('nav')
  let terms = 'CC BY 4.0'
  if (nasa) terms = 'NASA media terms'
  if (fixture) terms = ru ? 'Тестовая лицензия' : 'Test license'
  if (facts) terms = ru ? 'Условия' : 'Terms'
  if (daily) terms = source === canada ? 'Statistics Canada Open Licence' : 'OGL v3.0'
  links.append(link(ru ? 'Источник' : 'Source', item.source), link(terms, license))
  const status = item.status === 'estimate' ? (ru ? 'Оценка' : 'Estimate')
    : item.status === 'preliminary' ? (ru ? 'Предварительно' : 'Preliminary')
      : (ru ? 'По данным источника' : 'Source report')
  const update = item.updated ? (ru ? ' · Обновлено' : ' · Updated') : ''
  const checked = node('small', (ru ? 'Источник проверен ' : 'Source checked ') + item.verified + ' · ' + status + update)
  article.append(figure, node('strong', by), date, checked, node('p', ru ? item.ru : item.en),
    node('small', changes + (item.assisted ? ai : '')), links)
  if (!daily && !fixture && !item.event) article.prepend(node('strong', ru ? 'Контекст · не новость дня' : 'Context · not daily news'))
  if (daily && source === canada) {
    const title = item.metric === 'prices' ? 'Industrial product and raw materials price indexes'
      : "Canada’s international transactions in securities"
    article.append(node('small', 'Adapted from Statistics Canada, ' + title + ', ' + item.period +
      '. This does not constitute an endorsement by Statistics Canada of this product.'))
  }
  if (daily && source === uk) article.append(node('small', 'Contains public sector information licensed under the Open Government Licence v3.0.'))
  evidence(article, item, fixture, trade)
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
  const key = JSON.stringify([ru, date, synthetic, cards],
    (k, v) => k === 'lifetime' && v > 12000 ? 'valid' : v)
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
    const response = await fetch(yesterday ? '/api/yesterday' : '/api/pilot', {cache: 'no-store', signal: AbortSignal.timeout(3000)})
    if (!response.ok) throw Error()
    const data = await response.json()
    if (request !== generation) return
    const {date, synthetic, cards, ttl_ms: ttl} = data
    if (days && synthetic !== true) throw Error()
    if (typeof synthetic !== 'boolean' || !Array.isArray(cards) || !cards.length || cards.length > 8 ||
        !Number.isInteger(ttl) || ttl < 1 || ttl > 6000 || !/^\d{4}-\d{2}-\d{2}$/.test(date)) throw Error()
    loadedAt = start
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

function labelDays() {
  if (!days) return
  days.setAttribute('aria-label', ru ? 'День выпуска · UTC' : 'Edition day · UTC')
  const labels = ru ? ['Сегодня', 'Вчера'] : ['Today', 'Yesterday']
  Array.from(days.children).forEach((button, i) => {
    button.textContent = labels[i]
    button.setAttribute('aria-pressed', String(i === Number(yesterday)))
  })
}

if (days) {
  days.className = 'days'
  days.setAttribute('role', 'group')
  for (const prior of [false, true]) {
    const button = node('button', '')
    button.onclick = () => {
      if (yesterday === prior) return
      yesterday = prior
      clearEdition()
      end.textContent = '…'
      labelDays()
      refresh()
    }
    days.append(button)
  }
  document.querySelector('aside').after(days)
  end.setAttribute('role', 'status')
}

function language(lang) {
  ru = lang === 'ru'
  document.documentElement.lang = lang
  localizeTheme(lang)
  buttons.forEach(b => b.setAttribute('aria-pressed', b.lang === lang))
  document.querySelector('h1').textContent = ru ? 'Выпуск дня' : 'Daily briefing'
  document.querySelector('aside').textContent = ru
    ? 'Закрытый пилот · Ограниченный выбор источников, без полного обзора мировых новостей'
    : 'Private pilot · Limited sources, not a complete world news roundup'
  if (days) {
    labelDays()
    document.querySelector('aside').textContent = ru ? 'Вымысел · Учебные выпуски · UTC' : 'Fiction · Practice editions · UTC'
  }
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
