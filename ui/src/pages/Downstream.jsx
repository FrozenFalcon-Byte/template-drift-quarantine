import { useFetch, useMode } from '../hooks.js'
import { Empty, ErrorNote, ago, pretty } from '../ui.jsx'

const VIA = { pass: 'Passed check', release: 'Released after remap', batch_release: 'Released from batch' }

export default function Downstream() {
  const { scope, href } = useMode()
  const { data, error } = useFetch(`/downstream?limit=200&scope=${scope}`, { poll: 5000 })
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <p className="eyebrow">Downstream store</p>
          <h1>Safely <em>delivered</em></h1>
          <p className="muted">Records written to the downstream store. A held document can only get here through a reviewer's decision.</p>
        </div>
      </header>
      <ErrorNote error={error} />
      {data && !data.length && <Empty title="Nothing delivered yet" />}
      {data?.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Document</th><th>Route</th><th>Values</th><th>When</th></tr></thead>
            <tbody>
              {data.map((r) => (
                <tr key={r.document_id}>
                  <td><a href={href(`doc/${r.document_id}`)}><b>{pretty(r.doc_type)}</b></a>
                    <div className="mono muted small">{r.document_id.slice(0, 10)}</div></td>
                  <td className="small">{VIA[r.via] ?? r.via}</td>
                  <td className="kv small">
                    {Object.entries(r.values).map(([k, v]) => (
                      <span key={k}><span className="muted">{pretty(k)}</span> <span className="mono">{v ?? '—'}</span></span>
                    ))}
                  </td>
                  <td className="small muted">{ago(r.delivered_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
