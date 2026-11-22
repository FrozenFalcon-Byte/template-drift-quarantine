import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import { useFetch, useMode } from '../hooks.js'
import { Card, ErrorNote, FileViewer, ScoreBar, StateBadge, ago, pretty } from '../ui.jsx'

const COMPONENTS = {
  field_set: 'Label set',
  binding: 'Label binding',
  type: 'Value kinds',
  pattern: 'Formats & ID patterns',
  nulls: 'Missing fields',
  order: 'Section & label order',
  relations: 'Learned value checks',
}

export default function DocumentView({ id, reviewer, refreshStats }) {
  const { data: doc, error, reload } = useFetch(`/documents/${id}`)
  const llm = useFetch('/llm')
  const { admin, href } = useMode()
  const refresh = () => { reload(); refreshStats() }
  // While the model prepares a fix in the background, check back every few seconds.
  useEffect(() => {
    if (!doc?.fixing) return
    const t = setInterval(reload, 3000)
    return () => clearInterval(t)
  }, [doc?.fixing, reload])

  if (error) return <div className="page"><ErrorNote error={error} /></div>
  if (!doc) return <div className="page"><p className="muted">Loading…</p></div>

  const pending = doc.proposals.find((p) => p.status === 'pending')
  const held = doc.state === 'QUARANTINED'
  const heldByBatch = held && doc.hold_reason === 'batch'
  const cmp = doc.comparison
  const changes = cmp?.changes ?? []
  const title = doc.source_ref?.replace(/ · OCR$/, '') ?? pretty(doc.doc_type)

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <a className="back" href={href(held ? (admin ? 'queue' : 'review') : 'documents')}>← {held ? (admin ? 'Quarantine' : 'Review') : 'All documents'}</a>
          <h1 className="doc-title"><span>{title}</span> <StateBadge state={doc.state} reason={doc.hold_reason} /></h1>
          <p className="muted">
            Compared with <b>{doc.template?.title ?? pretty(doc.doc_type)}</b>
            {doc.template && <> (learned from {doc.template.samples} good documents)</>} · received {ago(doc.created_at)}
            {doc.source_ref?.endsWith('OCR') && <> · read with OCR</>}
          </p>
        </div>
      </header>

      {heldByBatch ? <BatchRelease doc={doc} reviewer={reviewer} onDone={refresh} />
        : <Verdict doc={doc} changes={changes} />}

      {held && !heldByBatch && (
        pending
          ? <FixReview key={pending.id} doc={doc} proposal={pending} reviewer={reviewer} onDone={refresh} />
          : doc.fixing ? <FixPending doc={doc} onDone={refresh} />
          : <StartRemap doc={doc} llm={llm.data} onDone={refresh} />
      )}
      {!held && <Outcome doc={doc} />}

      {(doc.file_id || doc.template?.sample) && (
        <div className="side-by-side">
          <FilePane title="Template: a good document" file={doc.template?.sample} marks={cmp && templateMarks(cmp)} />
          <FilePane title="This document" file={doc.file_id ? { file_id: doc.file_id, filename: title } : null} text={doc.text}
                    marks={cmp && docMarks(cmp)} />
        </div>
      )}

      {cmp && (
        <Card title="Line by line" aside={<Legend />}>
          <p className="muted small">
            Every line read from this document, next to what the template expects. Lines that differ are marked and explained.
          </p>
          <Comparison cmp={cmp} />
          {cmp.rules.length > 0 && (
            <div className="rules">
              <p className="field-label">Checks every good document passed</p>
              <ul>{cmp.rules.map((r, i) => (
                <li key={i} className={r.ok ? 'ok' : r.unchecked ? 'unchecked' : 'bad'}><span aria-hidden>{r.ok ? '✓' : r.unchecked ? '?' : '✕'}</span>{r.text}</li>
              ))}</ul>
            </div>
          )}
        </Card>
      )}


      <div className="grid-2">
        <Card title={doc.patch ? 'Values, read with the approved fix' : held ? 'Values as read (not sent on)' : 'Values sent on'}>
          <FieldsTable fields={doc.extraction.fields} />
        </Card>
        <Card title="History">
          <Audit events={doc.audit} />
        </Card>
      </div>

      <details className="tech card">
        <summary>Technical details: drift score {doc.drift.score.toFixed(3)} (limit {doc.drift.threshold.toFixed(3)})</summary>
        <ScoreBar score={doc.drift.score} threshold={doc.drift.threshold} />
        <Components components={doc.drift.components} />
        {doc.drift.reasons.length > 0 && <ul className="reasons">{doc.drift.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>}
        <p className="muted small mono">document {doc.id}{doc.batch_id && <> · batch {doc.batch_id.slice(0, 8)}</>}</p>
      </details>
    </div>
  )
}


