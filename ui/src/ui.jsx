// Small shared pieces.
import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api, fileToUpload } from './api.js'

export const STATE = {
  PASSED: { label: 'Passed', icon: '✓', tone: 'good' },
  QUARANTINED: { label: 'Held', icon: '⏸', tone: 'warn' },
  RELEASED: { label: 'Released', icon: '↗', tone: 'info' },
  REJECTED: { label: 'Rejected', icon: '✕', tone: 'bad' },
}

export function StateBadge({ state, reason }) {
  const s = STATE[state] ?? { label: state, icon: '•', tone: 'muted' }
  const label = state === 'QUARANTINED' && reason === 'batch' ? 'Held with batch' : s.label
  return <span className={`badge tone-${s.tone}`}><span aria-hidden>{s.icon}</span>{label}</span>
}

export function ScoreBar({ score, threshold, compact }) {
  const max = Math.max(1, threshold * 2.5, score * 1.1)
  const over = score > threshold
  return (
    <div className={`score ${compact ? 'compact' : ''}`} title={`drift ${score.toFixed(3)} · threshold ${threshold.toFixed(3)}`}>
      <div className="score-track">
        <div className={`score-fill ${over ? 'over' : ''}`} style={{ width: `${Math.min(100, (score / max) * 100)}%` }} />
        <div className="score-mark" style={{ left: `${(threshold / max) * 100}%` }} />
      </div>
      {!compact && (
        <div className="score-legend">
          <span><b>{score.toFixed(3)}</b> drift score</span>
          <span>threshold {threshold.toFixed(3)}</span>
        </div>
      )}
    </div>
  )
}

export function ago(ts) {
  if (!ts) return ''
  const s = (Date.now() - new Date(ts.endsWith('Z') || ts.includes('+') ? ts : `${ts}Z`).getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

export const pretty = (name) => name.replace(/_/g, ' ')

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      {children && <p className="muted">{children}</p>}
    </div>
  )
}

export function ErrorNote({ error }) {
  if (!error) return null
  return <div className="note tone-bad" role="alert">{error.message ?? String(error)}</div>
}

export function Card({ title, aside, children, className = '' }) {
  return (
    <section className={`card ${className}`}>
      {(title || aside) && (
        <header className="card-head">
          {title && <h2>{title}</h2>}
          {aside}
        </header>
      )}
      {children}
    </section>
  )
}

/** Number that eases up to its value whenever it changes. */
export function CountUp({ value }) {
  const [shown, setShown] = useState(0)
  const from = useRef(0)
  useEffect(() => {
    if (value == null) return
    const start = from.current, t0 = performance.now(), dur = 900
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { setShown(value); from.current = value; return }
    let raf
    const step = (t) => {
      const k = Math.min(1, (t - t0) / dur)
      const v = Math.round(start + (value - start) * (1 - Math.pow(1 - k, 4)))
      setShown(v)
      if (k < 1) raf = requestAnimationFrame(step)
      else from.current = value
    }
    raf = requestAnimationFrame(step)
    return () => { cancelAnimationFrame(raf); from.current = value }
  }, [value])
  return value == null ? '–' : shown
}

const ACCEPT = '.pdf,.png,.jpg,.jpeg,.tif,.tiff,.webp,.txt'

const keyOf = (f) => `${f.name}:${f.size}:${f.lastModified}`

/**
 * Reads each picked file on the server as soon as it is added (text layer or
 * OCR), two at a time, so every file shows its own progress. Returns the
 * per-file status and, once all are read, the uploaded ids to submit.
 */
