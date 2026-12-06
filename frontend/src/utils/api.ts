// API client for communicating with the backend

import type {
  ChatRequest,
  Conversation,
  ConversationCreate,
  ConversationUpdate,
  HealthCheck,
  Message,
  Settings,
} from '@/types'

const API_BASE = '/api'
const TOKEN_KEY = 'ai-assistant-token'

// --- Auth token management ---

let authToken: string | null =
  typeof localStorage !== 'undefined' ? localStorage.getItem(TOKEN_KEY) : null

// Called when the backend reports the token is missing/invalid, so the UI can
// drop back to the login screen.
let onUnauthorized: (() => void) | null = null

export function setAuthToken(token: string | null): void {
  authToken = token
  if (typeof localStorage === 'undefined') return
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export function getAuthToken(): string | null {
  return authToken
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler
}

function authHeaders(extra?: HeadersInit): HeadersInit {
  const headers = new Headers(extra)
  if (authToken) headers.set('Authorization', `Bearer ${authToken}`)
  return headers
}

function handleUnauthorized(status: number): void {
  if (status === 401 && onUnauthorized) onUnauthorized()
}

/** Auth form endpoints: a 401 here means bad credentials, not an expired session. */
const NO_SESSION_LOGOUT_ON_401 = new Set([
  '/auth/login',
  '/auth/register',
  '/auth/status',
])

async function request<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const headers = new Headers(options?.headers)
  headers.set('Content-Type', 'application/json')
  if (authToken) headers.set('Authorization', `Bearer ${authToken}`)

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  })

  if (!response.ok) {
    if (!NO_SESSION_LOGOUT_ON_401.has(endpoint)) {
      handleUnauthorized(response.status)
    }
    const error = await response.text()
    throw new Error(`API Error ${response.status}: ${error}`)
  }

  return response.json()
}

// --- Auth ---

export interface AuthStatus {
  registered: boolean
  auth_enabled: boolean
}

export interface LoginResult {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  username: string
}

export async function getAuthStatus(): Promise<AuthStatus> {
  return request<AuthStatus>('/auth/status')
}

export async function login(username: string, password: string): Promise<LoginResult> {
  return request<LoginResult>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
}

export async function register(username: string, password: string): Promise<LoginResult> {
  return request<LoginResult>('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
}

export async function getMe(): Promise<{ username: string; role: string; user_id: number }> {
  return request('/auth/me')
}

// --- Conversations ---

export async function getConversations(params?: {
  skip?: number
  limit?: number
  search?: string
}): Promise<Conversation[]> {
  const query = new URLSearchParams()
  if (params?.skip) query.set('skip', String(params.skip))
  if (params?.limit) query.set('limit', String(params.limit))
  if (params?.search) query.set('search', params.search)

  const response = await fetch(`${API_BASE}/conversations/?${query}`, {
    headers: authHeaders(),
  })
  if (!response.ok) {
    handleUnauthorized(response.status)
    throw new Error('Failed to fetch conversations')
  }
  return response.json()
}

export async function createConversation(data: ConversationCreate): Promise<Conversation> {
  return request<Conversation>('/conversations/', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export async function getConversation(id: number): Promise<Conversation> {
  return request<Conversation>(`/conversations/${id}`)
}

export async function updateConversation(id: number, data: ConversationUpdate): Promise<Conversation> {
  return request<Conversation>(`/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
}

export async function deleteConversation(id: number): Promise<void> {
  const response = await fetch(`${API_BASE}/conversations/${id}`, {
    method: 'DELETE',
    headers: authHeaders(),
  })
  if (!response.ok) handleUnauthorized(response.status)
}

export async function branchConversation(
  id: number,
  title?: string,
): Promise<Conversation> {
  return request<Conversation>(`/conversations/${id}/branch`, {
    method: 'POST',
    body: JSON.stringify(title ? { title } : {}),
  })
}

// --- Messages ---

export async function getMessageHistory(conversationId: number): Promise<Message[]> {
  const response = await fetch(`${API_BASE}/messages/conversation/${conversationId}`, {
    headers: authHeaders(),
  })
  if (!response.ok) {
    handleUnauthorized(response.status)
    throw new Error('Failed to fetch messages')
  }
  return response.json()
}

// --- Chat (Streaming) ---

export interface StreamDoneMeta {
  suggest_branch?: boolean
  message_count?: number
  branch_title?: string
}

export async function sendMessageStream(
  data: ChatRequest,
  onChunk: (chunk: string) => void,
  onError: (error: string) => void,
  onDone: (meta?: StreamDoneMeta) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE}/chat/send/stream`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(data),
    signal,
  })

  if (!response.ok) {
    handleUnauthorized(response.status)
    const error = await response.text()
    onError(`Failed to send message: ${error}`)
    return
  }

  const reader = response.body?.getReader()
  if (!reader) {
    onError('No response stream')
    return
  }

  const decoder = new TextDecoder()
  let buffer = ''
  let doneMeta: StreamDoneMeta | undefined
  let finished = false

  const finish = () => {
    if (finished) return
    finished = true
    onDone(doneMeta)
  }

  try {
    while (true) {
      const { done, value } = await reader.read()

      if (done) {
        finish()
        break
      }

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = line.slice(6)

          if (data === '[DONE]') {
            finish()
            break
          }

          try {
            const parsed = JSON.parse(data)
            if (parsed.content) {
              onChunk(parsed.content)
            } else if (parsed.error) {
              onError(parsed.error)
            } else if (parsed.done) {
              doneMeta = {
                suggest_branch: Boolean(parsed.suggest_branch),
                message_count: parsed.message_count,
                branch_title: parsed.branch_title,
              }
            }
          } catch {
            // Skip unparseable chunks
          }
        }
      }
    }
  } catch (error) {
    // Aborting the request is a user action, not a failure.
    if (error instanceof DOMException && error.name === 'AbortError') return
    onError(`Stream error: ${error}`)
  } finally {
    reader.releaseLock()
  }
}

// --- Files ---

export async function uploadFile(
  conversationId: number,
  file: File,
): Promise<{ id: number; original_filename: string; file_size: number; file_type: string }> {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(
    `${API_BASE}/files/upload/conversation/${conversationId}`,
    {
      method: 'POST',
      headers: authHeaders(),
      body: formData,
    },
  )

  if (!response.ok) {
    handleUnauthorized(response.status)
    const error = await response.text()
    throw new Error(`Upload failed: ${error}`)
  }

  return response.json()
}

// --- Settings ---

export async function getSettings(): Promise<Settings> {
  return request<Settings>('/settings/')
}

// --- Health ---

export async function healthCheck(): Promise<HealthCheck> {
  return request<HealthCheck>('/health')
}
