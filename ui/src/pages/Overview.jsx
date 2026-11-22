import { useState } from 'react'
import { api } from '../api.js'
import { go, useFetch } from '../hooks.js'
import { Card, CountUp, ErrorNote, STATE, pretty } from '../ui.jsx'

const SCENARIOS = [
  ['clean', 'No change (normal document)'],
  ['relabel_swap', 'Labels swapped'],
  ['relabel_insert', 'Label renamed + line inserted'],
  ['relabel_only', 'Label renamed'],
  ['label_reuse', 'Old label reused for another value'],
  ['section_redesign', 'Section redesigned'],
  ['move_field', 'Field moved to another section'],
  ['reformat', 'Date / amount format changed'],
  ['append_extra', 'Extra line appended'],
]

export default function Overview({ stats, refreshStats }) {
  const types = useFetch('/doc-types?scope=admin')
  const baselines = useFetch('/baselines?scope=admin')
  const llm = useFetch('/llm')
  const byType = Object.fromEntries((baselines.data ?? []).map((b) => [b.doc_type, b]))
  const held = stats?.documents.QUARANTINED ?? 0

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <p className="eyebrow">Admin · synthetic test bench</p>
          <h1>Nothing wrong gets <em>through.</em></h1>
          <p className="muted">Generated documents from three built-in templates, with injected layout changes, to test the gate end to end. Nothing here mixes with your own templates.</p>
        </div>
      </header>

      <div className="tiles">
        {['PASSED', 'QUARANTINED', 'RELEASED', 'REJECTED'].map((s) => (
          <a key={s} className={`tile ${s === 'QUARANTINED' && held ? 'attn' : ''}`}
             href={s === 'QUARANTINED' ? '#/admin/queue' : `#/admin/documents/${s}`}>
            <span className="tile-label"><span className="tile-ico" aria-hidden>{STATE[s].icon}</span> {STATE[s].label}</span>
            <span className="tile-num"><CountUp value={stats?.documents[s]} /></span>
          </a>
        ))}
        <a className="tile hero-tile" href="#/admin/downstream">
          <span className="tile-label"><span className="tile-ico" aria-hidden>→</span> Delivered downstream</span>
          <span className="tile-num"><CountUp value={stats?.downstream} /></span>
        </a>
      </div>

      <div className="grid-2">
        <Card title="Templates">
          <ErrorNote error={types.error || baselines.error} />
          <ul className="rows">
            {(types.data ?? []).map((t) => (
              <TemplateRow key={t.name} type={t} baseline={byType[t.name]}
                           onLearned={() => { baselines.reload(); refreshStats() }} />
            ))}
          </ul>
        </Card>

        <div className="stack">
          <Simulate types={types.data ?? []} ready={byType} onDone={refreshStats} />
          <Card title="Remap model">
            {llm.data?.configured ? (
              <p className="llm">
                <span className={`dot ${llm.data.reachable ? 'good' : 'bad'}`} aria-hidden />
                <span>
                  <b>{llm.data.model}</b> via {llm.data.provider}
                  <br />
                  <span className="muted">{llm.data.reachable ? 'Answering — held documents can get an LLM proposal.' : 'Not reachable — reviewers can still map fields by hand.'}</span>
                </span>
              </p>
            ) : (
              <p className="muted">No LLM configured. Reviewers map fields by hand; the same release checks apply.</p>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}

function TemplateRow({ type, baseline, onLearned }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const learn = async () => {
    setBusy(true); setError(null)
    try { await api.post(`/baselines/${type.name}/learn`, { synthetic_count: 300 }); onLearned() }
    catch (e) { setError(e) } finally { setBusy(false) }
  }
  const fp = baseline?.fingerprint
  return (
    <li className="row">
      <div className="row-main">
        <b>{type.title}</b>
        {baseline ? (
          <span className="muted small">
            Learned from {baseline.n_docs} documents · {Object.keys(fp.fields).length} fields · {fp.invariants.length} value checks
          </span>
        ) : <span className="muted small">No baseline yet — documents of this type can't be screened.</span>}
        <ErrorNote error={error} />
      </div>
      <div className="row-actions">
        {baseline && <a className="btn ghost" href={`#/admin/baselines/${type.name}`}>View</a>}
        <button className={baseline ? 'btn' : 'btn primary'} onClick={learn} disabled={busy}>
          {busy ? 'Learning…' : baseline ? 'Relearn' : 'Learn baseline'}
        </button>
      </div>
    </li>
  )
}

function Simulate({ types, ready, onDone }) {
  const [docType, setDocType] = useState('invoice')
  const [scenario, setScenario] = useState('relabel_swap')
  const [busy, setBusy] = useState(null)
  const [msg, setMsg] = useState(null)
  const [error, setError] = useState(null)
  const hasBaseline = Boolean(ready[docType])

  const run = async (kind) => {
    setBusy(kind); setError(null); setMsg(null)
    try {
      if (kind === 'doc') {
        const d = await api.post('/demo/documents', { doc_type: docType, scenario })
        onDone()
        if (d.state === 'QUARANTINED') go(`admin/doc/${d.id}`)
        else setMsg(`Passed the drift check (score ${d.drift_score.toFixed(3)}) and was delivered.`)
      } else {
        const b = await api.post('/demo/batches', { doc_type: docType, size: 5, scenario: scenario === 'clean' ? null : scenario })
        onDone()
        const heldCount = b.documents.filter((d) => d.state === 'QUARANTINED').length
        setMsg(heldCount ? `Batch of 5: ${heldCount} held (one drifted, the rest held with it).` : 'Batch of 5 passed and was delivered.')
      }
    } catch (e) { setError(e) } finally { setBusy(null) }
  }

  return (
    <Card title="Send a test document">
      <div className="form">
        <label>Template
          <select value={docType} onChange={(e) => setDocType(e.target.value)}>
            {types.map((t) => <option key={t.name} value={t.name}>{t.title}</option>)}
          </select>
        </label>
        <label>Layout change
          <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
            {SCENARIOS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
      </div>
      <div className="actions">
        <button className="btn primary" disabled={!hasBaseline || busy} onClick={() => run('doc')}>
          {busy === 'doc' ? 'Sending…' : 'Send document'}
        </button>
        <button className="btn" disabled={!hasBaseline || busy} onClick={() => run('batch')}>
          {busy === 'batch' ? 'Sending…' : 'Send batch of 5'}
        </button>
      </div>
      {!hasBaseline && <p className="muted small">Learn a baseline for {pretty(docType)} first.</p>}
      {msg && <div className="note tone-good">{msg}</div>}
      <ErrorNote error={error} />
    </Card>
  )
}
