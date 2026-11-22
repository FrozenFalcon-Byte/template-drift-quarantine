import { useEffect, useRef } from 'react'
import { gsap, reduce, scramble, useInView } from '../lib/motion.js'
import { G } from '../Glyphs.jsx'
import { LIMIT } from '../lib/data.js'

// Two invoices from the same supplier. The second uses the new layout: "Total"
// now holds the pre-tax amount and the real total moved to "Amount Due".
const NORMAL = {
  id: 'INV-2040',
  lines: [['Invoice No', 'INV-2040'], ['Invoice Date', '2026-09-27'], ['Customer', 'Konkan Logistics'],
    ['Subtotal', '10,508.00'], ['Tax', '1,891.44'], ['Total', '12,399.44'], ['Currency', 'INR']],
  tags: ['invoice_number', 'invoice_date', 'customer_name', 'subtotal', 'tax', 'total_amount', 'currency'],
  score: 0,
}
const DRIFT = {
  id: 'INV-2041',
  lines: [['Invoice No', 'INV-2041'], ['Invoice Date', '2026-09-28'], ['Customer', 'Konkan Logistics'],
    ['Subtotal', '8,240.00'], ['Tax', '1,483.20'], ['Total', '8,240.00'], ['Amount Due', '9,723.20']],
  tags: ['invoice_number', 'invoice_date', 'customer_name', 'subtotal', 'tax', 'total_amount', null],
  score: 0.148,
}
const CAPS = ['arrives', 'extractor reads it', 'checkpoint scores it', 'decision', 'one-off remap']
// meter: the limit sits at 30% so small scores stay visible
const pct = (v) => (v <= LIMIT ? (v / LIMIT) * 30 : 30 + Math.min(1, (v - LIMIT) / (0.25 - LIMIT)) * 70)

