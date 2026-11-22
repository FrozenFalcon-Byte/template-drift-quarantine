import { useState } from 'react'
import { api } from '../api.js'
import { go, useFetch } from '../hooks.js'
import { Card, CountUp, Dropzone, Empty, ErrorNote, STATE, ago, useUploads } from '../ui.jsx'

// Product home: your templates, and the three steps of using them.
export default function Templates({ stats, refreshStats }) {
  const list = useFetch('/templates', { poll: 6000 })
  const [confirm, setConfirm] = useState(null)
  const [removing, setRemoving] = useState(false)
  const [removeError, setRemoveError] = useState(null)
  const docCount = (t) => Object.values(t.documents ?? {}).reduce((a, b) => a + b, 0)
  const remove = async (name) => {
    setRemoving(true); setRemoveError(null)
    try { await api.del(`/templates/${name}`); setConfirm(null); list.reload(); refreshStats() }
    catch (e) { setRemoveError(e) }
    finally { setRemoving(false) }
  }
  const held = stats?.documents.QUARANTINED ?? 0

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <p className="eyebrow">Drift quarantine</p>
          <h1>Catch the wrong values <em>that look right.</em></h1>
          <p className="muted">Teach it a supplier's layout from a few normal documents. Every new document is checked against it; if the layout changed, it is held before any value is delivered.</p>
        </div>
      </header>

      <ol className="how">
        <li><span>1</span><b>Upload a template</b> a few normal documents of one layout</li>
        <li><span>2</span><b>Check new documents</b> each one passes or is held</li>
        <li><span>3</span><b>Review what's held</b> remap once, then release</li>
      </ol>

      <div className="tiles">
        {['PASSED', 'QUARANTINED', 'RELEASED', 'REJECTED'].map((s) => (
          <a key={s} className={`tile ${s === 'QUARANTINED' && held ? 'attn' : ''}`}
             href={s === 'QUARANTINED' ? '#/review' : `#/documents/${s}`}>
            <span className="tile-label"><span className="tile-ico" aria-hidden>{STATE[s].icon}</span> {STATE[s].label}</span>
            <span className="tile-num"><CountUp value={stats?.documents[s]} /></span>
          </a>
        ))}
        <a className="tile hero-tile" href="#/delivered">
          <span className="tile-label"><span className="tile-ico" aria-hidden>→</span> Delivered</span>
          <span className="tile-num"><CountUp value={stats?.downstream} /></span>
        </a>
      </div>

      <div className="grid-2">
        <Card title="Your templates" aside={list.data?.length > 0 && <a className="btn ghost" href="#/check">Check a document</a>}>
          <ErrorNote error={list.error} />
          <ErrorNote error={removeError} />
          {list.data && !list.data.length && (
            <Empty title="No templates yet">Upload a few normal documents on the right to learn your first one.</Empty>
          )}
          <ul className="rows">
            {(list.data ?? []).map((t) => (
              <li className="row" key={t.name}>
                <div className="row-main">
                  <a href={`#/t/${t.name}`}><b>{t.title}</b></a>
                  <span className="muted small">
                    {t.fields} fields · {t.samples.length} sample{t.samples.length === 1 ? '' : 's'}
                    {t.threshold != null && <> · limit {t.threshold.toFixed(3)}</>} · updated {ago(t.updated_at)}
                  </span>
                  <span className="small">
                    {t.documents.PASSED + t.documents.RELEASED} delivered
                    {t.documents.QUARANTINED > 0 && <> · <a className="tone-text-warn" href="#/review">{t.documents.QUARANTINED} held</a></>}
                  </span>
                </div>
                {confirm === t.name ? (
                  <div className="row-confirm" role="alert">
                    <span className="small">
                      Remove <b>{t.title}</b>{docCount(t) > 0 && <> and the {docCount(t)} document{docCount(t) === 1 ? '' : 's'} checked against it</>}? This can’t be undone.
                    </span>
                    <button className="btn danger" disabled={removing} onClick={() => remove(t.name)}>{removing ? 'Removing…' : 'Remove'}</button>
                    <button className="btn ghost" onClick={() => setConfirm(null)}>Cancel</button>
                  </div>
                ) : (
                  <div className="row-actions">
                    <a className="btn ghost" href={`#/t/${t.name}`}>Open</a>
                    <a className="btn primary" href={`#/check/${t.name}`}>Check</a>
                    <button className="btn icon-btn" aria-label={`Remove ${t.title}`} title="Remove this template" onClick={() => setConfirm(t.name)}>
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M4 7h16M10 11v6m4-6v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" /></svg>
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>

        <NewTemplate onCreated={(t) => { refreshStats(); go(`t/${t.name}`) }} />
      </div>
    </div>
  )
}

/** "invoice-01.pdf", "invoice-02.png" -> "Invoice" */
function guessName(files) {
  const stems = files.map((f) => f.name.replace(/\.[^.]+(\.[^.]+)?$/, '').replace(/[-_ ]*\d+$/, '').replace(/[-_]+/g, ' ').trim())
  const first = stems[0]
  if (!first || !stems.every((x) => x.toLowerCase() === first.toLowerCase())) return ''
  return first.charAt(0).toUpperCase() + first.slice(1)
}

function NewTemplate({ onCreated }) {
  const [name, setName] = useState('')
  const [touched, setTouched] = useState(false)
  const [files, setFiles] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const uploads = useUploads(files)

  const pick = (fs) => {
    setFiles(fs)
    if (!touched) setName(guessName(fs))
  }
  const blocker = !files.length ? 'Add at least one document.'
    : uploads.failed.length ? `${uploads.failed.length} file${uploads.failed.length > 1 ? 's' : ''} could not be read. Remove or retry ${uploads.failed.length > 1 ? 'them' : 'it'}.`
    : !uploads.ready ? `Reading files: ${uploads.done} of ${files.length} done…`
    : name.trim().length < 2 ? 'Give the template a name.'
    : null

  const create = async (e) => {
    e.preventDefault()
    if (blocker) return
    setBusy(true); setError(null)
    try { onCreated(await api.post('/templates', { name: name.trim(), files: uploads.uploads() })) }
    catch (err) { setError(err) } finally { setBusy(false) }
  }

  return (
    <Card title="New template" className="deep-ish">
      <form onSubmit={create}>
        <p className="field-label first">1. Add documents that came through fine</p>
        <Dropzone files={files} onChange={pick} uploads={uploads}
                  hint="3–10 documents from one supplier, all with the same layout. Click a file name to view it." />
        <label className="field">2. Name it
          <input value={name} onChange={(e) => { setName(e.target.value); setTouched(true) }}
                 placeholder="e.g. Surabhi Hardwares invoices" maxLength={60} />
        </label>
        <ErrorNote error={error} />
        <div className="actions">
          <button className={`btn primary ${busy ? 'busy' : ''}`} disabled={busy || !!blocker}>
            {busy ? 'Learning…' : 'Learn template'}
          </button>
          <span className={`small form-hint ${blocker && files.length ? 'warn' : 'muted'}`}>{blocker}</span>
        </div>
      </form>
    </Card>
  )
}
