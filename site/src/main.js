import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { MotionPathPlugin } from 'gsap/MotionPathPlugin'
import Lenis from 'lenis'

gsap.registerPlugin(ScrollTrigger, MotionPathPlugin)

const $ = (s, r = document) => r.querySelector(s)
const $$ = (s, r = document) => [...r.querySelectorAll(s)]
const SVG = 'http://www.w3.org/2000/svg'
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches
const narrow = () => innerWidth <= 960
const topH = () => $('.top').offsetHeight
// where a scrolly step becomes active; lower on phones, where the figure sits above the steps
const LINE = () => (narrow() ? '82%' : '62%')
const svgEl = (tag, attrs = {}, parent) => {
  const el = document.createElementNS(SVG, tag)
  for (const k in attrs) el.setAttribute(k, attrs[k])
  if (parent) parent.append(el)
  return el
}

/* ───────────────────────── smooth scroll */
let lenis = null
if (!reduce) {
  lenis = new Lenis({ lerp: 0.12, wheelMultiplier: 1 })
  lenis.on('scroll', ScrollTrigger.update)
  gsap.ticker.add((t) => lenis.raf(t * 1000))
  gsap.ticker.lagSmoothing(0)
}
function goTo(el) {
  const y = el.getBoundingClientRect().top + scrollY - topH() - 12
  if (lenis) lenis.scrollTo(y, { duration: 1.1 })
  else scrollTo({ top: y })
}
document.addEventListener('click', (e) => {
  const a = e.target.closest('a[href^="#"]')
  if (!a) return
  const id = a.getAttribute('href').slice(1)
  const el = id ? document.getElementById(id) : null
  if (!el) return
  e.preventDefault()
  closeMenu()
  goTo(el)
  history.replaceState(null, '', `#${id}`)
})

/* ───────────────────────── theme */
$('.theme-btn').addEventListener('click', () => {
  const root = document.documentElement
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches
  root.dataset.theme = dark ? 'light' : 'dark'
  try { localStorage.setItem('tdq-docs-theme', root.dataset.theme) } catch (e) { /* storage blocked */ }
})

/* ───────────────────────── mobile menu */
const side = $('.side')
const scrim = $('.scrim')
const menuBtn = $('.menu-btn')
function openMenu() {
  side.classList.add('open')
  menuBtn.setAttribute('aria-expanded', 'true')
  scrim.hidden = false
  requestAnimationFrame(() => scrim.classList.add('on'))
}
function closeMenu() {
  if (!side.classList.contains('open')) return
  side.classList.remove('open')
  menuBtn.setAttribute('aria-expanded', 'false')
  scrim.classList.remove('on')
  setTimeout(() => { scrim.hidden = true }, 300)
}
menuBtn.addEventListener('click', () => (side.classList.contains('open') ? closeMenu() : openMenu()))
scrim.addEventListener('click', closeMenu)

/* ───────────────────────── scroll spy, crumb, pager, progress */
const sections = $$('.doc .sec')
const links = new Map($$('.grp a').map((a) => [a.getAttribute('href').slice(1), a]))
const ind = $('.side-ind')
const crumb = $('.crumb')
const pagerPrev = $('.pg.prev')
const pagerNext = $('.pg.next')
const progress = $('.read-progress span')
let current = null

function placeIndicator() {
  const a = current && links.get(current.id)
  if (!a || a.classList.contains('hide') || a.closest('.grp.hide')) { ind.style.opacity = 0; return }
  ind.style.opacity = 1
  ind.style.transform = `translateY(${a.offsetTop}px)`
  ind.style.height = `${a.offsetHeight}px`
}
function setCurrent(sec) {
  if (sec === current) return
  current = sec
  links.forEach((a) => a.classList.toggle('on', a === links.get(sec.id)))
  placeIndicator()
  const a = links.get(sec.id)
  if (a && !side.classList.contains('open')) {
    const r = a.getBoundingClientRect()
    const sr = side.getBoundingClientRect()
    if (r.top < sr.top + 40 || r.bottom > sr.bottom - 40) side.scrollTo({ top: a.offsetTop - side.clientHeight / 2, behavior: 'smooth' })
  }
  crumb.classList.add('swap')
  setTimeout(() => {
    $('.crumb-group').textContent = sec.dataset.group
    $('.crumb-page').textContent = sec.dataset.title
    crumb.classList.remove('swap')
  }, 180)
  const i = sections.indexOf(sec)
  const prev = sections[i - 1]
  const next = sections[i + 1]
  pagerPrev.classList.toggle('hide', !prev)
  pagerNext.classList.toggle('hide', !next)
  if (prev) { pagerPrev.href = `#${prev.id}`; $('b', pagerPrev).textContent = prev.dataset.title }
  if (next) { pagerNext.href = `#${next.id}`; $('b', pagerNext).textContent = next.dataset.title }
}
function spy() {
  const y = scrollY + topH() + innerHeight * 0.3
  let s = sections[0]
  for (const sec of sections) if (sec.offsetTop <= y) s = sec
  if (scrollY + innerHeight >= document.documentElement.scrollHeight - 4) s = sections[sections.length - 1]
  setCurrent(s)
  const max = document.documentElement.scrollHeight - innerHeight
  progress.style.transform = `scaleX(${max > 0 ? scrollY / max : 0})`
}
let spyQueued = false
addEventListener('scroll', () => {
  if (spyQueued) return
  spyQueued = true
  requestAnimationFrame(() => { spyQueued = false; spy() })
}, { passive: true })
addEventListener('resize', () => { placeIndicator(); spy() })
spy()

/* ───────────────────────── search */
const search = $('.search input')
const texts = new Map(sections.map((s) => [s.id, s.textContent.toLowerCase()]))
function filter() {
  const q = search.value.trim().toLowerCase()
  let any = false
  $$('.grp').forEach((g) => {
    let shown = 0
    $$('a', g).forEach((a) => {
      const id = a.getAttribute('href').slice(1)
      const hit = !q || a.textContent.toLowerCase().includes(q) || (texts.get(id) || '').includes(q)
      a.classList.toggle('hide', !hit)
      if (hit) shown++
    })
    g.classList.toggle('hide', shown === 0)
    if (shown) any = true
  })
  $('.side-empty').hidden = any
  placeIndicator()
}
search.addEventListener('input', () => {
  filter()
  if (narrow() && search.value) openMenu()
})
search.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    const a = $$('.grp a').find((x) => !x.classList.contains('hide'))
    if (a) { a.click(); search.blur() }
  } else if (e.key === 'Escape') {
    search.value = ''
    filter()
    search.blur()
  }
})
document.addEventListener('keydown', (e) => {
  if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); search.focus() }
  if (e.key === 'Escape') closeMenu()
})

