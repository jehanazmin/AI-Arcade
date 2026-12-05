import type { H3Event } from 'h3'

const ALLOWED: RegExp[] = [
  /^health$/,
  /^health\/games$/,
  /^me$/,
  /^auth\/(rules|register|login|logout|logout-all|refresh|forgot|reset)$/,
  /^account\/(password|username|delete)$/,
  /^leaderboard\/(mystery|kitchen|quiz)$/,
  /^games\/(mystery|kitchen|quiz)\/[A-Za-z0-9/]{1,200}$/,
]
const PASSED_BACK = ['content-type', 'retry-after', 'x-request-id', 'cache-control']
const MAX_BODY_BYTES = 16_000
const TIMEOUT_MS = 120_000
const LOOPBACK = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1'])

// Behind Caddy every request comes from 127.0.0.1, so the player's real address is the
// last entry Caddy added to X-Forwarded-For. Only trusted when NUXT_TRUST_PROXY=true and
// the request really came from this computer; otherwise the header is ignored.
function clientIp(event: H3Event, trustProxy: boolean): string | undefined {
  const peer = getRequestIP(event)
  if (trustProxy && peer && LOOPBACK.has(peer)) {
    const forwarded = getRequestHeader(event, 'x-forwarded-for') ?? ''
    const last = forwarded.split(',').map((part) => part.trim()).filter(Boolean).pop()
    if (last && /^[0-9a-fA-F:.]{2,45}$/.test(last)) return last
  }
  return peer
}

function reply(event: H3Event, status: number, message: string, code: string) {
  setResponseStatus(event, status)
  setResponseHeader(event, 'cache-control', 'no-store')
  return { message, code }
}

export default defineEventHandler(async (event) => {
  const path = getRouterParam(event, 'path') ?? ''
  const method = event.method
  if ((method !== 'GET' && method !== 'POST') || path.includes('..') || !ALLOWED.some((rule) => rule.test(path))) {
    return reply(event, 404, 'Not found.', 'not_found')
  }

  const headers: Record<string, string> = { accept: 'application/json' }
  const cookie = getRequestHeader(event, 'cookie')
  if (cookie) headers.cookie = cookie
  const { gatewayUrl, trustProxy } = useRuntimeConfig(event)
  const ip = clientIp(event, Boolean(trustProxy))
  if (ip) headers['x-forwarded-for'] = ip

  let body: Buffer | undefined
  if (method === 'POST') {
    body = (await readRawBody(event, false)) ?? undefined
    if (body && body.length > MAX_BODY_BYTES) return reply(event, 413, 'That request is too large.', 'too_large')
    headers['content-type'] = 'application/json'
  }

  let upstream: Response
  try {
    upstream = await fetch(`${gatewayUrl}/${path}`, {
      method,
      headers,
      body,
      redirect: 'manual',
      signal: AbortSignal.timeout(TIMEOUT_MS),
    })
  } catch (error) {
    const slow = error instanceof Error && error.name === 'TimeoutError'
    return slow
      ? reply(event, 504, 'The arcade took too long to answer. Please try again.', 'gateway_slow')
      : reply(event, 503, 'The arcade server is not running right now. Please try again later.', 'gateway_offline')
  }

  setResponseStatus(event, upstream.status)
  for (const setCookie of upstream.headers.getSetCookie()) appendResponseHeader(event, 'set-cookie', setCookie)
  for (const name of PASSED_BACK) {
    const value = upstream.headers.get(name)
    if (value) setResponseHeader(event, name, value)
  }
  if (upstream.headers.get('content-type')?.startsWith('application/x-ndjson') && upstream.body) {
    return sendStream(event, upstream.body)
  }
  return await upstream.text()
})
