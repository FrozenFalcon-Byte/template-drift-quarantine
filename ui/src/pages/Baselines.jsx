import { useFetch, useMode } from '../hooks.js'
import { Card, Empty, ErrorNote, ago, pretty } from '../ui.jsx'

const pct = (x) => `${Math.round(x * 100)}%`
const top = (freqs, n = 2) => Object.entries(freqs).sort((a, b) => b[1] - a[1]).slice(0, n)

export default function Baselines({ arg }) {
  const { scope, href } = useMode()
  const { data, error } = useFetch(`/baselines?scope=${scope}`)
  const list = (data ?? []).filter((b) => !arg || b.doc_type === arg)

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <p className="eyebrow">Learned habits</p>
          <h1>Template <em>baselines</em></h1>
          <p className="muted">What each template normally looks like, learned from its own extraction output. No layout geometry or pixels.</p>
        </div>
        {arg && <a className="btn ghost" href={href('baselines')}>Show all</a>}
      </header>
      <ErrorNote error={error} />
      {data && !data.length && <Empty title="No baselines yet">Learn one from the overview.</Empty>}
      {list.map((b) => <BaselineCard key={b.id} b={b} />)}
    </div>
  )
}

export function BaselineCard({ b, title }) {
  const fp = b.fingerprint
  return (
    <Card title={title ?? pretty(b.doc_type)} aside={<span className="muted small">{b.n_docs} documents · threshold {b.threshold.toFixed(3)} · {ago(b.created_at)}</span>}>
      <h3 className="sub">Learned value checks</h3>
      {fp.invariants.length ? (
        <ul className="invariants">
          {fp.invariants.map((inv, i) => (
            <li key={i}>
              <span className="mono">
                {inv.type === 'sum'
                  ? `${inv.fields.slice(0, -1).join(' + ')} = ${inv.fields.at(-1)}`
                  : `${inv.fields[0]} ≤ ${inv.fields[1]}`}
              </span>
              <span className="muted small">held in at least 99% of the {inv.support} normal documents that have these fields</span>
            </li>
          ))}
        </ul>
      ) : <p className="muted small">No relation held often enough to become a check.</p>}

      <h3 className="sub">Fields</h3>
      <div className="table-wrap">
        <table className="table">
          <thead><tr><th>Field</th><th>Printed as</th><th>Kind</th><th>Format</th><th>Section</th><th>Missing</th></tr></thead>
          <tbody>
            {Object.entries(fp.fields).map(([name, f]) => (
              <tr key={name}>
                <td><b>{pretty(name)}</b></td>
                <td>{top(f.labels).map(([l, p]) => <div key={l}>“{l}” <span className="muted small">{pct(p)}</span></div>)}</td>
                <td>{top(f.kinds, 1).map(([k]) => k)}</td>
                <td className="mono small">
                  {top(Object.keys(f.id_patterns ?? {}).length ? f.id_patterns : f.shapes, 2).map(([s]) => <div key={s}>{s}</div>)}
                </td>
                <td className="small">{f.section}</td>
                <td className="mono small">{pct(f.null_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}
