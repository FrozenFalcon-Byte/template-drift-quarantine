import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { useProgress } from './useProgress'
import { Bar, CountUp, Icon, Reveal, StatusChip, Wave, ago, ease, useNow } from './ui'

const SECTIONS = [
  ['overview', 'Overview'],
  ['phases', 'Phases'],
  ['metrics', 'Metrics'],
  ['guardrails', 'Guardrails'],
  ['activity', 'Activity'],
]

const STATUS_COLOR = { done: 'var(--done)', active: 'var(--active)', blocked: 'var(--blocked)', todo: 'var(--todo)' }

export default function App() {
  const { snapshot, connection, trackerError, changes, dismiss, fresh } = useProgress()
  const now = useNow(15000)

  if (!snapshot) {
    return (
      <div className="loading">
        <Wave bars={7} />
        <div>{connection === 'offline' ? 'Backend not reachable — start it and this page will connect.' : 'Connecting to the build…'}</div>
      </div>
    )
  }

  const { tracker } = snapshot
  const summaries = Object.fromEntries(snapshot.phases.map((p) => [p.id, p]))

  return (
    <>
      <Nav connection={connection} updatedAt={tracker.updated_at} now={now} />
      <AnimatePresence>
        {trackerError && (
          <motion.div className="banner" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
            Showing the last good state. {trackerError}
          </motion.div>
        )}
      </AnimatePresence>

      <main>
        <Hero snapshot={snapshot} summaries={summaries} now={now} />
        <Mechanism tracker={tracker} summaries={summaries} />
        <Phases tracker={tracker} summaries={summaries} active={snapshot.active_phase} fresh={fresh} now={now} />
        <Metrics metrics={tracker.metrics} fresh={fresh} />
        <Guardrails rails={tracker.guardrails} />
        <Activity tracker={tracker} now={now} />
      </main>

      <footer className="wrap">
        Temporary build dashboard · updated {ago(tracker.updated_at, now)} · revision <code>{snapshot.revision}</code>
      </footer>

      <Toasts changes={changes} dismiss={dismiss} />
    </>
  )
}

function Nav({ connection, updatedAt, now }) {
  const [current, setCurrent] = useState('overview')
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && setCurrent(e.target.id)),
      { rootMargin: '-45% 0px -50% 0px' },
    )
    SECTIONS.forEach(([id]) => { const el = document.getElementById(id); if (el) observer.observe(el) })
    return () => observer.disconnect()
  }, [])

  const label = { live: `Live · ${ago(updatedAt, now)}`, connecting: 'Reconnecting…', offline: 'Offline' }[connection]
  const cls = { live: '', connecting: 'wait', offline: 'off' }[connection]

  return (
    <motion.nav className="nav" initial={{ y: -30, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ duration: 0.9, ease }}>
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          {[8, 14, 18, 11, 6].map((h, i) => <i key={i} style={{ height: h }} />)}
        </span>
        Drift Quarantine
      </div>
      <div className="nav-links">
        {SECTIONS.map(([id, text]) => (
          <a key={id} href={`#${id}`} className={current === id ? 'on' : ''}>
            {current === id && <motion.span layoutId="nav-pill" className="nav-pill" transition={{ type: 'spring', stiffness: 380, damping: 32 }} />}
            {text}
          </a>
        ))}
      </div>
      <div className={`live ${cls}`} role="status"><span className="live-dot" />{label}</div>
    </motion.nav>
  )
}

