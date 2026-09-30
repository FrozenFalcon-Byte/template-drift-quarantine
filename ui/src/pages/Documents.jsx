import { useFetch, useRoute } from '../hooks.js'
import { Empty, ErrorNote, STATE, ScoreBar, StateBadge, ago, pretty } from '../ui.jsx'

const FILTERS = ['ALL', 'PASSED', 'QUARANTINED', 'RELEASED', 'REJECTED']

export default function Documents() {
  const [, arg] = useRoute()
  const filter = FILTERS.includes(arg) ? arg : 'ALL'
  const q = filter === 'ALL' ? '' : `&state=${filter}`
  const { data, error } = useFetch(`/documents?limit=200${q}`, { poll: 5000 })

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <p className="eyebrow">Everything we read</p>
          <h1>All <em>documents</em></h1>
          <p className="muted">Newest first.</p>
        </div>
      </header>
      <div className="tabs" role="tablist">
        {FILTERS.map((f) => (
          <a key={f} role="tab" aria-selected={f === filter} className={f === filter ? 'on' : ''}
             href={`#/documents${f === 'ALL' ? '' : `/${f}`}`}>
            {f === 'ALL' ? 'All' : STATE[f].label}
          </a>
        ))}
      </div>
      <ErrorNote error={error} />
      {data && !data.length && <Empty title="No documents">Send a test document from the overview.</Empty>}
      {data?.length > 0 && <DocTable docs={data} />}
    </div>
  )
}

export function DocTable({ docs }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr><th>Document</th><th>Status</th><th className="w-score">Drift vs threshold</th><th>Source</th><th>Received</th></tr>
        </thead>
        <tbody>
          {docs.map((d) => (
            <tr key={d.id} onClick={() => { window.location.hash = `/doc/${d.id}` }} className="click">
              <td>
                <a href={`#/doc/${d.id}`} onClick={(e) => e.stopPropagation()}><b>{pretty(d.doc_type)}</b></a>
                <div className="mono muted small">{d.id.slice(0, 10)}</div>
              </td>
              <td><StateBadge state={d.state} reason={d.hold_reason} /></td>
              <td className="w-score"><ScoreBar score={d.drift_score} threshold={d.threshold} compact />
                <span className="small muted mono">{d.drift_score.toFixed(3)}</span></td>
              <td className="small muted">{d.source_ref ?? '—'}</td>
              <td className="small muted">{ago(d.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
