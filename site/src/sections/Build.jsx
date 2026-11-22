import { useEffect, useMemo, useRef, useState } from 'react'
import { G, Chapter, Mark } from '../Glyphs.jsx'
import { CODE, KINDS, LIMIT, STACK } from '../lib/data.js'
import { reduce, scramble, useInView } from '../lib/motion.js'

/* ───────────────────────── 09 · kinds */
function KindCard({ d, i }) {
  const ref = useRef(null)
  const inView = useInView(ref)
  const [after, setAfter] = useState(false)
  useEffect(() => {
    if (!inView || reduce) return
    let t = setTimeout(function flip() { setAfter((a) => !a); t = setTimeout(flip, 2900) }, 900 + i * 260)
    return () => clearTimeout(t)
  }, [inView, i])
  useEffect(() => {
    const lines = ref.current.querySelectorAll('.kd-ln')
    const to = after ? d.after : d.before
    const tw = [...lines].map((el, k) => scramble(el, to[k], 0.55))
    return () => tw.forEach((x) => x.progress(1).kill())
  }, [after, d])
  const changed = (k) => after && !d.before.includes(d.after[k])
  const pct = Math.min(100, (d.s / 0.5) * 100)
  return (
    <article className={`kd${after ? ' after' : ''}`} ref={ref} data-reveal>
      <div className="kd-h"><span className="glyph"><G name={d.g} /></span><b>{d.name}</b><span className="kd-tag mono">{after ? 'after' : 'before'}</span></div>
      <div className="kd-doc mono">{d.before.map((l, k) => <div key={k} className={`kd-ln${changed(k) ? ' ch' : ''}`}>{l}</div>)}</div>
      <p>{d.say}</p>
      <div className="kd-s">
        <div className="kd-track"><i style={{ width: after ? `${pct}%` : '0%' }} /><em style={{ left: `${(LIMIT / 0.5) * 100}%` }} /></div>
        <span className="mono">{after ? d.s.toFixed(3) : '0.000'}</span>
      </div>
    </article>
  )
}

export function Kinds() {
  return (
    <Chapter id="kinds" num="09" title="Eight ways a layout can change"
      lede={<>To test the idea we wrote a <b>drift injector</b>: code that takes a clean synthetic document and changes it the way a real supplier might. Each card replays its change. The bar is the drift score our scorer gave that example; the tick is the limit.</>}>
      <div className="kinds">{KINDS.map((d, i) => <KindCard d={d} i={i} key={d.k} />)}</div>
      <p className="aside" data-reveal><G name="spark" /> <span>In 7 of the 8 kinds, every document that carried a wrong value was caught. Label reuse is the hard one: <b>78.5%</b> caught, against <b>0%</b> for confidence routing.</span></p>
    </Chapter>
  )
}

/* ───────────────────────── 10 · architecture */
const NODES = {
  wide: {
    vb: [1000, 430], w: 132, h: 54,
    n: { src: [20, 188], ext: [192, 188], base: [364, 40], fp: [364, 188], gate: [536, 188], down: [848, 40],
      q: [536, 336], rm: [692, 336], rv: [848, 336], ver: [848, 188], audit: [192, 336] },
  },
  tall: {
    vb: [400, 860], w: 124, h: 52,
    n: { src: [138, 16], ext: [138, 108], base: [0, 200], fp: [138, 200], gate: [138, 300], down: [272, 300],
      q: [138, 420], rm: [138, 520], rv: [138, 620], ver: [272, 620], audit: [0, 420] },
  },
}
const LABEL = {
  src: ['Supplier documents', 'invoices, POs, bills'], ext: ['Extractor', 'unchanged'], base: ['Baseline', 'learned, step 1'],
  fp: ['Fingerprint + score', 'step 2'], gate: ['Gate', 'step 3'], down: ['Downstream', 'accounting, ERP'],
  q: ['Quarantine', 'held documents'], rm: ['Remap proposer', 'LangGraph + local LLM'], rv: ['Review console', 'a person decides'],
  ver: ['Release check', 'same learned rules'], audit: ['Audit log', 'who, when, why'],
}
const EDGES = [['src', 'ext'], ['ext', 'fp'], ['base', 'fp', 'dash'], ['fp', 'gate'], ['gate', 'down', 'good'], ['gate', 'q', 'bad'],
  ['q', 'rm', 'bad'], ['rm', 'rv', 'bad'], ['rv', 'ver', 'bad'], ['ver', 'down', 'good'], ['gate', 'audit', 'dash'], ['rv', 'audit', 'dash']]