export function useUploads(files) {
  const [status, setStatus] = useState({})
  const started = useRef(new Set())
  const queue = useRef([])
  const running = useRef(0)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    const pump = () => {
      while (running.current < 2 && queue.current.length) {
        const f = queue.current.shift()
        const k = keyOf(f)
        running.current += 1
        setStatus((s) => ({ ...s, [k]: { state: 'reading' } }))
        fileToUpload(f)
          .then((body) => api.post('/files', body))
          .then((r) => setStatus((s) => ({ ...s, [k]: { state: 'done', ...r } })))
          .catch((e) => { started.current.delete(k); setStatus((s) => ({ ...s, [k]: { state: 'error', error: e.message } })) })
          .finally(() => { running.current -= 1; pump() })
      }
    }
    for (const f of files) {
      const k = keyOf(f)
      if (!started.current.has(k)) {
        started.current.add(k)
        queue.current.push(f)
        setStatus((s) => ({ ...s, [k]: { state: 'queued' } }))
      }
    }
    pump()
  }, [files, tick])

  const of = (f) => status[keyOf(f)] ?? { state: 'queued' }
  const done = files.filter((f) => of(f).state === 'done').length
  const failed = files.filter((f) => of(f).state === 'error')
  const retry = (f) => { started.current.delete(keyOf(f)); setTick((t) => t + 1) }
  return {
    of, done, failed, retry,
    ready: files.length > 0 && done === files.length,
    uploads: () => files.map((f) => ({ filename: f.name, file_id: of(f).file_id })),
  }
}

/** Drop files here or click to pick. Each file shows whether it has been read yet, and can be opened. */
export function Dropzone({ files, onChange, multiple = true, hint, uploads }) {
  const input = useRef(null)
  const [over, setOver] = useState(false)
  const [view, setView] = useState(null)
  const add = (list) => {
    const picked = [...list]
    onChange(multiple ? [...files, ...picked.filter((f) => !files.some((g) => g.name === f.name && g.size === f.size))] : picked.slice(0, 1))
  }
  return (
    <div className="dz-wrap">
      <button type="button" className={`dropzone ${over ? 'over' : ''} ${files.length ? 'has-files' : ''}`}
              onClick={() => input.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setOver(true) }}
              onDragLeave={() => setOver(false)}
              onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files) }}>
        <svg viewBox="0 0 24 24" aria-hidden><path d="M12 16V4m0 0-4.5 4.5M12 4l4.5 4.5M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3" /></svg>
        <b>{files.length ? 'Add more files' : `Drop ${multiple ? 'files' : 'a file'} here, or click to choose`}</b>
        <span className="muted small">{hint ?? 'PDF (with text or scanned), PNG / JPG / TIFF scans, or .txt'}</span>
      </button>
      <input ref={input} type="file" accept={ACCEPT} multiple={multiple} hidden
             onChange={(e) => { add(e.target.files); e.target.value = '' }} />
      {files.length > 0 && (
        <ul className="dz-files">
          {files.map((f, i) => {
            const st = uploads?.of(f)
            return (
              <li key={`${f.name}-${i}`} className={st ? `st-${st.state}` : ''}>
                <FileIcon name={f.name} />
                <button type="button" className="dz-name mono" title="Open this file" onClick={() => setView(f)}>{f.name}</button>
                {st && <UploadState st={st} onRetry={() => uploads.retry(f)} />}
                <span className="muted small dz-size">{(f.size / 1024).toFixed(0)} KB</span>
                <button type="button" className="dz-x" aria-label={`Remove ${f.name}`}
                        onClick={() => onChange(files.filter((_, j) => j !== i))}>×</button>
              </li>
            )
          })}
        </ul>
      )}
      {view && <FileViewer file={view} onClose={() => setView(null)} />}
    </div>
  )
}

function UploadState({ st, onRetry }) {
  if (st.state === 'queued') return <span className="up up-wait small">Waiting…</span>
  if (st.state === 'reading') return <span className="up up-busy small"><span className="spin" aria-hidden />Reading…</span>
  if (st.state === 'error') return (
    <span className="up up-bad small" title={st.error}>
      Can't read · <button type="button" className="linkish" onClick={onRetry}>retry</button>
    </span>
  )
  return <span className="up up-ok small" title={`${st.lines} label lines found`}>✓ {READ_AS[st.method]} · {st.lines} lines</span>
}

