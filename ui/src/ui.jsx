// Small shared pieces.
import { useEffect, useRef, useState } from 'react'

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
