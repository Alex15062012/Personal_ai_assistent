import { BookOpen, X } from 'lucide-react'

interface HelpGuideProps {
  open: boolean
  onClose: () => void
}

export function HelpGuide({ open, onClose }: HelpGuideProps) {
  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center">
      <button
        type="button"
        className="absolute inset-0 bg-black/60"
        aria-label="Закрыть инструкцию"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="help-guide-title"
        className="relative z-10 flex max-h-[min(85dvh,36rem)] w-full max-w-lg flex-col overflow-hidden rounded-t-2xl border border-border bg-secondary shadow-2xl sm:mx-4 sm:rounded-2xl"
      >
        <div className="flex items-center gap-2 border-b border-border px-4 py-3">
          <BookOpen size={18} className="text-primary" />
          <h2 id="help-guide-title" className="flex-1 text-sm font-semibold text-foreground">
            Инструкция
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted/60 hover:text-foreground"
            aria-label="Закрыть"
          >
            <X size={16} />
          </button>
        </div>

        <div className="space-y-4 overflow-y-auto px-4 py-4 text-sm text-muted-foreground pb-[max(1rem,env(safe-area-inset-bottom))]">
          <section>
            <h3 className="mb-1.5 font-medium text-foreground">Что умеет ассистент</h3>
            <ul className="list-disc space-y-1 pl-4">
              <li>Отвечает на вопросы и помогает с текстами</li>
              <li>Разбирает PDF, DOCX, TXT и таблицы Excel/CSV</li>
              <li>Смотрит изображения и описывает их содержимое</li>
              <li>Считает, пишет код и создаёт простые документы</li>
            </ul>
          </section>

          <section>
            <h3 className="mb-1.5 font-medium text-foreground">Как начать работу</h3>
            <ol className="list-decimal space-y-1 pl-4">
              <li>Нажмите «Новый чат» или напишите сообщение внизу экрана</li>
              <li>При необходимости прикрепите файл скрепкой</li>
              <li>Дождитесь ответа; при необходимости нажмите «Стоп»</li>
            </ol>
          </section>

          <section>
            <h3 className="mb-1.5 font-medium text-foreground">Диалоги и ветки</h3>
            <ul className="list-disc space-y-1 pl-4">
              <li>Все переписки сохраняются и доступны слева в списке</li>
              <li>Диалог можно переименовать или удалить</li>
              <li>После ~30 сообщений можно открыть новую ветку с тем же названием — память о беседе переносится</li>
            </ul>
          </section>

          <section>
            <h3 className="mb-1.5 font-medium text-foreground">Сессия</h3>
            <ul className="list-disc space-y-1 pl-4">
              <li>Если 5 минут нет активности, сессия закрывается</li>
              <li>Сообщения при этом не удаляются — войдите снова и продолжите</li>
            </ul>
          </section>

          <p className="text-xs">
            Ассистент может ошибаться. Важные факты и цифры лучше перепроверять.
          </p>
        </div>
      </div>
    </div>
  )
}