export function FileIcon({ name }) {
  const ext = (name.split('.').pop() || '').toLowerCase()
  const kind = ext === 'pdf' ? 'PDF' : ['png', 'jpg', 'jpeg', 'tif', 'tiff', 'webp'].includes(ext) ? 'IMG' : 'TXT'
  return <span className={`ficon ficon-${kind.toLowerCase()}`} aria-hidden>{kind}</span>
}

/**
 * Shows an original file in a dialog: PDFs and images as they are, plus the
 * text that was read from it when given. `file` is a browser File, or
 * { file_id, filename } for one already stored on the server.
 */
export function FileViewer({ file, text, onClose }) {
  const [tab, setTab] = useState('file')
  const [plain, setPlain] = useState(null)
  const [zoom, setZoom] = useState(false)
  const name = file.name ?? file.filename
  const url = useMemo(() => (file instanceof Blob ? URL.createObjectURL(file) : `/api/files/${file.file_id}`), [file])
  useEffect(() => () => { if (file instanceof Blob) URL.revokeObjectURL(url) }, [file, url])
  const ext = name.split('.').pop().toLowerCase()
  const isPdf = ext === 'pdf', isImg = ['png', 'jpg', 'jpeg', 'webp', 'gif'].includes(ext), isTiff = ['tif', 'tiff'].includes(ext)
  useEffect(() => {
    if (isPdf || isImg || isTiff) return
    fetch(url).then((r) => r.text()).then(setPlain).catch(() => setPlain('(could not load)'))
  }, [url, isPdf, isImg, isTiff])
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', esc)
    document.body.classList.add('noscroll')
    return () => { document.removeEventListener('keydown', esc); document.body.classList.remove('noscroll') }
  }, [onClose])
  const page = (src) => (
    <img src={src} alt={name} className={zoom ? 'zoomed' : 'fit'} title={zoom ? 'Click to fit the page' : 'Click to zoom in'}
         onClick={() => setZoom((z) => !z)} />
  )
  // Portal to <body>: an animated (transformed) ancestor would otherwise trap the fixed overlay inside it.
  return createPortal(
    <div className="viewer-bg" onClick={onClose}>
      <div className="viewer" role="dialog" aria-label={name} onClick={(e) => e.stopPropagation()}>
        <header>
          <FileIcon name={name} />
          <b className="mono">{name}</b>
          {text != null && (
            <div className="seg small-seg">
              <button type="button" className={tab === 'file' ? 'on' : ''} onClick={() => setTab('file')}>Original</button>
              <button type="button" className={tab === 'text' ? 'on' : ''} onClick={() => setTab('text')}>Text read</button>
            </div>
          )}
          <a className="btn ghost small-btn" href={url} target="_blank" rel="noreferrer">Open in new tab</a>
          <button type="button" className="dz-x" aria-label="Close" onClick={onClose}>×</button>
        </header>
        <div className={`viewer-body ${zoom ? 'is-zoomed' : ''}`}>
          {tab === 'text' ? <pre className="viewer-text">{text}</pre>
            : isPdf && !(file instanceof Blob) ? page(`${url}/preview.png`)
            : isPdf ? <object data={url} type="application/pdf" aria-label={name}><p className="muted">This browser can't show PDFs inline. Use "Open in new tab".</p></object>
            : isImg ? page(url)
            : isTiff ? <p className="muted">TIFF can't be previewed in the browser. Use "Open in new tab" to download it.</p>
            : <pre className="viewer-text">{plain ?? 'Loading…'}</pre>}
        </div>
      </div>
    </div>,
    document.body,
  )
}

export const READ_AS = { 'pdf-text': 'PDF text', ocr: 'OCR', text: 'Text' }