function Hero({ snapshot, summaries, now }) {
  const { tracker } = snapshot
  const activePhase = tracker.phases.find((p) => p.id === snapshot.active_phase)
  const activeStatus = activePhase ? summaries[activePhase.id].status : 'done'
  const day = Math.floor((now - new Date(tracker.project.started_at).getTime()) / 86400000) + 1
  const phasesDone = snapshot.phases.filter((p) => p.status === 'done').length
  const circumference = 2 * Math.PI * 70

  return (
    <section id="overview" className="hero wrap">
      <motion.div className="eyebrow" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.2, duration: 1 }}>
        {tracker.project.name} · Day {day}
      </motion.div>
      <motion.h1 className="display" initial={{ opacity: 0, y: 30, filter: 'blur(10px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }} transition={{ duration: 1.1, ease, delay: 0.1 }}>
        {activePhase ? (
          <>{activePhase.title},<br /><em>{{ blocked: 'waiting on something.', todo: 'up next.' }[activeStatus] ?? 'underway.'}</em></>
        ) : (
          <>Built,<br /><em>and measured.</em></>
        )}
      </motion.h1>
      <motion.p className="lede" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 1, ease, delay: 0.3 }}>
        {tracker.project.tagline}
      </motion.p>

      <motion.div className="focus" initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.8, ease, delay: 0.45 }}>
        <Wave />
        <AnimatePresence mode="wait">
          <motion.span key={tracker.focus} className="focus-text" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.4, ease }}>
            {tracker.focus}
          </motion.span>
        </AnimatePresence>
      </motion.div>

      <Reveal className="hero-stats" delay={0.2}>
        <div className="ring" role="img" aria-label={`${snapshot.overall_percent}% of tasks done`}>
          <svg viewBox="0 0 160 160">
            <circle cx="80" cy="80" r="70" fill="none" stroke="var(--todo-soft)" strokeWidth="10" />
            <motion.circle cx="80" cy="80" r="70" fill="none" stroke="var(--ink)" strokeWidth="10" strokeLinecap="round"
              strokeDasharray={circumference}
              initial={{ strokeDashoffset: circumference }}
              animate={{ strokeDashoffset: circumference * (1 - snapshot.overall_percent / 100) }}
              transition={{ duration: 1.6, ease }} />
          </svg>
          <div className="ring-num">
            <strong><CountUp value={snapshot.overall_percent} />%</strong>
            <span>complete</span>
          </div>
        </div>
        <div>
          <div className="stat-row">
            <div className="stat"><b><CountUp value={snapshot.tasks_done} /><span style={{ fontSize: 22, color: 'var(--muted)' }}> / {snapshot.tasks_total}</span></b><span>tasks done</span></div>
            <div className="stat"><b><CountUp value={phasesDone} /><span style={{ fontSize: 22, color: 'var(--muted)' }}> / {snapshot.phases.length}</span></b><span>phases done</span></div>
            <div className="stat"><b><CountUp value={tracker.metrics.filter((m) => m.value != null).length} /><span style={{ fontSize: 22, color: 'var(--muted)' }}> / {tracker.metrics.length}</span></b><span>metrics measured</span></div>
          </div>
          <div className="phase-strip" aria-hidden="true">
            {snapshot.phases.map((p) => (
              <div key={p.id} title={`${p.id} · ${p.percent}%`}>
                <motion.i initial={{ width: 0 }} animate={{ width: `${Math.max(p.percent, p.status === 'active' ? 6 : 0)}%` }} transition={{ duration: 1.2, ease }} style={{ background: STATUS_COLOR[p.status] }} />
              </div>
            ))}
          </div>
          <div className="phase-strip-labels"><span>Foundations</span><span>Measurement</span></div>
        </div>
      </Reveal>
    </section>
  )
}

const MECHANISM = [
  [1, 'Learn the baseline', 'Fingerprint each template: fields, types, value patterns, null rates, ordering.'],
  [2, 'Check for drift', 'Fingerprint every extraction and score its distance from the baseline.'],
  [3, 'Quarantine', 'Past the threshold, the document is held. Downstream never sees it.'],
  [4, 'Propose a remap', 'An LLM drafts a one-off field patch; a human approves before release.'],
]

