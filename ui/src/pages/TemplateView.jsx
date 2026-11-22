import { useState } from 'react'
import { api } from '../api.js'
import { useFetch } from '../hooks.js'
import { Card, Dropzone, Empty, ErrorNote, FileIcon, FileViewer, READ_AS, StateBadge, useUploads } from '../ui.jsx'
import { BaselineCard } from './Baselines.jsx'

export default function TemplateView({ name, refreshStats }) {
  const { data: t, error, reload } = useFetch(`/templates/${name}`)
  if (error) return <div className="page"><a className="back" href="#/templates">← Templates</a><ErrorNote error={error} /></div>
  if (!t) return <div className="page"><p className="muted">Loading…</p></div>

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <a className="back" href="#/templates">← Templates</a>
          <h1>{t.title}</h1>
          <p className="muted">
            Learned {t.fields} lines from {t.samples.length} document{t.samples.length === 1 ? '' : 's'}
          </p>
        </div>
      </header>

      {t.in_sample && (
        <div className="note tone-info">
          Learned from {t.samples.length} document{t.samples.length === 1 ? '' : 's'}. With fewer than 10 it is strict: a
          normal document with an optional line left empty may also be held. Add more good documents to loosen it.
        </div>
      )}

      <div className="grid-2">
        <CheckPanel template={t.name} onDone={() => { reload(); refreshStats() }} />
        <Samples t={t} onAdded={reload} />
      </div>

      {t.baseline && <BaselineCard b={{ ...t.baseline, doc_type: t.name }} title="What it learned" />}

      <Card title="Text read from each document">
        <p className="muted small">Each file becomes section headings and <span className="mono">Label: value</span> lines. Only this text is compared, never the picture.</p>
        {t.sample_texts.map((x, i) => (
          <details key={i} className="readout">
            <summary className="mono">{x.filename}</summary>
            <pre>{x.text}</pre>
          </details>
        ))}
      </Card>
    </div>
  )
}

function Samples({ t, onAdded }) {
  const [files, setFiles] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [view, setView] = useState(null)
  const uploads = useUploads(files)
  const add = async () => {
    setBusy(true); setError(null)
    try { await api.post(`/templates/${t.name}/samples`, { files: uploads.uploads() }); setFiles([]); onAdded() }
    catch (e) { setError(e) } finally { setBusy(false) }
  }
  return (
    <Card title="Good documents it learned from" aside={<span className="muted small">{t.samples.length}</span>}>
      <ul className="samples">
        {t.samples.map((s, i) => (
          <li key={i}>
            <FileIcon name={s.filename} />
            {s.file_id
              ? <button type="button" className="dz-name mono" title="View this file" onClick={() => setView(i)}>{s.filename}</button>
              : <span className="mono" title="Uploaded before originals were kept">{s.filename}</span>}
            <span className={`pill ${s.method === 'ocr' ? 'tone-info' : ''}`}>{READ_AS[s.method]}</span>
          </li>
        ))}
      </ul>
      {view != null && (
        <FileViewer file={t.samples[view]} text={t.sample_texts[view]?.text} onClose={() => setView(null)} />
      )}
      <p className="field-label">Add more good documents</p>
      <Dropzone files={files} onChange={setFiles} uploads={uploads} hint="The template is relearned from all of them together." />
      <ErrorNote error={error} />
      {files.length > 0 && (
        <div className="actions">
          <button className={`btn ${busy ? 'busy' : ''}`} disabled={busy || !uploads.ready} onClick={add}>
            {uploads.ready ? `Add ${files.length} and relearn` : `Reading ${uploads.done} of ${files.length}…`}
          </button>
        </div>
      )}
    </Card>
  )
}

/** Upload new documents and screen them against one template. */
export function CheckPanel({ template, onDone }) {
  const [files, setFiles] = useState([])
  const [holdBatch, setHoldBatch] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [results, setResults] = useState(null)
  const uploads = useUploads(files)

  const run = async () => {
    setBusy(true); setError(null); setResults(null)
    try {
      const r = await api.post(`/templates/${template}/check`, { files: uploads.uploads(), hold_batch: holdBatch })
      setResults(r.documents); setFiles([]); onDone?.()
    } catch (e) { setError(e) } finally { setBusy(false) }
  }

  const held = results?.filter((d) => d.state === 'QUARANTINED').length ?? 0
  return (
    <Card title="Check new documents" className="check-card">
      <Dropzone files={files} onChange={setFiles} uploads={uploads} hint="The latest documents from this supplier. Each is compared with the template." />
      {files.length > 1 && (
        <label className="check">
          <input type="checkbox" checked={holdBatch} onChange={(e) => setHoldBatch(e.target.checked)} />
          <span>If one of them changed, hold them all</span>
        </label>
      )}
      <div className="actions">
        <button className={`btn primary ${busy ? 'busy' : ''}`} disabled={busy || !uploads.ready} onClick={run}>
          {files.length && !uploads.ready ? `Reading ${uploads.done} of ${files.length}…` : `Check ${files.length > 1 ? `${files.length} documents` : 'document'}`}
        </button>
      </div>
      <ErrorNote error={error} />
      {results && (
        <div className={`note ${held ? 'tone-warn' : 'tone-good'}`}>
          {held
            ? `${held} of ${results.length} held because the layout changed. Nothing from ${held === 1 ? 'it' : 'them'} was sent on. Open ${held === 1 ? 'it' : 'each'} to see what changed.`
            : `${results.length === 1 ? 'Looks' : 'All look'} the same as the template. Values sent on.`}
        </div>
      )}
      {results?.length > 0 && (
        <ul className="results">
          {results.map((d) => (
            <li key={d.id}>
              <a href={`#/doc/${d.id}`}>
                <span className="mono">{d.source_ref}</span>
                <StateBadge state={d.state} reason={d.hold_reason} />
              </a>
              <a className="btn small-btn" href={`#/doc/${d.id}`}>{d.state === 'QUARANTINED' ? 'See what changed →' : 'Open'}</a>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

export function Check({ name, refreshStats }) {
  const list = useFetch('/templates')
  const [pick, setPick] = useState(name ?? '')
  const chosen = pick || list.data?.[0]?.name
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <p className="eyebrow">Step 2</p>
          <h1>Check a <em>document</em></h1>
          <p className="muted">Pick the supplier's template, then upload the latest document. If its layout drifted, it's held for review instead of delivered.</p>
        </div>
      </header>
      <ErrorNote error={list.error} />
      {list.data && !list.data.length && <Empty title="No templates yet"><a href="#/templates">Upload a template first.</a></Empty>}
      {list.data?.length > 0 && (
        <div className="grid-2">
          <Card title="Template">
            <label className="field first">Compare against
              <select value={chosen} onChange={(e) => setPick(e.target.value)}>
                {list.data.map((t) => <option key={t.name} value={t.name}>{t.title}</option>)}
              </select>
            </label>
            {list.data.filter((t) => t.name === chosen).map((t) => (
              <p className="muted small" key={t.name}>
                {t.fields} lines learned from {t.samples.length} documents · <a href={`#/t/${t.name}`}>open template</a>
              </p>
            ))}
          </Card>
          <CheckPanel key={chosen} template={chosen} onDone={refreshStats} />
        </div>
      )}
    </div>
  )
}
