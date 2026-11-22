import { useEffect, useState } from 'react'
import { CHAPTERS } from './lib/data.js'
import { gsap, ScrollTrigger, goTo, lockScroll, reduce, startLenis } from './lib/motion.js'
import { G, Mark } from './Glyphs.jsx'
import Hero from './sections/Hero.jsx'
import { Gist, Problem, Confidence, Idea } from './sections/Story.jsx'
import { Learn, Score, Gate, Remap } from './sections/Steps.jsx'
import { Kinds, Architecture, Stack, Code, Console } from './sections/Build.jsx'
import { Results, Problems, Journey, Limits, Glossary, Run, End } from './sections/Outcome.jsx'

export default function App() {
  const [active, setActive] = useState(-1)
  const [menu, setMenu] = useState(false)
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light')

  useEffect(() => startLenis(), [])
  useEffect(() => { lockScroll(menu); document.body.classList.toggle('locked', menu) }, [menu])

  // in-page links go through Lenis so the jump is smooth too
  useEffect(() => {
    const onClick = (e) => {
      const a = e.target.closest('a[href^="#"]')
      if (!a) return
      e.preventDefault()
      setMenu(false)
      goTo(a.getAttribute('href').slice(1) || 'top')
    }
    document.addEventListener('click', onClick)
    return () => document.removeEventListener('click', onClick)
  }, [])

  // page-wide motion: progress bar, chapter tracking, reveals, headline words, count-ups
  useEffect(() => {
    const ctx = gsap.context(() => {
      gsap.to('.progress span', { scaleX: 1, ease: 'none', scrollTrigger: { start: 0, end: 'max', scrub: 0.2 } })

      CHAPTERS.forEach(([id], i) => ScrollTrigger.create({
        trigger: `#${id}`, start: 'top 45%', end: 'bottom 45%',
        onToggle: (self) => self.isActive && setActive(i),
        onLeaveBack: () => i === 0 && setActive(-1),
      }))

      if (reduce) return
      gsap.set('[data-reveal]', { opacity: 0 })
      ScrollTrigger.batch('[data-reveal]', {
        start: 'top 88%', once: true,
        onEnter: (els) => gsap.fromTo(els, { y: 34, opacity: 0, filter: 'blur(6px)' },
          { y: 0, opacity: 1, filter: 'blur(0px)', duration: 0.9, ease: 'expo.out', stagger: 0.07, overwrite: true,
            clearProps: 'filter,transform' }),
      })

      gsap.utils.toArray('.split').forEach((h) => gsap.from(h.querySelectorAll('.w > span'), {
        yPercent: 110, rotate: 4, duration: 1, ease: 'expo.out', stagger: 0.045,
        scrollTrigger: { trigger: h, start: 'top 88%', once: true },
      }))
      gsap.utils.toArray('.ch-num').forEach((n) => gsap.from(n, {
        opacity: 0, x: -24, duration: 0.9, ease: 'expo.out',
        scrollTrigger: { trigger: n, start: 'top 90%', once: true },
      }))
    })
    // count-ups run even with reduced motion (they just land instantly)
    const counts = gsap.utils.toArray('[data-count]').map((el) => {
      const to = +el.dataset.count, dec = +(el.dataset.dec || 0), o = { v: 0 }
      return ScrollTrigger.create({
        trigger: el, start: 'top 92%', once: true,
        onEnter: () => gsap.to(o, { v: to, duration: reduce ? 0 : 1.6, ease: 'power3.out',
          onUpdate: () => { el.textContent = o.v.toFixed(dec) } }),
      })
    })
    const refresh = () => ScrollTrigger.refresh()
    document.fonts?.ready.then(refresh)
    addEventListener('load', refresh)
    return () => { ctx.revert(); counts.forEach((c) => c.kill()); removeEventListener('load', refresh) }
  }, [])

  const flipTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('tdq-theme', next) } catch { /* private mode */ }
  }

  const cur = CHAPTERS[active]
  const num = (i) => String(i + 1).padStart(2, '0')

  return (
    <>
      <div className="progress" aria-hidden="true"><span /></div>

      <header className="bar">
        <a className="brand" href="#top" aria-label="Drift Quarantine, back to top"><Mark className="brand-mark" /><b>Drift Quarantine</b></a>
        <div className="bar-now" aria-live="polite">
          <span key={active} className="bar-now-in"><span className="mono">{cur ? num(active) : '00'}</span>{cur ? cur[1] : 'Start'}</span>
        </div>
        <div className="bar-end">
          <a className="bar-link" href="#run">Run it</a>
          <button className={`theme-sw${theme === 'dark' ? ' dark' : ''}`} type="button" role="switch" aria-checked={theme === 'dark'} onClick={flipTheme} aria-label="Dark mode">
            <G name="sun" /><G name="moon" /><span className="theme-knob" />
          </button>
          <button className={`icon-btn menu-btn${menu ? ' open' : ''}`} type="button" onClick={() => setMenu(!menu)}
            aria-label={menu ? 'Close chapters' : 'Open chapters'} aria-expanded={menu}><span /><span /></button>
        </div>
      </header>

      <nav className="rail" aria-label="Chapters">
        <ol>
          {CHAPTERS.map(([id, name], i) => (
            <li key={id} className={i === active ? 'on' : i < active ? 'past' : ''}>
              <a href={`#${id}`}><i /><span>{name}</span></a>
            </li>
          ))}
        </ol>
      </nav>

      <div className={`sheet${menu ? ' open' : ''}`} aria-hidden={!menu} onClick={(e) => e.target === e.currentTarget && setMenu(false)}>
        <div className="sheet-in">
          <p className="eyebrow">Chapters</p>
          <ol>
            {CHAPTERS.map(([id, name], i) => (
              <li key={id} style={{ '--i': i }} className={i === active ? 'on' : ''}>
                <a href={`#${id}`} tabIndex={menu ? 0 : -1}><span className="mono">{num(i)}</span>{name}</a>
              </li>
            ))}
          </ol>
        </div>
      </div>

      <main>
        <Hero />
        <Gist /><Problem /><Confidence /><Idea />
        <Learn /><Score /><Gate /><Remap />
        <Kinds /><Architecture /><Stack /><Code /><Console />
        <Results /><Problems /><Journey /><Limits /><Glossary /><Run />
        <End />
      </main>
    </>
  )
}
