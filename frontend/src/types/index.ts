// TypeScript types for the AI Assistant application

export interface Message {
  id: number
  conversation_id: number
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string | null
  created_at: string
  tool_calls?: ToolCall[] | null
  tool_responses?: ToolResponse[] | null
  prompt_tokens?: number | null
  completion_tokens?: number | null
  total_tokens?: number | null
  attachments?: MessageFile[]
}

export interface ToolCall {
  id: string
  type: string
  function: {
    name: string
    arguments: string
  }
}

export interface ToolResponse {
  tool_call_id: string
  name: string
  result: string
}

export interface Conversation {
  id: number
  title: string
  parent_id?: number | null
  context_summary?: string | null
  created_at: string
  updated_at: string
  message_count?: number
  branch_suggested?: boolean
  messages?: Message[]
}

export interface ConversationCreate {
  title?: string
}

export interface ConversationUpdate {
  title: string
}

export interface MessageFile {
  id: number
  original_filename: string
  stored_filename: string
  file_size: number
  file_type: string
  created_at?: string
}

export interface UploadedFile {
  id: string
  file: File
  preview?: string
  name: string
  size: number
  type: string
}

export interface ChatRequest {
  conversation_id: number
  role: 'user'
  content: string
  tool_calls?: string | null
  tool_responses?: string | null
}

export interface Settings {
  model: string
  max_tokens: number
  temperature: number
  proxy_api_base_url: string
  has_api_key: boolean
}

export interface StreamingChunk {
  content?: string
  tool_calls?: ToolCall[]
  tool_results?: ToolResponse[]
  error?: string
}

export interface HealthCheck {
  status: string
  model: string
  proxy_api_url: string
}
