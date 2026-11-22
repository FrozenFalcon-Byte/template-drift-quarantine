import { useEffect, useRef, useState } from 'react'
import { G, Chapter, Mark } from '../Glyphs.jsx'
import { ABLATION, GLOSSARY, JOURNEY, LIMITS, PROBLEMS, RESULTS, RUN } from '../lib/data.js'
import { gsap, reduce, useInView } from '../lib/motion.js'

function useSeen(ref, margin = '0px 0px -15% 0px') {
  const inView = useInView(ref, margin)
  const [seen, setSeen] = useState(false)
  useEffect(() => { if (inView) setSeen(true) }, [inView])
  return seen
}

/* ───────────────────────── 14 · results */
function Waffle({ ok, blocked, title }) {
  const ref = useRef(null)
  const seen = useSeen(ref)
  const n = ok + blocked
  return (
    <div className={`waf card${seen ? ' seen' : ''}`} ref={ref} data-reveal>
      <p className="waf-t">{title}</p>
      <div className="waf-cells" aria-hidden="true">
        {[...Array(n)].map((_, i) => <i key={i} className={i < ok ? 'good' : 'bad'} style={{ '--d': `${i * 28}ms` }}>{i < ok ? '' : <G name="x" />}</i>)}
      </div>
      <ul className="waf-k">
        <li><i className="good" />{ok} fully right, released</li>
        <li><i className="bad" />{blocked} wrong, blocked at release</li>
        <li><i className="leak" /><b>0</b> wrong and released</li>
      </ul>
    </div>
  )
}

export function Results() {
  const [x, setX] = useState('template')
  const bars = useRef(null), abl = useRef(null)
  const seen = useSeen(bars), seenA = useSeen(abl)
  return (
    <Chapter id="results" num="14" title="Does it work?"
      lede="We measured it on 3 document types, 5 random seeds and 2 different extractors. Per type and seed: 300 normal documents to learn from, 150 to set the limit, 500 to count false alarms, and 700 drifted ones spread over the eight kinds.">
      <div className="res-bars card" ref={bars} data-reveal>
        <div className="tog" role="tablist" aria-label="Extractor">
          {[['template', 'Template extractor'], ['regex', 'Regex extractor']].map(([k, l]) => (
            <button key={k} role="tab" aria-selected={x === k} className={x === k ? 'on' : ''} onClick={() => setX(k)}>{l}</button>
          ))}
        </div>
        {RESULTS[x].map(([label, v, tone, zero], i) => (
          <div className={`rb ${tone}`} key={i}>
            <span className="rb-l">{label}</span>
            <div className="rb-track"><i style={{ width: seen ? `${v}%` : 0, transitionDelay: `${i * 70}ms` }} />{zero && <em>zero</em>}</div>
            <b className="mono">{v.toFixed(1)}%</b>
          </div>
        ))}
        <p className="fine">5-seed means. Source: <code>scripts/evidence.py</code> → <code>docs/patent/evidence.md</code> §3.</p>
      </div>

      <div className="kpis">
        <div className="kpi" data-reveal><span className="kpi-n"><b className="mono" data-count="0.14" data-dec="2">0.00</b> ms</span><span>to check one document (median, CPU)</span></div>
        <div className="kpi" data-reveal><span className="kpi-n"><b className="mono" data-count="2.4" data-dec="1">0.0</b>%</span><span>of drifted documents still deliver a wrong value</span></div>
        <div className="kpi" data-reveal><span className="kpi-n"><b className="mono" data-count="70">0</b>%</span><span>of harmless layout changes are held too: the price of safety</span></div>
      </div>

      <h3 className="sub" data-reveal>Take one check away, and see what breaks</h3>
      <div className="abl card" ref={abl} data-reveal>
        {ABLATION.map(([l, v], i) => (
          <div className={`ab${i === 0 ? ' full' : ''}${v < 85 ? ' drop' : ''}`} key={l}>
            <span>{l}</span>
            <div className="ab-track"><i style={{ width: seenA ? `${((v - 60) / 40) * 100}%` : 0, transitionDelay: `${i * 90}ms` }} /></div>
            <b className="mono">{v.toFixed(1)}%</b>
          </div>
        ))}
        <p className="fine">High-confidence wrong values caught, one part of the fingerprint switched off, limit recalibrated (seed 0, axis from 60%). The value rules and ID patterns carry the confident cases, which is why they sit in the main claims.</p>
      </div>

      <h3 className="sub" data-reveal>The AI remap, with a free 7B model on a laptop</h3>
      <div className="waf-grid">
        <Waffle ok={18} blocked={12} title="30 held synthetic documents" />
        <Waffle ok={36} blocked={5} title="41 held independent documents" />
      </div>
      <p className="aside" data-reveal><G name="spark" /> <span>The small model gets 95.5% of fields right but only 60% of whole documents. That's fine: the safety doesn't come from the model being smart, it comes from the check after it. A bigger model would just mean fewer clicks.</span></p>

      <div className="indep card" data-reveal>
        <div>
          <p className="eyebrow">Independent test</p>
          <h3>A different AI played the supplier</h3>
          <p>To be sure we weren't just catching our own injector's habits, <code>llama3.1:8b</code> redesigned documents from eight vague briefs ("new billing system", "redesign from scratch", "some old labels kept but meaning changed"). It never saw the detector. Each result was checked mechanically; 4 of 45 were thrown out.</p>
          <p className="fine">What it doesn't show: its redesigns were mostly obvious relabels, so confidence routing caught the same 4 documents. The subtle label-reuse case still rests on the main experiment.</p>
        </div>
        <ul className="indep-n">
          <li><span><b className="mono" data-count="41">0</b> / 41</span>redesigns held</li>
          <li><span><b className="mono" data-count="4">0</b> / 4</span>wrong values caught</li>
          <li><span><b className="mono" data-count="0">0</b></span>wrong values delivered</li>
        </ul>
      </div>
    </Chapter>
  )
}