function Components({ components }) {
  return (
    <ul className="comps">
      {Object.entries(COMPONENTS).map(([k, label]) => {
        const v = components[k] ?? 0
        return (
          <li key={k} className={v > 0 ? 'hit' : ''}>
            <span>{label}</span>
            <span className="comp-track"><span style={{ width: `${v * 100}%` }} /></span>
            <span className="mono small">{v.toFixed(2)}</span>
          </li>
        )
      })}
    </ul>
  )
}

const STATUS = {
  rule: { label: 'Numbers don’t add up', tone: 'bad' },
  missing: { label: 'Missing', tone: 'bad' },
  renamed: { label: 'Renamed', tone: 'warn' },
  moved: { label: 'Moved', tone: 'warn' },
  format: { label: 'Looks different', tone: 'warn' },
  new: { label: 'New', tone: 'info' },
  reordered: { label: 'Reordered', tone: 'warn' },
}

function Verdict({ doc, changes }) {
  if (doc.state === 'QUARANTINED') {
    return (
      <div className="verdict tone-warn">
        <div className="verdict-head">
          <span className="verdict-ico" aria-hidden>⏸</span>
          <div>
            <b>Held. The layout is different from the template, so nothing was sent on.</b>
            <p>The extractor would still read values from it with full confidence, but some could be the wrong ones.
              {changes.length > 0 && ` What changed (${changes.length}):`}</p>
          </div>
        </div>
        {changes.length > 0 && (
          <ul className="changes">
            {changes.map((c, i) => <li key={i} className={`ch-${STATUS[c.status]?.tone ?? 'warn'}`}>{c.text}</li>)}
          </ul>
        )}
      </div>
    )
  }
  const text = {
    PASSED: 'Same layout as the template. The values were sent on.',
    RELEASED: 'Released after review. The values were sent on.',
    REJECTED: 'Rejected after review. Nothing was sent on.',
  }[doc.state]
  return (
    <div className={`verdict tone-${doc.state === 'REJECTED' ? 'bad' : 'good'}`}>
      <div className="verdict-head"><span className="verdict-ico" aria-hidden>{STATE_ICON[doc.state]}</span><b>{text}</b></div>
      {changes.length > 0 && doc.state !== 'PASSED' && (
        <ul className="changes">{changes.map((c, i) => <li key={i} className={`ch-${STATUS[c.status]?.tone ?? 'warn'}`}>{c.text}</li>)}</ul>
      )}
    </div>
  )
}
const STATE_ICON = { PASSED: '✓', RELEASED: '↗', REJECTED: '✕' }

/** What to highlight on this document's preview: every line that differs, and the line the checks point to. */
function docMarks(cmp) {
  const hint = Object.fromEntries((cmp.suggestions ?? []).map((g) => [g.label, g]))
  const out = []
  for (const sec of cmp.sections) {
    for (const r of sec.rows) {
      if (r.status === 'ok' || r.status === 'missing') continue
      const tag = {
        rule: 'Doesn’t add up', new: 'New line', renamed: `Was “${r.template_label}”`,
        moved: 'Moved', format: 'Looks different',
      }[r.status]
      out.push({ label: r.label, value: r.value, tone: STATUS[r.status].tone, tag, note: r.note })
    }
  }
  for (const g of cmp.suggestions ?? []) {
    const m = out.find((o) => o.label === g.label)
    const tag = `Likely the real ${pretty(g.field)}`
    if (m) Object.assign(m, { tone: 'good', tag: `${m.tag} · ${tag}`, note: g.why })
    else out.push({ label: g.label, value: g.value, tone: 'good', tag, note: g.why })
  }
  return out
}

