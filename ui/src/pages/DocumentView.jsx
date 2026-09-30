import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import { useFetch } from '../hooks.js'
import { Card, ErrorNote, ScoreBar, StateBadge, ago, pretty } from '../ui.jsx'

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
  const [draft, setDraft] = useState(null)
  const refresh = () => { reload(); refreshStats() }

  if (error) return <div className="page"><ErrorNote error={error} /></div>
  if (!doc) return <div className="page"><p className="muted">Loading…</p></div>

  const pending = doc.proposals.find((p) => p.status === 'pending')
  const held = doc.state === 'QUARANTINED'
  const heldByBatch = held && doc.hold_reason === 'batch'

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <a className="back" href={held ? '#/queue' : '#/documents'}>← {held ? 'Quarantine' : 'All documents'}</a>
          <h1><span className="cap">{pretty(doc.doc_type)}</span> <StateBadge state={doc.state} reason={doc.hold_reason} /></h1>
          <p className="muted small mono">
            {doc.id} · {doc.source_ref ?? 'no source'} · received {ago(doc.created_at)}
            {doc.batch_id && <> · batch {doc.batch_id.slice(0, 8)}</>}
          </p>
        </div>
      </header>

      {heldByBatch && <BatchRelease doc={doc} reviewer={reviewer} onDone={refresh} />}

      <div className="doc-grid">
        <Card title="Document" className="doc-card">
          <DocumentText doc={doc} mapping={pending ? draft : null} />
        </Card>

        <div className="stack">
          <Card title="Drift check">
            <ScoreBar score={doc.drift.score} threshold={doc.drift.threshold} />
            <Components components={doc.drift.components} />
            {doc.drift.reasons.length > 0 ? (
              <ul className="reasons">{doc.drift.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
            ) : <p className="muted small">No deviations from the baseline.</p>}
          </Card>

          {held && !heldByBatch && (
            pending
              ? <RemapEditor key={pending.id} doc={doc} proposal={pending} reviewer={reviewer} onDone={refresh} onDraft={setDraft} />
              : <StartRemap doc={doc} llm={llm.data} onDone={refresh} />
          )}
          {!held && <Outcome doc={doc} />}
        </div>
      </div>

      <div className="grid-2">
        <Card title={doc.patch ? 'Extractor output, re-read with the approved patch' : 'Extractor output, as read'}>
          <FieldsTable fields={doc.extraction.fields} />
        </Card>
        <Card title="Audit trail">
          <Audit events={doc.audit} />
        </Card>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ document text

function DocumentText({ doc, mapping }) {
  // Which template field each label feeds: the mapping under review, else the patch, else the extractor's reading.
  const byLabel = useMemo(() => {
    const src = mapping
      ?? doc.patch ?? Object.fromEntries(Object.entries(doc.extraction.fields).map(([f, x]) => [f, x.source_label]))
    const out = {}
    for (const [field, label] of Object.entries(src)) if (label) (out[label] ??= []).push(field)
    return out
  }, [doc, mapping])

  const sections = []
  for (const line of doc.lines) {
    if (!sections.length || sections.at(-1).name !== line.section) sections.push({ name: line.section, lines: [] })
    sections.at(-1).lines.push(line)
  }
  return (
    <div className="doctext">
      {sections.map((s, i) => (
        <div key={i} className="doc-sec">
          <div className="doc-sec-name">{s.name}</div>
          {s.lines.map((l, j) => (
            <div key={j} className={`doc-line ${byLabel[l.label] ? 'mapped' : ''}`}>
              <span className="doc-label">{l.label}</span>
              <span className="doc-value">{l.value}</span>
              {byLabel[l.label] && <span className="doc-tags">{byLabel[l.label].map((f) => <span key={f} className="tag">{pretty(f)}</span>)}</span>}
            </div>
          ))}
        </div>
      ))}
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
    <Card title="Remap this document">
      <p className="muted small">
        Point each template field at the label that now carries it. The patch applies to this document only;
        the template is not changed and the mapping is not reused.
      </p>
      <div className="actions">
        <button className="btn primary" disabled={!llmUp || busy} onClick={() => start('llm')}
                title={llmUp ? '' : 'No LLM reachable'}>
          {busy === 'llm' ? 'Asking the model… (up to a minute)' : 'Propose with LLM'}
        </button>
        <button className="btn" disabled={busy} onClick={() => start('manual')}>Map manually</button>
      </div>
      {!llmUp && <p className="muted small">No LLM reachable{llm?.model ? ` (${llm.model})` : ''}; map the fields by hand.</p>}
      <ErrorNote error={error} />
    </Card>
  )
}

function RemapEditor({ doc, proposal, reviewer, onDone, onDraft }) {
  const fields = doc.extraction.fields
  const initial = useMemo(
    () => Object.fromEntries(Object.keys(fields).map((f) => [f, proposal.mapping[f]?.label ?? null])),
    [fields, proposal],
  )
  const [sel, setSel] = useState(initial)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [blocked, setBlocked] = useState(null)
  useEffect(() => { setBlocked(null); onDraft(sel) }, [sel, onDraft])
  useEffect(() => () => onDraft(null), [onDraft])

  const labels = useMemo(() => {
    const seen = new Map()
    for (const l of doc.lines) if (!seen.has(l.label)) seen.set(l.label, l)
    return [...seen.values()]
  }, [doc.lines])
  const valueOf = (label) => labels.find((l) => l.label === label)?.value
  const edits = Object.fromEntries(Object.entries(sel).filter(([f, l]) => l !== initial[f]))
  const edited = Object.keys(edits).length > 0

  const decide = async (action, override = false) => {
    setBusy(action + (override ? '-override' : '')); setError(null)
    try {
      await api.post(`/proposals/${proposal.id}/decision`, {
        action: action === 'reject' ? 'reject' : edited ? 'edit' : 'approve',
        reviewer, note: note || null, edits: edited ? edits : null, override,
      })
      onDone()
    } catch (e) {
      if (e.status === 422 && e.detail?.issues) { setBlocked(e.detail.issues); onDone() }
      else setError(e)
    } finally { setBusy(null) }
  }

  const bySection = labels.reduce((acc, l) => ((acc[l.section] ??= []).push(l), acc), {})
  const isManual = proposal.model === 'manual'

  return (
    <Card title="Review the remap" aside={<span className="pill">{isManual ? 'manual' : proposal.model}</span>}>
      {!isManual && proposal.summary && <p className="summary">{proposal.summary}</p>}
      <div className="table-wrap">
        <table className="table remap">
          <thead><tr><th>Field</th><th>Read from label</th><th>Value delivered</th></tr></thead>
          <tbody>
            {Object.entries(fields).map(([name, f]) => {
              const m = proposal.mapping[name]
              const changed = sel[name] !== initial[name]
              return (
                <tr key={name} className={changed ? 'changed' : ''}>
                  <td>
                    <b>{pretty(name)}</b>
                    <div className="small muted">{f.kind}</div>
                  </td>
                  <td>
                    <select value={sel[name] ?? ''} onChange={(e) => setSel({ ...sel, [name]: e.target.value || null })}
                            aria-label={`Label for ${pretty(name)}`}>
                      <option value="">— not in this document —</option>
                      {Object.entries(bySection).map(([sec, ls]) => (
                        <optgroup key={sec} label={sec}>
                          {ls.map((l) => <option key={l.label} value={l.label}>{l.label}</option>)}
                        </optgroup>
                      ))}
                    </select>
                    {!isManual && m?.reason && !changed && (
                      <div className="small muted why" title={m.reason}>
                        {m.confidence != null && <span className="mono">{Math.round(m.confidence * 100)}% · </span>}{m.reason}
                      </div>
                    )}
                    {changed && <div className="small tone-text-info">changed by you</div>}
                  </td>
                  <td className="mono">{sel[name] ? valueOf(sel[name]) : <span className="muted">empty</span>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {blocked && (
        <div className="note tone-bad" role="alert">
          <b>Release blocked.</b> The patched values fail the checks learned from this template's normal documents:
          <ul>{blocked.map((b, i) => <li key={i}>{b}</li>)}</ul>
          Fix the mapping above, or override with a note explaining why these values are right.
        </div>
      )}

      <label className="field">
        <span>Note {blocked ? '(required to override)' : '(optional)'}</span>
        <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Why this mapping is right" />
      </label>
      {!reviewer && <p className="note tone-warn">Enter your name under “Reviewer” in the sidebar to decide.</p>}

      <div className="actions">
        <button className="btn primary" disabled={!reviewer || busy} onClick={() => decide('approve')}>
          {busy === 'approve' ? 'Checking…' : edited ? 'Approve edited mapping & release' : 'Approve & release'}
        </button>
        {blocked && (
          <button className="btn warn" disabled={!reviewer || !note.trim() || busy} onClick={() => decide('approve', true)}>
            Override checks & release
          </button>
        )}
        <button className="btn ghost danger" disabled={!reviewer || busy} onClick={() => decide('reject')}>Reject document</button>
      </div>
      <ErrorNote error={error} />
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
      {!reviewer && <p className="small">Enter your name under “Reviewer” first.</p>}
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