function useWide() {
  const [wide, setWide] = useState(() => innerWidth > 700)
  useEffect(() => {
    const m = matchMedia('(min-width: 701px)')
    const on = () => setWide(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [])
  return wide
}

export function Architecture() {
  const L = NODES[useWide() ? 'wide' : 'tall']
  const c = (k) => [L.n[k][0] + L.w / 2, L.n[k][1] + L.h / 2]
  // orthogonal route between two node centres, leaving the box edge
  const route = (a, b) => {
    const [x1, y1] = c(a), [x2, y2] = c(b)
    if (Math.abs(y1 - y2) < 2) return `M${x1 + Math.sign(x2 - x1) * L.w / 2} ${y1} H${x2 - Math.sign(x2 - x1) * L.w / 2}`
    if (Math.abs(x1 - x2) < 2) return `M${x1} ${y1 + Math.sign(y2 - y1) * L.h / 2} V${y2 - Math.sign(y2 - y1) * L.h / 2}`
    return `M${x1} ${y1 + Math.sign(y2 - y1) * L.h / 2} V${y2} H${x2 - Math.sign(x2 - x1) * L.w / 2}`
  }
  const through = (ks) => ks.map((k, i) => `${i ? 'L' : 'M'}${c(k)[0]} ${c(k)[1]}`).join(' ')
  const good = through(['src', 'ext', 'fp', 'gate']) + ` L${c('gate')[0]} ${c('down')[1]} L${c('down')[0]} ${c('down')[1]}`
  const bad = through(['src', 'ext', 'fp', 'gate', 'q', 'rm', 'rv', 'ver', 'down'])
  return (
    <Chapter id="architecture" num="10" title="How the pieces fit"
      lede="The dots are documents. Green ones pass straight through. Coral ones take the long way: quarantine, a proposal, a person, a check.">
      <div className="arch card" data-reveal>
        <svg className="arch-svg" viewBox={`0 0 ${L.vb[0]} ${L.vb[1]}`} role="img"
          aria-label="Supplier documents go to the extractor, then fingerprint and score against the baseline, then the gate. Passed documents go downstream. Held ones go to quarantine, the remap proposer, the review console and the release check before going downstream. The gate and console write to the audit log.">
          <defs><marker id="aa" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" /></marker></defs>
          {EDGES.map(([a, b, k]) => <path key={a + b} className={`ae ${k ?? ''}`} d={route(a, b)} markerEnd="url(#aa)" />)}
          {Object.entries(L.n).map(([k, [x, y]]) => (
            <g key={k} className={`an an-${k}`} transform={`translate(${x} ${y})`}>
              <rect width={L.w} height={L.h} rx="12" />
              <text x={L.w / 2} y={L.h / 2 - 3}>{LABEL[k][0]}</text>
              <text className="sub" x={L.w / 2} y={L.h / 2 + 13}>{LABEL[k][1]}</text>
            </g>
          ))}
          {!reduce && [0, 1, 2, 3].map((i) => (
            <circle key={`g${i}`} className="pkt good" r="6"><animateMotion dur="5s" begin={`${i * 1.25}s`} repeatCount="indefinite" path={good} keyPoints="0;1" keyTimes="0;1" calcMode="linear" /></circle>
          ))}
          {!reduce && [0, 1].map((i) => (
            <circle key={`b${i}`} className="pkt bad" r="6"><animateMotion dur="9s" begin={`${0.6 + i * 4.5}s`} repeatCount="indefinite" path={bad} /></circle>
          ))}
        </svg>
      </div>
      <div className="arch-legend">
        <div data-reveal><i className="good" /><span><b>Normal path.</b> About 0.14 ms of checking per document.</span></div>
        <div data-reveal><i className="bad" /><span><b>Held path.</b> The model runs only here, never on normal documents.</span></div>
        <div data-reveal><i className="mute" /><span><b>Audit log.</b> Every decision written with who, when and why.</span></div>
      </div>
    </Chapter>
  )
}

/* ───────────────────────── 11 · stack */
export function Stack() {
  return (
    <Chapter id="stack" num="11" title="What we built it with" lede="Plain, free tools, on purpose. Everything runs on one laptop with no paid service.">
      <div className="stack">
        {STACK.map(([g, name, what, where]) => (
          <article className="tool" key={name} data-reveal>
            <span className="glyph"><G name={g} /></span>
            <h3>{name}</h3>
            <p>{what}</p>
            <span className="tool-where mono">{where}</span>
          </article>
        ))}
      </div>
    </Chapter>
  )
}

/* ───────────────────────── 12 · code */
const KW = new Set('def return if else elif for in not and or is None True False raise import from class with as continue pass lambda yield try except'.split(' '))
// a small Python highlighter: enough for the five snippets, no dependency
function highlight(line) {
  const out = []
  const re = /(#.*$)|("""[^]*?"""|f?"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|(\b\d+(?:\.\d+)?\b)|(\b[A-Za-z_]\w*\b)|(\s+|.)/g
  let m, k = 0
  while ((m = re.exec(line))) {
    const [t, com, str, num, word] = m
    const cls = com ? 'c' : str ? 's' : num ? 'n' : word && KW.has(word) ? 'k' : word && /^[A-Z][A-Z_]+$/.test(word) ? 'K' : word && line[re.lastIndex] === '(' ? 'f' : ''
    out.push(cls ? <span key={k++} className={`t-${cls}`}>{t}</span> : t)
  }
  return out
}

export function Code() {
  const [tab, setTab] = useState(0)
  const [note, setNote] = useState(-1)
  const c = CODE[tab]
  // lines inside a triple-quoted docstring are coloured whole
  const lines = useMemo(() => {
    let open = false
    return c.src.split('\n').map((l) => {
      const n = l.split('"""').length - 1
      const doc = open || n > 0
      if (n % 2) open = !open
      return [l, doc]
    })
  }, [c])
  const [a, b] = note >= 0 ? c.notes[note][0] : [0, -1]
  return (
    <Chapter id="code" num="12" title="The code that matters"
      lede="About 2,700 lines of Python in the app, 700 in tests and 1,000 of React. These five pieces carry the idea. Hover or tap a note to light up the lines it talks about.">
      <div className="cw card" data-reveal>
        <div className="cw-tabs" role="tablist" aria-label="Code pieces">
          {CODE.map((x, i) => (
            <button key={x.id} role="tab" aria-selected={i === tab} className={i === tab ? 'on' : ''} onClick={() => { setTab(i); setNote(-1) }}>
              <span className="mono">{i + 1}</span>{x.tab}
            </button>
          ))}
        </div>
        <div className="cw-body" key={tab}>
          <div className="code-card">
            <div className="code-top"><span className="dotz"><i /><i /><i /></span><span className="mono">{c.file}</span></div>
            <pre className={`code${note >= 0 ? ' focus' : ''}`}><code>
              {lines.map(([l, doc], i) => (
                <span key={i} className={`cl${i + 1 >= a && i + 1 <= b ? ' hl' : ''}`}><span className="lno">{i + 1}</span>{doc ? <span className="t-s">{l}</span> : highlight(l)}{'\n'}</span>
              ))}
            </code></pre>
          </div>
          <ol className="cw-notes">
            {c.notes.map(([[x, y], text], i) => (
              <li key={i} className={i === note ? 'on' : ''} tabIndex={0}
                onMouseEnter={() => setNote(i)} onMouseLeave={() => setNote(-1)} onFocus={() => setNote(i)} onBlur={() => setNote(-1)}
                onClick={() => setNote(i === note ? -1 : i)}>
                <span className="mono">{x === y ? `L${x}` : `L${x}–${y}`}</span>{text}
              </li>
            ))}
          </ol>
        </div>
      </div>
      <div className="map card" data-reveal>
        <p className="eyebrow">Where everything lives</p>
        <div className="map-grid mono">
          <div>
            <b>backend/app/drift/</b>
            {[['corpus.py', 'synthetic documents + the drift injector'], ['doctypes.py', 'invoice, purchase order, utility bill'], ['extract.py', 'the template extractor (not drift-aware)'],
              ['extract_regex.py', 'a second, regex extractor'], ['values.py', 'kinds, shapes, id patterns'], ['fingerprint.py', 'step 1'], ['scorer.py', 'step 2 + release checks'],
              ['gate.py', 'step 3 and the whole pipeline'], ['remap.py', 'step 4: prompts, graph, free LLM client'], ['api.py', 'HTTP routes']].map(([f, w]) => <span key={f}><em>{f}</em>{w}</span>)}
          </div>
          <div>
            <b>backend/tests/</b>
            <span><em>test_pipeline.py</em>gate, release, batch, audit</span>
            <span><em>test_drift.py</em>no geometry, invariants, label reuse</span>
            <span><em>test_openrouter.py</em>constrained output, :free only</span>
            <b>scripts/</b>
            <span><em>evidence.py</em>5 seeds × 2 extractors, ablation</span>
            <span><em>eval_remap.py · independent.py</em>the AI parts</span>
            <b>ui/src/pages/</b>
            <span><em>Overview · Queue · DocumentView</em>Documents · Baselines · Downstream</span>
            <b>docs/patent/</b>
            <span><em>prior-art · specification · evidence</em>drawings/ · results/</span>
          </div>
        </div>
      </div>
    </Chapter>
  )
}

/* ───────────────────────── 13 · console */
export function Console() {
  const [hot, setHot] = useState(-1)
  const keys = [
    ['The document itself', 'with the line each field was read from marked. Under a proposal, the proposed label lights up.'],
    ['Why it was held', 'the score against the limit, a bar per check, and the reasons in words.'],
    ['The remap', 'one dropdown per field, limited to labels in this document. If release is blocked, the failing checks show here. An override needs a written note.'],
    ['The audit trail', 'every event on this document, in order, with the reviewer\'s name.'],
  ]
  const Hot = ({ i }) => <button type="button" className={`cn-hot${hot === i ? ' on' : ''}`} onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(-1)} onClick={() => setHot(i)} aria-label={keys[i][0]}>{i + 1}</button>
  return (
    <Chapter id="console" num="13" title="The review console"
      lede={<>Where a person meets the quarantine: a React app on <code>localhost:5173</code> that talks to the API. This is a drawing of its document view.</>}>
      <div className={`cn${hot >= 0 ? ` h${hot}` : ''}`} data-reveal>
        <div className="cn-win">
          <div className="cn-top">
            <Mark className="cn-logo" />
            <span className="cn-pill">Overview</span><span className="cn-pill on">Quarantine <i>3</i></span><span className="cn-pill">Documents</span><span className="cn-pill">Baselines</span><span className="cn-pill">Downstream</span>
          </div>
          <div className="cn-body">
            <div className="cn-doc cn-z0 mono">
              <Hot i={0} />
              <p className="cn-h">Invoice <span className="cn-state">QUARANTINED</span></p>
              {[['Invoice No', 'INV-2041'], ['Invoice Date', '2026-09-28'], ['Customer', 'Konkan Logistics'], ['Subtotal', '8,240.00'], ['Tax', '1,483.20'], ['Total', '8,240.00', 'warn'], ['Amount Due', '9,723.20', 'hl']]
                .map(([l, v, k]) => <div key={l} className={`cn-l ${k ?? ''}`}><span>{l}</span><span>{v}</span></div>)}
            </div>
            <div className="cn-side">
              <div className="cn-card cn-z1"><Hot i={1} />
                <p className="cn-ct">Drift check <b className="mono">0.148 / 0.041</b></p>
                <div className="cn-bars">{[9, 0, 50, 0, 0, 0, 0].map((w, i) => <i key={i} className={w > 20 ? 'hot' : ''} style={{ '--w': `${w}%` }} />)}</div>
                <p className="cn-r mono">subtotal + tax no longer equals total_amount</p>
              </div>
              <div className="cn-card cn-z2"><Hot i={2} />
                <p className="cn-ct">Remap proposal <span className="mono">qwen2.5:7b</span></p>
                <div className="cn-map mono"><span>total_amount</span><span className="cn-sel">Amount Due ▾</span></div>
                <div className="cn-map mono"><span>subtotal</span><span className="cn-sel">Subtotal ▾</span></div>
                <div className="cn-acts"><span className="ok">Approve</span><span>Save edits</span><span>Reject</span></div>
              </div>
              <div className="cn-card cn-z3"><Hot i={3} />
                <p className="cn-ct">Audit trail</p>
                <p className="cn-a mono">quarantined · remap_proposed · …</p>
              </div>
            </div>
          </div>
        </div>
        <ol className="cn-keys">
          {keys.map(([b, t], i) => <li key={b} className={hot === i ? 'on' : ''} onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(-1)}><span className="mono">{i + 1}</span><span><b>{b}:</b> {t}</span></li>)}
        </ol>
      </div>
      <div className="pages">
        {[['Overview', 'counts by state, learned baselines, and a sender for test documents of any drift kind'], ['Quarantine', 'the queue, split into drifted documents and siblings held by their batch'],
          ['Documents', 'everything ever screened, filterable by state'], ['Baselines', 'what each template\'s fingerprint learned, limits included'], ['Downstream', 'exactly what reached the downstream table, and by which path']]
          .map(([b, s]) => <div key={b} data-reveal><b>{b}</b><span>{s}</span></div>)}
      </div>
    </Chapter>
  )
}
