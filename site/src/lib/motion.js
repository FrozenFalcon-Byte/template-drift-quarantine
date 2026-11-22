import { useEffect, useRef, useState } from 'react'
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { MotionPathPlugin } from 'gsap/MotionPathPlugin'
import Lenis from 'lenis'

gsap.registerPlugin(ScrollTrigger, MotionPathPlugin)

export { gsap, ScrollTrigger }

export const reduce = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches

/* ───────── smooth scroll */
let lenis = null
export function startLenis() {
  if (reduce || lenis) return () => {}
  lenis = new Lenis({ lerp: 0.11, wheelMultiplier: 1 })
  lenis.on('scroll', ScrollTrigger.update)
  const tick = (t) => lenis.raf(t * 1000)
  gsap.ticker.add(tick)
  gsap.ticker.lagSmoothing(0)
  return () => { gsap.ticker.remove(tick); lenis.destroy(); lenis = null }
}
export function goTo(id) {
  const el = document.getElementById(id)
  if (!el) return
  const y = el.getBoundingClientRect().top + scrollY - 72
  if (lenis) lenis.scrollTo(y, { duration: 1.2 })
  else scrollTo({ top: y, behavior: reduce ? 'auto' : 'smooth' })
}
export const lockScroll = (on) => { if (lenis) on ? lenis.stop() : lenis.start() }

/* ───────── glyph scramble: text resolves out of noise, left to right */
const NOISE = '░▒▓<>/\\[]{}=+*#%01·:'
// `from` is read when the tween starts, so it can sit inside a looping timeline
export function scramble(el, to, duration = 0.7) {
  const st = { p: 0 }
  let from = '', len = 0
  return gsap.to(st, {
    p: 1, duration: reduce ? 0 : duration, ease: 'none',
    onStart() { from = el.textContent; len = Math.max(from.length, to.length) },
    onUpdate() {
      const settled = Math.floor(st.p * len)
      let out = ''
      for (let i = 0; i < len; i++) {
        if (i < settled) out += to[i] ?? ''
        else if (i < settled + 4) out += (to[i] ?? from[i]) === ' ' ? ' ' : NOISE[(Math.random() * NOISE.length) | 0]
        else out += from[i] ?? ''
      }
      el.textContent = out
    },
    onComplete() { el.textContent = to },
  })
}

/* ───────── hooks */
// true while the element is on screen; drives looping scenes so they idle off-screen
export function useInView(ref, margin = '0px') {
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => setSeen(e.isIntersecting), { rootMargin: margin })
    io.observe(el)
    return () => io.disconnect()
  }, [ref, margin])
  return seen
}

// index of the active step in a scrolly block
export function useSteps(ref) {
  const [active, setActive] = useState(0)
  useEffect(() => {
    const steps = [...ref.current.querySelectorAll('.step')]
    // the active step is the last one whose top has crossed the reading line,
    // so the gaps between steps keep the right state in both directions
    const pick = () => {
      const line = innerHeight * (innerWidth <= 900 ? 0.78 : 0.6)
      let i = 0
      steps.forEach((s, k) => { if (s.getBoundingClientRect().top < line) i = k })
      setActive(i)
    }
    const st = ScrollTrigger.create({ trigger: ref.current, start: 'top bottom', end: 'bottom top', onUpdate: pick, onRefresh: pick })
    pick()
    return () => st.kill()
  }, [ref])
  return active
}

// number that tweens to `value` whenever it changes
export function useTweenNumber(value, dec = 3, duration = 0.9) {
  const ref = useRef(null)
  const cur = useRef({ v: value })
  useEffect(() => {
    const t = gsap.to(cur.current, {
      v: value, duration: reduce ? 0 : duration, ease: 'power3.out',
      onUpdate: () => { if (ref.current) ref.current.textContent = cur.current.v.toFixed(dec) },
    })
    return () => t.kill()
  }, [value, dec, duration])
  return ref
}
