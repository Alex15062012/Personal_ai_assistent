import { useEffect, useRef } from 'react'
import { useAuthStore } from '@/stores/authStore'
import { useChatStore } from '@/stores/chatStore'

/** Close the auth session after this much idle time. Conversations stay in the DB. */
export const IDLE_SESSION_MS = 5 * 60 * 1000

const ACTIVITY_EVENTS: Array<keyof WindowEventMap> = [
  'mousemove',
  'mousedown',
  'keydown',
  'scroll',
  'touchstart',
  'pointerdown',
  'wheel',
]

/**
 * Ends the login session after IDLE_SESSION_MS without user activity.
 * Chat history is not deleted — only the auth token is cleared.
 */
export function useIdleSession(enabled: boolean): void {
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const lastBeatRef = useRef(Date.now())

  useEffect(() => {
    if (!enabled) return

    const clearTimer = () => {
      if (timerRef.current != null) {
        clearTimeout(timerRef.current)
        timerRef.current = null
      }
    }

    const schedule = () => {
      clearTimer()
      timerRef.current = setTimeout(() => {
        // Generation counts as active work — wait for the next idle window.
        if (useChatStore.getState().isGenerating) {
          lastBeatRef.current = Date.now()
          schedule()
          return
        }
        useAuthStore.getState().logout('idle')
      }, IDLE_SESSION_MS)
    }

    const onActivity = () => {
      const now = Date.now()
      // Throttle timer resets so mousemove does not thrash setTimeout.
      if (now - lastBeatRef.current < 1000) return
      lastBeatRef.current = now
      schedule()
    }

    const onVisibility = () => {
      if (document.visibilityState === 'visible') onActivity()
    }

    lastBeatRef.current = Date.now()
    schedule()

    for (const event of ACTIVITY_EVENTS) {
      window.addEventListener(event, onActivity, { passive: true })
    }
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      clearTimer()
      for (const event of ACTIVITY_EVENTS) {
        window.removeEventListener(event, onActivity)
      }
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [enabled])
}