function Mechanism({ tracker, summaries }) {
  return (
    <section className="section wrap">
      <Reveal className="section-head">
        <div className="eyebrow">The mechanism</div>
        <h2 className="h2">Four steps, <em>nothing more.</em></h2>
      </Reveal>
      <div className="mech">
        {MECHANISM.map(([step, title, body], i) => {
          const phase = tracker.phases.find((p) => p.mechanism_step === step)
          const s = phase ? summaries[phase.id] : { status: 'todo', percent: 0 }
          return (
            <Reveal key={step} delay={i * 0.08} className={`mech-card ${s.status}`}>
              <div className="mech-num">{String(step).padStart(2, '0')}</div>
              <h3>{title}</h3>
              <p>{body}</p>
              <Bar percent={s.percent} color={STATUS_COLOR[s.status]} />
              <div style={{ marginTop: 14 }}><StatusChip status={s.status} /></div>
            </Reveal>
          )
        })}
      </div>
    </section>
  )
}

function Phases({ tracker, summaries, active, fresh, now }) {
  const [open, setOpen] = useState(() => new Set([active]))
  // Follow the build: when a new phase becomes active, open it.
  useEffect(() => { if (active) setOpen((s) => new Set(s).add(active)) }, [active])
  const toggle = (id) => setOpen((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })

  return (
    <section id="phases" className="section wrap" style={{ paddingTop: 24 }}>
      <Reveal className="section-head">
        <div className="eyebrow">The plan</div>
        <h2 className="h2">Eight phases, <em>one at a time.</em></h2>
        <p className="sub">The MVP scope, broken into tasks. The active phase opens on its own as work moves.</p>
      </Reveal>
      <div className="phases">
        {tracker.phases.map((phase, i) => {
          const s = summaries[phase.id]
          const isOpen = open.has(phase.id)
          return (
            <Reveal key={phase.id} delay={i * 0.04} className={`phase ${isOpen ? 'open' : ''}`}>
              <button className="phase-head" onClick={() => toggle(phase.id)} aria-expanded={isOpen}>
                <span className="phase-id">{phase.id.slice(1).padStart(2, '0')}</span>
                <span>
                  <div className="phase-title">{phase.title}</div>
                  <div className="phase-sum">{phase.summary}</div>
                </span>
                <span className="phase-progress">
                  <Bar percent={s.percent} color={STATUS_COLOR[s.status]} />
                  <div className="phase-count">{s.done} of {s.total}</div>
                </span>
                <StatusChip status={s.status} />
                <span className="chev"><Icon name="arrow" size={18} /></span>
              </button>
              <AnimatePresence initial={false}>
                {isOpen && (
                  <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.55, ease }}>
                    <ul className="tasks">
                      {phase.tasks.map((task) => (
                        <motion.li key={task.id} layout className={`task ${task.status} ${fresh.has(task.id) ? 'fresh' : ''}`}>
                          <span className="task-box">
                            <AnimatePresence>
                              {(task.status === 'done' || task.status === 'blocked') && (
                                <motion.span key={task.status} initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0 }} transition={{ type: 'spring', stiffness: 500, damping: 22 }} style={{ display: 'grid' }}>
                                  <Icon name={task.status === 'done' ? 'check' : 'block'} />
                                </motion.span>
                              )}
                            </AnimatePresence>
                          </span>
                          <span>
                            <div className="task-title">{task.title}</div>
                            {task.note && <div className="task-note">{task.note}</div>}
                          </span>
                          {task.updated_at && <span className="task-meta">{ago(task.updated_at, now)}</span>}
                        </motion.li>
                      ))}
                    </ul>
                  </motion.div>
                )}
              </AnimatePresence>
            </Reveal>
          )
        })}
      </div>
    </section>
  )
}

function formatValue(m) {
  if (m.unit === 'ms') return [m.value.toFixed(m.value < 10 ? 1 : 0), 'ms']
  if (m.unit === '%') return [m.value.toFixed(1), '%']
  return [String(m.value), '']
}

