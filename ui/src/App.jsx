import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useFetch, useReviewer, useRoute } from './hooks.js'
import Overview from './pages/Overview.jsx'
import Queue from './pages/Queue.jsx'
import Documents from './pages/Documents.jsx'
import DocumentView from './pages/DocumentView.jsx'
import Baselines from './pages/Baselines.jsx'
import Downstream from './pages/Downstream.jsx'

const NAV = [
  { key: 'overview', label: 'Overview' },
  { key: 'queue', label: 'Quarantine', count: (s) => s?.documents.QUARANTINED },
  { key: 'documents', label: 'Documents' },
  { key: 'baselines', label: 'Baselines', count: (s) => s?.baselines },
  { key: 'downstream', label: 'Delivered', count: (s) => s?.downstream },
]

export default function App() {
  const [page, arg] = useRoute()
  const stats = useFetch('/stats', { poll: 4000 })
  const [reviewer, setReviewer] = useReviewer()
  const active = page === 'doc' ? 'queue' : (NAV.some((n) => n.key === page) ? page : 'overview')
  const ctx = { reviewer, refreshStats: stats.reload }

  let body
  if (page === 'doc' && arg) body = <DocumentView id={arg} {...ctx} />
  else if (page === 'queue') body = <Queue />
  else if (page === 'documents') body = <Documents />
  else if (page === 'baselines') body = <Baselines {...ctx} />
  else if (page === 'downstream') body = <Downstream />
  else body = <Overview stats={stats.data} {...ctx} />

  useEffect(() => { window.scrollTo({ top: 0 }) }, [page, arg])

  return (
    <div className="shell">
      <Topbar active={active} stats={stats.data} reviewer={reviewer} setReviewer={setReviewer} />
      {stats.error && <p className="side-warn">Backend not reachable on :8000. Start it with ./scripts/dev.sh</p>}
      <main className="main">
        <div className="route" key={`${page}/${arg ?? ''}`}>{body}</div>
      </main>
    </div>
  )
}

function Topbar({ active, stats, reviewer, setReviewer }) {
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
  }, [active, stats?.documents.QUARANTINED, stats?.baselines, stats?.downstream])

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
        <a className="brand" href="#/">
          <svg className="mark" viewBox="0 0 32 32" aria-hidden>
            <path className="br l" d="M11 6H7v20h4" />
            <path className="br r" d="M21 6h4v20h-4" />
            <rect className="core" x="12" y="10.5" width="8" height="11" rx="2" />
          </svg>
          <span>
            <b>Quarantine</b>
            <small>Extraction review</small>
          </span>
        </a>
        <nav className="navtabs" ref={tabs}>
          {slider && <span className="slider" style={{ width: slider.w, transform: `translateX(${slider.x}px)` }} />}
          {NAV.map((n) => {
            const c = n.count?.(stats)
            return (
              <a key={n.key} href={`#/${n.key}`} className={active === n.key ? 'on' : ''}>
                <span>{n.label}</span>
                {c > 0 && <span className={`pill ${n.key === 'queue' ? 'tone-warn' : ''}`}>{c}</span>}
              </a>
            )
          })}
        </nav>
        <label className={`reviewer ${reviewer ? '' : 'empty-name'}`}>
          <span>Reviewer</span>
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Reviewer name" aria-label="Reviewer name" />
        </label>
      </div>
    </header>
  )
}
