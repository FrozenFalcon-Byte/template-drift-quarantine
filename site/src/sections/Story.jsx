import { useEffect, useRef, useState } from 'react'
import { G, Chapter } from '../Glyphs.jsx'
import { SWEEP } from '../lib/data.js'
import { scramble } from '../lib/motion.js'
import Scrolly from './Scrolly.jsx'

/* ───────────────────────── 01 */
export function Gist() {
  const items = [
    ['print', 'Learn what normal looks like', 'Read a few hundred normal documents from one template and write down its habits: which labels it uses, what kind of value each one holds, which numbers always add up.'],
    ['gauge', 'Score every new document', 'Compare each incoming document with those habits and give it one number: how far it has drifted from normal.'],
    ['lock', 'Hold it if it drifted', 'Above the limit, the document is locked in quarantine. Nothing locked can reach accounting. There is no "maybe" lane.'],
    ['link', 'Fix it once, with a person', 'A free AI model suggests which new label holds each value. A person approves, the values are checked again, and only then does it go through.'],
  ]
  return (
    <Chapter id="gist" num="01" title="The whole thing in one minute"
      lede="Companies feed thousands of invoices, purchase orders and bills into software that pulls out the numbers. That software learns where each number sits on a supplier's template. Our project guards that step.">
      <ol className="gist">
        {items.map(([g, t, p], i) => (
          <li key={t} data-reveal>
            <span className="gist-n mono">{i + 1}</span>
            <span className="glyph"><G name={g} /></span>
            <b>{t}</b>
            <p>{p}</p>
          </li>
        ))}
      </ol>
      <p className="aside" data-reveal><G name="spark" /> <span>The point is not to catch documents the software is unsure about. It is to catch the ones it is <em>sure</em> about and still gets wrong.</span></p>
    </Chapter>
  )
}

