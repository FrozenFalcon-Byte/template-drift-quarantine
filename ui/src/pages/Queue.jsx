import { useFetch, useMode } from '../hooks.js'
import { DocTable } from './Documents.jsx'
import { Empty, ErrorNote } from '../ui.jsx'

export default function Queue() {
  const { admin, scope } = useMode()
  const { data, error } = useFetch(`/documents?state=QUARANTINED&limit=200&scope=${scope}`, { poll: 4000 })
  const docs = data ?? []
  const drift = docs.filter((d) => d.hold_reason !== 'batch')
  const batch = docs.filter((d) => d.hold_reason === 'batch')

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <p className="eyebrow">Held for review</p>
          <h1>Quarantine <em>queue</em></h1>
          <p className="muted">Nothing here has been delivered. Each document needs a remap decision or an explicit release.</p>
        </div>
      </header>
      <ErrorNote error={error} />
      {data && !docs.length && <Empty title="Queue is empty">Every document so far matched its template.{!admin && ' Held documents show up here.'}</Empty>}
      {drift.length > 0 && (
        <section className="block">
          <h2 className="block-title">Layout drift <span className="pill tone-warn">{drift.length}</span></h2>
          <DocTable docs={drift} />
        </section>
      )}
      {batch.length > 0 && (
        <section className="block">
          <h2 className="block-title">Held with their batch <span className="pill">{batch.length}</span></h2>
          <p className="muted small">These passed on their own but arrived with a drifted document.</p>
          <DocTable docs={batch} />
        </section>
      )}
    </div>
  )
}