/* ───────────────────────── word reveals, generic reveals, counters */
function splitWords(el) {
  const walk = (node) => {
    ;[...node.childNodes].forEach((n) => {
      if (n.nodeType === 3) {
        const frag = document.createDocumentFragment()
        n.textContent.split(/(\s+)/).forEach((part) => {
          if (!part) return
          if (/^\s+$/.test(part)) { frag.append(document.createTextNode(part)); return }
          const w = document.createElement('span')
          w.className = 'wd'
          const inner = document.createElement('span')
          inner.textContent = part
          w.append(inner)
          frag.append(w)
        })
        n.replaceWith(frag)
      } else if (n.nodeType === 1) walk(n)
    })
  }
  walk(el)
  return $$('.wd > span', el)
}

if (!reduce) {
  $$('.doc h1, .doc h2').forEach((h) => {
    const words = splitWords(h)
    gsap.from(words, {
      yPercent: 115, duration: 1, ease: 'power4.out', stagger: 0.05,
      scrollTrigger: { trigger: h, start: 'top 88%', once: true },
    })
  })

  const R = [
    '.sec > p', '.sec > h3', '.sec > .callout', '.mini', '.four li', '.sig', '.tbl', '.ep', '.g', '.rail', '.lim',
    '.ind-c', '.bs', '.scr', '.rc-col', '.checks li', '.cmp-r', '.cmp-h', '.faq details', '.term', '.sec > pre.code',
    '.stat-row', '.hero-fig', '.twice', '.arch', '.seq-wrap', '.meter', '.chart', '.sweep', '.stack-chart', '.tree',
    '.tt-wrap', '.scen', '.abl', '.nexts li', '.cta-mark', '.pager',
  ].join(',')
  const els = $$(R)
  els.forEach((e) => e.setAttribute('data-reveal', ''))
  ScrollTrigger.batch(els, {
    start: 'top 92%',
    once: true,
    onEnter: (batch) => gsap.to(batch, {
      opacity: 1, y: 0, duration: 0.8, ease: 'power3.out', stagger: 0.06, overwrite: true,
      onComplete() { batch.forEach((b) => { b.removeAttribute('data-reveal'); gsap.set(b, { clearProps: 'opacity,transform' }) }) },
    }),
  })
}

function countUp(el, delay = 0) {
  const to = parseFloat(el.dataset.count)
  const dec = parseInt(el.dataset.dec || '0', 10)
  const fmt = (v) => v.toFixed(dec)
  if (reduce || to === 0) { el.textContent = fmt(to); return }
  const o = { v: 0 }
  gsap.to(o, { v: to, duration: 1.6, delay, ease: 'power3.out', onUpdate: () => { el.textContent = fmt(o.v) } })
}
$$('[data-count]').forEach((el, i) => {
  ScrollTrigger.create({ trigger: el, start: 'top 92%', once: true, onEnter: () => countUp(el, (i % 4) * 0.08) })
})

