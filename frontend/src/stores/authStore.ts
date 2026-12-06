// Auth store using Zustand (single-admin model)

import { create } from 'zustand'
import * as api from '@/utils/api'
import { useChatStore } from '@/stores/chatStore'

export type LogoutReason = 'manual' | 'idle' | 'unauthorized'

interface AuthState {
  token: string | null
  username: string | null
  // null = unknown yet; true/false once /auth/status resolves
  registered: boolean | null
  authEnabled: boolean
  isAuthenticated: boolean
  isReady: boolean
  error: string | null
  /** Shown on the login screen after idle/auto logout; chats remain saved. */
  sessionNotice: string | null
  /** After first-run register: show the success screen before opening chat. */
  registrationWelcome: string | null

  init: () => Promise<void>
  login: (username: string, password: string) => Promise<void>
  register: (username: string, password: string) => Promise<void>
  logout: (reason?: LogoutReason) => void
  clearError: () => void
  clearSessionNotice: () => void
  dismissRegistrationWelcome: () => void
}

export const useAuthStore = create<AuthState>((set, get) => ({
  token: api.getAuthToken(),
  username: null,
  registered: null,
  authEnabled: true,
  isAuthenticated: false,
  isReady: false,
  error: null,
  sessionNotice: null,
  registrationWelcome: null,

  init: async () => {
    // When the token becomes invalid anywhere in the app, drop to login.
    api.setUnauthorizedHandler(() => get().logout('unauthorized'))

    try {
      const status = await api.getAuthStatus()
      let isAuthenticated = false
      let username: string | null = null

      if (!status.auth_enabled) {
        isAuthenticated = true
      } else if (api.getAuthToken()) {
        try {
          const me = await api.getMe()
          isAuthenticated = true
          username = me.username
        } catch {
          api.setAuthToken(null)
        }
      }

      set({
        registered: status.registered,
        authEnabled: status.auth_enabled,
        isAuthenticated,
        username,
        token: api.getAuthToken(),
        isReady: true,
      })
    } catch {
      // Backend unreachable: let the app render and surface errors later.
      set({ isReady: true })
    }
  },

  login: async (username, password) => {
    set({ error: null, sessionNotice: null })
    try {
      const result = await api.login(username, password)
      api.setAuthToken(result.access_token)
      set({
        token: result.access_token,
        username: result.username,
        isAuthenticated: true,
        registered: true,
        error: null,
        sessionNotice: null,
      })
    } catch (e) {
      set({ error: parseError(e) })
      throw e
    }
  },

  register: async (username, password) => {
    set({ error: null, sessionNotice: null, registrationWelcome: null })
    try {
      const result = await api.register(username, password)
      api.setAuthToken(result.access_token)
      set({
        token: result.access_token,
        username: result.username,
        isAuthenticated: true,
        registered: true,
        error: null,
        sessionNotice: null,
        registrationWelcome: result.username,
      })
    } catch (e) {
      set({ error: parseError(e), registrationWelcome: null })
      throw e
    }
  },

  logout: (reason: LogoutReason = 'manual') => {
    // Guard against onClick={logout} passing a click event as `reason`.
    const safeReason: LogoutReason =
      reason === 'idle' || reason === 'unauthorized' || reason === 'manual'
        ? reason
        : 'manual'

    api.setAuthToken(null)
    // Drop UI state only — conversations/messages remain in the database.
    // Also aborts any in-flight chat stream so it cannot update state after logout.
    useChatStore.getState().clearSessionState()
    const sessionNotice =
      safeReason === 'idle'
        ? 'Сессия закрыта из‑за бездействия более 5 минут. Вся переписка сохранена — войдите снова, чтобы продолжить.'
        : null
    set({
      token: null,
      username: null,
      isAuthenticated: false,
      sessionNotice,
      registrationWelcome: null,
      error:
        safeReason === 'unauthorized' ? 'Сессия истекла. Войдите снова.' : null,
    })
  },

  clearError: () => set({ error: null }),

  clearSessionNotice: () => set({ sessionNotice: null }),

  dismissRegistrationWelcome: () => set({ registrationWelcome: null }),
}))

function parseError(e: unknown): string {
  const msg = e instanceof Error ? e.message : String(e)
  // Try to pull the backend `detail` out of "API Error 401: {"detail":"..."}"
  const match = msg.match(/API Error \d+:\s*(.*)$/)
  if (match) {
    try {
      const parsed = JSON.parse(match[1])
      if (parsed?.detail) return String(parsed.detail)
    } catch {
      /* fall through */
    }
    return match[1]
  }
  return msg
}
