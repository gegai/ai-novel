/**
 * Auth store 单元测试。
 * 测试登录/登出状态管理，使用 fetch mock。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { useAuthStore } from '@/features/auth/store'

// Mock fetch
const mockFetch = vi.fn()
globalThis.fetch = mockFetch

beforeEach(() => {
  // 每个测试前重置 store 和 mock
  useAuthStore.setState({ token: null, user: null })
  mockFetch.mockReset()
  localStorage.clear()
})

describe('useAuthStore', () => {
  it('初始状态：未登录', () => {
    const { token, user, isAuthenticated } = useAuthStore.getState()
    expect(token).toBeNull()
    expect(user).toBeNull()
    expect(isAuthenticated()).toBe(false)
  })

  it('登录成功：保存 token 和用户信息', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        access_token: 'test-jwt-token',
        token_type: 'bearer',
        username: 'admin',
      }),
    })

    await useAuthStore.getState().login('admin', 'admin123')

    const { token, isAuthenticated } = useAuthStore.getState()
    expect(token).toBe('test-jwt-token')
    expect(isAuthenticated()).toBe(true)
  })

  it('登录失败：抛出错误，不保存 token', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      json: async () => ({ detail: '用户名或密码错误' }),
    })

    await expect(
      useAuthStore.getState().login('admin', 'wrong')
    ).rejects.toThrow('用户名或密码错误')

    expect(useAuthStore.getState().token).toBeNull()
    expect(useAuthStore.getState().isAuthenticated()).toBe(false)
  })

  it('登出：清除 token 和用户信息', async () => {
    // 先登录
    useAuthStore.setState({ token: 'some-token', user: { username: 'admin', ai_provider: 'openai', ai_model: 'gpt-4o' } })
    expect(useAuthStore.getState().isAuthenticated()).toBe(true)

    // 登出
    useAuthStore.getState().logout()

    expect(useAuthStore.getState().token).toBeNull()
    expect(useAuthStore.getState().user).toBeNull()
    expect(useAuthStore.getState().isAuthenticated()).toBe(false)
  })
})
