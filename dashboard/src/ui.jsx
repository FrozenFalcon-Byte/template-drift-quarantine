import { useEffect, useRef, useState } from 'react'
import { animate, motion, useInView } from 'motion/react'

export const ease = [0.22, 1, 0.36, 1]

const paths = {
  check: <path d="M3.5 8.5l3 3 6-7" />,
  dot: <circle cx="8" cy="8" r="3" fill="currentColor" stroke="none" />,
  block: <path d="M4.5 4.5l7 7M11.5 4.5l-7 7" />,
  clock: <><circle cx="8" cy="8" r="5.5" /><path d="M8 5v3.2l2 1.3" /></>,
  note: <path d="M3.5 5h9M3.5 8h9M3.5 11h5.5" />,
  spark: <path d="M8 2.5v3M8 10.5v3M2.5 8h3M10.5 8h3M4.2 4.2l1.9 1.9M9.9 9.9l1.9 1.9M11.8 4.2L9.9 6.1M6.1 9.9l-1.9 1.9" />,
  chart: <path d="M3 13V8M6.5 13V4.5M10 13V9.5M13.5 13V6" />,
  flask: <path d="M6.5 2.5h3M7 2.5v4L3.8 12a1 1 0 00.9 1.5h6.6a1 1 0 00.9-1.5L9 6.5v-4" />,
  shield: <><path d="M8 2l5 2v4c0 3-2.2 5.2-5 6-2.8-.8-5-3-5-6V4z" /><path d="M5.8 8.2l1.6 1.6 3-3.2" /></>,
  alert: <><path d="M8 2.5l6 10.5H2z" /><path d="M8 7v2.5M8 11.2v.1" /></>,
  arrow: <path d="M4 6l4 4 4-4" />,
  q: <><circle cx="8" cy="8" r="5.5" /><path d="M6.4 6.4a1.7 1.7 0 113 1.1c-.6.4-1.4.8-1.4 1.6M8 11v.1" /></>,
}

export function Icon({ name, size = 16 }) {
  return (
    <svg viewBox="0 0 16 16" width={size} height={size} fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name]}
    </svg>
  )
}

const statusMeta = {
  done: { label: 'Done', icon: 'check' },
  active: { label: 'In progress', icon: 'dot' },
  blocked: { label: 'Blocked', icon: 'block' },
  todo: { label: 'Up next', icon: 'clock' },
}

export function StatusChip({ status }) {
  const meta = statusMeta[status]
  return <span className={`chip ${status}`}><Icon name={meta.icon} />{meta.label}</span>
}

/** Fades and lifts children into view once, as they scroll in. */
export function Reveal({ children, delay = 0, className, as = 'div' }) {
  const Tag = motion[as]
  return (
    <Tag className={className}
      initial={{ opacity: 0, y: 28, filter: 'blur(6px)' }}
      whileInView={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
      viewport={{ once: true, margin: '-60px' }}
      transition={{ duration: 0.9, ease, delay }}>
      {children}
    </Tag>
  )
}

/** Animates a number from its previous value whenever it changes. */
export function CountUp({ value, decimals = 0 }) {
  const ref = useRef(null)
  const last = useRef(0)
  const inView = useInView(ref, { once: true })
  useEffect(() => {
    if (!inView || value == null) return
    const controls = animate(last.current, value, {
      duration: 1.4, ease,
      onUpdate: (v) => { if (ref.current) ref.current.textContent = v.toFixed(decimals) },
    })
    last.current = value
    return () => controls.stop()
  }, [value, inView, decimals])
  return <span ref={ref}>{(0).toFixed(decimals)}</span>
}

export function Bar({ percent, color }) {
  return (
    <div className="bar">
      <motion.i initial={{ width: 0 }} animate={{ width: `${percent}%` }} transition={{ duration: 1.1, ease }}
        style={color ? { background: color } : undefined} />
    </div>
  )
}

export function Wave({ bars = 5 }) {
  return (
    <span className="wave" aria-hidden="true">
      {Array.from({ length: bars }, (_, i) => <i key={i} style={{ animationDelay: `${i * 0.12}s` }} />)}
    </span>
  )
}

/** Re-renders every `ms` so relative times stay current. */
export function useNow(ms = 30000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms)
    return () => clearInterval(id)
  }, [ms])
  return now
}

export function ago(iso, now) {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (s < 45) return 'just now'
  const m = Math.round(s / 60)
  if (m < 60) return `${m}m ago`
  const h = Math.round(m / 60)
  if (h < 24) return `${h}h ago`
  return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
