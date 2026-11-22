import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from './api.js'
import { ModeContext, useFetch, useReviewer, useRoute } from './hooks.js'
import Overview from './pages/Overview.jsx'
import Queue from './pages/Queue.jsx'
import Documents from './pages/Documents.jsx'
import DocumentView from './pages/DocumentView.jsx'
import Baselines from './pages/Baselines.jsx'
import Downstream from './pages/Downstream.jsx'
import Templates from './pages/Templates.jsx'
import TemplateView, { Check } from './pages/TemplateView.jsx'

// Product mode: your own templates. Admin mode: the synthetic test bench.
const PRODUCT_NAV = [
  { key: 'templates', label: 'Templates', count: (s) => s?.templates },
  { key: 'check', label: 'Check' },
  { key: 'review', label: 'Review', count: (s) => s?.documents.QUARANTINED, warn: true },
  { key: 'documents', label: 'Documents' },
  { key: 'delivered', label: 'Delivered', count: (s) => s?.downstream },
]
const ADMIN_NAV = [
  { key: 'overview', label: 'Overview' },
  { key: 'queue', label: 'Quarantine', count: (s) => s?.documents.QUARANTINED, warn: true },
  { key: 'documents', label: 'Documents' },
  { key: 'baselines', label: 'Baselines', count: (s) => s?.baselines },
  { key: 'downstream', label: 'Delivered', count: (s) => s?.downstream },
]

export default function App() {
  const route = useRoute()
  const admin = route[0] === 'admin'
  const [page = admin ? 'overview' : 'templates', arg] = admin ? route.slice(1) : route
  const stats = useFetch(`/stats?scope=${admin ? 'admin' : 'product'}`, { poll: 4000 })
  const [reviewer, setReviewer] = useReviewer()
  const ctx = { reviewer, refreshStats: stats.reload }
  const nav = admin ? ADMIN_NAV : PRODUCT_NAV
  const parent = { doc: admin ? 'queue' : 'review', t: 'templates' }[page]
  const active = parent ?? (nav.some((n) => n.key === page) ? page : nav[0].key)

  let body
  if (page === 'doc' && arg) body = <DocumentView id={arg} {...ctx} />
  else if (page === 'documents') body = <Documents arg={arg} />
  else if (admin) {
    if (page === 'queue') body = <Queue />
    else if (page === 'baselines') body = <Baselines arg={arg} />
    else if (page === 'downstream') body = <Downstream />
    else body = <Overview stats={stats.data} {...ctx} />
  } else if (page === 't' && arg) body = <TemplateView name={arg} {...ctx} />
  else if (page === 'check') body = <Check name={arg} {...ctx} />
  else if (page === 'review') body = <Queue />
  else if (page === 'delivered') body = <Downstream />
  else body = <Templates stats={stats.data} {...ctx} />

  useEffect(() => { window.scrollTo({ top: 0 }) }, [page, arg, admin])

  return (
    <ModeContext.Provider value={{ admin }}>
      <div className={`shell ${admin ? 'is-admin' : ''}`}>
        <Topbar nav={nav} admin={admin} active={active} stats={stats.data} reviewer={reviewer} setReviewer={setReviewer} />
        {stats.error && <p className="side-warn">Backend not reachable on :8000. Start it with ./scripts/dev.sh</p>}
        <main className="main">
          <div className="route" key={`${admin}/${page}/${arg ?? ''}`}>{body}</div>
        </main>
      </div>
    </ModeContext.Provider>
  )
}

