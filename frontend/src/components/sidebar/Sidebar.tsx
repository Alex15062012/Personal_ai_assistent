import { Plus, Search, Trash2, Edit3, GitBranch, BookOpen } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useChatStore } from '@/stores/chatStore'
import { HelpGuide } from './HelpGuide'

interface SidebarProps {
  open: boolean
  onClose: () => void
}

export function Sidebar({ open, onClose }: SidebarProps) {
  const {
    conversations,
    currentConversation,
    createConversation,
    selectConversation,
    deleteConversation,
    renameConversation,
  } = useChatStore()

  const [searchQuery, setSearchQuery] = useState('')
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editTitle, setEditTitle] = useState('')
  const [helpOpen, setHelpOpen] = useState(false)
  const [creating, setCreating] = useState(false)

  const filteredConversations = conversations.filter((c) =>
    c.title.toLowerCase().includes(searchQuery.toLowerCase()),
  )

  useEffect(() => {
    if (!open && !helpOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      if (helpOpen) {
        setHelpOpen(false)
        return
      }
      onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, helpOpen, onClose])

  const handleNewChat = async () => {
    if (creating) return
    setCreating(true)
    try {
      await createConversation()
      onClose()
    } finally {
      setCreating(false)
    }
  }

  const handleSelect = (id: number) => {
    selectConversation(id)
    setEditingId(null)
    onClose()
  }

  const handleDelete = async (e: React.MouseEvent, id: number) => {
    e.stopPropagation()
    if (confirm('Удалить этот диалог?')) {
      await deleteConversation(id)
    }
  }

  const startEditing = (conversation: { id: number; title: string }) => {
    setEditingId(conversation.id)
    setEditTitle(conversation.title)
  }

  const saveTitle = async () => {
    if (editingId && editTitle.trim()) {
      await renameConversation(editingId, editTitle.trim())
    }
    setEditingId(null)
  }

  return (
    <>
    {open && (
      <button
        type="button"
        className="fixed inset-0 z-30 bg-black/50 lg:hidden"
        aria-label="Закрыть список диалогов"
        onClick={onClose}
      />
    )}
    <aside
      className={`fixed inset-y-0 left-0 z-40 flex w-[min(20rem,92vw)] flex-col border-r border-border bg-secondary pt-[env(safe-area-inset-top)] transition-transform duration-200 ease-out lg:static lg:z-auto lg:h-full lg:w-72 lg:translate-x-0 lg:pointer-events-auto lg:pt-0 ${
        open
          ? 'pointer-events-auto translate-x-0 shadow-2xl'
          : 'pointer-events-none -translate-x-full lg:shadow-none'
      }`}
    >
      {/* Header */}
      <div className="p-4 border-b border-border">
        <button
          type="button"
          onClick={() => void handleNewChat()}
          disabled={creating}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 py-3 text-primary-foreground transition-opacity hover:opacity-90 disabled:cursor-wait disabled:opacity-70"
        >
          <Plus size={18} />
          <span>{creating ? 'Создание…' : 'Новый чат'}</span>
        </button>
      </div>

      {/* Search */}
      <div className="p-4">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" size={16} />
          <input
            type="text"
            placeholder="Поиск диалогов..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-lg border border-border bg-muted/50 py-2.5 pl-10 pr-4 text-base focus:outline-none focus:ring-2 focus:ring-primary/50 lg:py-2 lg:text-sm"
          />
        </div>
      </div>

      {/* Conversation List */}
      <div className="flex-1 overflow-y-auto px-2 pb-4">
        {filteredConversations.length === 0 ? (
          <div className="text-center text-muted-foreground text-sm py-8">
            {searchQuery ? 'Ничего не найдено' : 'Нет диалогов'}
          </div>
        ) : (
          <div className="space-y-1">
            {filteredConversations.map((conv) => (
              <div
                key={conv.id}
                onClick={() => handleSelect(conv.id)}
                className={`group flex items-center gap-2 px-3 py-2.5 rounded-lg cursor-pointer transition-colors ${
                  currentConversation?.id === conv.id
                    ? 'bg-muted/80 text-foreground'
                    : 'text-muted-foreground hover:bg-muted/40 hover:text-foreground'
                }`}
              >
                {editingId === conv.id ? (
                  <input
                    type="text"
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    onBlur={saveTitle}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') saveTitle()
                      if (e.key === 'Escape') setEditingId(null)
                    }}
                    className="flex-1 bg-transparent text-sm focus:outline-none border-b border-primary"
                    autoFocus
                  />
                ) : (
                  <>
                    <span className="flex min-w-0 flex-1 items-center gap-1.5 text-sm">
                      {conv.parent_id ? (
                        <GitBranch size={12} className="shrink-0 text-primary/80" aria-label="Ветка" />
                      ) : null}
                      <span className="truncate">{conv.title}</span>
                      {typeof conv.message_count === 'number' && conv.message_count > 0 && (
                        <span className="shrink-0 text-xs text-muted-foreground/70">{conv.message_count}</span>
                      )}
                    </span>
                    <button
                      onClick={(e) => {
                        e.stopPropagation()
                        startEditing(conv)
                      }}
                      className="rounded p-2 hover:bg-muted/60 lg:opacity-0 lg:group-hover:opacity-100"
                    >
                      <Edit3 size={14} />
                    </button>
                    <button
                      onClick={(e) => handleDelete(e, conv.id)}
                      className="rounded p-2 text-red-400 hover:bg-red-500/20 lg:opacity-0 lg:group-hover:opacity-100"
                    >
                      <Trash2 size={14} />
                    </button>
                  </>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Footer */}
      <div className="border-t border-border px-3 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <button
          type="button"
          onClick={() => setHelpOpen(true)}
          className="mb-2 flex w-full items-center justify-center gap-2 rounded-lg border border-border bg-muted/30 px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-muted/50"
        >
          <BookOpen size={14} className="text-primary" />
          Инструкция
        </button>
        <p className="text-center text-xs text-muted-foreground">AI Assistant v0.1.0</p>
      </div>
    </aside>
    <HelpGuide open={helpOpen} onClose={() => setHelpOpen(false)} />
    </>
  )
}
