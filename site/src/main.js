import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { MotionPathPlugin } from 'gsap/MotionPathPlugin'
import Lenis from 'lenis'

gsap.registerPlugin(ScrollTrigger, MotionPathPlugin)

const $ = (s, r = document) => r.querySelector(s)
const $$ = (s, r = document) => [...r.querySelectorAll(s)]
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const desktop = () => matchMedia('(min-width: 1081px)').matches

/* ───────────────────────── smooth scroll */
let lenis = null
if (!reduced) {
  lenis = new Lenis({ lerp: 0.1, wheelMultiplier: 1 })
  lenis.on('scroll', ScrollTrigger.update)
  gsap.ticker.add((t) => lenis.raf(t * 1000))
  gsap.ticker.lagSmoothing(0)
}
const scrollTo = (target, offset = -90) =>
  lenis ? lenis.scrollTo(target, { offset, duration: 1.4 }) : window.scrollTo({ top: (typeof target === 'number' ? target : target.getBoundingClientRect().top + scrollY) + offset })

$$('a[href^="#"]').forEach((a) =>
  a.addEventListener('click', (e) => {
    const id = a.getAttribute('href')
    const el = id === '#top' ? document.body : $(id)
    if (!el) return
    e.preventDefault()
    closeSheet()
    scrollTo(id === '#top' ? 0 : el)
  }),
)

/* ───────────────────────── split headings into masked words */
function splitWords(el) {
  const walk = (node) => {
    ;[...node.childNodes].forEach((child) => {
      if (child.nodeType === 3) {
        const frag = document.createDocumentFragment()
        child.textContent.split(/(\s+)/).forEach((part) => {
          if (!part) return
          if (/^\s+$/.test(part)) return frag.append(' ')
          const w = document.createElement('span')
          w.className = 'w'
          const inner = document.createElement('span')
          inner.textContent = part
          w.append(inner)
          frag.append(w)
        })
        child.replaceWith(frag)
      } else if (child.nodeType === 1 && child.tagName !== 'BR') walk(child)
    })
  }
  walk(el)
  return $$('.w > span', el)
}

// Hand-drawn underline under .squiggle words.
function squiggle(el) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('viewBox', '0 0 200 12')
  svg.setAttribute('preserveAspectRatio', 'none')
  svg.setAttribute('aria-hidden', 'true')
  svg.innerHTML = '<path d="M2 8 C 40 2, 70 11, 110 6 S 170 3, 198 7"/>'
  el.append(svg)
  const p = svg.querySelector('path')
  const len = p.getTotalLength()
  gsap.set(p, { strokeDasharray: len, strokeDashoffset: reduced ? 0 : len })
  return p
}

const splits = new Map()
$$('[data-split]').forEach((el) => splits.set(el, splitWords(el)))
const squiggles = $$('.squiggle').map((el) => [el, squiggle(el)])

/* ───────────────────────── nav */
const nav = $('.nav')
ScrollTrigger.create({ start: 40, onUpdate: (s) => nav.classList.toggle('scrolled', s.scroll() > 40) })

const burger = $('.nav-burger')
const sheet = $('.nav-sheet')
function closeSheet() {
  if (sheet.hidden) return
  burger.setAttribute('aria-expanded', 'false')
  gsap.to(sheet, { autoAlpha: 0, y: -8, duration: 0.25, onComplete: () => (sheet.hidden = true) })
}
burger.addEventListener('click', () => {
  if (!sheet.hidden) return closeSheet()
  sheet.hidden = false
  burger.setAttribute('aria-expanded', 'true')
  gsap.fromTo(sheet, { autoAlpha: 0, y: -8 }, { autoAlpha: 1, y: 0, duration: 0.35, ease: 'power3.out' })
})

// Sliding pill follows the section you're in.
const tabs = $$('.tab')
const pill = $('.tab-pill')
function movePill(tab) {
  if (!tab) return (pill.style.opacity = 0)
  pill.style.opacity = 1
  pill.style.width = `${tab.offsetWidth}px`
  pill.style.transform = `translateX(${tab.offsetLeft}px)`
  tabs.forEach((t) => t.classList.toggle('is-on', t === tab))
}
// Created last, so their positions account for the pinned sections above them.
function navSpy() {
  tabs.forEach((tab) => {
    const sec = $(tab.getAttribute('href'))
    ScrollTrigger.create({
      trigger: sec, start: 'top 45%', end: 'bottom 45%',
      onToggle: (s) => s.isActive && movePill(tab),
    })
  })
  ScrollTrigger.create({ trigger: '.hero', start: 'top top', end: 'bottom 45%', onToggle: (s) => s.isActive && movePill(null) })
}