function Metric({ metric, fresh }) {
  const has = metric.value != null
  const scale = metric.unit === '%' ? 100 : Math.max((metric.target ?? 0) * 2, metric.value ?? 0, 1)
  const met = has && metric.target != null && (metric.higher_is_better ? metric.value >= metric.target : metric.value <= metric.target)
  const [num, unit] = has ? formatValue(metric) : []
  const targetLabel = metric.target != null ? `goal ${metric.higher_is_better ? '≥' : '≤'} ${metric.target}${metric.unit === 'count' ? '' : metric.unit}` : 'baseline'

  return (
    <div className={`metric ${metric.core ? 'core-m' : ''} ${fresh ? 'fresh' : ''}`}>
      <div className="metric-label">{metric.label}{metric.core && <span className="core-tag">Core</span>}</div>
      <div className="metric-desc">{metric.description}</div>
      <AnimatePresence mode="wait">
        {has ? (
          <motion.div key="v" className="metric-value" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease }}>
            <CountUp value={Number(num)} decimals={num.includes('.') ? 1 : 0} /><small>{unit}</small>
          </motion.div>
        ) : (
          <motion.div key="p" className="metric-pending" exit={{ opacity: 0 }}>Not yet measured</motion.div>
        )}
      </AnimatePresence>
      <div className={`meter ${has ? '' : 'pending'}`}>
        {has && <motion.i initial={{ width: 0 }} animate={{ width: `${Math.min(100, (metric.value / scale) * 100)}%` }} transition={{ duration: 1.2, ease }} />}
        {metric.target != null && <b style={{ left: `${Math.min(100, (metric.target / scale) * 100)}%` }} title={targetLabel} />}
      </div>
      <div className="metric-foot">
        <span>{targetLabel}</span>
        {has && metric.target != null && <span className={met ? 'met' : 'miss'}>{met ? 'Goal met' : 'Below goal'}</span>}
      </div>
    </div>
  )
}

function Metrics({ metrics, fresh }) {
  const core = metrics.filter((m) => m.core)
  const rest = metrics.filter((m) => !m.core)
  return (
    <section id="metrics" className="block">
      <div className="wrap">
        <Reveal className="section-head">
          <div className="eyebrow">Technical effect</div>
          <h2 className="h2">The numbers <em>behind the claim.</em></h2>
          <p className="sub">
            The core argument: how many silent errors are high-confidence, and how many of those this
            system stops. Measured in phase 8 against a corpus with injected drift.
          </p>
        </Reveal>
        <div className="core">
          {core.map((m, i) => <Reveal key={m.id} delay={i * 0.08}><Metric metric={m} fresh={fresh.has(m.id)} /></Reveal>)}
        </div>
        <div className="metrics">
          {rest.map((m, i) => <Reveal key={m.id} delay={i * 0.05}><Metric metric={m} fresh={fresh.has(m.id)} /></Reveal>)}
        </div>
      </div>
    </section>
  )
}

function Guardrails({ rails }) {
  const label = { held: 'Held', at_risk: 'At risk', violated: 'Violated' }
  return (
    <section id="guardrails" className="section wrap">
      <Reveal className="section-head">
        <div className="eyebrow">Novelty guardrails</div>
        <h2 className="h2">What we're <em>not</em> building.</h2>
        <p className="sub">Each of these is claimed by prior art. Crossing one weakens the patent, so every change is checked against them.</p>
      </Reveal>
      <div className="rails">
        {rails.map((r, i) => (
          <Reveal key={r.id} delay={i * 0.07} className={`rail ${r.status}`}>
            <div className="rail-icon"><Icon name={r.status === 'held' ? 'shield' : 'alert'} size={20} /></div>
            <h3>{r.rule}</h3>
            <p>{r.why}</p>
            {r.note && <p style={{ color: 'var(--blocked)' }}>{r.note}</p>}
            <span className={`chip ${r.status}`}><Icon name={r.status === 'held' ? 'check' : 'alert'} />{label[r.status]}</span>
          </Reveal>
        ))}
      </div>
    </section>
  )
}

