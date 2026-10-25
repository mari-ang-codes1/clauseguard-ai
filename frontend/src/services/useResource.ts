import { useEffect, useState } from 'react'
import { ApiError, errorMessage } from './api'

export function useResource<T>(
  load: (signal: AbortSignal) => Promise<T>,
  keepPolling: (result: T) => boolean,
) {
  const [state, setState] = useState<{ data?: T; error?: string }>({})
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let timeout: number | undefined
    let active = false
    setState({})

    async function refresh() {
      try {
        const data = await load(controller.signal)
        if (controller.signal.aborted) return
        active = keepPolling(data)
        setState({ data })
      } catch (error) {
        if (controller.signal.aborted) return
        if (error instanceof ApiError && error.status < 500) active = false
        setState((previous) => ({ ...previous, error: errorMessage(error) }))
      }
      if (active) timeout = window.setTimeout(refresh, 2500)
    }

    void refresh()
    return () => {
      controller.abort()
      window.clearTimeout(timeout)
    }
  }, [load, keepPolling, revision])

  return { ...state, retry: () => setRevision((previous) => previous + 1) }
}