/* ───────────────────────── 02 */
const PROBLEM_STEPS = [
  ['The software learned the old layout', <>An <b>extractor</b> is the program that reads a document and pulls out the values. It learned that on this supplier's invoices the grand total sits next to <code>Total</code>. It reads <code>9,723.20</code>, is 97% confident, and the right number lands in accounting.</>],
  ['The supplier redesigns the invoice', <>Nobody tells you. The new layout moves the grand total to a new label, <code>Amount Due</code>, and reuses <code>Total</code> for the amount <em>before</em> tax. Every label the extractor knows is still on the page.</>],
  ['It reads the wrong line, and is still sure', <>The extractor finds <code>Total</code> exactly where it expects it, so it reports the same 97% confidence. The value is a believable amount in the right format. By every signal it has, nothing is wrong.</>],
  ['The wrong number goes through, silently', <>Accounting books <code>8,240.00</code> instead of <code>9,723.20</code>. No error, no warning. Repeat for every invoice from this supplier until someone finds a gap weeks later. We call this a <b>silent wrong value</b>.</>],
]

function ProblemFig({ s }) {
  const total = useRef(null), id = useRef(null)
  useEffect(() => {
    const tw = [scramble(total.current, s >= 1 ? '8,240.00' : '9,723.20', 0.6), scramble(id.current, s >= 1 ? 'INV-2041' : 'INV-2040', 0.5)]
    return () => tw.forEach((t) => t.progress(1).kill())
  }, [s >= 1]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className={`pb s${s}`}>
      <div className="pb-col">
        <p className="pb-cap"><G name="doc" /> Supplier's invoice <span className="mono pb-id" ref={id}>INV-2040</span></p>
        <div className="pb-doc mono">
          <div className="pb-sec">== Totals ==</div>
          <div className="pb-ln"><span>Subtotal</span><span>8,240.00</span></div>
          <div className="pb-ln"><span>Tax</span><span>1,483.20</span></div>
          <div className="pb-ln pb-tot"><span>Total</span><span ref={total}>9,723.20</span></div>
          <div className="pb-ln pb-new"><span>Amount Due</span><span>9,723.20</span></div>
        </div>
      </div>
      <div className="pb-mid">
        <div className="pb-bot"><G name="eye" /><span>extractor</span></div>
        <div className="pb-read mono">reads "Total" <span className="pb-conf">0.97</span></div>
        <svg className="pb-arrow" viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true"><path d="M1 6h94M89 1.5l6 4.5-6 4.5" /></svg>
      </div>
      <div className="pb-col">
        <p className="pb-cap"><G name="db" /> Accounting</p>
        <div className="pb-ledger mono">
          <div className="pb-row head"><span>invoice</span><span>total</span></div>
          <div className="pb-row"><span>INV-2039</span><span>4,410.00</span></div>
          <div className="pb-row pb-old"><span>INV-2040</span><span>9,723.20</span></div>
          <div className="pb-row pb-cur"><span>INV-2041</span><span>{s >= 3 ? '8,240.00' : '—'}</span></div>
        </div>
        <p className="pb-loss"><G name="warn" /> short by <b className="mono">₹1,483.20</b>, and nobody is told</p>
      </div>
    </div>
  )
}

export function Problem() {
  return (
    <Chapter id="problem" num="02" title="A confident wrong number" lede="Here is the failure we set out to stop, one step at a time. Scroll slowly.">
      <Scrolly name="problem" steps={PROBLEM_STEPS}>{(s) => <ProblemFig s={s} />}</Scrolly>
    </Chapter>
  )
}

/* ───────────────────────── 03 */
export function Confidence() {
  const [i, setI] = useState(0)
  const d = SWEEP[i]
  return (
    <Chapter id="confidence" num="03" title={'Why "check the unsure ones" doesn\'t work'}
      lede={<>The usual safety net is <b>confidence routing</b>: send a document to a person when the extractor is not sure enough. Drag the slider through every threshold we tested.</>}>
      <div className="sweep card" data-reveal>
        <label className="sweep-label" htmlFor="sweep">Send to a person when confidence is below <b className="mono">{d.t}</b></label>
        <input id="sweep" className="range" type="range" min="0" max="4" step="1" value={i}
          style={{ '--p': `${i * 25}%` }} onChange={(e) => setI(+e.target.value)} aria-valuetext={d.t} />
        <div className="sweep-ticks mono" aria-hidden="true">{SWEEP.map((x, k) => <span key={x.t} className={k === i ? 'on' : ''}>{x.t}</span>)}</div>
        <div className="sweep-bars">
          <Bar label="Documents with a wrong value that get caught" v={d.caught} tone="good" refV={94.5} />
          <Bar label="Normal documents sent to a person for nothing" v={d.clean} tone="bad" refV={0} />
        </div>
        <p className="sweep-say" key={i}>{d.say}</p>
        <p className="fine">Template extractor, 5 seeds, 3 document types. The dashed mark is drift quarantine. Source: <code>docs/patent/evidence.md</code> §3.</p>
      </div>
      <div className="two">
        <div className="callout" data-reveal>
          <span className="big"><b className="mono" data-count="59.8" data-dec="1">0.0</b>%</span>
          <p>of silent wrong values were reported with confidence of <b>0.8 or more</b> by our template extractor.</p>
        </div>
        <div className="callout" data-reveal>
          <span className="big"><b className="mono" data-count="100">0</b>%</span>
          <p>for the second extractor we tried, a regex engine. Its confidence is all or nothing, so it says nothing about being wrong.</p>
        </div>
      </div>
      <p className="aside" data-reveal><G name="spark" /> <span>Confidence measures <em>how the value was found</em>, not <em>whether the layout still means what it used to</em>. That is the gap this project fills.</span></p>
    </Chapter>
  )
}

function Bar({ label, v, tone, refV }) {
  return (
    <div className="sb">
      <div className="sb-l"><span>{label}</span><b className="mono">{v.toFixed(1)}%</b></div>
      <div className="sb-track">
        <i className={`sb-fill ${tone}`} style={{ width: `${v}%` }} />
        <i className="sb-ref" style={{ left: `${refV}%` }}><span>quarantine {refV}%</span></i>
      </div>
    </div>
  )
}

/* ───────────────────────── 04 */
export function Idea() {
  const steps = [['learn', 'print', '1 · Learn', 'the baseline'], ['score', 'gauge', '2 · Score', 'the drift'], ['gate', 'lock', '3 · Gate', 'a hard hold'], ['remap', 'link', '4 · Remap', 'fix it once']]
  const rules = [
    ['tag', 'Text and labels only.', 'The drift signal comes from labels, values and their order. No pixels, no box positions, no fonts.'],
    ['lock', 'A real gate.', 'Held means held. It is a state, not a score someone can ignore.'],
    ['recycle', 'One fix per document.', 'A remap applies to one document. We never rebuild the template or keep a library of fixes.'],
    ['eye', 'Aim at confident mistakes.', 'The target is wrong values the extractor is sure about.'],
  ]
  return (
    <Chapter id="idea" num="04" title="Put a checkpoint in front"
      lede={<>We don't replace the extractor. We let it do its job, then look at <em>what it read and where it read it from</em>, and compare that with the template's history. Four steps.</>}>
      <div className="flow" data-reveal>
        <div className="flow-track" aria-hidden="true"><i className="flow-dot a" /><i className="flow-dot b" /><i className="flow-dot c" /></div>
        <ol>
          {steps.map(([href, g, t, s]) => (
            <li key={href}><a href={`#${href}`}><span className="glyph"><G name={g} /></span><b>{t}</b><span>{s}</span></a></li>
          ))}
        </ol>
      </div>
      <div className="rules card" data-reveal>
        <p className="eyebrow">Four rules we never broke</p>
        <ul>{rules.map(([g, b, p]) => <li key={b}><G name={g} /><div><b>{b}</b> {p}</div></li>)}</ul>
        <p className="fine">These are what make the idea different from what already exists. They come straight out of our prior-art search.</p>
      </div>
    </Chapter>
  )
}
