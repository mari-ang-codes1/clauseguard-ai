import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApi } from './api'

afterEach(() => vi.unstubAllGlobals())

function response(data: unknown) {
  return new Response(JSON.stringify(data), { headers: { 'Content-Type': 'application/json' } })
}

describe('cliente de ClauseGuard', () => {
  it('envía el inicio de sesión como formulario OAuth2', async () => {
    const fetch = vi.fn().mockResolvedValue(response({ access_token: 'abc' }))
    vi.stubGlobal('fetch', fetch)

    await expect(createApi().login('auditor@example.com', 'password')).resolves.toEqual({ access_token: 'abc' })
    const [url, request] = fetch.mock.calls[0]
    expect(url).toMatch(/\/auth\/login$/)
    expect(request.method).toBe('POST')
    expect(request.body.get('username')).toBe('auditor@example.com')
    expect(request.body.get('password')).toBe('password')
  })

  it('consulta la cola y el procesamiento fuera de los filtros de la tabla', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(response({ total: 2 }))
      .mockResolvedValueOnce(response({ total: 1 }))
    vi.stubGlobal('fetch', fetch)

    await expect(createApi('abc').activeCount()).resolves.toBe(3)
    const queries = fetch.mock.calls.map(([url]) => new URL(url, 'http://localhost').searchParams.get('status'))
    expect(queries).toEqual(['PENDING', 'PROCESSING'])
    expect(fetch.mock.calls[0][1].headers.get('Authorization')).toBe('Bearer abc')
  })

  it('envía el PDF como multipart y conserva el nombre de campo del backend', async () => {
    const fetch = vi.fn().mockResolvedValue(response({ contract_id: 7, job_id: 'job', status: 'PENDING' }))
    vi.stubGlobal('fetch', fetch)
    const file = new File(['%PDF-'], 'msa.pdf', { type: 'application/pdf' })

    await expect(createApi('abc').upload(file)).resolves.toMatchObject({ contract_id: 7 })
    const [, request] = fetch.mock.calls[0]
    expect(request.body.get('file').name).toBe('msa.pdf')
    expect(request.headers.has('Content-Type')).toBe(false)
  })

  it('invalida la sesión cuando una ruta protegida responde con 401', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 401 })))
    const onUnauthorized = vi.fn()

    await expect(createApi('expired', onUnauthorized).me()).rejects.toMatchObject({ status: 401 })
    expect(onUnauthorized).toHaveBeenCalledOnce()
  })
})
