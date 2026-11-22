import { useEffect, useRef, useState } from 'react'
import { useInView, useSteps } from '../lib/motion.js'

// Sticky figure beside steps of text. The figure is a function of the active step,
// so scrolling back up replays every state in reverse for free. `seen` turns true
// the first time the block is on screen, for entrance animations.
export default function Scrolly({ name, steps, children }) {
  const ref = useRef(null)
  const active = useSteps(ref)
  const inView = useInView(ref, '0px 0px -30% 0px')
  const [seen, setSeen] = useState(false)
  useEffect(() => { if (inView) setSeen(true) }, [inView])
  return (
    <div className={`scrolly sc-${name}`} ref={ref}>
      <div className="scrolly-fig"><div className="scrolly-fig-in">{children(active, seen)}</div></div>
      <div className="scrolly-steps">
        {steps.map(([title, body], i) => (
          <div className={`step${i === active ? ' on' : ''}`} key={title}>
            <span className="step-n mono">{String.fromCharCode(97 + i)}</span>
            <h3>{title}</h3>
            <p>{body}</p>
          </div>
        ))}
      </div>
    </div>
  )
}
