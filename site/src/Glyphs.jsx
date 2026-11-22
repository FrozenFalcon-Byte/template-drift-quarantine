import { Fragment } from 'react'
// One stroke language for every icon on the page. <G name="lock" /> draws one.
const PATHS = {
  doc: <><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v4h4M9 11h6M9 14.5h6M9 18h4" /></>,
  docs: <><path d="M8 3h8l3 3v12H8z" /><path d="M5 6v15h11" /><path d="M11 9h5M11 12h5M11 15h3" /></>,
  print: <><path d="M6.5 8.5a6.5 6.5 0 0 1 11 0" /><path d="M5 13c0-1 .2-2 .6-2.8M19 13a7 7 0 0 0-.4-2.4" /><path d="M8.5 19.5c.9-1.6 1.5-3.6 1.5-6a2 2 0 0 1 4 0c0 2.8-.6 5.2-1.7 7.2" /><path d="M16 18.5c.6-1.6 1-3.3 1-5.3a5 5 0 0 0-10 0c0 1.6-.3 3-1 4.3" /></>,
  gauge: <><path d="M4 16a8 8 0 1 1 16 0" /><path d="M12 16l4-5" /><circle cx="12" cy="16" r="1.4" /><path d="M6.5 11.5l1 .7M12 8v1.2" /></>,
  gate: <><path d="M9 5H5v14h4M15 5h4v14h-4" /><rect x="9.5" y="9" width="5" height="6" rx="1.2" /></>,
  lock: <><rect x="5" y="10.5" width="14" height="10" rx="2" /><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" /><path d="M12 14.5v2.5" /></>,
  link: <><circle cx="5.5" cy="7" r="2" /><circle cx="18.5" cy="17" r="2" /><path d="M7.5 7h3a3 3 0 0 1 3 3v4a3 3 0 0 0 3 3" /></>,
  check: <><circle cx="12" cy="12" r="9" /><path d="M8 12.3l2.7 2.7L16.2 9.5" /></>,
  x: <><circle cx="12" cy="12" r="9" /><path d="M9 9l6 6M15 9l-6 6" /></>,
  warn: <><path d="M12 4l9 16H3z" /><path d="M12 10v4.5M12 17.4v.1" /></>,
  user: <><circle cx="12" cy="8.5" r="3.5" /><path d="M5 20a7 7 0 0 1 14 0" /></>,
  spark: <><path d="M12 3l1.8 5.4L19 10l-5.2 1.7L12 17l-1.8-5.3L5 10l5.2-1.6z" /><path d="M18.5 16.5l.7 2 2 .7-2 .6-.7 2-.6-2-2-.6 2-.7z" /></>,
  db: <><ellipse cx="12" cy="6" rx="7" ry="2.6" /><path d="M5 6v12c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6V6M5 12c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6" /></>,
  loop: <><path d="M5 12a7 7 0 0 1 12-4.9L19 9" /><path d="M19 4.5V9h-4.5" /><path d="M19 12a7 7 0 0 1-12 4.9L5 15" /><path d="M5 19.5V15h4.5" /></>,
  code: <path d="M8.5 7L3.5 12l5 5M15.5 7l5 5-5 5M13.5 4.5l-3 15" />,
  flask: <><path d="M9.5 3h5M10.5 3v6L5 19a1.4 1.4 0 0 0 1.2 2h11.6a1.4 1.4 0 0 0 1.2-2L13.5 9V3" /><path d="M7.5 15h9" /></>,
  layers: <><path d="M12 3l9 5-9 5-9-5z" /><path d="M3 12.5l9 5 9-5M3 16.5l9 5 9-5" /></>,
  bolt: <path d="M13 3L5 13.5h6L10 21l8-10.5h-6z" />,
  eye: <><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" /><circle cx="12" cy="12" r="3" /></>,
  box: <><path d="M3.5 8L12 3.5 20.5 8v8L12 20.5 3.5 16z" /><path d="M3.5 8L12 12.5 20.5 8M12 12.5v8" /></>,
  tag: <><path d="M3.5 12.5V4h8.5l8.5 8.5-8.5 8.5z" /><circle cx="8" cy="8.5" r="1.4" /></>,
  shuffle: <><path d="M3 7h4l10 10h4M3 17h4l3-3M14 10l3-3h4" /><path d="M18.5 4.5L21 7l-2.5 2.5M18.5 14.5L21 17l-2.5 2.5" /></>,
  plus: <><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M12 8.5v7M8.5 12h7" /></>,
  move: <><rect x="3.5" y="4" width="7" height="7" rx="1.5" /><rect x="13.5" y="13" width="7" height="7" rx="1.5" strokeDasharray="2 2" /><path d="M8 14v2.5a2 2 0 0 0 2 2h1.5M10 16.5l1.5 2-1.5 2" /></>,
  font: <path d="M4 19l5-14h1l5 14M6 14h8M16.5 12.5h4M18.5 10.5v8" />,
  recycle: <><path d="M4 7h11a3 3 0 0 1 0 6H8" /><path d="M11 10l-3 3 3 3" /><path d="M20 17H9" /><path d="M17 14l3 3-3 3" /></>,
  section: <><rect x="3.5" y="4" width="17" height="16" rx="2" /><path d="M3.5 9h17M7 13h6M7 16h4" /></>,
  wand: <><path d="M4 20L15 9M13 7l2-2 4 4-2 2z" /><path d="M19 3v2M18 4h2M8 4v2M7 5h2M19.5 13.5v2M18.5 14.5h2" /></>,
  arrow: <path d="M4 12h15M14 7l5 5-5 5" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2.5v2M12 19.5v2M4.6 4.6L6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4" /></>,
  moon: <path d="M19.5 14.5A7.5 7.5 0 0 1 9.5 4.5a7.5 7.5 0 1 0 10 10z" />,
}

export function G({ name, className = 'i' }) {
  return (
    <svg className={className} viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor"
      strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">{PATHS[name]}</svg>
  )
}

export function Mark({ className = 'mark' }) {
  return (
    <svg className={className} viewBox="0 0 32 32" aria-hidden="true">
      <path className="br l" d="M11 6H7v20h4" /><path className="br r" d="M21 6h4v20h-4" />
      <rect className="core" x="12" y="10.5" width="8" height="11" rx="2" />
    </svg>
  )
}

// headline whose words rise into place when it scrolls in (see App's reveal setup)
export function Split({ children, as: Tag = 'h2', className }) {
  const words = String(children).split(' ')
  return (
    <Tag className={`split ${className ?? ''}`} aria-label={children}>
      {words.map((w, i) => (
        // the space sits outside the inline-block, or the browser trims it
        <Fragment key={i}><span className="w" aria-hidden="true"><span>{w}</span></span>{i < words.length - 1 ? ' ' : ''}</Fragment>
      ))}
    </Tag>
  )
}

export function Chapter({ id, num, kicker, title, lede, children }) {
  return (
    <section className="ch" id={id}>
      <header className="ch-head">
        <span className="ch-num mono">{num}</span>
        {kicker && <p className="kicker"><G name={kicker[0]} />{kicker[1]}</p>}
        <Split>{title}</Split>
        {lede && <p className="ch-lede">{lede}</p>}
      </header>
      {children}
    </section>
  )
}

export function Count({ to, dec = 0 }) {
  return <b className="mono" data-count={to} data-dec={dec}>{(0).toFixed(dec)}</b>
}