/* ───────────────────────── hero */
function heroIntro() {
  const words = splits.get($('.hero-title'))
  const tl = gsap.timeline({ defaults: { ease: 'expo.out' } })
  tl.from('.nav', { y: -30, autoAlpha: 0, duration: 1 })
    .from('.hero .eyebrow', { y: 20, autoAlpha: 0, duration: 0.9 }, 0.1)
    .from(words, { yPercent: 110, duration: 1.3, stagger: 0.07 }, 0.15)
    .from('.hero [data-hero]:not(.eyebrow)', { y: 24, autoAlpha: 0, duration: 1, stagger: 0.1 }, 0.55)
    .from('.gate-pill', { scale: 0.4, autoAlpha: 0, duration: 1.1, ease: 'back.out(1.8)' }, 0.7)
    .from('.flow-svg', { autoAlpha: 0, duration: 1.4, ease: 'power2.out' }, 0.8)
}

function flowText() {
  const messy = 'Invoice No INV-20931 · Buyer: Kiran Stores · Account No ACM-0042 · Net Amount 10,576.00 · GST 1,904.00 · Amount Due 12,480.00 · Pay By 14 Oct 2026 · Reference No REF-88213 · '
  const clean = 'invoice_number = INV-20931 ✓   customer_id = ACM-0042 ✓   subtotal + tax = total ✓   invoice_date ≤ due_date ✓   '
  const lanes = [
    { tp: $('#tp-in'), path: $('#p-in'), unit: messy, speed: 55 },
    { tp: $('#tp-out'), path: $('#p-out'), unit: clean, speed: 70 },
  ].map((lane) => {
    const plen = lane.path.getTotalLength()
    lane.tp.textContent = lane.unit
    const ulen = lane.tp.getComputedTextLength() || 800
    lane.tp.textContent = lane.unit.repeat(Math.ceil(plen / ulen) + 2)
    return { ...lane, ulen, off: -ulen }
  })
  if (reduced) return lanes.forEach((l) => l.tp.setAttribute('startOffset', -l.ulen / 2))
  let visible = true
  ScrollTrigger.create({ trigger: '.hero', start: 'top top', end: 'bottom top', onToggle: (s) => (visible = s.isActive) })
  gsap.ticker.add((_, dt) => {
    if (!visible) return
    lanes.forEach((l) => {
      l.off += (l.speed * dt) / 1000
      if (l.off >= 0) l.off -= l.ulen
      l.tp.setAttribute('startOffset', l.off.toFixed(2))
    })
  })
}

/* ───────────────────────── generic reveals */
function reveals() {
  if (reduced) {
    $$('[data-count]').forEach((el) => (el.textContent = (+el.dataset.count).toFixed(+el.dataset.dec || 0)))
    $('.weights').classList.add('in')
    $$('.cmp').forEach((c) => c.classList.add('in'))
    return
  }
  ScrollTrigger.batch('[data-reveal]', {
    start: 'top 88%',
    once: true,
    onEnter: (els) => gsap.to(els, { opacity: 1, y: 0, duration: 1.1, ease: 'expo.out', stagger: 0.08, onComplete: () => els.forEach((e) => e.classList.add('in')) }),
  })
  splits.forEach((words, el) => {
    if (el.classList.contains('hero-title')) return
    gsap.from(words, {
      yPercent: 110, duration: 1.2, ease: 'expo.out', stagger: 0.05,
      scrollTrigger: { trigger: el, start: 'top 85%', once: true },
    })
  })
  squiggles.forEach(([el, p]) =>
    gsap.to(p, { strokeDashoffset: 0, duration: 1.1, ease: 'power2.inOut', delay: 0.5, scrollTrigger: { trigger: el, start: 'top 85%', once: true } }),
  )
  $$('[data-count]').forEach((el) => {
    const to = parseFloat(el.dataset.count)
    const dec = +el.dataset.dec || 0
    const o = { v: 0 }
    ScrollTrigger.create({
      trigger: el, start: 'top 90%', once: true,
      onEnter: () => gsap.to(o, { v: to, duration: 1.8, ease: 'power3.out', onUpdate: () => (el.textContent = o.v.toFixed(dec)) }),
    })
  })
  ScrollTrigger.create({ trigger: '.weights', start: 'top 85%', once: true, onEnter: () => $('.weights').classList.add('in') })
}

