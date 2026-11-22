import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { G, Chapter } from '../Glyphs.jsx'
import { LIMIT, SCENARIOS, WEIGHTS } from '../lib/data.js'
import { gsap, reduce, useInView, useTweenNumber } from '../lib/motion.js'
import Scrolly from './Scrolly.jsx'

/* ───────────────────────── 05 · learn */
const LEARN_STEPS = [
  ['Read a pile of normal documents', <>For each document type we took 300 normal documents and ran them through the extractor. We only look at its output: the labels, the values, the sections and their order.</>],
  ['Note the labels and where each field comes from', <>Which labels show up and how often, in what order inside each section, and which label each field is normally read from. If <code>total_amount</code> has always come from <code>Total</code>, that's written down.</>],
  ['Note what the values look like', <>Each value gets a <b>kind</b> (id, date, money, number, code, text) and a <b>shape</b>: digits become 9, letters become A. <code>INV-37661</code> has an identifier pattern, <code>2026-03-21</code> a date shape. We also note how often each field is empty.</>],
  ['Discover rules hiding in the numbers', <>Nobody types these in. The code tries every pair of money fields to see if they add up to a third, and every pair of dates to see if one always comes first. A rule is kept if it holds in 99% of at least 20 documents. On invoices it found two.</>],
  ['Set the limit from real normal documents', <>We score 150 normal documents held back from learning. 110 score exactly 0; 40 score 0.021 because an optional field was empty. The limit sits above the top 0.5% plus a margin: <b className="mono">0.041</b>. Every normal document lands below it.</>],
]
const ROWS = [
  [1, 'labels & order', ['Invoice No', 'Invoice Date', 'Due Date', 'PO Number', 'Customer', '…']],
  [1, 'field → label', ['total_amount → Total', 'tax → Tax', 'customer_id → Customer ID']],
  [2, 'kinds & formats', ['id · INV-#####', 'date · 9999-99-99', 'money · 9+.99']],
  [2, 'how often empty', ['PO Number 19%', 'everything else 0%']],
  [3, 'rules in the values', ['subtotal + tax = total_amount  300/300', 'invoice_date ≤ due_date  300/300']],
]
const cx = (v) => 60 + (v / LIMIT) * 256
const DOTS = [...Array(150)].map((_, i) => {
  const zero = i < 110, k = zero ? i : i - 110
  return { x: cx(zero ? 0 : 0.0207) + ((k % 10) - 4.5) * 7.4, y: 148 - Math.floor(k / 10) * 7.4, d: (zero ? k : k + 20) * 6 }
})

function LearnFig({ s, seen }) {
  const n = useTweenNumber(seen ? 300 : 0, 0, 1.8)
  return (
    <div className={`ln s${s}${seen ? ' seen' : ''}`}>
      <div className="ln-left">
        <div className="ln-pile card">
          <div className="ln-stack" aria-hidden="true">{[...Array(40)].map((_, i) => <i key={i} style={{ '--i': i }} />)}</div>
          <p className="ln-count"><b className="mono" ref={n}>0</b> normal invoices</p>
        </div>
        <div className="ln-cal card">
          <p className="ln-cal-h"><b>Setting the limit</b><span className="mono">150 held-out invoices</span></p>
          <svg viewBox="0 0 400 186" aria-label="110 normal invoices score 0, 40 score 0.021; the limit is 0.041">
            <line className="ax" x1="20" y1="156" x2="390" y2="156" />
            {DOTS.map((d, i) => <circle key={i} cx={d.x} cy={d.y} r="2.8" style={{ '--d': `${d.d}ms` }} />)}
            <line className="lim" x1={cx(LIMIT)} y1="22" x2={cx(LIMIT)} y2="156" />
            <text className="lim-t" x={cx(LIMIT) + 6} y="34">limit 0.041</text>
            <text className="lim-s" x={cx(LIMIT) + 6} y="48">p99.5 + 0.02</text>
            <text x={cx(0)} y="176" textAnchor="middle">0.000</text>
            <text x={cx(0.0207)} y="176" textAnchor="middle">0.021</text>
            <text x={cx(0)} y="62" textAnchor="middle" className="cnt">110</text>
            <text x={cx(0.0207)} y="106" textAnchor="middle" className="cnt">40</text>
          </svg>
        </div>
      </div>
      <div className="ln-fp card">
        <div className="ln-fp-h"><G name="print" /><b>invoice baseline</b><span className="mono">{s >= 1 ? 'learning…' : 'empty'}</span></div>
        {ROWS.map(([at, k, vals]) => (
          <div className={`ln-row${s >= at ? ' on' : ''}${k.startsWith('rules') ? ' rule' : ''}`} key={k}>
            <span className="ln-k">{k}</span>
            <span className="ln-v mono">{vals.map((v, i) => <i key={v} style={{ '--i': i }}>{v}</i>)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function Learn() {
  return (
    <Chapter id="learn" num="05" kicker={['print', 'Step 1']} title="Learn what normal looks like"
      lede={<>Before checking anything we need a picture of the template on a good day. We call it the <b>baseline</b>: a fingerprint of the template.</>}>
      <Scrolly name="learn" steps={LEARN_STEPS}>{(s, seen) => <LearnFig s={s} seen={seen} />}</Scrolly>
      <p className="fine wrap">Code: <code>backend/app/drift/fingerprint.py</code> (<code>learn_baseline</code>, <code>learn_invariants</code>) and <code>scorer.py</code> (<code>calibrate</code>).</p>
    </Chapter>
  )
}

/* ───────────────────────── 06 · score */
const SCALE = 0.5
export function Score() {
  const [k, setK] = useState('label_reuse')
  const sc = SCENARIOS[k]
  const total = useTweenNumber(sc.s, 3)
  const held = sc.s > LIMIT
  return (
    <Chapter id="score" num="06" kicker={['gauge', 'Step 2']} title="Give every document a drift score"
      lede={<>Each new document is fingerprinted the same way and compared with the baseline on seven checks. Each check gives 0 to 1, each has a weight, and the weighted sum is the <b>drift score</b>. Pick a document: these are real outputs of our scorer.</>}>
      <div className="ds card" data-reveal>
        <div className="ds-pick" role="tablist" aria-label="Example document">
          {Object.entries(SCENARIOS).map(([key, v]) => (
            <button key={key} role="tab" aria-selected={k === key} className={k === key ? 'on' : ''} onClick={() => setK(key)}>{v.name}</button>
          ))}
        </div>
        <div className="ds-grid">
          <div className="ds-comps">
            {WEIGHTS.map(([key, label, w, hint]) => {
              const v = sc.c[key] ?? 0
              return (
                <div className={`dc${v > 0 ? ' hit' : ''}`} key={key}>
                  <div className="dc-l"><b>{label}</b><span className="mono">×{w.toFixed(2)}</span></div>
                  <div className="dc-track"><i style={{ width: `${v * 100}%` }} /></div>
                  <div className="dc-r"><span>{hint}</span><b className="mono">{v.toFixed(2)}</b></div>
                </div>
              )
            })}
          </div>
          <div className="ds-side">
            <div className={`ds-total${held ? ' held' : ''}`}>
              <span>drift score</span>
              <b className="mono" ref={total}>0.000</b>
              <span className="ds-verdict" key={String(held)}><G name={held ? 'lock' : 'check'} />{held ? 'over the limit → held' : 'under the limit → passes'}</span>
            </div>
            <div className="ds-stack" aria-hidden="true">
              {WEIGHTS.map(([key, , w]) => <i key={key} className={`seg-${key}`} style={{ width: `${(w * (sc.c[key] ?? 0)) / SCALE * 100}%` }} />)}
              <em style={{ left: `${(LIMIT / SCALE) * 100}%` }}><span>limit</span></em>
            </div>
            <div className="ds-reasons">
              <p className="eyebrow">What the scorer wrote</p>
              <ul key={k}>{sc.r.map((r) => <li key={r} className="mono">{r}</li>)}</ul>
            </div>
          </div>
        </div>
        <p className="fine">Invoice baseline, seed 0, limit 0.0407. Generated from the project's own corpus with <code>scorer.score</code>.</p>
      </div>
      <div className="explain">
        <div data-reveal><b>Why a saturation point?</b> One field with a never-seen format is already strong evidence. Counting problems against a cap of 3 stops a template with many fields from watering it down.</div>
        <div data-reveal><b>Why do the value rules weigh so much?</b> They're the only check that sees label reuse: every label familiar, every format right, but subtotal + tax no longer equals the total.</div>
        <div data-reveal><b>Why not positions on the page?</b> On purpose. Layout geometry would make this an OCR-layout idea, which already exists. A test fails if a geometry key ever enters the fingerprint.</div>
      </div>
    </Chapter>
  )
}

/* ───────────────────────── 07 · gate */
function StateMachine() {
  const ref = useRef(null)
  const inView = useInView(ref)
  const tl = useRef(null)
  useEffect(() => {
    const q = gsap.utils.selector(ref)
    const tok = q('.sm-tok')[0], say = q('.sm-say')[0]
    const lit = (...ns) => { q('.sm-n').forEach((el) => el.classList.toggle('lit', ns.includes(el.dataset.n))) }
    const edge = (...es) => { q('.sm-e').forEach((el) => el.classList.toggle('lit', es.includes(el.id))) }
    const move = (id, t) => gsap.to(tok, { duration: t, ease: 'power2.inOut', motionPath: { path: `#${id}`, align: `#${id}`, alignOrigin: [0.5, 0.5] } })
    const step = (t, fn) => t.call(fn)
    const run = (path) => {
      const t = gsap.timeline()
      step(t, () => { tok.dataset.tone = 'in'; lit('rec'); edge(); say.textContent = 'a document arrives…' })
      t.set(tok, { x: 60, y: 150, xPercent: -50, yPercent: -50 })
      t.to({}, { duration: 0.6 })
      path.forEach(([e, n, text, toneAfter]) => {
        step(t, () => edge(e))
        t.add(move(e, 0.9))
        step(t, () => { lit(n); say.textContent = text; if (toneAfter) tok.dataset.tone = toneAfter })
        t.to({}, { duration: 1 })
      })
      return t
    }
    const T = gsap.timeline({ repeat: -1, paused: true })
    T.add(run([['e-rp', 'pass', 'score ≤ limit → PASSED', 'good'], ['e-pd', 'down', '→ delivered downstream']]))
    T.add(run([['e-rq', 'q', 'score > limit → QUARANTINED', 'bad'], ['e-qr', 'rel', 'remap approved, checks pass → RELEASED', 'good'], ['e-rd', 'down', '→ delivered, with the corrected values']]))
    T.add(run([['e-rq', 'q', 'score > limit → QUARANTINED', 'bad'], ['e-qx', 'rej', 'reviewer rejects → never delivered', 'mute']]))
    tl.current = T
    if (reduce) { lit('rec', 'pass', 'q', 'rel', 'rej', 'down'); gsap.set(tok, { opacity: 0 }) }
    return () => T.kill()
  }, [])
  useEffect(() => { if (!reduce && tl.current) inView ? tl.current.play() : tl.current.pause() }, [inView])
  return (
    <div className="sm card" ref={ref} data-reveal>
      <svg className="sm-svg" viewBox="0 0 560 300" aria-label="Document states: received, then passed or quarantined; quarantined then released or rejected; only passed and released reach downstream.">
        <defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" /></marker></defs>
        <path className="sm-e" id="e-rp" d="M110 150 C 160 150 175 60 230 60" markerEnd="url(#ah)" />
        <path className="sm-e" id="e-rq" d="M110 150 C 160 150 165 240 220 240" markerEnd="url(#ah)" />
        <path className="sm-e" id="e-qr" d="M340 240 C 390 240 395 160 440 160" markerEnd="url(#ah)" />
        <path className="sm-e" id="e-qx" d="M340 240 H 440" markerEnd="url(#ah)" />
        <path className="sm-e" id="e-pd" d="M330 60 H 440" markerEnd="url(#ah)" />
        <path className="sm-e" id="e-rd" d="M495 138 V 82" markerEnd="url(#ah)" />
        <g className="sm-n" data-n="rec"><rect x="10" y="128" width="100" height="44" rx="22" /><text x="60" y="155">RECEIVED</text></g>
        <g className="sm-n good" data-n="pass"><rect x="230" y="38" width="100" height="44" rx="22" /><text x="280" y="65">PASSED</text></g>
        <g className="sm-n bad" data-n="q"><rect x="220" y="218" width="120" height="44" rx="22" /><text x="280" y="245">QUARANTINED</text></g>
        <g className="sm-n good" data-n="rel"><rect x="440" y="138" width="110" height="44" rx="22" /><text x="495" y="165">RELEASED</text></g>
        <g className="sm-n mute" data-n="rej"><rect x="440" y="218" width="110" height="44" rx="22" /><text x="495" y="245">REJECTED</text></g>
        <g className="sm-n down" data-n="down"><rect x="440" y="38" width="110" height="44" rx="10" /><text x="495" y="65">downstream</text></g>
        <g className="sm-tok" data-tone="in"><circle r="9" /><circle className="ring" r="9" /></g>
      </svg>
      <p className="sm-say mono">a document arrives…</p>
    </div>
  )
}

const BATCH = [['0.000', 0], ['0.021', 0], ['0.264', 1], ['0.000', 0], ['0.021', 0]]
function Batch() {
  const ref = useRef(null)
  const inView = useInView(ref, '0px 0px -25% 0px')
  const tl = useRef(null)
  const [runs, setRuns] = useState(0)
  useEffect(() => {
    const q = gsap.utils.selector(ref)
    const tiles = q('.bt'), tray = q('.batch-tray')[0], say = q('.batch-say')[0]
    const t = gsap.timeline({ paused: true })
    t.call(() => { tray.className = 'batch-tray'; tiles.forEach((x) => { x.className = `bt${x.dataset.bad === '1' ? ' bad' : ''}` }); say.textContent = 'a batch of 5 arrives from one source' })
    t.fromTo(tiles, { y: -26, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6, ease: 'back.out(1.8)', stagger: 0.09 })
    t.call(() => { tiles.forEach((x) => x.classList.add('scored')); say.textContent = 'each one is scored' }, null, '+=0.3')
    t.call(() => { tray.classList.add('locked'); say.textContent = 'one drifted → the whole batch is held' }, null, '+=1.2')
    tiles.forEach((x, i) => {
      if (BATCH[i][1]) return
      t.call(() => { x.classList.add('rel'); say.textContent = 'a reviewer releases the clean ones, one by one' }, null, i === 0 ? '+=1.4' : '+=0.45')
    })
    t.call(() => { say.textContent = 'the drifted one waits for its remap' }, null, '+=0.7')
    tl.current = t
    return () => t.kill()
  }, [])
  useEffect(() => { if (inView && tl.current) tl.current.restart() }, [inView, runs])
  return (
    <div className="batch card" ref={ref} data-reveal>
      <div className="batch-copy">
        <h3>One drifted document holds the batch</h3>
        <p>Documents often arrive together from the same source. If one of them drifted, its siblings probably share the new layout, even if they slipped under the limit. So the whole batch is held, and a person releases the clean ones.</p>
        <button className="btn small" type="button" onClick={() => setRuns(runs + 1)}><G name="loop" /> Play again</button>
      </div>
      <div className="batch-stage">
        <div className="batch-tray">
          <span className="batch-lock"><G name="lock" /></span>
          {BATCH.map(([s, bad], i) => (
            <div className="bt" data-bad={bad} key={i}>
              <G name="doc" />
              <span className="bt-s mono">{s}</span>
              <span className="bt-r mono">{bad ? 'remap' : 'released'}</span>
            </div>
          ))}
        </div>
        <p className="batch-say mono">a batch of 5 arrives from one source</p>
      </div>
    </div>
  )
}

export function Gate() {
  return (
    <Chapter id="gate" num="07" kicker={['lock', 'Step 3']} title="Hold it. Really hold it."
      lede={<>Over the limit, the document's <b>state</b> becomes <code>QUARANTINED</code>. That's not a flag a downstream system can choose to ignore: the only code that writes downstream refuses it.</>}>
      <div className="gate-grid">
        <StateMachine />
        <div className="gate-code" data-reveal>
          <div className="code-card">
            <div className="code-top"><span className="dotz"><i /><i /><i /></span><span className="mono">backend/app/drift/gate.py</span></div>
            <pre className="code"><code>{`DELIVERABLE = (DocState.PASSED, DocState.RELEASED)

def _deliver(self, doc, values, via):
    if doc.state not in DELIVERABLE:
        raise QuarantineViolation(
            f"document {doc.id} is {doc.state.value}; "
            "it cannot be delivered")
    self.s.add(DownstreamRecord(document_id=doc.id, ...))
    self._audit(doc.id, "delivered", {"via": via})`}</code></pre>
          </div>
          <p>In plain words: there is exactly one door to the downstream table, and it checks the badge. Even a bug elsewhere that <em>tries</em> to deliver a held document gets an error, and a test makes sure of it.</p>
        </div>
      </div>
      <Batch />
    </Chapter>
  )
}

/* ───────────────────────── 08 · remap */
const FIELDS = ['invoice_number', 'invoice_date', 'customer_name', 'subtotal', 'tax', 'total_amount']
const LABELS = [['Invoice No', 'INV-2041'], ['Invoice Date', '2026-09-28'], ['Customer', 'Konkan Logistics'], ['Subtotal', '8,240.00'], ['Tax', '1,483.20'], ['Total', '8,240.00'], ['Amount Due', '9,723.20']]
const GOOD = [0, 1, 2, 3, 4, 6]
const REMAP_STEPS = [
  ['Give the model the evidence', <>The model gets three things: the baseline's description of each field (usual labels, kind, formats, examples), every labelled line in this document, and the reasons it was held. It never sees past fixes. Every proposal starts from scratch.</>],
  ['Only real labels allowed', <>Small models sometimes make up a label. So we build the answer format per document: the <code>label</code> slot can only hold a label on this page, or nothing. "Grand Total" isn't on the page, so it can't be picked.</>],
  ['It proposes a mapping, and we check it', <>A small <b>LangGraph</b> flow runs propose → validate. Validation catches a label used twice, a missing field or a label not in the document, and sends the errors back for another try, three at most. Here it maps <code>total_amount</code> to <code>Amount Due</code>.</>],
  ['A person approves, edits or rejects', <>The reviewer sees the document with each field's proposed label marked, and can approve, change any field, or reject. An approved mapping becomes a <b>patch</b> stored on this one document. It is never looked up for any other.</>],
  ['Check the numbers again, then release', <>The document is read again with the patch, and the new values must pass the same rules that held it: kinds, identifier formats, required fields, the learned sums and date order. All pass, so it is <code>RELEASED</code> and delivered.</>],
  ['A wrong proposal is stopped', <>Suppose the model had kept <code>total_amount → Total</code>. Subtotal + tax = total fails, release is blocked, and the proposal stays open for the reviewer. In our tests <b>every</b> wrong proposal was stopped: 12 of 12, and 5 of 5 on the independent set.</>],
]
const PHASE = ['context', 'constrained', 'propose · validate', 'review', 'release check', 'release check']

function RemapFig({ s }) {
  const box = useRef(null)
  const [geo, setGeo] = useState(null)
  useLayoutEffect(() => {
    const el = box.current
    const measure = () => {
      const r = el.getBoundingClientRect()
      const f = [...el.querySelectorAll('.rf')].map((x) => { const b = x.getBoundingClientRect(); return [b.right - r.left, b.top + b.height / 2 - r.top] })
      const l = [...el.querySelectorAll('.rl')].map((x) => { const b = x.getBoundingClientRect(); return [b.left - r.left, b.top + b.height / 2 - r.top] })
      setGeo({ f, l, w: r.width, h: r.height })
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const target = (i) => (i === 5 && s === 5 ? 5 : GOOD[i])
  const badge = s === 4 ? ['rel', 'INV-2041 · RELEASED'] : s === 5 ? ['blk', 'INV-2041 · release blocked'] : ['held', 'INV-2041 · QUARANTINED']
  return (
    <div className={`rm card s${s}`}>
      <div className="rm-head">
        <span className={`rm-badge mono ${badge[0]}`}>{badge[1]}</span>
        <span className="rm-phase mono" key={s}>{PHASE[s]}</span>
      </div>
      <div className="rm-cols" ref={box}>
        <div className="rm-col">
          <p className="rm-cap">template fields</p>
          {FIELDS.map((f, i) => <span key={f} className={`rf mono${i === 5 ? ' key' : ''}`}>{f}</span>)}
        </div>
        <div className="rm-col">
          <p className="rm-cap">labels in this document</p>
          {LABELS.map(([l, v], i) => (
            <span key={l} className={`rl mono${i === 6 ? ' due' : ''}${i === 5 ? ' tot' : ''}`}><b>{l}</b><span>{v}</span></span>
          ))}
          <span className="rl ghost mono"><b>Grand Total</b><span>not on this page</span></span>
        </div>
        {geo && (
          <svg className="rm-wires" viewBox={`0 0 ${geo.w} ${geo.h}`} aria-hidden="true">
            {FIELDS.map((f, i) => {
              const [x1, y1] = geo.f[i], [x2, y2] = geo.l[target(i)]
              const mx = (x1 + x2) / 2
              const cls = `${i === 5 ? 'key' : ''}${i === 5 && s === 5 ? ' bad' : ''}`
              return <path key={f} className={cls} pathLength="1" style={{ '--d': `${i * 90}ms` }} d={`M${x1 + 4} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2 - 4} ${y2}`} />
            })}
          </svg>
        )}
      </div>
      <div className="rm-strip">
        <div className={`rm-panel${s === 0 ? ' on' : ''}`}>
          <span className="chip"><G name="print" />baseline schema</span><span className="chip"><G name="doc" />every labelled line</span><span className="chip"><G name="warn" />drift reasons</span>
          <G name="arrow" className="i to" /><span className="chip dark"><G name="spark" />qwen2.5:7b · local</span>
        </div>
        <div className={`rm-panel${s === 1 ? ' on' : ''}`}><span className="chip"><G name="lock" />label ∈ {'{'} Invoice No, Invoice Date, Customer, Subtotal, Tax, Total, Amount Due, null {'}'}</span></div>
        <div className={`rm-panel${s === 2 ? ' on' : ''}`}>
          <span className="node">propose</span><G name="arrow" className="i to" /><span className="node">validate</span><G name="arrow" className="i to" /><span className="node ok">done</span>
          <span className="chip ghosty"><G name="loop" />retry with the errors · max 3</span>
        </div>
        <div className={`rm-panel${s === 3 ? ' on' : ''}`}>
          <span className="chip"><G name="user" />reviewer</span><span className="act ok">Approve</span><span className="act">Edit</span><span className="act">Reject</span>
          <span className="chip ghosty">patch kept on this document only</span>
        </div>
        <div className={`rm-panel${s === 4 ? ' on' : ''}`}>
          <span className="chip ok"><G name="check" />8,240.00 + 1,483.20 = 9,723.20</span><span className="chip ok"><G name="check" />INV-##### pattern</span><span className="chip ok"><G name="check" />dates in order</span>
        </div>
        <div className={`rm-panel${s === 5 ? ' on' : ''}`}>
          <span className="chip bad"><G name="x" />8,240.00 + 1,483.20 ≠ 8,240.00</span><span className="chip ghosty">proposal stays open for the reviewer</span>
        </div>
      </div>
    </div>
  )
}

export function Remap() {
  return (
    <Chapter id="remap" num="08" kicker={['link', 'Step 4']} title="Fix it once, with a person in charge"
      lede={<>A held document needs one answer: in <em>this</em> new layout, which label holds each field? An AI model proposes it, a person decides, and the numbers get checked one more time.</>}>
      <Scrolly name="remap" steps={REMAP_STEPS}>{(s) => <RemapFig s={s} />}</Scrolly>
      <p className="fine wrap">Code: <code>backend/app/drift/remap.py</code> (<code>constrained_output</code>, <code>build_graph</code>, <code>validate</code>) and <code>gate.py</code> (<code>decide</code>). No model running? Reviewers map fields by hand, and the same checks apply.</p>
    </Chapter>
  )
}