/* ───────────────────────── 15 · problems */
export function Problems() {
  const ref = useRef(null)
  useEffect(() => {
    if (reduce) return
    const ctx = gsap.context(() => {
      gsap.fromTo('.pr-line i', { scaleY: 0 }, { scaleY: 1, ease: 'none', scrollTrigger: { trigger: '.pr', start: 'top 70%', end: 'bottom 70%', scrub: 0.4 } })
      gsap.utils.toArray('.pr-item').forEach((el) => gsap.fromTo(el.querySelector('.pr-g'), { scale: 0.4, rotate: -30 },
        { scale: 1, rotate: 0, ease: 'back.out(2)', duration: 0.7, scrollTrigger: { trigger: el, start: 'top 75%', once: true } }))
    }, ref)
    return () => ctx.revert()
  }, [])
  return (
    <Chapter id="problems" num="15" title="Problems we hit, and how we got past them" lede="The honest build log. Each one changed the design.">
      <div className="pr" ref={ref}>
        <div className="pr-line" aria-hidden="true"><i /></div>
        {PROBLEMS.map(([g, tag, title, p, f], i) => (
          <article className={`pr-item${i % 2 ? ' r' : ''}`} key={title} data-reveal>
            <span className="pr-g"><G name={g} /></span>
            <div className="pr-body card">
              <p className="pr-tag mono">{String(i + 1).padStart(2, '0')} · {tag}</p>
              <h3>{title}</h3>
              <p className="pr-p"><b>Problem.</b> {p}</p>
              <p className="pr-f"><b>Fix.</b> {f}</p>
            </div>
          </article>
        ))}
      </div>
    </Chapter>
  )
}

/* ───────────────────────── 16–19 */
export function Journey() {
  return (
    <Chapter id="journey" num="16" title="How we got here" lede="Straight from the git history.">
      <ol className="jr">
        {JOURNEY.map(([d, t, p]) => <li key={t} data-reveal><time className="mono">{d}</time><div><b>{t}</b><p>{p}</p></div></li>)}
      </ol>
    </Chapter>
  )
}

export function Limits() {
  return (
    <Chapter id="limits" num="17" title={'What it doesn\'t do (yet)'} lede="Being clear about the edges is part of the work.">
      <div className="lim">
        {LIMITS.map(([g, b, p]) => <div className="lim-i card" key={b} data-reveal><span className="glyph"><G name={g} /></span><b>{b}</b><p>{p}</p></div>)}
      </div>
    </Chapter>
  )
}

export function Glossary() {
  return (
    <Chapter id="glossary" num="18" title="Words we use">
      <dl className="gl">
        {GLOSSARY.map(([t, d]) => <div key={t} data-reveal><dt>{t}</dt><dd>{d}</dd></div>)}
      </dl>
    </Chapter>
  )
}

export function Run() {
  return (
    <Chapter id="run" num="19" title="Run it on your laptop" lede="Everything stays local. No accounts, no paid keys.">
      <div className="run">
        {RUN.map(([t, cmds, note], i) => (
          <div className="run-step" key={t} data-reveal>
            <span className="run-n mono">{i + 1}</span>
            <div>
              <b>{t}</b>
              <pre className="term mono">{cmds.map((c) => <span key={c}>{c}</span>)}</pre>
              {note && <p className="fine">{note}</p>}
            </div>
          </div>
        ))}
      </div>
    </Chapter>
  )
}

export function End() {
  return (
    <footer className="end">
      <Mark className="end-mark" />
      <p className="end-t">Learn. Score. Hold. <em>Fix once.</em></p>
      <p className="fine">Template-Drift Quarantine · private working copy, not for distribution before filing.</p>
      <a className="btn small" href="#top">Back to top</a>
    </footer>
  )
}