/* ───────────────────────── hero: the checkpoint */
;(function hero() {
  const wrap = $('.stage-wrap')
  if (!wrap) return
  const st = $('.stage', wrap)
  const q = (s) => $(s, st)
  const doc = q('.hdoc'), beam = q('.beam'), scanner = q('.scanner'), gate = q('.gate'), bar = q('.gate .bar')
  const trap = q('.trap'), flaps = $$('.trap i', st), vault = q('.vault'), readout = q('.readout'), rule = q('.ro-rule')
  const gauge = q('.gauge'), needle = q('.needle'), gval = q('.g-val'), remap = q('.remap'), rmLines = $$('.rm-line', st)
  const okBtn = q('.rm-ok'), cursor = q('.cursor'), tray = q('.tray'), trayN = q('.tray-n'), stamp = q('.stamp'), tv = q('.tv')
  const belts = $$('.belt', st)
  const cap = $('.hero-cap .cap-t'), dots = $$('.hero-cap .cap-dots li')

  const FIELDS = ['Invoice No', 'Date', 'Subtotal', 'Tax', 'Total']
  $('.chips', st).innerHTML = FIELDS.map((f) => `<span class="chip">${f}</span>`).join('') + '<span class="chip new">Amount Due · new</span>'
  const chips = $$('.chip', st)
  const CAPS = [
    'Reading the extracted fields',
    'Scoring them against the learned baseline',
    'Under the limit: delivered untouched',
    'Over the limit: held, nothing leaves',
    'A one-off remap, approved by a person',
    'Checked against its own totals, then released',
  ]
  const DW = 112, DH = 138
  const DESK = { W: 960, H: 505, beltY: 290, scanX: 230, gateX: 345,
    readout: { x: 380, y: 16, w: 340 }, gauge: { x: 742, y: 16, w: 190 },
    remap: { x: 360, y: 318, w: 360, h: 150 }, tray: { x: 800, w: 136, h: 96 } }
  const MOB = { W: 540, H: 575, beltY: 360, scanX: 110, gateX: 222,
    readout: { x: 14, y: 12, w: 330 }, gauge: { x: 356, y: 12, w: 170 },
    remap: { x: 200, y: 388, w: 326, h: 150 }, tray: { x: 410, w: 120, h: 96 } }
  let L = null
  let tl = null
  let delivered = 1284

  const px = (el, o) => { for (const k in o) el.style[k] = o[k] + 'px' }
  function place() {
    const trapL = L.scanX - DW / 2 - 6, trapR = L.scanX + DW / 2 + 6
    st.style.width = L.W + 'px'; st.style.height = L.H + 'px'
    px(belts[0], { left: -40, top: L.beltY, width: trapL + 40 })
    px(belts[1], { left: trapR, top: L.beltY, width: L.tray.x + 30 - trapR })
    px(trap, { left: trapL, top: L.beltY, width: trapR - trapL })
    px(scanner, { left: L.scanX - 72, top: L.beltY - 178, width: 144, height: 178 })
    px(beam, { left: L.scanX - 64, width: 128, top: L.beltY - 160 })
    px(gate, { left: L.gateX - 15, top: L.beltY - 156, height: 156 })
    px(vault, { left: L.scanX - (DW + 28) / 2, top: L.beltY + 22, width: DW + 28, height: DH + 40 })
    px(readout, { left: L.readout.x, top: L.readout.y, width: L.readout.w })
    px(gauge, { left: L.gauge.x, top: L.gauge.y, width: L.gauge.w })
    px(remap, { left: L.remap.x, top: L.remap.y, width: L.remap.w, height: L.remap.h })
    px(tray, { left: L.tray.x, top: L.beltY + 12 - L.tray.h, width: L.tray.w, height: L.tray.h })
  }

  function say(i) {
    dots.forEach((d, k) => { d.classList.toggle('on', k === i); d.classList.toggle('warm', k === i && i >= 3) })
    gsap.to(cap, { opacity: 0, y: -6, duration: 0.18, overwrite: true, onComplete() {
      cap.textContent = CAPS[i]
      gsap.fromTo(cap, { opacity: 0, y: 6 }, { opacity: 1, y: 0, duration: 0.3 })
    } })
  }
  // the dial is not linear: the limit (0.040) sits at 30% of the arc, 0.5 at the end
  function readNeedle() {
    const k = Math.min(1, Math.max(0, (gsap.getProperty(needle, 'rotation') + 90) / 180))
    const v = k <= 0.3 ? (k / 0.3) * 0.04 : 0.04 + ((k - 0.3) / 0.7) * 0.5
    gval.textContent = v.toFixed(3)
  }
  function bump() {
    delivered += 1
    trayN.textContent = delivered.toLocaleString('en-US')
    gsap.fromTo(tray, { scale: 1.07 }, { scale: 1, duration: 0.6, ease: 'elastic.out(1, .45)' })
  }
  function reset(drift) {
    doc.classList.toggle('drift', drift)
    doc.classList.remove('mapped', 'fixed')
    tv.textContent = drift ? '10,576' : '12,480'
    chips.forEach((c) => c.classList.remove('ok', 'bad', 'in'))
    rule.classList.remove('in')
    gauge.classList.remove('over')
    okBtn.classList.remove('done'); okBtn.textContent = 'Approve'
    gsap.set(rmLines, { clipPath: 'inset(0 100% 0 0)' })
    gsap.set(stamp, { opacity: 0 })
  }

  function cycle(drift) {
    const onBelt = L.beltY - DH
    const scanAt = L.scanX - DW / 2
    const trayAt = L.tray.x + 8
    const inVault = L.beltY + 30
    const f = drift ? 0.797 : 0.09
    const t = gsap.timeline()
    t.call(() => reset(drift))
      .set(doc, { x: -DW - 50, y: onBelt, opacity: 1, scale: 1 })
      .call(say, [0])
      .to(doc, { x: scanAt, duration: 1.3, ease: 'power2.inOut' })
      .to(needle, { rotation: -90, svgOrigin: '70 74', duration: 0.8, ease: 'power2.inOut', onUpdate: readNeedle }, '<')
      .addLabel('scan')
      .set(beam, { top: L.beltY - 160, opacity: 1 })
      .to(beam, { top: L.beltY - 6, duration: 1, ease: 'sine.inOut' })
      .to(beam, { opacity: 0, duration: 0.2 })
    FIELDS.forEach((_, i) => t.call(() => chips[i].classList.add(drift && i === 4 ? 'bad' : 'ok'), null, `scan+=${0.1 + i * 0.17}`))
    if (drift) {
      t.call(() => chips[5].classList.add('in'), null, 'scan+=1')
      t.call(() => rule.classList.add('in'), null, 'scan+=1.2')
    }
    t.call(say, [1])
      .to(needle, { rotation: -90 + 180 * f, svgOrigin: '70 74', duration: 1.1, ease: drift ? 'back.out(2.4)' : 'power3.out', onUpdate: readNeedle })
      .call(() => gauge.classList.toggle('over', drift), null, '<0.35')
      .to({}, { duration: 0.5 })

    if (!drift) {
      return t.call(say, [2])
        .to(doc, { x: trayAt, duration: 1.6, ease: 'power2.inOut' })
        .to(doc, { x: trayAt + 50, scale: 0.85, opacity: 0, duration: 0.45, ease: 'power2.in' })
        .call(bump)
        .to({}, { duration: 0.6 })
    }

    return t.call(() => { say(3); scanner.classList.add('alarm'); gate.classList.add('shut'); belts.forEach((b) => b.classList.add('stop')) })
      .to(bar, { scaleY: 1, duration: 0.6, ease: 'bounce.out' })
      .to(doc, { x: scanAt + 5, duration: 0.07, repeat: 5, yoyo: true, ease: 'sine.inOut' }, '-=0.2')
      .addLabel('drop', '+=0.2')
      .to(flaps[0], { rotation: 86, duration: 0.3, ease: 'power2.in' }, 'drop')
      .to(flaps[1], { rotation: -86, duration: 0.3, ease: 'power2.in' }, 'drop')
      .to(doc, { y: inVault, duration: 0.8, ease: 'bounce.out' }, 'drop+=.12')
      .to(flaps, { rotation: 0, duration: 0.35, ease: 'power2.out' }, 'drop+=.75')
      .call(() => vault.classList.add('on'), null, 'drop+=.5')
      .to({}, { duration: 0.7 })
      // remap
      .call(say, [4])
      .fromTo(remap, { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.5, ease: 'power3.out' })
      .to(rmLines[0], { clipPath: 'inset(0 0% 0 0)', duration: 0.9, ease: 'steps(28)' })
      .call(() => doc.classList.add('mapped'))
      .fromTo(cursor,
        { x: L.remap.x + 60, y: L.remap.y + L.remap.h + 10, opacity: 0 },
        { x: L.remap.x + L.remap.w - 52, y: L.remap.y + L.remap.h - 26, opacity: 1, duration: 0.9, ease: 'power2.inOut' })
      .to(okBtn, { scale: 0.88, duration: 0.1, yoyo: true, repeat: 1 })
      .to(cursor, { scale: 0.85, duration: 0.1, yoyo: true, repeat: 1, transformOrigin: '0 0' }, '<')
      .call(() => { okBtn.classList.add('done'); okBtn.textContent = 'Approved' })
      .to(cursor, { opacity: 0, x: '+=30', y: '+=24', duration: 0.4 }, '+=0.3')
      // verify & release
      .call(say, [5])
      .to(rmLines[1], { clipPath: 'inset(0 0% 0 0)', duration: 0.9, ease: 'steps(30)' })
      .call(() => { doc.classList.add('fixed'); tv.textContent = '12,480' })
      .fromTo(stamp, { opacity: 0, scale: 2.4, rotation: -50 }, { opacity: 1, scale: 1, rotation: -14, duration: 0.5, ease: 'back.out(3)' })
      .call(() => vault.classList.remove('on'), null, '+=0.3')
      .addLabel('rise')
      .to(flaps[0], { rotation: 86, duration: 0.3 }, 'rise')
      .to(flaps[1], { rotation: -86, duration: 0.3 }, 'rise')
      .to(doc, { y: onBelt, duration: 0.8, ease: 'power3.out' }, 'rise+=.15')
      .to(flaps, { rotation: 0, duration: 0.3 }, 'rise+=.8')
      .call(() => { scanner.classList.remove('alarm'); gate.classList.remove('shut'); belts.forEach((b) => b.classList.remove('stop')) })
      .to(bar, { scaleY: 0, duration: 0.45, ease: 'power2.in' })
      .to(remap, { opacity: 0, y: 12, duration: 0.45 }, '<')
      .to(doc, { x: trayAt, duration: 1.5, ease: 'power2.inOut' }, '-=0.1')
      .to(doc, { x: trayAt + 50, scale: 0.85, opacity: 0, duration: 0.45, ease: 'power2.in' })
      .call(bump)
      .to({}, { duration: 0.8 })
  }

  let visible = false
  function build() {
    const next = wrap.clientWidth < 620 ? MOB : DESK
    const k = wrap.clientWidth / next.W
    st.style.transform = `scale(${k})`
    wrap.style.height = next.H * k + 'px'
    if (next === L) return
    L = next
    tl?.kill()
    gsap.set([bar, flaps, remap, cursor], { clearProps: 'all' })
    ;[scanner, gate, vault].forEach((el) => el.classList.remove('alarm', 'shut', 'on'))
    belts.forEach((b) => b.classList.remove('stop'))
    place()
    tl = gsap.timeline({ repeat: -1, paused: true }).add(cycle(false)).add(cycle(true))
    if (reduce) { tl.progress(0.8, false).pause(); return }
    if (visible) tl.play()
  }
  build()
  new ResizeObserver(build).observe(wrap)
  if (!reduce) {
    ScrollTrigger.create({
      trigger: wrap, start: 'top bottom', end: 'bottom top',
      onToggle: (s) => { visible = s.isActive; visible ? tl.play() : tl.pause() },
    })
  }
})()