/** On the template sample: the lines that were renamed, went missing, or feed a broken check. */
function templateMarks(cmp) {
  const out = []
  for (const sec of cmp.sections) {
    for (const r of sec.rows) {
      if (r.status === 'renamed') out.push({ label: r.template_label, tone: 'warn', tag: `Now “${r.label}”` })
      else if (r.status === 'missing') out.push({ label: r.label, tone: 'bad', tag: 'Missing in new one' })
      else if (r.status === 'rule' && r.template_label) out.push({ label: r.template_label, tone: 'info', tag: 'Compare' })
    }
  }
  return out
}

const norm = (t) => (t ?? '').toLowerCase().replace(/[:\s]+$/g, '').replace(/\s+/g, ' ').trim()

/** The preview image with boxes drawn around the marked lines (label through value). */
function Annotated({ file, marks, onOpen }) {
  const [boxes, setBoxes] = useState(null)
  useEffect(() => {
    if (!marks?.length) return
    let live = true
    api.get(`/files/${file.file_id}/boxes`).then((b) => live && setBoxes(b)).catch(() => live && setBoxes([]))
    return () => { live = false }
  }, [file.file_id, marks?.length])
  const placed = useMemo(() => {
    if (!boxes || !marks) return []
    const used = new Set()
    return marks.map((m) => {
      const i = boxes.findIndex((b, k) => !used.has(k) && norm(b.text) === norm(m.label))
      if (i < 0) return null
      used.add(i)
      const l = boxes[i]
      // the value: the nearest run to the right on the same line
      const v = boxes.filter((b) => b.x0 > l.x1 && Math.min(b.y1, l.y1) - Math.max(b.y0, l.y0) > 0.4 * (l.y1 - l.y0))
        .sort((a, b) => a.x0 - b.x0)[0]
      const x1 = v ? v.x1 : l.x1
      return { ...m, x0: l.x0, y0: Math.min(l.y0, v?.y0 ?? 1), x1, y1: Math.max(l.y1, v?.y1 ?? 0) }
    }).filter(Boolean)
  }, [boxes, marks])
  const padX = 0.008, padY = 0.004
  return (
    <>
      <div className="fp-frame"><button type="button" className="fp-img annotated" title="Enlarge" onClick={onOpen}>
        <img src={`/api/files/${file.file_id}/preview.png`} alt={file.filename} />
        {placed.map((m, i) => (
          <span key={i} className={`ann ann-${m.tone}`} title={`${m.tag}${m.note ? ` — ${m.note}` : ''}`}
                style={{ left: `${(m.x0 - padX) * 100}%`, top: `${(m.y0 - padY) * 100}%`,
                         width: `${(m.x1 - m.x0 + 2 * padX) * 100}%`, height: `${(m.y1 - m.y0 + 2 * padY) * 100}%` }}>
            <span className="ann-pin">{i + 1}</span>
          </span>
        ))}
      </button></div>
      {placed.length > 0 && (
        <ol className="ann-key">
          {placed.map((m, i) => (
            <li key={i} className={`ann-${m.tone}`}>
              <span className="ann-pin">{i + 1}</span>
              <span><b>{m.label}</b> · {m.tag}{m.note && m.note !== m.tag && <span className="muted"> — {m.note}</span>}</span>
            </li>
          ))}
        </ol>
      )}
    </>
  )
}

