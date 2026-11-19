import { useState, useRef, useEffect, type RefObject } from 'react'

interface UseFileUploadOptions {
  maxSizeMB?: number
  allowedTypes?: string[]
}

export function useFileUpload(options: UseFileUploadOptions = {}) {
  const { maxSizeMB = 50, allowedTypes = [] } = options
  const [isDragging, setIsDragging] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const validateFile = (file: File): string | null => {
    if (file.size > maxSizeMB * 1024 * 1024) {
      return `Файл слишком большой (максимум ${maxSizeMB} МБ)`
    }

    if (allowedTypes.length > 0 && !allowedTypes.includes(file.type)) {
      return `Неподдерживаемый тип файла: ${file.type}`
    }

    return null
  }

  const handleFiles = (files: FileList | File[]): { file: File; preview?: string }[] => {
    const validFiles: { file: File; preview?: string }[] = []

    for (const file of Array.from(files)) {
      const error = validateFile(file)
      if (error) {
        console.warn(`File validation failed: ${error}`)
        continue
      }

      let preview: string | undefined
      if (file.type.startsWith('image/')) {
        preview = URL.createObjectURL(file)
      }

      validFiles.push({ file, preview })
    }

    return validFiles
  }

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(true)
  }

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)

    if (e.dataTransfer.files?.length) {
      return handleFiles(e.dataTransfer.files)
    }

    return []
  }

  const triggerFileInput = () => {
    fileInputRef.current?.click()
  }

  return {
    fileInputRef,
    isDragging,
    validateFile,
    handleFiles,
    handleDragOver,
    handleDragLeave,
    handleDrop,
    triggerFileInput,
  }
}