/* ───────────────────────── scrollies */
const figures = {}

figures.problem = (fig, state, i) => {
  ;['new', 'read', 'check', 'held'].forEach((s, k) => fig.classList.toggle(`at-${s}`, i >= k + 1))
}

figures.ladder = (fig, state, i) => {
  $$('.rung', fig).forEach((r, k) => r.classList.toggle('on', k <= i))
}

;(function learnSetup() {
  const grid = $('.docs-grid')
  if (!grid) return
  const n = 90
  const order = [...Array(n).keys()].sort(() => Math.random() - 0.5)
  const cal = new Set(order.slice(0, Math.round(n * 0.3)))
  for (let k = 0; k < n; k++) {
    const i = document.createElement('i')
    i.dataset.k = cal.has(k) ? 'b' : 'a'
    i.style.transitionDelay = `${(Math.random() * 0.9).toFixed(2)}s`
    grid.append(i)
  }
  // histogram of clean calibration scores
  const svg = $('.hist')
  const x0 = 34, x1 = 300, yb = 146, yt = 24
  const X = (v) => x0 + (v / 0.08) * (x1 - x0)
  const heights = [62, 34, 18, 9, 4, 2]
  svgEl('line', { class: 'axis', x1: x0, x2: x1, y1: yb, y2: yb }, svg)
  ;[0, 0.02, 0.04, 0.06, 0.08].forEach((v) => {
    const t = svgEl('text', { x: X(v), y: yb + 16, 'text-anchor': 'middle' }, svg)
    t.textContent = v === 0 ? '0' : v.toFixed(2)
  })
  heights.forEach((h, k) => {
    const bw = X(0.004) - X(0) - 2
    const r = svgEl('rect', { class: 'bar', x: X(k * 0.004) + 1, y: yb - h * 1.7, width: bw, height: h * 1.7, rx: 2 }, svg)
    svgEl('title', {}, r).textContent = `${h} clean docs scored ${(k * 0.004).toFixed(3)}–${((k + 1) * 0.004).toFixed(3)}`
  })
  svgEl('line', { class: 'p995', x1: X(0.02), x2: X(0.02), y1: yt + 12, y2: yb }, svg)
  svgEl('line', { class: 'thr', x1: X(0.04), x2: X(0.04), y1: yt, y2: yb }, svg)
  const p = svgEl('text', { class: 'p-t', x: X(0.02) + 5, y: yt + 22 }, svg); p.textContent = 'p99.5'
  const t = svgEl('text', { class: 'thr-t', x: X(0.04) + 5, y: yt + 8 }, svg); t.textContent = 'threshold 0.040'
  const lab = svgEl('text', { x: (X(0.02) + X(0.04)) / 2, y: yb - 8, 'text-anchor': 'middle' }, svg); lab.textContent = '+0.02'
  const cap = svgEl('text', { x: x0, y: 14 }, svg); cap.textContent = 'held-back clean documents, by drift score'
})()

figures.learn = (fig, state) => {
  $$('.lp', fig).forEach((p) => p.classList.toggle('on', p.classList.contains(`lp-${state}`)))
  const cells = $$('.docs-grid i', fig)
  cells.forEach((c) => { c.className = state === 'split' ? c.dataset.k : '' })
  const rules = $('.lp-rules', fig)
  const tallies = $$('.tally b', rules)
  gsap.killTweensOf(tallies)
  rules.classList.remove('done')
  if (state === 'rules') {
    tallies.forEach((b) => {
      const to = +b.dataset.to
      const o = { v: 0 }
      gsap.to(o, {
        v: to, duration: reduce ? 0 : 1.1, ease: 'power2.out',
        onUpdate: () => { b.textContent = Math.round(o.v) },
        onComplete: () => { b.textContent = to; rules.classList.add('done') },
      })
    })
  } else tallies.forEach((b) => { b.textContent = 0 })
  const bars = $$('.hist .bar', fig)
  const thr = $('.hist .thr', fig)
  gsap.killTweensOf([bars, thr])
  if (state === 'thr' && !reduce) {
    gsap.fromTo(bars, { scaleY: 0 }, { scaleY: 1, duration: 0.7, ease: 'power3.out', stagger: 0.07 })
    gsap.fromTo(thr, { opacity: 0, y: -12 }, { opacity: 1, y: 0, duration: 0.5, delay: 0.6 })
  }
}

