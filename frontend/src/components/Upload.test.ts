import { describe, expect, it } from 'vitest'
import { validatePdf } from './Upload'

describe('validación de PDF', () => {
  it('acepta archivos PDF aunque el navegador no detecte el MIME', () => {
    expect(validatePdf({ name: 'contrato.PDF', type: '', size: 1024 })).toBeUndefined()
  })

  it('rechaza archivos vacíos, tipos incompatibles y archivos de más de 20 MiB', () => {
    expect(validatePdf({ name: 'contrato.pdf', type: '', size: 0 })).toContain('vacío')
    expect(validatePdf({ name: 'contrato.docx', type: '', size: 8 })).toContain('PDF')
    expect(validatePdf({ name: 'contrato.pdf', type: '', size: 20 * 1024 * 1024 + 1 })).toContain('20 MiB')
  })
})