const LOG_ICON = { start: 'dot', done: 'check', note: 'note', decision: 'spark', blocker: 'alert', test: 'flask', metric: 'chart' }

function Activity({ tracker, now }) {
  const entries = [...tracker.log].reverse().slice(0, 60)
  const phaseTitle = Object.fromEntries(tracker.phases.map((p) => [p.id, p.title]))
  const open = tracker.questions.filter((q) => q.status === 'open')
  return (
    <section id="activity" className="section wrap" style={{ paddingTop: 24 }}>
      <Reveal className="section-head">
        <div className="eyebrow">Activity</div>
        <h2 className="h2">Every change, <em>as it lands.</em></h2>
      </Reveal>
      <div className="split">
        <Reveal className="panel">
          <div className="panel-head"><h3>Build log</h3><span>{tracker.log.length} entries</span></div>
          <ul className="feed">
            <AnimatePresence initial={false}>
              {entries.map((e) => (
                <motion.li key={`${e.ts}-${e.message}`} className="entry" layout
                  initial={{ opacity: 0, height: 0, y: -10 }} animate={{ opacity: 1, height: 'auto', y: 0 }} exit={{ opacity: 0 }}
                  transition={{ duration: 0.5, ease }}>
                  <span className={`entry-icon ${e.kind}`}><Icon name={LOG_ICON[e.kind]} /></span>
                  <span>
                    <div className="entry-msg">{e.message}</div>
                    {e.phase && <div className="entry-phase">{phaseTitle[e.phase] ?? e.phase}</div>}
                  </span>
                  <span className="entry-time">{ago(e.ts, now)}</span>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </Reveal>
        <Reveal className="panel" delay={0.1}>
          <div className="panel-head"><h3>Decisions for you</h3><span>{open.length} open</span></div>
          <ul className="qs">
            {[...open, ...tracker.questions.filter((q) => q.status === 'answered')].map((q) => (
              <motion.li key={q.id} layout className={`q ${q.status}`} transition={{ duration: 0.5, ease }}>
                <span className={`chip ${q.status === 'open' ? 'active' : 'done'}`}>
                  <Icon name={q.status === 'open' ? 'q' : 'check'} />{q.status === 'open' ? 'Needs an answer' : 'Decided'}
                </span>
                <div className="q-text">{q.text}</div>
                {q.answer && <div className="q-answer">{q.answer}</div>}
              </motion.li>
            ))}
          </ul>
        </Reveal>
      </div>
    </section>
  )
}

function Toasts({ changes, dismiss }) {
  return (
    <div className="toasts" aria-live="polite">
      <AnimatePresence>
        {changes.map((c) => <Toast key={c.id} change={c} dismiss={dismiss} />)}
      </AnimatePresence>
    </div>
  )
}

function Toast({ change, dismiss }) {
  useEffect(() => {
    const id = setTimeout(() => dismiss(change.id), 4800)
    return () => clearTimeout(id)
  }, [change.id, dismiss])
  const icon = { done: 'check', active: 'dot', blocked: 'block', metric: 'chart', focus: 'spark', decision: 'spark', todo: 'clock' }[change.kind]
  return (
    <motion.button className="toast" layout="position" onClick={() => dismiss(change.id)}
      initial={{ opacity: 0, y: 24, scale: 0.9, filter: 'blur(6px)' }}
      animate={{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)' }}
      exit={{ opacity: 0, y: 12, scale: 0.95, filter: 'blur(4px)' }}
      transition={{ type: 'spring', stiffness: 420, damping: 32 }}>
      <span className={`toast-icon ${change.kind}`}><Icon name={icon} /></span>
      <span>{change.text}</span>
    </motion.button>
  )
}