// gate state machine
;(function gateSetup() {
  const svg = $('.sm')
  if (!svg) return
  const tok = $('.gtok', svg)
  tok.setAttribute('cx', 0); tok.setAttribute('cy', 0)
  gsap.set(tok, { x: 220, y: 70, opacity: 0 })
  const lit = {
    in: ['s-in'],
    pass: ['s-in', 'e-pass', 's-pass', 'e-deliv', 's-down'],
    hold: ['s-in', 'e-hold', 's-hold'],
    block: ['s-hold', 'e-block'],
    batch: ['s-hold'],
    out: ['s-hold', 'e-rel', 's-rel', 'e-out', 's-down', 'e-rej', 's-rej'],
  }
  const E = (c) => $(`.${c}`, svg)
  let tl = null
  figures.gate = (fig, state) => {
    $$('.s, .e', svg).forEach((el) => el.classList.remove('lit'))
    ;(lit[state] || []).forEach((c) => E(c).classList.add('lit'))
    svg.setAttribute('class', `sm st-${state}`)
    tl?.kill()
    if (reduce) return
    const path = (p, d) => ({ motionPath: { path: E(p) }, duration: d, ease: 'power1.inOut' })
    tl = gsap.timeline()
    if (state === 'in') tl.set(tok, { x: 220, y: 70, opacity: 1, scale: 1 }).to(tok, { scale: 1.3, yoyo: true, repeat: -1, duration: 0.6 })
    if (state === 'pass') tl.set(tok, { opacity: 1, scale: 1 }).to(tok, path('e-pass', 0.9)).to(tok, path('e-deliv', 0.7)).to(tok, { opacity: 0, duration: 0.3 })
    if (state === 'hold') tl.set(tok, { opacity: 1, scale: 1 }).to(tok, path('e-hold', 0.9)).to(tok, { opacity: 0, duration: 0.3 })
    if (state === 'block') {
      tl.set(tok, { x: 250, y: 196, opacity: 1, scale: 1 })
        .to(tok, { x: 222, duration: 0.5, ease: 'power2.in' })
        .to(tok, { x: 262, duration: 0.6, ease: 'back.out(3)' })
        .to(tok, { opacity: 0, duration: 0.3 })
        .fromTo($('.boom', svg), { scale: 0.6, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.5, ease: 'back.out(3)' }, 0.45)
    }
    if (state === 'batch') tl.set(tok, { opacity: 0 }).fromTo($$('.batch rect', svg), { y: -18, opacity: 0 }, { y: 0, opacity: 1, stagger: 0.12, duration: 0.5, ease: 'back.out(2)' })
    if (state === 'out') tl.set(tok, { opacity: 1, scale: 1 }).to(tok, path('e-rel', 0.9)).to(tok, path('e-out', 0.5)).to(tok, { opacity: 0, duration: 0.3 })
  }
})()

// remap loop
;(function loopSetup() {
  const svg = $('.loop')
  if (!svg) return
  const tok = $('.ltok', svg)
  tok.setAttribute('cx', 0); tok.setAttribute('cy', 0)
  gsap.set(tok, { x: 220, y: 60, opacity: 0 })
  const lit = {
    ctx: ['n-ctx'],
    propose: ['n-ctx', 'le-1', 'n-propose'],
    validate: ['n-propose', 'le-2', 'n-validate'],
    retry: ['n-propose', 'n-validate', 'le-retry'],
    human: ['n-validate', 'le-3', 'n-human'],
    once: ['n-human', 'le-4', 'n-once'],
  }
  const E = (c) => $(`.${c}`, svg)
  let tl = null
  figures.loop = (fig, state) => {
    $$('.n, .le', svg).forEach((el) => el.classList.remove('lit'))
    ;(lit[state] || []).forEach((c) => E(c).classList.add('lit'))
    svg.setAttribute('class', `loop st-${state}`)
    tl?.kill()
    if (reduce) return
    const path = (p, d) => ({ motionPath: { path: E(p) }, duration: d, ease: 'power1.inOut' })
    tl = gsap.timeline()
    const edge = { propose: 'le-1', validate: 'le-2', human: 'le-3', once: 'le-4' }[state]
    if (edge) tl.set(tok, { opacity: 1 }).to(tok, path(edge, 0.8)).to(tok, { opacity: 0, duration: 0.3 })
    if (state === 'ctx') tl.set(tok, { x: 220, y: 60, opacity: 1 }).to(tok, { scale: 1.3, yoyo: true, repeat: -1, duration: 0.6 })
    if (state === 'retry') tl.set(tok, { opacity: 1 }).to(tok, { ...path('le-retry', 1.2), repeat: -1, repeatDelay: 0.3 })
  }
})()

$$('.scrolly').forEach((sc) => {
  const fig = $('.figure', sc)
  const type = sc.dataset.fig
  const steps = $$('.step', sc)
  let active = -1
  const activate = (i) => {
    if (i === active) return
    active = i
    steps.forEach((s, k) => s.classList.toggle('on', k === i))
    figures[type]?.(fig, steps[i].dataset.state, i)
  }
  activate(0)
  steps.forEach((s, i) => {
    ScrollTrigger.create({
      trigger: s, start: () => `top ${LINE()}`, end: () => `bottom ${LINE()}`,
      onEnter: () => activate(i), onEnterBack: () => activate(i),
    })
  })
})

