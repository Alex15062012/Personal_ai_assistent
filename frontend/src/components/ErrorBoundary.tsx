import { Component, type ErrorInfo, type ReactNode } from 'react'

interface Props {
  children: ReactNode
}

interface State {
  hasError: boolean
  message: string | null
}

/** Catches render errors so idle→re-login does not leave a blank white page. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: null }

  static getDerivedStateFromError(error: unknown): State {
    const message = error instanceof Error ? error.message : String(error)
    return { hasError: true, message }
  }

  componentDidCatch(error: unknown, info: ErrorInfo): void {
    console.error('UI crashed:', error, info.componentStack)
  }

  private handleReload = () => {
    this.setState({ hasError: false, message: null })
    window.location.reload()
  }

  render() {
    if (!this.state.hasError) return this.props.children

    return (
      <div className="flex h-dvh flex-col items-center justify-center gap-3 bg-background px-6 text-center">
        <p className="text-base font-medium text-foreground">Интерфейс остановился из‑за ошибки</p>
        {this.state.message && (
          <p className="max-w-md break-words text-xs text-muted-foreground">{this.state.message}</p>
        )}
        <button
          type="button"
          onClick={this.handleReload}
          className="mt-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
        >
          Обновить страницу
        </button>
      </div>
    )
  }
}