/* ───────────────────────── dark band */
function band() {
  const track = $('.marquee-track')
  track.innerHTML += track.innerHTML
  if (reduced) return
  gsap.to(track, { xPercent: -50, duration: 28, ease: 'none', repeat: -1 })
  gsap.fromTo('.band-inner', { scaleX: 0.94 }, { scaleX: 1, ease: 'none', scrollTrigger: { trigger: '.band', start: 'top bottom', end: 'top 30%', scrub: true } })
}

/* ───────────────────────── problem story (pinned) */
function story() {
  const steps = $$('.story-step')
  const total = $('.row-total')
  const due = $('.row-due')
  const val = $('.rt-val')
  gsap.set(due, { height: 0, paddingTop: 0, paddingBottom: 0, opacity: 0, borderBottomWidth: 0 })
  gsap.set('.read-tag', { autoAlpha: 1, y: 0 })

  let step = -1
  const setStep = (i) => {
    if (i === step) return
    step = i
    steps.forEach((s, j) => s.classList.toggle('is-active', j === i))
    total.classList.toggle('lit', i === 0 || i === 2)
    total.classList.toggle('bad', i === 3)
    val.textContent = i >= 2 ? '10,576.00' : '12,480.00'
  }
  setStep(0)

  const tl = gsap.timeline({ defaults: { ease: 'power2.inOut' } })
  tl.to({}, { duration: 1 })
    .to('.read-tag', { autoAlpha: 0, y: 10, duration: 0.3 }, 'redesign')
    .to(due, { height: 'auto', paddingTop: 11, paddingBottom: 11, opacity: 1, borderBottomWidth: 1, duration: 0.6 }, 'redesign')
    .to('.v-old', { autoAlpha: 0, y: -12, duration: 0.4 }, 'redesign+=0.2')
    .fromTo('.v-new', { autoAlpha: 0, y: 12 }, { autoAlpha: 1, y: 0, duration: 0.4 }, 'redesign+=0.3')
    .to({}, { duration: 0.6 })
    .to('.read-tag', { autoAlpha: 1, y: 0, duration: 0.35 }, 'read')
    .to({}, { duration: 0.9 })
    .fromTo('.rule-tag', { autoAlpha: 0, y: 16 }, { autoAlpha: 1, y: 0, duration: 0.35 }, 'hold')
    .fromTo('.stamp', { autoAlpha: 0, scale: 2.2, rotate: -24 }, { autoAlpha: 1, scale: 1, rotate: -12, duration: 0.35, ease: 'back.out(2)' }, 'hold+=0.2')
    .to('.invoice', { rotate: 1.5, duration: 0.4 }, 'hold')
    .to({}, { duration: 0.8 })

  const marks = [0, tl.labels.redesign, tl.labels.read, tl.labels.hold].map((t) => t / tl.duration())
  ScrollTrigger.create({
    trigger: '.story', start: 'center center', end: '+=2200', pin: true, scrub: 0.6, animation: tl,
    onUpdate: (s) => setStep(marks.filter((m) => s.progress >= m - 0.02).length - 1),
  })
}

