import type { Player } from './useAuth'

export interface ApiError {
  status: number
  message: string
  code: string
  retryAfter?: number
}

export interface CallOptions {
  method?: 'GET' | 'POST'
  body?: unknown
  redirectOn401?: boolean
}

const FRIENDLY: Record<number, string> = {
  502: 'The game sent back something unreadable. Please try again.',
  503: 'This game is not running right now. Please try again later.',
  504: 'The game took too long to answer. Please try again.',
}

export async function toApiError(response: Response): Promise<ApiError> {
  let data: { message?: string; code?: string } = {}
  try {
    data = await response.json()
  } catch {
    data = {}
  }
  const retryAfter = Number(response.headers.get('retry-after')) || undefined
  let message = data.message || FRIENDLY[response.status] || 'Something went wrong. Please try again.'
  if (response.status === 429) {
    message = `${data.message || 'Too many tries.'} Try again in ${retryAfter ?? 'a few'} seconds.`
  }
  return { status: response.status, message, code: data.code || 'error', retryAfter }
}

export function isApiError(value: unknown): value is ApiError {
  return typeof value === 'object' && value !== null && 'status' in value && 'message' in value
}

export function useApi() {
  const router = useRouter()
  const route = useRoute()
  const player = useState<Player | null>('player', () => null)

  async function send(path: string, options: CallOptions): Promise<Response> {
    const hasBody = options.body !== undefined
    return fetch(`/api${path}`, {
      method: options.method ?? 'GET',
      headers: hasBody ? { 'content-type': 'application/json' } : {},
      body: hasBody ? JSON.stringify(options.body) : undefined,
      credentials: 'same-origin',
    })
  }

  async function withSession(path: string, options: CallOptions): Promise<Response> {
    let response = await send(path, options)
    if (response.status === 401 && !path.startsWith('/auth/')) {
      const renewed = await fetch('/api/auth/refresh', { method: 'POST', credentials: 'same-origin' })
      if (renewed.ok) {
        response = await send(path, options)
      } else if (options.redirectOn401 !== false) {
        player.value = null
        await router.push({ path: '/login', query: { next: route.fullPath } })
      }
    }
    return response
  }

  async function call<T>(path: string, options: CallOptions = {}): Promise<T> {
    const response = await withSession(path, options)
    if (!response.ok) throw await toApiError(response)
    return (await response.json()) as T
  }

  async function stream<T>(path: string, body: unknown, onEvent: (event: T) => void): Promise<void> {
    const response = await withSession(path, { method: 'POST', body })
    if (!response.ok || !response.body) throw await toApiError(response)
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffered = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffered += decoder.decode(value, { stream: true })
      const lines = buffered.split('\n')
      buffered = lines.pop() ?? ''
      for (const line of lines) if (line.trim()) onEvent(JSON.parse(line) as T)
    }
    if (buffered.trim()) onEvent(JSON.parse(buffered) as T)
  }

  return { call, stream }
}