/* ───────────────────────── code: highlight, number, walk */
const PY = /(#[^\n]*)|(f?"(?:[^"\\\n]|\\.)*"|f?'(?:[^'\\\n]|\\.)*')|\b(def|return|for|in|if|else|elif|not|and|or|None|True|False|import|from|class|continue|raise|is|lambda|with|as)\b|\b([A-Z][A-Z0-9_]{2,})\b|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_]\w*)(?=\()/g
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
function highlight(src) {
  let out = ''
  let last = 0
  src.replace(PY, (m, c, s, k, b, n, f, idx) => {
    out += esc(src.slice(last, idx))
    const cls = c ? 'c' : s ? 's' : k ? 'k' : b ? 'b' : n ? 'n' : 'f'
    out += `<span class="tk-${cls}">${esc(m)}</span>`
    last = idx + m.length
    return m
  })
  return out + esc(src.slice(last))
}
$$('pre.code').forEach((pre) => {
  const code = $('code', pre)
  const html = highlight(code.textContent)
  code.innerHTML = html.split('\n').map((l, i) => `<span class="ln" data-n="${i + 1}">${l || ' '}</span>`).join('')
})

$$('.walk').forEach((walk) => {
  const pre = $('.code', walk)
  pre.dataset.file = walk.dataset.file
  pre.classList.add('idle')
  const lines = $$('.ln', pre)
  const steps = $$('.step', walk)
  const show = (i) => {
    steps.forEach((s, k) => s.classList.toggle('on', k === i))
    pre.classList.toggle('idle', i < 0)
    if (i < 0) return
    const [a, b] = steps[i].dataset.lines.split('-').map(Number)
    lines.forEach((l, k) => l.classList.toggle('hl', k + 1 >= a && k + 1 <= b))
    const first = lines[a - 1]
    const target = first.offsetTop - pre.clientHeight / 3
    gsap.to(pre, { scrollTop: Math.max(0, target), duration: reduce ? 0 : 0.6, ease: 'power2.out', overwrite: true })
  }
  steps.forEach((s, i) => {
    ScrollTrigger.create({
      trigger: s, start: () => `top ${LINE()}`, end: () => `bottom ${LINE()}`,
      onEnter: () => show(i), onEnterBack: () => show(i),
      onLeaveBack: () => { if (i === 0) show(-1) },
    })
  })
})

/* ───────────────────────── terminal typing */
;(function terminal() {
  const lines = $$('.term .tl')
  if (!lines.length) return
  const fill = () => lines.forEach((l) => { l.textContent = l.dataset.cmd ?? l.dataset.out; l.classList.remove('pending') })
  if (reduce) { fill(); return }
  lines.forEach((l) => l.classList.add('pending'))
  const caret = document.createElement('span')
  caret.className = 'caret'
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  async function run() {
    for (const l of lines) {
      l.classList.remove('pending')
      if (l.dataset.cmd != null) {
        l.textContent = ''
        l.append(caret)
        for (const ch of l.dataset.cmd) {
          caret.before(ch)
          await sleep(22 + Math.random() * 40)
        }
        await sleep(350)
      } else {
        l.textContent = l.dataset.out
        await sleep(160)
      }
    }
    lines[lines.length - 1].append(caret)
  }
  ScrollTrigger.create({ trigger: '.term', start: 'top 80%', once: true, onEnter: run })
})()

/* ───────────────────────── drift meter */
;(function meter() {
  const root = $('#meter')
  if (!root) return
  const W = { field_set: 0.25, binding: 0.25, relations: 0.25, type: 0.15, pattern: 0.15, order: 0.15, nulls: 0.05 }
  const THR = 0.04
  const P = {
    clean: {
      v: { field_set: 0.05 },
      reasons: [['ok', "optional label 'PO Number' is missing (it appears on 75% of invoices)"], ['ok', 'within normal variation, so it passes']],
    },
    swap: {
      v: { field_set: 0.41, binding: 0.67, relations: 0.5 },
      reasons: [['', "expected label 'Invoice Date' is missing"], ['', "unseen labels 'Billing Date' and 'Pay By'"], ['', "invoice_date was read from 'Pay By', a label it is never bound to"], ['', 'rule broken: invoice_date ≤ due_date']],
    },
    reuse: {
      v: { field_set: 0.12, relations: 0.5 },
      reasons: [['', "unseen label 'Amount Due'"], ['', 'rule broken: subtotal + tax = total_amount (10,576 + 1,904 ≠ 10,576)'], ['', 'extractor confidence on the wrong total: 0.97']],
    },
    section: {
      v: { field_set: 0.3, binding: 0.33, order: 0.5 },
      reasons: [['', "section 'Totals' is missing; new section 'Payment Summary'"], ['', "total_amount was read from 'Grand Total', a label it is never bound to"], ['', 'labels appear out of their usual order']],
    },
    format: {
      v: { pattern: 0.67 },
      reasons: [['', "invoice_date has shape '99 AAA 9999', never seen (usual '9999-99-99')"], ['', 'due_date has a new shape too'], ['ok', 'harmless, but held; a one-click remap clears it']],
    },
  }
  const rows = $('.meter-rows', root)
  const rowEls = {}
  Object.entries(W).forEach(([k, w]) => {
    const r = document.createElement('div')
    r.className = 'mrow'
    r.innerHTML = `<span>${k}</span><span class="mb"><i></i></span><span class="mw">×${w.toFixed(2).replace(/^0/, '')}</span><span class="mv">0</span>`
    rows.append(r)
    rowEls[k] = r
  })
  const val = $('.mt-val', root)
  const fill = $('.mt-fill', root)
  const reasons = $('.mt-reasons', root)
  const shown = { v: 0 }
  const MAX = 0.5
  $('.mt-thr', root).style.left = `${(THR / MAX) * 100}%`
  function set(name) {
    const p = P[name]
    let total = 0
    Object.entries(W).forEach(([k, w]) => {
      const v = p.v[k] || 0
      total += v * w
      const r = rowEls[k]
      r.classList.toggle('zero', !v)
      $('.mb i', r).style.transform = `scaleX(${v})`
      $('.mv', r).textContent = v ? (v * w).toFixed(3).replace(/^0/, '') : '0'
    })
    fill.style.transform = `scaleX(${Math.min(1, total / MAX)})`
    root.classList.toggle('held', total > THR)
    gsap.to(shown, { v: total, duration: reduce ? 0 : 0.8, ease: 'power3.out', overwrite: true, onUpdate: () => { val.textContent = shown.v.toFixed(3) } })
    reasons.innerHTML = p.reasons.map(([c, t], i) => `<li class="${c}" style="animation-delay:${i * 0.07}s">${esc(t)}</li>`).join('')
    $$('.meter-tabs button', root).forEach((b) => {
      b.classList.toggle('on', b.dataset.preset === name)
      b.setAttribute('aria-selected', b.dataset.preset === name)
    })
  }
  $$('.meter-tabs button', root).forEach((b) => b.addEventListener('click', () => set(b.dataset.preset)))
  ScrollTrigger.create({ trigger: root, start: 'top 80%', once: true, onEnter: () => set('clean') })
})()

/* ───────────────────────── architecture */
;(function arch() {
  const svg = $('.arch-svg')
  if (!svg) return
  const D = {
    ui: ['Review console · ui/', 'React + Vite. Shows the quarantine queue, scores and reasons, and is the only place a human approves, edits or rejects a remap.'],
    api: ['FastAPI · drift/api.py', 'A thin HTTP layer. It validates requests, opens a database session and calls the Pipeline. Gate errors come back as 4xx with the reason.'],
    pipe: ['Pipeline · drift/gate.py', 'The conductor: learn(), ingest(), ingest_batch(), propose(), decide(). It owns the state machine and the only path to downstream.'],
    extract: ['extract.py', 'The ordinary template extractor: label, section and position rules with fallback confidences. We protect it and never change it.'],
    fp: ['fingerprint.py · step 1', 'Turns an extraction into a text-only fingerprint, then learns baselines and value rules (sums, date order) from normal documents.'],
    score: ['scorer.py · step 2', 'Seven weighted signals become one drift score with reasons. Also calibration and the release checks.'],
    remap: ['remap.py · step 4', 'Builds the context, limits the output to labels that exist, and runs propose → validate → retry in LangGraph. Runs only on held documents.'],
    llm: ['Ollama · qwen2.5:7b', 'A free local model. OpenRouter is allowed only for :free models, and the client refuses anything else.'],
    db: ['SQLite · db.py', 'One file holds everything: baselines, documents, remap proposals, downstream records and the audit log.'],
    scripts: ['scripts/', 'Experiment and evaluation scripts that regenerate every number in the Results section.'],
    gate: ['_deliver() · the lock', 'The only function that writes downstream. It raises QuarantineViolation for anything not PASSED or RELEASED.'],
  }
  const info = $('.arch-info')
  const nodes = $$('.an', svg)
  function pick(k) {
    nodes.forEach((n) => n.classList.toggle('on', n.dataset.k === k))
    $('.ai-k', info).textContent = D[k][0]
    $('.ai-d', info).textContent = D[k][1]
    info.classList.remove('swap'); void info.offsetWidth; info.classList.add('swap')
  }
  nodes.forEach((n) => {
    n.setAttribute('tabindex', '0')
    n.setAttribute('role', 'button')
    n.setAttribute('aria-label', D[n.dataset.k][0])
    n.addEventListener('mouseenter', () => pick(n.dataset.k))
    n.addEventListener('click', () => pick(n.dataset.k))
    n.addEventListener('focus', () => pick(n.dataset.k))
  })
  pick('pipe')

  const wires = $$('.wire', svg)
  if (reduce) return
  wires.forEach((w) => {
    if (w.classList.contains('dash')) return
    const len = w.getTotalLength()
    gsap.set(w, { strokeDasharray: len, strokeDashoffset: len })
  })
  gsap.set($$('.an', svg), { opacity: 0, scale: 0.9, transformOrigin: '50% 50%' })
  const pulses = $$('.pulse', svg)
  gsap.set(pulses, { opacity: 0 })
  const tl = gsap.timeline({ scrollTrigger: { trigger: svg, start: 'top 75%', once: true } })
  tl.to($$('.an', svg), { opacity: 1, scale: 1, duration: 0.5, stagger: 0.05, ease: 'back.out(1.8)' })
    .to(wires.filter((w) => !w.classList.contains('dash')), { strokeDashoffset: 0, duration: 0.7, stagger: 0.06, ease: 'power2.inOut' }, 0.3)
    .add(() => {
      const routes = [[0, 1], [3], [9, 6]]
      pulses.forEach((p, i) => {
        const r = gsap.timeline({ repeat: -1, delay: i * 0.7, repeatDelay: 0.6 })
        r.set(p, { opacity: 1 })
        routes[i].forEach((w) => r.to(p, { motionPath: { path: wires[w], align: wires[w], alignOrigin: [0.5, 0.5] }, duration: 1.1, ease: 'none' }))
        r.to(p, { opacity: 0, duration: 0.2 })
      })
    })
})()

/* ───────────────────────── sequence diagram */
;(function seq() {
  const svg = $('.seq')
  if (!svg) return
  const msgs = $$('.msg', svg)
  msgs.forEach((m) => {
    const p = $('path', m)
    const L = p.getTotalLength()
    const end = p.getPointAtLength(L)
    const pre = p.getPointAtLength(Math.max(0, L - 2))
    const ang = (Math.atan2(end.y - pre.y, end.x - pre.x) * 180) / Math.PI
    svgEl('path', { class: 'head', d: 'M0 0 L-9 -4.5 L-9 4.5Z', transform: `translate(${end.x} ${end.y}) rotate(${ang})` }, m)
    m._len = L
  })
  if (reduce) return
  const tl = gsap.timeline({ scrollTrigger: { trigger: svg, start: 'top 72%', end: 'bottom 55%', scrub: 0.6 } })
  msgs.forEach((m, i) => {
    const p = $('path:not(.head)', m)
    const dashed = m.classList.contains('back')
    const parts = [$('.head', m), $('text', m)]
    gsap.set(parts, { opacity: 0 })
    if (dashed) {
      gsap.set(p, { opacity: 0 })
      tl.to(p, { opacity: 1, duration: 0.5 }, i)
    } else {
      gsap.set(p, { strokeDasharray: m._len, strokeDashoffset: m._len })
      tl.to(p, { strokeDashoffset: 0, duration: 0.6, ease: 'none' }, i)
    }
    tl.to(parts, { opacity: 1, duration: 0.3 }, i + 0.45)
  })
})()

/* ───────────────────────── grow-on-enter groups */
$$('.scen, .abl').forEach((g) => $$('i', g).forEach((i, k) => i.style.setProperty('--d', `${k * 0.08}s`)))
$$('.tree .tf:not(.dir) i').forEach((i, k) => i.style.setProperty('--d', `${k * 0.04}s`))
$$('.scen, .abl, .tree, .stack-chart').forEach((el) => {
  ScrollTrigger.create({ trigger: el, start: 'top 82%', once: true, onEnter: () => el.classList.add('in') })
})

/* ───────────────────────── detection chart */
;(function detection() {
  const root = $('#det')
  if (!root) return
  const DATA = {
    template: [
      ['Documents with a wrong value caught', 'mean of 5 seeds', 42.4, 94.5],
      ['High-confidence wrong values caught', 'confidence ≥ 0.8', 0, 92.8],
      ['Normal documents sent to review', 'lower is better', 0, 0],
    ],
    regex: [
      ['Documents with a wrong value caught', 'mean of 5 seeds', 0, 80.7],
      ['High-confidence wrong values caught', 'every value is "found"', 0, 80.7],
      ['Normal documents sent to review', 'lower is better', 0, 0],
    ],
  }
  const bars = $('.bars', root)
  bars.innerHTML = DATA.template.map(([t, s]) => `
    <div class="bgroup"><p>${t} <em>· ${s}</em></p>
      <div class="brow cr"><span class="bt"><i></i></span><b>0%</b></div>
      <div class="brow dq"><span class="bt"><i></i></span><b>0%</b></div>
    </div>`).join('')
  const groups = $$('.bgroup', bars)
  function set(x) {
    DATA[x].forEach(([t, s, cr, dq], i) => {
      const g = groups[i]
      $('p', g).innerHTML = `${t} <em>· ${s}</em>`
      ;[[cr, '.cr'], [dq, '.dq']].forEach(([v, c]) => {
        const row = $(c, g)
        $('i', row).style.width = `${v}%`
        $('i', row).title = `${v}%`
        const b = $('b', row)
        const o = { v: parseFloat(b.textContent) || 0 }
        gsap.to(o, { v, duration: reduce ? 0 : 0.9, ease: 'power3.out', onUpdate: () => { b.textContent = `${o.v.toFixed(1).replace(/\.0$/, '')}%` } })
      })
    })
    $$('.chart-tabs button', root).forEach((b) => b.classList.toggle('on', b.dataset.x === x))
  }
  $$('.chart-tabs button', root).forEach((b) => b.addEventListener('click', () => set(b.dataset.x)))
  ScrollTrigger.create({ trigger: root, start: 'top 80%', once: true, onEnter: () => { set('template'); root.classList.add('in') } })
})()

/* ───────────────────────── threshold sweep */
;(function sweep() {
  const svg = $('.sweep svg')
  if (!svg) return
  const x0 = 56, x1 = 610, y0 = 290, y1 = 24
  const X = (t) => x0 + ((t - 0.8) / 0.2) * (x1 - x0)
  const Y = (v) => y0 - (v / 100) * (y0 - y1)
  const T = [0.8, 0.85, 0.9, 0.95, 0.99]
  const CR = [42.4, 46.4, 70.6, 71.9, 100]
  const FP = [0, 0, 0, 0, 100]
  const clip = svgEl('clipPath', { id: 'sweep-clip' }, svgEl('defs', {}, svg))
  const clipR = svgEl('rect', { x: 0, y: 0, width: reduce ? 700 : 0, height: 340 }, clip)
  ;[0, 25, 50, 75, 100].forEach((v) => {
    svgEl('line', { class: 'gl', x1: x0, x2: x1, y1: Y(v), y2: Y(v) }, svg)
    const t = svgEl('text', { x: x0 - 10, y: Y(v) + 4, 'text-anchor': 'end' }, svg); t.textContent = `${v}%`
  })
  T.forEach((t) => {
    const l = svgEl('text', { x: X(t), y: y0 + 22, 'text-anchor': 'middle' }, svg); l.textContent = t.toFixed(2)
  })
  const xl = svgEl('text', { x: (x0 + x1) / 2, y: y0 + 44, 'text-anchor': 'middle' }, svg); xl.textContent = 'confidence routing threshold'
  const g = svgEl('g', { 'clip-path': 'url(#sweep-clip)' }, svg)
  svgEl('rect', { class: 'ceil', x: x0, y: Y(100), width: X(0.95) - x0 + 20, height: Y(72) - Y(100) }, g)
  const ceilT = svgEl('text', { class: 'ann-t', x: x0 + 10, y: Y(72) - 8 }, g); ceilT.textContent = 'out of reach below 0.99: reused labels read at 0.97'
  svgEl('line', { class: 'dq', x1: x0, x2: x1, y1: Y(94.5), y2: Y(94.5) }, g)
  const dqT = svgEl('text', { class: 'dq-t', x: x0 + 10, y: Y(94.5) - 8 }, g); dqT.textContent = 'drift quarantine 94.5%, 0 clean sent'
  const line = (vals, cls) => svgEl('path', { class: cls, d: vals.map((v, i) => `${i ? 'L' : 'M'}${X(T[i])} ${Y(v)}`).join(' ') }, g)
  line(FP, 'fp')
  line(CR, 'cr')
  const pts = (vals, cls, what) => vals.forEach((v, i) => {
    const c = svgEl('circle', { class: `pt ${cls}`, cx: X(T[i]), cy: Y(v), r: 5 }, g)
    svgEl('title', {}, c).textContent = `threshold ${T[i].toFixed(2)}: ${v}% ${what}`
  })
  pts(FP, 'fpp', 'of clean docs sent to review')
  pts(CR, '', 'of wrong-value docs caught')
  if (!reduce) {
    ScrollTrigger.create({ trigger: svg, start: 'top 78%', once: true, onEnter: () => gsap.to(clipR, { attr: { width: 700 }, duration: 1.8, ease: 'power2.inOut' }) })
  }
})()

/* ───────────────────────── FAQ */
$$('.faq details').forEach((d) => {
  const body = $('div', d)
  const sum = $('summary', d)
  sum.addEventListener('click', (e) => {
    e.preventDefault()
    if (d.open) {
      d.classList.remove('open')
      gsap.to(body, { height: 0, duration: reduce ? 0 : 0.4, ease: 'power2.inOut', onComplete: () => { d.open = false; gsap.set(body, { clearProps: 'height' }) } })
    } else {
      d.open = true
      d.classList.add('open')
      gsap.fromTo(body, { height: 0 }, { height: 'auto', duration: reduce ? 0 : 0.45, ease: 'power3.out', clearProps: 'height' })
    }
  })
})

/* ───────────────────────── twice loop */
;(function twice() {
  const svg = $('.twice svg')
  if (!svg || reduce) return
  const dot = $('.tw-dot', svg)
  dot.setAttribute('cx', 0); dot.setAttribute('cy', 0)
  const a = $('.tw-arc.a', svg)
  const b = $('.tw-arc.b', svg)
  const tl = gsap.timeline({ repeat: -1, paused: true })
  tl.set(a, { opacity: 1 }).set(b, { opacity: 0.25 })
    .to(dot, { motionPath: { path: a }, duration: 2.4, ease: 'power1.inOut' })
    .set(a, { opacity: 0.25 }).set(b, { opacity: 1 })
    .to(dot, { motionPath: { path: b }, duration: 2.4, ease: 'power1.inOut' })
  ScrollTrigger.create({ trigger: svg, start: 'top bottom', end: 'bottom top', onToggle: (st) => (st.isActive ? tl.play() : tl.pause()) })
})()

/* ───────────────────────── logo */
if (!reduce) {
  gsap.from('.logo-mark .br.l', { x: 4, duration: 0.9, ease: 'power3.out', delay: 0.2 })
  gsap.from('.logo-mark .br.r', { x: -4, duration: 0.9, ease: 'power3.out', delay: 0.2 })
  gsap.from('.logo-mark .core', { scale: 0, rotation: -90, transformOrigin: '50% 50%', duration: 0.8, ease: 'back.out(2)', delay: 0.45 })
  ScrollTrigger.create({
    trigger: '.cta-mark', start: 'top 85%', once: true,
    onEnter: () => {
      gsap.from('.cta-mark .br.l', { x: -10, duration: 1, ease: 'power3.out' })
      gsap.from('.cta-mark .br.r', { x: 10, duration: 1, ease: 'power3.out' })
      gsap.from('.cta-mark .core', { scale: 0, rotation: 180, transformOrigin: '50% 50%', duration: 1, ease: 'back.out(2)', delay: 0.2 })
    },
  })
}

/* ───────────────────────── boot */
document.fonts?.ready.then(() => { ScrollTrigger.refresh(); placeIndicator() })
if (location.hash) {
  const el = document.getElementById(location.hash.slice(1))
  if (el) setTimeout(() => goTo(el), 60)
}

// Dev helpers: the preview pane pauses rAF when hidden, so let tooling jump and settle animations.
if (import.meta.env.DEV) {
  window.__go = (id) => {
    const el = document.getElementById(id)
    lenis?.stop()
    scrollTo(0, el.getBoundingClientRect().top + scrollY - topH() - 12)
    lenis?.start()
    ScrollTrigger.update()
    spy()
  }
  window.__pump = (ms = 2000) => {
    const steps = Math.ceil(ms / 16)
    const t0 = gsap.ticker.time
    for (let i = 1; i <= steps; i++) gsap.updateRoot(t0 + (i * 16) / 1000)
  }
}