/* ───────────────────────── four steps */
function sceneTimelines() {
  const s = $$('.scene')
  return [
    gsap.timeline({ paused: true })
      .fromTo($$('.paper', s[0]), { rotate: 0, x: 0, y: 30, autoAlpha: 0 }, { autoAlpha: 1, y: 0, rotate: (i) => (i - 2) * 7, x: (i) => (i - 2) * 16, duration: 0.9, ease: 'expo.out', stagger: 0.06 })
      .fromTo($$('.chip', s[0]), { scale: 0.6, autoAlpha: 0, y: 14 }, { scale: 1, autoAlpha: 1, y: 0, duration: 0.7, ease: 'back.out(2)', stagger: 0.18 }, 0.5),
    gsap.timeline({ paused: true })
      .fromTo($$('.mrow', s[1]), { '--p': 0 }, { '--p': (i, el) => el.querySelector('i').style.getPropertyValue('--w'), duration: 0.8, ease: 'power3.out', stagger: 0.09 })
      .fromTo($('.gauge-fill', s[1]), { scaleX: 0 }, { scaleX: 0.78, duration: 1.2, ease: 'power2.inOut' }, 0.5)
      .fromTo($('.gauge-read b', s[1]), { autoAlpha: 0, x: -10 }, { autoAlpha: 1, x: 0, duration: 0.5 }, 1.4),
    gsap.timeline({ paused: true })
      .fromTo($('.doc-mini', s[2]), { y: -160, rotate: -10 }, { y: 0, rotate: 0, duration: 0.9, ease: 'bounce.out' })
      .fromTo($$('.cage span', s[2]), { scaleY: 0 }, { scaleY: 1, duration: 0.5, ease: 'power3.out', stagger: 0.06 }, 0.6)
      .fromTo($('.lock', s[2]), { scale: 0 }, { scale: 1, duration: 0.6, ease: 'back.out(3)' }, 1)
      .fromTo($('.pipe', s[2]), { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.4 }, 1.1)
      .fromTo($('.pipe-bar i', s[2]), { scale: 0 }, { scale: 1, duration: 0.5, ease: 'back.out(3)' }, 1.3),
    (() => {
      const paths = $$('.links path', s[3])
      paths.forEach((p) => gsap.set(p, { strokeDasharray: p.getTotalLength(), strokeDashoffset: p.getTotalLength() }))
      return gsap.timeline({ paused: true })
        .fromTo($$('.col-f span', s[3]), { x: -20, autoAlpha: 0 }, { x: 0, autoAlpha: 1, stagger: 0.08, duration: 0.5 })
        .fromTo($$('.col-l span', s[3]), { x: 20, autoAlpha: 0 }, { x: 0, autoAlpha: 1, stagger: 0.08, duration: 0.5 }, 0.1)
        .to(paths, { strokeDashoffset: 0, duration: 0.7, stagger: 0.15, ease: 'power2.inOut' }, 0.5)
        .fromTo($$('.checks li', s[3]), { y: 12, autoAlpha: 0 }, { y: 0, autoAlpha: 1, stagger: 0.35, duration: 0.5, ease: 'back.out(2)' }, 1.1)
    })(),
  ]
}

function fourSteps() {
  const scenes = $$('.scene')
  const copies = $$('.copy')
  const items = $$('.steps-nav li')
  const tls = sceneTimelines()
  let cur = -1
  const show = (i) => {
    if (i === cur) return
    const prev = cur
    cur = i
    items.forEach((li, j) => li.classList.toggle('is-active', j === i))
    const bar = items[i].parentElement
    if (bar.scrollWidth > bar.clientWidth) bar.scrollTo({ left: items[i].offsetLeft - 16, behavior: 'smooth' })
    ;[scenes, copies].forEach((group) => {
      if (prev >= 0) gsap.to(group[prev], { autoAlpha: 0, y: -16, duration: 0.35, ease: 'power2.in', onComplete: () => group[prev].classList.remove('is-active') })
      group[i].classList.add('is-active')
      gsap.fromTo(group[i], { autoAlpha: 0, y: 20 }, { autoAlpha: 1, y: 0, duration: 0.6, delay: prev >= 0 ? 0.2 : 0, ease: 'expo.out' })
    })
    tls[i].restart(true)
  }
  scenes.forEach((s) => gsap.set(s, { autoAlpha: 0 }))
  copies.forEach((c) => gsap.set(c, { autoAlpha: 0 }))

  const mm = gsap.matchMedia()
  mm.add('(min-width: 1081px)', () => {
    const st = ScrollTrigger.create({
      trigger: '.steps', start: 'center center', end: '+=2600', pin: true,
      onUpdate: (s) => show(Math.min(3, Math.floor(s.progress * 4))),
      onEnter: () => show(0),
    })
    items.forEach((li, i) => (li.onclick = () => scrollTo(st.start + (st.end - st.start) * ((i + 0.5) / 4), 0)))
    show(0)
  })
  mm.add('(max-width: 1080px)', () => {
    let timer = null
    const next = () => show((cur + 1) % 4)
    const start = () => { stop(); timer = setInterval(next, 5200) }
    const stop = () => clearInterval(timer)
    items.forEach((li, i) => (li.onclick = () => { show(i); start() }))
    ScrollTrigger.create({ trigger: '.steps', start: 'top 70%', end: 'bottom 20%', onToggle: (s) => (s.isActive ? (cur < 0 && show(0), start()) : stop()) })
    show(0)
    return stop
  })
}