export default function Hero() {
  const root = useRef(null)
  const stage = useRef(null)
  const tlRef = useRef(null)
  const inView = useInView(stage)

  useEffect(() => {
    const q = gsap.utils.selector(root)
    const doc = q('.hs-doc')[0], scan = q('.hs-scan')[0], stamp = q('.hs-stamp')[0]
    const lines = q('.hs-ln'), lbs = q('.hs-ln .lb'), vls = q('.hs-ln .vl'), tags = q('.hs-tag'), tagT = q('.hs-tag b')
    const brs = q('.hs-br'), stateEl = q('.hs-state')[0], idEl = q('.hs-id')[0], noteEl = q('.hs-note span')[0]
    const scoreEl = q('.hs-score')[0], fill = q('.hs-m-fill')[0], meter = q('.hs-meter')[0]
    const capT = q('.hs-cap-t')[0], dots = q('.hs-cap-dots i'), frame = q('.hs-frame')[0]
    const sc = { v: 0 }

    const meterDraw = () => {
      scoreEl.textContent = sc.v.toFixed(3)
      fill.style.width = `${pct(sc.v)}%`
      meter.classList.toggle('over', sc.v > LIMIT)
    }
    const state = (s, label) => { stateEl.dataset.s = s; stateEl.textContent = label; frame.dataset.s = s }
    const cap = (i, text) => { capT.textContent = text; dots.forEach((d, k) => d.classList.toggle('on', k <= i)) }
    const note = (t, tone = '') => { noteEl.textContent = t; noteEl.className = tone }
    const reset = (d) => {
      idEl.textContent = d.id
      lines.forEach((l) => l.classList.remove('flag', 'good', 'dim'))
      tags.forEach((t, i) => { t.classList.remove('hot'); tagT[i].textContent = d.tags[i] ?? '' })
      gsap.set(tags, { opacity: 0, y: 0 })
      gsap.set(brs, { x: 0 })
      gsap.set(stamp, { opacity: 0 })
      brs.forEach((b) => b.classList.remove('clamp'))
      sc.v = 0; meterDraw(); note(' ')
    }

    if (reduce) {
      reset(DRIFT)
      DRIFT.lines.forEach(([l, v], i) => { lbs[i].textContent = l; vls[i].textContent = v })
      gsap.set(tags, { opacity: 1 }); gsap.set(doc, { opacity: 1 })
      lines[5].classList.add('flag'); sc.v = DRIFT.score; meterDraw()
      state('held', 'quarantined'); note('subtotal + tax ≠ total_amount', 'bad')
      cap(3, 'A redesigned invoice is held before its wrong total goes anywhere')
      return
    }

    const cycle = (drift) => {
      const d = drift ? DRIFT : NORMAL
      const t = gsap.timeline()
      t.call(() => {
        reset(d); state('in', 'received')
        cap(0, drift ? 'The next invoice: same supplier, new layout' : 'A normal invoice arrives')
      })
      t.fromTo(doc, { x: -36, opacity: 0 }, { x: 0, opacity: 1, duration: 0.7, ease: 'expo.out' })
      d.lines.forEach(([l, v], i) => {
        t.add(scramble(lbs[i], l, 0.45), 0.15 + i * 0.07)
        t.add(scramble(vls[i], v, 0.55), 0.22 + i * 0.07)
      })

      t.addLabel('scan', '+=0.3')
      t.call(() => { state('read', 'reading'); cap(1, 'The extractor reads each field from its label') }, null, 'scan')
      t.fromTo(scan, { top: '0%', opacity: 1 }, { top: '100%', duration: 1.4, ease: 'none' }, 'scan')
      d.tags.forEach((tag, i) => {
        if (!tag) return
        t.fromTo(tags[i], { opacity: 0, x: 10 }, { opacity: 1, x: 0, duration: 0.4, ease: 'back.out(2.2)' }, `scan+=${0.1 + i * 0.18}`)
      })
      t.to(scan, { opacity: 0, duration: 0.2 })
      t.call(() => drift
        ? (tags[5].classList.add('hot'), note('total_amount = 8,240.00 · confidence 0.97', 'ok'))
        : note('7 fields read · confidence 0.97', 'ok'))

      t.addLabel('score', '+=0.9')
      t.call(() => { state('score', 'scoring'); cap(2, 'The checkpoint compares it with the baseline') }, null, 'score')
      if (drift) t.call(() => { lines[5].classList.add('flag'); note('subtotal + tax ≠ total_amount', 'bad') }, null, 'score+=0.5')
      t.to(sc, { v: d.score, duration: drift ? 1.2 : 0.8, ease: 'power2.out', onUpdate: meterDraw }, 'score+=0.5')

      if (!drift) {
        t.call(() => { state('pass', 'passed'); cap(3, 'Score 0.000, under the limit: delivered'); note('→ downstream', 'ok') }, null, '+=0.25')
        t.to(doc, { x: 46, opacity: 0, duration: 0.65, ease: 'power2.in' }, '+=1.5')
        return t
      }

      t.call(() => { state('held', 'quarantined'); cap(3, 'Over the limit: held. Nothing reaches accounting'); brs.forEach((b) => b.classList.add('clamp')) }, null, '+=0.25')
      t.to(brs[0], { x: 14, duration: 0.32, ease: 'back.in(1.6)' }, '<')
      t.to(brs[1], { x: -14, duration: 0.32, ease: 'back.in(1.6)' }, '<')
      t.fromTo(doc, { x: 0 }, { x: 3, duration: 0.05, repeat: 5, yoyo: true, ease: 'none' })

      t.addLabel('remap', '+=1.3')
      t.call(() => { state('remap', 'remapping'); cap(4, 'A one-off remap, approved by a person'); note('remap: total_amount → Amount Due', 'lav') }, null, 'remap')
      t.to(tags[5], { y: () => lines[6].offsetTop - lines[5].offsetTop, duration: 0.9, ease: 'expo.inOut' }, 'remap+=0.4')
      t.call(() => { lines[5].classList.replace('flag', 'dim'); lines[6].classList.add('good') }, null, 'remap+=1.1')
      t.call(() => { note('8,240.00 + 1,483.20 = 9,723.20 ✓', 'ok'); sc.v = 0; meterDraw() }, null, 'remap+=1.9')
      t.call(() => { state('rel', 'released'); cap(4, 'Checked again, then released'); brs.forEach((b) => b.classList.remove('clamp')) }, null, 'remap+=2.6')
      t.to(brs, { x: 0, duration: 0.6, ease: 'expo.out' }, 'remap+=2.6')
      t.fromTo(stamp, { scale: 1.7, opacity: 0, rotate: -16 }, { scale: 1, opacity: 1, rotate: -8, duration: 0.5, ease: 'back.out(2)' }, 'remap+=2.7')
      t.to(doc, { x: 46, opacity: 0, duration: 0.65, ease: 'power2.in' }, '+=1.8')
      return t
    }

    const tl = gsap.timeline({ repeat: -1, paused: true })
    tl.add(cycle(false)).add(cycle(true))
    tlRef.current = tl
    return () => tl.kill()
  }, [])

  useEffect(() => {
    const tl = tlRef.current
    if (!tl) return
    if (inView) tl.play()
    else tl.pause()
  }, [inView])

  // title lines rise in once on load
  useEffect(() => {
    if (reduce) return
    const ctx = gsap.context(() => {
      gsap.from('.ht-line > span', { yPercent: 110, duration: 1.2, ease: 'expo.out', stagger: 0.12, delay: 0.1 })
      gsap.from(['.hero .eyebrow', '.hero-lede', '.hero-cta', '.hero-facts li'], { y: 22, opacity: 0, duration: 1, ease: 'expo.out', stagger: 0.08, delay: 0.35 })
      gsap.from('.hero-stage', { y: 40, opacity: 0, scale: 0.97, duration: 1.3, ease: 'expo.out', delay: 0.25 })
    }, root)
    return () => ctx.revert()
  }, [])

  return (
    <section className="hero" id="top" ref={root}>
      <div className="hero-copy">
        <p className="eyebrow"><span className="dot" /> Template-Drift Quarantine</p>
        <h1 className="hero-title">
          <span className="ht-line"><span>Catch the wrong values</span></span>
          <span className="ht-line"><span>that <em>look right.</em></span></span>
        </h1>
        <p className="hero-lede">When a supplier quietly changes the layout of their invoice, the software that reads it can grab the wrong number and still be 97% sure of itself. We built a checkpoint that notices the layout changed, holds the document, and helps a person fix it before the wrong number goes anywhere.</p>
        <div className="hero-cta">
          <a className="btn solid" href="#gist">Start reading <G name="arrow" /></a>
          <a className="btn" href="#results">Jump to results</a>
        </div>
        <ul className="hero-facts">
          <li><span className="hf-n"><b className="mono" data-count="94.5" data-dec="1">0.0</b>%</span><span>of documents with a wrong value caught</span></li>
          <li><span className="hf-n"><b className="mono" data-count="0" data-dec="0">0</b>%</span><span>false alarms on normal documents</span></li>
          <li><span className="hf-n"><b className="mono" data-count="70">0</b></span><span>tests guarding the rules</span></li>
        </ul>
      </div>

      <figure className="hero-stage" ref={stage} aria-label="Animation: a normal invoice passes the checkpoint; a redesigned one is held, remapped by a person and released.">
        <div className="hs-frame" data-s="in">
          <div className="hs-head">
            <span className="hs-state" data-s="in">received</span>
            <span className="hs-id mono">INV-2040</span>
          </div>
          <div className="hs-body">
            <svg className="hs-br l" viewBox="0 0 20 300" preserveAspectRatio="none" aria-hidden="true"><path d="M18 2H3v296h15" /></svg>
            <svg className="hs-br r" viewBox="0 0 20 300" preserveAspectRatio="none" aria-hidden="true"><path d="M2 2h15v296H2" /></svg>
            <div className="hs-doc mono">
              <div className="hs-title">TAX INVOICE</div>
              {NORMAL.lines.map((_, i) => (
                <div className="hs-ln" key={i}>
                  <span className="hs-tag"><b /></span>
                  <span className="lb" /><span className="vl" />
                </div>
              ))}
              <div className="hs-scan" />
              <div className="hs-stamp">RELEASED</div>
            </div>
          </div>
          <div className="hs-foot">
            <div className="hs-meter">
              <div className="hs-m-top"><span>drift score</span><b className="hs-score mono">0.000</b></div>
              <div className="hs-m-track"><i className="hs-m-fill" /><i className="hs-m-lim" style={{ left: '30%' }}><span>limit {LIMIT.toFixed(3)}</span></i></div>
            </div>
            <div className="hs-note mono"><span>&nbsp;</span></div>
          </div>
        </div>
        <figcaption className="hs-cap">
          <span className="hs-cap-dots" aria-hidden="true">{CAPS.map((c) => <i key={c} title={c} />)}</span>
          <span className="hs-cap-t">A normal invoice arrives</span>
        </figcaption>
      </figure>
      <a className="scroll-hint" href="#gist" aria-label="Scroll down"><span /></a>
    </section>
  )
}
