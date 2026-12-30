import { useEffect } from 'react'

export function imageError(file: File, limit: number) {
  if (!['image/png', 'image/jpeg'].includes(file.type)) {
    return 'Unsupported file type. Please choose a PNG or JPEG scan of a single poetry page.'
  }
  if (file.size > limit) return `Image exceeds the ${(limit / 1048576).toFixed(1)} MB upload limit.`
  return null
}

export function useImagePaste(enabled: boolean, receive: (file: File) => void) {
  useEffect(() => {
    if (!enabled) return
    function paste(event: ClipboardEvent) {
      if (event.defaultPrevented || !event.clipboardData) return
      const image = Array.from(event.clipboardData.files).find(file => file.type.startsWith('image/'))
      if (!image) return
      event.preventDefault()
      receive(image)
    }
    window.addEventListener('paste', paste)
    return () => window.removeEventListener('paste', paste)
  }, [enabled, receive])
}