/* ───────────────────────── signals list */
function signals() {
  $$('.sig').forEach((el) =>
    ScrollTrigger.create({ trigger: el, start: 'top 72%', end: 'bottom 28%', toggleClass: 'is-lit' }),
  )
}

/* ───────────────────────── architecture */
const STATUS = {
  normal: {
    docs: 'A normal invoice arrives as text.',
    reader: 'The existing reader pulls out the values, just like before.',
    fp: 'We note its labels and what its values look like.',
    check: 'Compared with the learned baseline: looks like itself.',
    gate: 'Score is under the line. The gate opens.',
    down: 'Delivered to accounting. Nobody had to look at it.',
  },
  drift: {
    docs: 'This invoice comes from a redesigned layout.',
    reader: 'The reader still pulls out values, with high confidence.',
    fp: 'But its labels and values look different.',
    check: 'Subtotal + tax no longer equals the total. Score jumps.',
    gate: 'Over the line. The gate slams shut.',
    quar: 'Locked in quarantine. It cannot reach accounting.',
    ai: 'A free local AI suggests which label now holds which value.',
    human: 'A reviewer approves the suggestion, or edits it.',
    patch: 'The fix is applied to this one document only.',
    verify: 'The same learned rules check the fixed values. They add up.',
    down: 'Released to accounting, with a full audit trail. The fix is discarded.',
  },
}

function architecture() {
  const svg = $('.arch-svg')
  const wires = $$('.wires path:not([stroke-dasharray])', svg)
  wires.forEach((p) => p.style.setProperty('--len', p.getTotalLength()))
  gsap.from($$('.node', svg), {
    autoAlpha: 0, y: 16, duration: 0.7, stagger: 0.05, ease: 'expo.out',
    scrollTrigger: { trigger: svg, start: 'top 75%', once: true },
  })
  gsap.to(wires, {
    strokeDashoffset: 0, duration: 0.6, stagger: 0.08, ease: 'power2.inOut',
    scrollTrigger: { trigger: svg, start: 'top 70%', once: true },
  })

  const dot = $('.dot', svg)
  const status = $('.arch-status')
  const nodes = $$('.node', svg).map((g) => {
    const r = g.querySelector('rect').getBBox()
    return { g, id: g.dataset.n, x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width / 2, h: r.height / 2 }
  })
  const buttons = $$('.arch-toggle .btn')
  let run = null

  function play(kind) {
    buttons.forEach((b) => {
      const on = b.dataset.route === kind
      b.classList.toggle('is-on', on)
      b.classList.toggle('btn-lav', on)
      b.classList.toggle('btn-ghost', !on)
    })
    run?.kill()
    nodes.forEach((n) => n.g.classList.remove('ping'))
    dot.classList.toggle('normal', kind === 'normal')
    const seen = new Set()
    gsap.set(dot, { attr: { cx: 0, cy: 0 } })
    run = gsap.timeline()
      .set(dot, { autoAlpha: 1 })
      .to(dot, {
        duration: kind === 'normal' ? 4 : 9, ease: 'none',
        motionPath: { path: `#route-${kind}`, align: `#route-${kind}`, alignOrigin: [0.5, 0.5] },
        onUpdate() {
          const m = dot.getCTM()
          const x = m.e, y = m.f
          nodes.forEach((n) => {
            const inside = Math.abs(x - n.x) < n.w && Math.abs(y - n.y) < n.h
            n.g.classList.toggle('ping', inside)
            if (inside && !seen.has(n.id) && STATUS[kind][n.id]) {
              seen.add(n.id)
              status.textContent = STATUS[kind][n.id]
              gsap.fromTo(status, { autoAlpha: 0, y: 8 }, { autoAlpha: 1, y: 0, duration: 0.4 })
            }
          })
        },
      })
      .to(dot, { autoAlpha: 0, duration: 0.4 })
  }
  buttons.forEach((b) => b.addEventListener('click', () => play(b.dataset.route)))
  ScrollTrigger.create({ trigger: svg, start: 'top 55%', once: true, onEnter: () => gsap.delayedCall(1.2, () => play('normal')) })
}

