import { useLayoutEffect } from 'react'
import { onLocationChange } from '../routes'

// Only content that starts below the fold gets a one-shot entrance.
// Anchors, keyboard focus, printing and reduced motion always show it immediately.
export function useEntrance() {
  useLayoutEffect(() => {
    if (!('IntersectionObserver' in window)) return
    const motion = matchMedia('(prefers-reduced-motion: reduce)')
    if (motion.matches) return
    const pending = new Map<HTMLElement, IntersectionObserver>()
    const direct = () => document.getElementById(location.hash.slice(1).split('?')[0])
    const finish = (element: HTMLElement) => {
      pending.get(element)?.disconnect()
      pending.delete(element)
      delete element.dataset.enter
    }
    const clear = () => pending.forEach((_, element) => finish(element))
    const skipTarget = () => {
      const target = direct()
      if (target) finish(target)
    }
    const skipFocused = (e: FocusEvent) => {
      const section = (e.target as Element)?.closest<HTMLElement>('[data-enter]')
      if (section) finish(section)
    }
    const sections = document.querySelectorAll<HTMLElement>(
      'main > .section, #quickstart, .benchPanel, .benchFooter',
    )
    for (const element of sections) {
      // A tall viewport can already contain the section's top padding.
      // Observe the whole section, offset by that padding, so upward scrolling
      // can still reveal the lower half of a section skipped by a deep link.
      const inset = parseFloat(getComputedStyle(element).paddingTop)
      if (element === direct() || element.getBoundingClientRect().top + inset < innerHeight) continue
      const observer = new IntersectionObserver(
        ([item]) => {
          if (!item.isIntersecting || !pending.has(element)) return
          observer.disconnect()
          if (motion.matches || item.boundingClientRect.top < innerHeight * 0.22) {
            finish(element)
            return
          }
          element.dataset.enter = 'visible'
          element.addEventListener('animationend', function done(event) {
            if (event.target !== element) return
            element.removeEventListener('animationend', done)
            finish(element)
          })
        },
        { rootMargin: '0px 0px -' + Math.floor(inset) + 'px' },
      )
      element.dataset.enter = 'pending'
      pending.set(element, observer)
      observer.observe(element)
    }
    const unsubscribe = onLocationChange(skipTarget)
    document.addEventListener('focusin', skipFocused)
    motion.addEventListener('change', clear)
    return () => {
      clear()
      unsubscribe()
      document.removeEventListener('focusin', skipFocused)
      motion.removeEventListener('change', clear)
    }
  }, [])
}