/** Local Ollama or Groq's free API for remap suggestions. */
function ModelSwitch() {
  const llm = useFetch('/llm', { poll: 20000 })
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [ask, setAsk] = useState(null) // the option waiting for "are you sure?"
  const cur = llm.data?.provider
  const opts = llm.data?.options ?? [{ id: 'ollama', label: 'Local' }, { id: 'groq', label: 'Groq' }]
  const name = (id) => (id === 'ollama' ? 'the local model' : 'Groq')
  const pick = (id) => { if (id !== cur && !busy) { setError(null); setAsk(opts.find((o) => o.id === id) ?? { id }) } }
  const confirm = async () => {
    const id = ask.id
    setBusy(id)
    try {
      await api.post('/llm', { provider: id })
      window.location.reload() // start everything again with the new model
    } catch (e) { setError(e); setBusy(null); setAsk(null) }
  }
  useEffect(() => {
    if (!ask) return
    const esc = (e) => { if (e.key === 'Escape' && !busy) setAsk(null) }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [ask, busy])
  return (
    <div className="model-switch">
      <span className="ms-label">Model</span>
      <div className="seg" role="radiogroup" aria-label="Remap model">
        {opts.map((o) => (
          <button key={o.id} type="button" role="radio" aria-checked={cur === o.id}
                  className={`${cur === o.id ? 'on' : ''} ${busy === o.id ? 'busy' : ''}`}
                  title={`${o.label}${o.model ? ` · ${o.model}` : ''}${o.ready === false ? ' · needs GROQ_API_KEY in .env' : ''}`}
                  onClick={() => pick(o.id)}>
            {cur === o.id && <span className={`ms-dot ${llm.data?.reachable ? 'good' : 'bad'}`} aria-hidden />}
            {o.id === 'ollama' ? 'Local' : 'Groq'}
          </button>
        ))}
      </div>
      {ask && createPortal(
        <div className="dlg-back" onClick={(e) => { if (e.target === e.currentTarget && !busy) setAsk(null) }}>
          <div className="dlg" role="alertdialog" aria-modal="true" aria-labelledby="dlg-title">
            <h2 id="dlg-title">Switch to {ask.id === 'ollama' ? 'Local' : 'Groq'}?</h2>
            <p>Fixes now come from {name(ask.id)}{ask.model ? <> ({ask.model})</> : null}.</p>
            <p>Any fix being prepared is dropped and started again with the new model, then the page reloads. Fixes already waiting for your review stay as they are.</p>
            <div className="dlg-actions">
              <button type="button" className="btn ghost" disabled={!!busy} onClick={() => setAsk(null)}>Cancel</button>
              <button type="button" className={`btn primary ${busy ? 'busy' : ''}`} disabled={!!busy} autoFocus onClick={confirm}>Yes, switch</button>
            </div>
          </div>
        </div>, document.body)}
      {error && (
        <div className="ms-pop" role="alert">
          {error.message}
          <button type="button" aria-label="Dismiss" onClick={() => setError(null)}>×</button>
        </div>
      )}
    </div>
  )
}

const initials = (n) => n.trim().split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join('')

/** Who is reviewing: an avatar chip; click to change the name stamped on every decision. */
function ReviewerChip({ name, setName }) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState(name)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return
    const away = (e) => { if (!box.current?.contains(e.target)) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', away)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', esc) }
  }, [open])
  const save = (e) => { e.preventDefault(); setName(draft.trim()); setOpen(false) }
  return (
    <div className="who" ref={box}>
      <button type="button" className={`who-chip ${name ? '' : 'empty'}`} aria-expanded={open}
              aria-label={name ? `Reviewing as ${name}; change` : 'Add your reviewer name'}
              onClick={() => { setDraft(name); setOpen((o) => !o) }}>
        <span className="who-av" aria-hidden>{name ? initials(name) : '+'}</span>
        <span className="who-name">{name || 'Add your name'}</span>
      </button>
      {open && (
        <form className="who-pop" onSubmit={save}>
          <label>Reviewing as
            <input autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Your name" maxLength={60} />
          </label>
          <p className="muted small">Stamped on every approval, edit and release in the audit trail.</p>
          <div className="who-actions">
            <button type="button" className="btn ghost" onClick={() => setOpen(false)}>Cancel</button>
            <button className="btn primary" disabled={!draft.trim()}>Save</button>
          </div>
        </form>
      )}
    </div>
  )
}

function AdminSwitch({ admin }) {
  return (
    <button type="button" role="switch" aria-checked={admin} className={`admin-switch ${admin ? 'on' : ''}`}
            title={admin ? 'Back to your templates' : 'Synthetic test bench'}
            onClick={() => { window.location.hash = admin ? '/templates' : '/admin' }}>
      <span className="as-track"><span className="as-knob" /></span>
      Admin
    </button>
  )
}

function Topbar({ nav, admin, active, stats, reviewer, setReviewer }) {
  const tabs = useRef(null)
  const [slider, setSlider] = useState(null)
  const [lifted, setLifted] = useState(false)

  // Slide the cream pill under the active tab.
  useLayoutEffect(() => {
    const place = () => {
      const el = tabs.current?.querySelector('a.on')
      if (el) setSlider({ x: el.offsetLeft, w: el.offsetWidth })
    }
    place()
    window.addEventListener('resize', place)
    return () => window.removeEventListener('resize', place)
  }, [active, admin, stats?.documents.QUARANTINED, stats?.baselines, stats?.downstream, stats?.templates])

  useEffect(() => {
    tabs.current?.querySelector('a.on')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [active])

  useEffect(() => {
    const on = () => setLifted(window.scrollY > 8)
    on()
    window.addEventListener('scroll', on, { passive: true })
    return () => window.removeEventListener('scroll', on)
  }, [])

  return (
    <header className={`topbar ${lifted ? 'lifted' : ''}`}>
      <div className="topbar-inner">
        <a className="brand" href={admin ? '#/admin' : '#/templates'}>
          <svg className="mark" viewBox="0 0 32 32" aria-hidden>
            <path className="br l" d="M11 6H7v20h4" />
            <path className="br r" d="M21 6h4v20h-4" />
            <rect className="core" x="12" y="10.5" width="8" height="11" rx="2" />
          </svg>
          <span>
            <b>Quarantine</b>
            <small>{admin ? 'Admin · test bench' : 'Template drift checks'}</small>
          </span>
        </a>
        <nav className="navtabs" ref={tabs}>
          {slider && <span className="slider" style={{ width: slider.w, transform: `translateX(${slider.x}px)` }} />}
          {nav.map((n) => {
            const c = n.count?.(stats)
            return (
              <a key={n.key} href={`#/${admin ? 'admin/' : ''}${n.key}`} className={active === n.key ? 'on' : ''}>
                <span>{n.label}</span>
                {c > 0 && <span className={`pill ${n.warn ? 'tone-warn' : ''}`}>{c}</span>}
              </a>
            )
          })}
        </nav>
        <div className="topbar-end">
        <ModelSwitch />
        <AdminSwitch admin={admin} />
        <ReviewerChip name={reviewer} setName={setReviewer} />
        </div>
      </div>
    </header>
  )
}