/* ───────────────────────── proof (horizontal) */
function proof() {
  const track = $('.cards-track')
  const dist = () => Math.max(0, track.scrollWidth - innerWidth)
  gsap.to(track, {
    x: () => -dist(), ease: 'none',
    scrollTrigger: { trigger: '.proof-pin', start: 'top top', end: () => `+=${dist()}`, pin: true, scrub: 0.8, invalidateOnRefresh: true },
  })
  gsap.from('.pcard', { y: 80, autoAlpha: 0, duration: 1, stagger: 0.07, ease: 'expo.out', scrollTrigger: { trigger: '.proof', start: 'top 60%', once: true } })
}

/* ───────────────────────── faq: smooth open/close */
function faq() {
  $$('details').forEach((d) => {
    const summary = d.querySelector('summary')
    const body = d.querySelector('p')
    summary.addEventListener('click', (e) => {
      e.preventDefault()
      if (d.open) {
        gsap.to(body, { height: 0, opacity: 0, duration: 0.4, ease: 'power2.inOut', onComplete: () => { d.open = false; gsap.set(body, { clearProps: 'all' }) } })
      } else {
        d.open = true
        gsap.fromTo(body, { height: 0, opacity: 0 }, { height: 'auto', opacity: 1, duration: 0.5, ease: 'expo.out', clearProps: 'height' })
      }
    })
  })
}

/* ───────────────────────── cta + footer */
function outro() {
  $$('.fl').forEach((el, i) => {
    gsap.to(el, { y: i % 2 ? 14 : -14, rotate: i % 2 ? 3 : -3, duration: 3 + (i % 3), ease: 'sine.inOut', yoyo: true, repeat: -1 })
    gsap.fromTo(el, { yPercent: 60 * ((i % 3) + 1) }, { yPercent: -60 * ((i % 3) + 1), ease: 'none', scrollTrigger: { trigger: '.cta-card', start: 'top bottom', end: 'bottom top', scrub: true } })
  })
  gsap.from('.next li', { y: 30, autoAlpha: 0, stagger: 0.1, duration: 0.9, ease: 'expo.out', scrollTrigger: { trigger: '.next', start: 'top 90%', once: true } })
  gsap.fromTo('.cta-card', { scale: 0.94 }, { scale: 1, ease: 'none', scrollTrigger: { trigger: '.cta', start: 'top bottom', end: 'top 35%', scrub: true } })
  gsap.from('.foot-mark .mark i', { scaleY: 0, transformOrigin: 'bottom', stagger: 0.08, duration: 1, ease: 'expo.out', scrollTrigger: { trigger: '.foot-mark', start: 'top 90%', once: true } })
  gsap.from('.foot-word', { yPercent: 40, autoAlpha: 0, duration: 1.2, ease: 'expo.out', scrollTrigger: { trigger: '.foot-mark', start: 'top 90%', once: true } })
}

/* ───────────────────────── boot */
flowText()
if (!reduced) heroIntro()
reveals()
band()
story()
fourSteps()
signals()
architecture()
proof()
faq()
if (!reduced) outro()
navSpy()
document.fonts?.ready.then(() => ScrollTrigger.refresh())
if (import.meta.env.DEV) {
  // Lets a hidden preview tab be stepped forward for screenshots.
  const pump = async (ms = 2000) => {
    const end = performance.now() + ms
    while (performance.now() < end) { gsap.ticker.tick(); await new Promise((r) => setTimeout(r, 30)) }
    gsap.ticker.tick()
  }
  const go = async (target, ms = 1800) => {
    const y = typeof target === 'number' ? target : $(target).getBoundingClientRect().top + scrollY - 80
    lenis ? lenis.scrollTo(y, { immediate: true, force: true }) : scrollTo(0, y)
    ScrollTrigger.update()
    await pump(ms)
    return scrollY
  }
  Object.assign(window, { gsap, ScrollTrigger, lenis, __pump: pump, __go: go })
}
