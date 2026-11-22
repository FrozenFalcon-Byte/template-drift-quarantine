import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { api } from './api.js'

/** Hash routes: #/templates, #/doc/<id>, #/admin/queue, … */
export function useRoute() {
  const read = () => (window.location.hash.replace(/^#\/?/, '') || 'templates').split('/')
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const on = () => setRoute(read())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return route
}

export const go = (path) => { window.location.hash = `/${path}` }

/** GET a path, optionally re-polling; `reload` refetches now. */
export function useFetch(path, { poll } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const alive = useRef(true)
  const load = useCallback(async () => {
    if (!path) return
    try {
      const data = await api.get(path)
      if (alive.current) setState({ data, error: null, loading: false })
    } catch (error) {
      if (alive.current) setState((s) => ({ ...s, error, loading: false }))
    }
  }, [path])
  useEffect(() => {
    alive.current = true
    setState({ data: null, error: null, loading: true })
    load()
    const t = poll ? setInterval(load, poll) : null
    return () => { alive.current = false; if (t) clearInterval(t) }
  }, [load, poll])
  return { ...state, reload: load }
}

const DEFAULT_REVIEWER = 'Ajinkya Chavan'

/** Reviewer name, remembered in this browser; the default until someone changes it. */
export function useReviewer() {
  const [name, setName] = useState(() => {
    try { return localStorage.getItem('tdq.reviewer') ?? DEFAULT_REVIEWER } catch { return DEFAULT_REVIEWER }
  })
  const save = (v) => {
    setName(v)
    try { localStorage.setItem('tdq.reviewer', v) } catch { /* storage unavailable */ }
  }
  return [name, save]
}

/**
 * Product mode (your own templates) or admin mode (the synthetic test bench).
 * `path('doc/x')` -> 'admin/doc/x' in admin mode; `href` adds the '#/'; `scope`
 * filters API lists so the two never mix.
 */
export const ModeContext = createContext({ admin: false })

export function useMode() {
  const { admin } = useContext(ModeContext)
  const path = (p) => `${admin ? 'admin/' : ''}${p}`
  return { admin, scope: admin ? 'admin' : 'product', path, href: (p) => `#/${path(p)}` }
}
