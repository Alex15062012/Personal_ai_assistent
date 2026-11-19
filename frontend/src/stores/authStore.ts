// Auth store using Zustand (single-admin model)

import { create } from 'zustand'
import * as api from '@/utils/api'

interface AuthState {
  token: string | null
  username: string | null
  // null = unknown yet; true/false once /auth/status resolves
  registered: boolean | null
  authEnabled: boolean
  isAuthenticated: boolean
  isReady: boolean
  error: string | null

  init: () => Promise<void>
  login: (username: string, password: string) => Promise<void>
  register: (username: string, password: string) => Promise<void>
  logout: () => void
  clearError: () => void
}

export const useAuthStore = create<AuthState>((set, get) => ({
  token: api.getAuthToken(),
  username: null,
  registered: null,
  authEnabled: true,
  isAuthenticated: false,
  isReady: false,
  error: null,

  init: async () => {
    // When the token becomes invalid anywhere in the app, drop to login.
    api.setUnauthorizedHandler(() => get().logout())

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
    set({ error: null })
    try {
      const result = await api.login(username, password)
      api.setAuthToken(result.access_token)
      set({
        token: result.access_token,
        username: result.username,
        isAuthenticated: true,
        registered: true,
        error: null,
      })
    } catch (e) {
      set({ error: parseError(e) })
      throw e
    }
  },

  register: async (username, password) => {
    set({ error: null })
    try {
      const result = await api.register(username, password)
      api.setAuthToken(result.access_token)
      set({
        token: result.access_token,
        username: result.username,
        isAuthenticated: true,
        registered: true,
        error: null,
      })
    } catch (e) {
      set({ error: parseError(e) })
      throw e
    }
  },

  logout: () => {
    api.setAuthToken(null)
    set({ token: null, username: null, isAuthenticated: false })
  },

  clearError: () => set({ error: null }),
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
