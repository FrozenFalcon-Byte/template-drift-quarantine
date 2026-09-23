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
  { key: 'documents', label: 'All documents' },
  { key: 'baselines', label: 'Baselines', count: (s) => s?.baselines },
  { key: 'downstream', label: 'Delivered', count: (s) => s?.downstream },
]

export default function App() {
  const [page, arg] = useRoute()
  const stats = useFetch('/stats', { poll: 4000 })
  const [reviewer, setReviewer] = useReviewer()
  const active = page === 'doc' ? 'queue' : page
  const ctx = { reviewer, refreshStats: stats.reload }

  let body
  if (page === 'doc' && arg) body = <DocumentView id={arg} {...ctx} />
  else if (page === 'queue') body = <Queue />
  else if (page === 'documents') body = <Documents />
  else if (page === 'baselines') body = <Baselines {...ctx} />
  else if (page === 'downstream') body = <Downstream />
  else body = <Overview stats={stats.data} {...ctx} />

  return (
    <div className="shell">
      <aside className="side">
        <a className="brand" href="#/">
          <span className="brand-mark" aria-hidden>⧉</span>
          <span>
            <b>Drift Quarantine</b>
            <small>Extraction review</small>
          </span>
        </a>
        <nav>
          {NAV.map((n) => {
            const c = n.count?.(stats.data)
            return (
              <a key={n.key} href={`#/${n.key}`} className={active === n.key ? 'on' : ''}>
                <span>{n.label}</span>
                {c > 0 && <span className={`pill ${n.key === 'queue' ? 'tone-warn' : ''}`}>{c}</span>}
              </a>
            )
          })}
        </nav>
        <label className="reviewer">
          <span>Reviewer</span>
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="your name" />
        </label>
        {stats.error && <p className="side-warn">Backend not reachable on :8000</p>}
      </aside>
      <main className="main">{body}</main>
    </div>
  )
}
