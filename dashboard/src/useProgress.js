import { useCallback, useEffect, useRef, useState } from 'react'

const STREAM_URL = '/api/progress/stream'

/**
 * Subscribes to the backend's SSE stream and keeps the latest snapshot.
 * Also diffs consecutive snapshots so the UI can announce what changed.
 */
export function useProgress() {
  const [snapshot, setSnapshot] = useState(null)
  const [connection, setConnection] = useState('connecting') // connecting | live | offline
  const [trackerError, setTrackerError] = useState(null)
  const [changes, setChanges] = useState([]) // [{ id, kind, text }]
  const [fresh, setFresh] = useState(() => new Set()) // task/metric ids that just changed
  const previous = useRef(null)

  useEffect(() => {
    const source = new EventSource(STREAM_URL)
    let freshTimer

    source.onopen = () => setConnection('live')
    source.onerror = () => setConnection(source.readyState === EventSource.CLOSED ? 'offline' : 'connecting')

    source.addEventListener('snapshot', (event) => {
      const next = JSON.parse(event.data)
      const diff = previous.current ? diffSnapshots(previous.current, next) : []
      previous.current = next
      setSnapshot(next)
      setTrackerError(null)
      setConnection('live')
      if (diff.length) {
        setChanges((list) => [...list, ...diff].slice(-4))
        setFresh(new Set(diff.map((d) => d.target)))
        clearTimeout(freshTimer)
        freshTimer = setTimeout(() => setFresh(new Set()), 2600)
      }
    })

    source.addEventListener('tracker_error', (event) => {
      setTrackerError(JSON.parse(event.data).message)
    })

    return () => {
      clearTimeout(freshTimer)
      source.close()
    }
  }, [])

  const dismiss = useCallback((id) => setChanges((list) => list.filter((c) => c.id !== id)), [])

  return { snapshot, connection, trackerError, changes, dismiss, fresh }
}

let changeSeq = 0

function diffSnapshots(prev, next) {
  const out = []
  const push = (kind, text, target) => out.push({ id: ++changeSeq, kind, text, target })

  const prevTasks = new Map(prev.tracker.phases.flatMap((p) => p.tasks.map((t) => [t.id, t])))
  for (const phase of next.tracker.phases) {
    for (const task of phase.tasks) {
      const before = prevTasks.get(task.id)
      if (before && before.status !== task.status) {
        const verb = { done: 'Finished', active: 'Started', blocked: 'Blocked', todo: 'Reopened' }[task.status]
        push(task.status, `${verb}: ${task.title}`, task.id)
      }
    }
  }

  const prevMetrics = new Map(prev.tracker.metrics.map((m) => [m.id, m]))
  for (const metric of next.tracker.metrics) {
    const before = prevMetrics.get(metric.id)
    if (before && before.value !== metric.value && metric.value != null) {
      push('metric', `${metric.label} measured`, metric.id)
    }
  }

  if (prev.tracker.focus !== next.tracker.focus) push('focus', `Now: ${next.tracker.focus}`, 'focus')

  const prevAnswered = new Set(prev.tracker.questions.filter((q) => q.status === 'answered').map((q) => q.id))
  for (const q of next.tracker.questions) {
    if (q.status === 'answered' && !prevAnswered.has(q.id)) push('decision', `Decided: ${q.answer}`, q.id)
  }
  return out
}
