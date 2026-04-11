/**
 * API 客户端基础层。
 *
 * 功能：
 * - 自动在请求头中注入 Authorization: Bearer <token>
 * - 401 时自动跳转登录页
 * - 统一错误处理
 *
 * 使用示例：
 *   import { apiFetch, apiStream } from '@/api/client'
 *   const projects = await apiFetch<Project[]>('/projects')
 */

const BASE = import.meta.env.VITE_API_URL ?? ''

/** 从 localStorage 读取 token（由 auth store 维护）*/
function getToken(): string | null {
  try {
    const raw = localStorage.getItem('auth')
    if (!raw) return null
    return JSON.parse(raw)?.state?.token ?? null
  } catch {
    return null
  }
}

function buildHeaders(extra?: HeadersInit): Headers {
  const headers = new Headers(extra)
  headers.set('Content-Type', 'application/json')
  const token = getToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  return headers
}

/** API 错误，携带 HTTP 状态码 */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

/** 通用 JSON 请求 */
export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const { headers: extraHeaders, ...rest } = options
  const res = await fetch(`${BASE}/api/v1${path}`, {
    ...rest,
    headers: buildHeaders(extraHeaders as HeadersInit),
  })

  if (res.status === 401 || res.status === 403) {
    // Token 过期或无效，跳转登录
    localStorage.removeItem('auth')
    window.location.href = '/login'
    throw new ApiError(res.status, '请重新登录')
  }

  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new ApiError(res.status, body?.detail ?? `HTTP ${res.status}`)
  }

  // 204 No Content 不解析 body
  if (res.status === 204) return undefined as T

  return res.json()
}

/**
 * SSE 流式请求。
 *
 * 使用 fetch + ReadableStream 手动解析 SSE，
 * 支持 POST 方法（EventSource 只支持 GET）。
 *
 * 用法：
 *   for await (const event of apiStream('/chapters/xxx/generate')) {
 *     if (event.type === 'chunk') appendContent(event.content)
 *     if (event.type === 'done')  setWordCount(event.value)
 *   }
 */
export async function* apiStream<T = SseEvent>(
  path: string,
  body?: unknown,
): AsyncGenerator<T> {
  const token = getToken()
  const res = await fetch(`${BASE}/api/v1${path}`, {
    method: body !== undefined ? 'POST' : 'GET',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (!res.ok || !res.body) {
    const body = await res.json().catch(() => ({}))
    throw new ApiError(res.status, body?.detail ?? '流式请求失败')
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })

    // SSE 消息以 \n\n 分隔
    const parts = buffer.split('\n\n')
    buffer = parts.pop() ?? ''

    for (const part of parts) {
      const line = part.trim()
      if (!line || line.startsWith(':')) continue // 心跳行
      const dataMatch = line.match(/^data:\s*(.+)$/m)
      if (dataMatch?.[1]) {
        try {
          yield JSON.parse(dataMatch[1]) as T
        } catch {
          // 忽略非 JSON 行
        }
      }
    }
  }
}

/** SSE 事件类型联合 */
export type SseEvent =
  | { type: 'progress'; message: string; progress: number }
  | { type: 'chunk'; content: string }
  | { type: 'done'; value: number }
  | { type: 'error'; message: string }
