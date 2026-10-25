import { CloudUpload } from 'lucide-react'
import { useState, type RefObject } from 'react'

interface UploadProps {
  inputRef: RefObject<HTMLInputElement>
  busy: boolean
  onFile: (file: File) => void
}

export function Upload({ inputRef, busy, onFile }: UploadProps) {
  const [dragging, setDragging] = useState(false)

  return <div className={`dropzone ${dragging ? 'dragging' : ''}`}
    onDragOver={(event) => {
      event.preventDefault()
      if (!busy) setDragging(true)
    }}
    onDragLeave={() => setDragging(false)}
    onDrop={(event) => {
      event.preventDefault()
      setDragging(false)
      const file = event.dataTransfer.files[0]
      if (!busy && file) onFile(file)
    }}>
    <input ref={inputRef} aria-label="Archivo PDF" type="file" accept=".pdf,application/pdf" hidden
      disabled={busy} onChange={(event) => {
        const file = event.target.files?.[0]
        event.target.value = ''
        if (file) onFile(file)
      }} />
    <span className="upload-icon"><CloudUpload size={24} /></span>
    <strong>Arrastra tu PDF aquí</strong>
    <button className="inline-link" type="button" disabled={busy} onClick={() => inputRef.current?.click()}>
      o selecciona un archivo
    </button>
    <small>PDF · Máximo 20 MiB</small>
  </div>
}

export function validatePdf(file: Pick<File, 'name' | 'type' | 'size'>) {
  if (!file.name.toLowerCase().endsWith('.pdf') && file.type !== 'application/pdf') {
    return 'Selecciona un archivo PDF.'
  }
  if (file.size > 20 * 1024 * 1024) return 'El PDF supera el límite de 20 MiB.'
  if (file.size === 0) return 'El archivo PDF está vacío.'
}