function FilePane({ title, file, text, marks }) {
  const [open, setOpen] = useState(false)
  const name = file?.filename ?? ''
  const ext = name.split('.').pop().toLowerCase()
  const url = file ? `/api/files/${file.file_id}` : null
  return (
    <section className="card file-pane">
      <header className="card-head">
        <h2>{title}</h2>
        {file && <button type="button" className="btn ghost small-btn" onClick={() => setOpen(true)}>Enlarge</button>}
      </header>
      {!file ? <p className="muted small">No original file kept for this one.</p> : (
        <>
          <p className="muted small mono fp-name">{name}</p>
          {['pdf', 'png', 'jpg', 'jpeg', 'webp'].includes(ext)
            ? <Annotated file={{ ...file, filename: name }} marks={marks} onOpen={() => setOpen(true)} />
            : <div className="fp-frame"><iframe title={name} src={url} /></div>}
        </>
      )}
      {open && <FileViewer file={file} text={text} onClose={() => setOpen(false)} />}
    </section>
  )
}

function Legend() {
  return (
    <span className="legend small">
      {['missing', 'renamed', 'new', 'rule'].map((k) => <span key={k} className={`lg lg-${STATUS[k].tone}`}>{STATUS[k].label}</span>)}
    </span>
  )
}

function Comparison({ cmp }) {
  return (
    <div className="cmp">
      <div className="cmp-head">
        <span>In the template</span><span>In this document</span><span>What’s different</span>
      </div>
      {cmp.sections.map((sec, i) => (
        <div key={i} className={`cmp-sec st-${sec.status}`}>
          <div className="cmp-sec-name">
            <span>{sec.template_name ?? <i className="muted">—</i>}</span>
            <span>{sec.status === 'missing' ? <i className="muted">not in this document</i> : sec.name}</span>
            <span>{sec.note && <Tag status={sec.status} text={sec.note} />}</span>
          </div>
          {sec.rows.map((r, j) => (
            <div key={j} className={`cmp-row st-${r.status}`}>
              <div className="cmp-tmpl">
                {r.template_label
                  ? <><span className="cmp-label">{r.template_label}</span>{r.usual && <span className="cmp-usual mono">e.g. {r.usual}</span>}</>
                  : <i className="muted">not in the template</i>}
              </div>
              <div className="cmp-doc">
                {r.status === 'missing' ? <i className="muted">missing</i>
                  : <><span className="cmp-label">{r.label}</span><span className="cmp-value mono">{r.value || <i className="muted">empty</i>}</span></>}
              </div>
              <div className="cmp-why">
                {r.status !== 'ok' && <Tag status={r.status} text={r.note} />}
                {r.rule && r.status !== 'rule' && <Tag status="rule" text={r.rule} />}
              </div>
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

function Tag({ status, text }) {
  const st = STATUS[status] ?? { label: status, tone: 'warn' }
  return (
    <span className={`why why-${st.tone}`}>
      <b>{st.label}</b>{text && <span>{text}</span>}
    </span>
  )
}

// ------------------------------------------------------------------ remap

function StartRemap({ doc, llm, onDone }) {
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const start = async (mode) => {
    setBusy(mode); setError(null)
    try { await api.post(`/documents/${doc.id}/remap`, { mode }); onDone() }
    catch (e) { setError(e) } finally { setBusy(null) }
  }
  const llmUp = llm?.configured && llm?.reachable
  return (
    <Card title="Fix this document">
      {doc.fix_error && <div className="note tone-warn">The AI couldn't prepare a fix automatically: {doc.fix_error}</div>}
      <p className="muted small">
        Tell it which line now holds each value. The fix applies to this document only; the template stays as it is.
      </p>
      <div className="actions">
        <button className="btn primary" disabled={!llmUp || busy} onClick={() => start('llm')}
                title={llmUp ? '' : 'No LLM reachable'}>
          {busy === 'llm' ? 'Asking the model… (up to a minute)' : doc.fix_error ? 'Try the AI again' : 'Suggest a fix with AI'}
        </button>
        <button className="btn" disabled={busy} onClick={() => start('manual')}>Fix it by hand</button>
      </div>
      {!llmUp && <p className="muted small">No LLM reachable{llm?.model ? ` (${llm.model})` : ''}; map the fields by hand.</p>}
      <ErrorNote error={error} />
    </Card>
  )
}

function FixPending({ doc, onDone }) {
  const hints = doc.comparison?.suggestions ?? []
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const start = async () => {
    setBusy(true); setError(null)
    try { await api.post(`/documents/${doc.id}/remap`, { mode: 'manual' }); onDone() }
    catch (e) { setError(e) } finally { setBusy(false) }
  }
  return (
    <Card title="Fix this document">
      {hints.length > 0 && (
        <div className="fix-hint">
          <p><b>The numbers already point to the fix.</b> {hints[0].why}.</p>
          <ul>{hints.map((h) => (
            <li key={h.field}>Read <b>{pretty(h.field)}</b> from “{h.label}” ({h.value}){h.was ? <> instead of “{h.was}”</> : null}</li>
          ))}</ul>
          <button className="btn primary" disabled={busy} onClick={start}>{busy ? 'Opening…' : 'Review this fix now'}</button>
          <ErrorNote error={error} />
        </div>
      )}
      <div className="fix-pending">
        <span className="spin big" aria-hidden />
        <div>
          <b>The AI is {hints.length ? 'also ' : ''}preparing a fix…</b>
          <p className="muted small">
            It reads the lines in this document and works out where each value moved. On the local model this can take a few minutes; this page updates by itself.
            {!hints.length && <> Or <button type="button" className="linkish" disabled={busy} onClick={start}>fix it by hand now</button>.</>}
          </p>
        </div>
      </div>
    </Card>
  )
}

/**
 * The AI's fix, one change at a time: for each value it wants read from a
 * different line, accept it, keep the original, or pick another line. Then
 * release. The release still runs the value checks learned from the template.
 */
function FixReview({ doc, proposal, reviewer, onDone }) {
  const fields = doc.extraction.fields
  const valueOf = useMemo(() => {
    const m = new Map()
    for (const l of doc.lines) if (!m.has(l.label)) m.set(l.label, l.value)
    return (label) => (label ? m.get(label) : undefined)
  }, [doc.lines])
  const labels = useMemo(() => [...new Set(doc.lines.map((l) => l.label))], [doc.lines])
  const proposed = (f) => proposal.mapping[f]?.label ?? null
  // Lines the learned checks point to (e.g. the amount that makes the total add up again).
  const hint = useMemo(() => Object.fromEntries((doc.comparison?.suggestions ?? [])
    .filter((g) => g.field in fields).map((g) => [g.field, g])), [doc.comparison, fields])
  const [extra, setExtra] = useState([])
  const changes = Object.keys(fields).filter((f) =>
    proposed(f) !== (fields[f].source_label ?? null) || (hint[f] && hint[f].label !== proposed(f)) || extra.includes(f))
  // Flagged only for how the value is written (24/08/2024 vs 24-Aug-2024): same line, nothing to remap.
  const reformatted = (doc.comparison?.changes ?? []).filter((c) => c.status === 'format' && c.field in fields && !changes.includes(c.field)).map((c) => c.field)
  const same = Object.keys(fields).filter((f) => !changes.includes(f) && !reformatted.includes(f))
  const sends = (g) => (finalLabel(g) === (fields[g].source_label ?? null) && fields[g].normalized) || valueOf(finalLabel(g))

  const [choice, setChoice] = useState({})
  const [step, setStep] = useState(0)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [blocked, setBlocked] = useState(null)
  const decided = changes.filter((f) => f in choice).length
  const done = step >= changes.length

  const pick = (f, label) => {
    setChoice((c) => ({ ...c, [f]: label }))
    setBlocked(null)
    setStep((i) => { const next = changes.findIndex((g, k) => k > i && !(g in choice)); return next === -1 ? changes.length : next })
  }

  const finalLabel = (f) => (f in choice ? choice[f] : proposed(f))
  const edits = Object.fromEntries(Object.keys(fields).filter((f) => finalLabel(f) !== proposed(f)).map((f) => [f, finalLabel(f)]))

  const decide = async (action, override = false) => {
    setBusy(action); setError(null)
    try {
      const edited = Object.keys(edits).length > 0
      await api.post(`/proposals/${proposal.id}/decision`, {
        action: action === 'reject' ? 'reject' : edited ? 'edit' : 'approve',
        reviewer, note: note || null, edits: edited ? edits : null, override,
      })
      onDone()
    } catch (e) {
      if (e.status === 422 && e.detail?.issues) setBlocked(e.detail.issues)
      else setError(e)
    } finally { setBusy(null) }
  }

  const f = changes[step]
  const cur = f && fields[f].source_label
  const sug = f && proposed(f)
  const why = f && proposal.mapping[f]
  const h = f && hint[f]
  const aiChanged = f && sug !== (cur ?? null)
  const edit = (g) => { setExtra((x) => (x.includes(g) ? x : [...x, g])); setStep(Object.keys(fields).filter((x) => changes.includes(x) || x === g).indexOf(g)) }

  return (
    <Card title={proposal.model === 'manual' ? 'Check the fix' : 'Check the AI’s fix'} aside={<span className="pill">{proposal.model === 'manual' ? 'by hand' : proposal.model}</span>}>
      {proposal.summary && proposal.model !== 'manual' && <p className="summary">{proposal.summary}</p>}

      {changes.length > 0 && (
        <ol className="fix-steps" aria-label="Changes">
          {changes.map((g, k) => (
            <li key={g}>
              <button type="button" className={`${k === step ? 'on' : ''} ${g in choice ? 'done' : ''}`} onClick={() => setStep(k)}
                      title={pretty(g)}>{g in choice ? '✓' : k + 1}</button>
            </li>
          ))}
          <li><button type="button" className={done ? 'on' : ''} onClick={() => setStep(changes.length)} title="Review and release">→</button></li>
        </ol>
      )}

      {!done && f && (
        <div className="fix-card" key={f}>
          <p className="eyebrow">Change {step + 1} of {changes.length}</p>
          <h3 className="fix-field">{pretty(f)} <span className="muted small">{fields[f].kind}</span></h3>
          <div className="fix-compare">
            <div className="fix-side was">
              <span className="fix-tag">Now reads</span>
              <b>{cur ?? <i>nothing</i>}</b>
              <span className="mono">{cur ? valueOf(cur) ?? '—' : 'empty'}</span>
            </div>
            <span className="fix-arrow" aria-hidden>→</span>
            {h ? (
              <div className="fix-side sug">
                <span className="fix-tag">The numbers suggest</span>
                <b>{h.label}</b>
                <span className="mono">{h.value}</span>
              </div>
            ) : aiChanged ? (
              <div className="fix-side sug">
                <span className="fix-tag">AI suggests</span>
                <b>{sug ?? <i>leave empty</i>}</b>
                <span className="mono">{sug ? valueOf(sug) ?? '—' : 'not in this document'}</span>
              </div>
            ) : (
              <div className="fix-side">
                <span className="fix-tag">Pick a line below</span>
              </div>
            )}
          </div>
          {h && (
            <p className="fix-why small">
              <b>Why:</b> {h.why}.{proposal.model !== 'manual' && (aiChanged
                ? <> The AI suggested “{sug ?? 'leave empty'}” instead.</>
                : <> The AI kept the current line, but then the check fails.</>)}
            </p>
          )}
          {!h && aiChanged && why?.reason && (
            <p className="fix-why small">
              {why.confidence != null && <span className="mono">{Math.round(why.confidence * 100)}% sure · </span>}{why.reason}
            </p>
          )}
          <div className="actions">
            {h ? <button className="btn primary" onClick={() => pick(f, h.label)}>Use “{h.label}”</button>
              : aiChanged && <button className="btn primary" onClick={() => pick(f, sug)}>Accept</button>}
            <button className="btn" onClick={() => pick(f, cur ?? null)}>Keep as it was</button>
            <label className="fix-other">
              <span className="sr-only">Use a different line</span>
              <select value="" onChange={(e) => pick(f, e.target.value === '__none' ? null : e.target.value)}>
                <option value="" disabled>Use a different line…</option>
                {labels.map((l) => <option key={l} value={l}>{l}: {valueOf(l)}</option>)}
                <option value="__none">Not in this document</option>
              </select>
            </label>
          </div>
        </div>
      )}

      {done && (
        <div className="fix-done">
          {changes.length === 0 && reformatted.length > 0
            ? <p><b>Nothing needs moving.</b> Every value is on its usual line; only how {reformatted.length > 1 ? 'some are' : 'one is'} written changed. {reformatted.length > 1 ? 'They are' : 'It is'} sent in the standard form below, so if {reformatted.length > 1 ? 'they look' : 'it looks'} right, release. Whatever way a document prints them, dates always go out as YYYY-MM-DD and amounts as plain numbers, so what reaches downstream looks the same as for every other document.</p>
            : changes.length === 0
            ? <p>{proposal.model === 'manual' ? 'Every value is still on its usual line' : 'The AI kept every value on its current line'}, and the checks found nothing better. If a value is wrong, open “other values” below and change it; otherwise release.</p>
            : <p><b>{decided === changes.length ? 'All changes checked.' : `${changes.length - decided} change${changes.length - decided > 1 ? 's' : ''} not checked yet; they will use the AI’s suggestion.`}</b> This is what will be sent on:</p>}
          <table className="table fix-table">
            <thead><tr><th>Value</th><th>Read from</th><th>Will send</th></tr></thead>
            <tbody>
              {changes.map((g, k) => (
                <tr key={g} className="changed">
                  <td><b>{pretty(g)}</b></td>
                  <td>{finalLabel(g) ?? <span className="muted">—</span>} <button type="button" className="linkish small" onClick={() => setStep(k)}>change</button></td>
                  <td className="mono">{valueOf(finalLabel(g)) ?? <span className="muted">empty</span>}</td>
                </tr>
              ))}
              {reformatted.map((g) => (
                <tr key={g} className="changed">
                  <td><b>{pretty(g)}</b></td>
                  <td>{finalLabel(g) ?? '—'} <span className="muted small">reads {valueOf(finalLabel(g))}</span> <button type="button" className="linkish small" onClick={() => edit(g)}>change</button></td>
                  <td className="mono">{sends(g) ?? <span className="muted">empty</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {same.length > 0 && (
            <details className="fix-same">
              <summary className="muted small">{same.length} other value{same.length > 1 ? 's' : ''} read from the same line as before</summary>
              <table className="table"><tbody>
                {same.map((g) => <tr key={g}><td>{pretty(g)}</td><td>{finalLabel(g) ?? '—'} <button type="button" className="linkish small" onClick={() => edit(g)}>change</button></td><td className="mono">{valueOf(finalLabel(g)) ?? <span className="muted">empty</span>}</td></tr>)}
              </tbody></table>
            </details>
          )}

          {blocked && (
            <div className="note tone-bad" role="alert">
              <b>Not released.</b> With these choices the values fail checks every good document passed:
              <ul>{blocked.map((b, i) => <li key={i}>{b}</li>)}</ul>
              Go back and change a line, or release anyway with a note explaining why.
            </div>
          )}
          <label className="field">
            <span>Note {blocked ? '(required to release anyway)' : '(optional)'}</span>
            <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Anything the next person should know" />
          </label>
          {!reviewer && <p className="note tone-warn">Add your name (top right) before deciding.</p>}
          <div className="actions">
            <button className="btn primary" disabled={!reviewer || !!busy} onClick={() => decide('approve')}>
              {busy === 'approve' ? 'Checking…' : 'Release document'}
            </button>
            {blocked && (
              <button className="btn warn" disabled={!reviewer || !note.trim() || !!busy} onClick={() => decide('approve', true)}>Release anyway</button>
            )}
            <button className="btn ghost danger" disabled={!reviewer || !!busy} onClick={() => decide('reject')}>Reject document</button>
          </div>
          <ErrorNote error={error} />
        </div>
      )}
    </Card>
  )
}

function BatchRelease({ doc, reviewer, onDone }) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const release = async () => {
    setBusy(true); setError(null)
    try { await api.post(`/documents/${doc.id}/release`, { reviewer, note: note || null }); onDone() }
    catch (e) { setError(e) } finally { setBusy(false) }
  }
  return (
    <div className="banner tone-warn">
      <div>
        <b>Held with its batch.</b> This document matched its template, but another document that arrived
        with it drifted. Check it and release it, or wait until the drifted one is resolved.
      </div>
      <div className="banner-actions">
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note (optional)" />
        <button className="btn primary" disabled={!reviewer || busy} onClick={release}>{busy ? 'Releasing…' : 'Release'}</button>
      </div>
      {!reviewer && <p className="small">Add your name (top right) first.</p>}
      <ErrorNote error={error} />
    </div>
  )
}

function Outcome({ doc }) {
  const decided = [...doc.proposals].reverse().find((p) => p.status !== 'pending')
  if (doc.state === 'PASSED') {
    return <Card title="Outcome"><p>Matched its template and was delivered unchanged.</p></Card>
  }
  if (doc.state === 'REJECTED') {
    return <Card title="Outcome"><p>Rejected by <b>{decided?.reviewer}</b>{decided?.note && <> — “{decided.note}”</>}. Nothing was delivered.</p></Card>
  }
  const overridden = doc.audit.some((a) => a.event === 'checks_overridden')
  return (
    <Card title="Outcome">
      {doc.patch ? (
        <>
          <p>
            Released with a one-off patch by <b>{decided?.reviewer}</b>
            {decided?.model && decided.model !== 'manual' ? <> (proposed by {decided.model}{decided.status === 'edited' ? ', edited' : ''})</> : ' (mapped by hand)'}.
            {overridden && <span className="badge tone-warn">checks overridden</span>}
          </p>
          <table className="table">
            <thead><tr><th>Field</th><th>Label</th><th>Delivered</th></tr></thead>
            <tbody>
              {Object.entries(doc.patch).map(([f, l]) => (
                <tr key={f}><td>{pretty(f)}</td><td>{l ?? <span className="muted">—</span>}</td>
                  <td className="mono">{doc.extraction.fields[f]?.normalized ?? <span className="muted">empty</span>}</td></tr>
              ))}
            </tbody>
          </table>
        </>
      ) : <p>Released from its batch after review.</p>}
    </Card>
  )
}

// ------------------------------------------------------------------ tables

function FieldsTable({ fields }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead><tr><th>Field</th><th>Value</th><th>Confidence</th><th>Found by</th></tr></thead>
        <tbody>
          {Object.entries(fields).map(([name, f]) => (
            <tr key={name}>
              <td>{pretty(name)}</td>
              <td className="mono">{f.value ?? <span className="muted">—</span>}</td>
              <td className="mono">{f.value == null ? '—' : f.confidence.toFixed(2)}</td>
              <td className="small muted">{f.method ? `${pretty(f.method)}${f.source_label ? ` · “${f.source_label}”` : ''}` : 'not found'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const EVENT = {
  quarantined: 'Held: layout drifted',
  held_with_batch: 'Held with its batch',
  delivered: 'Delivered downstream',
  remap_proposed: 'Remap proposed',
  release_blocked: 'Release blocked by value checks',
  checks_overridden: 'Checks overridden',
  released: 'Released',
  released_from_batch: 'Released from batch',
  rejected: 'Rejected',
}

function Audit({ events }) {
  return (
    <ol className="audit">
      {events.map((e, i) => (
        <li key={i}>
          <span className="audit-ts small muted">{ago(e.ts)}</span>
          <span>
            <b>{EVENT[e.event] ?? pretty(e.event)}</b>
            <AuditDetail e={e} />
          </span>
        </li>
      ))}
    </ol>
  )
}

function AuditDetail({ e }) {
  const d = e.detail ?? {}
  const bits = []
  if (d.reviewer) bits.push(`by ${d.reviewer}`)
  if (d.model) bits.push(d.model)
  if (d.via) bits.push(`via ${pretty(d.via)}`)
  if (d.score != null) bits.push(`score ${d.score.toFixed(3)} > ${d.threshold.toFixed(3)}`)
  if (d.note) bits.push(`“${d.note}”`)
  return (
    <>
      {bits.length > 0 && <span className="muted small"> — {bits.join(' · ')}</span>}
      {d.issues && <ul className="small">{d.issues.map((x, i) => <li key={i}>{x}</li>)}</ul>}
    </>
  )
}
