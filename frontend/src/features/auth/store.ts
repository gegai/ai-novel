/**
 * 认证状态管理（Zustand + persist）。
 *
 * token 持久化到 localStorage，刷新页面后自动恢复登录状态。
 * API 客户端（client.ts）从 localStorage 读取 token，不依赖 store 实例。
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface User {
  username: string
  ai_provider: string
  ai_model: string
}

interface AuthState {
  token: string | null
  user: User | null

  /** 登录：调用 /auth/login，成功后保存 token */
  login: (username: string, password: string) => Promise<void>

  /** 登出：清除本地状态 */
  logout: () => void

  /** 判断是否已登录 */
  isAuthenticated: () => boolean
}

const API_BASE = import.meta.env.VITE_API_URL ?? ''

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      token: null,
      user: null,

      login: async (username: string, password: string) => {
        // OAuth2PasswordRequestForm 要求 form-data 格式
        const form = new FormData()
        form.append('username', username)
        form.append('password', password)

        const res = await fetch(`${API_BASE}/api/v1/auth/login`, {
          method: 'POST',
          body: form,
        })

        if (!res.ok) {
          const err = await res.json().catch(() => ({}))
          throw new Error(err?.detail ?? '登录失败')
        }

        const data = await res.json()
        set({ token: data.access_token, user: { username: data.username, ai_provider: '', ai_model: '' } })
      },

      logout: () => {
        set({ token: null, user: null })
      },

      isAuthenticated: () => get().token !== null,
    }),
    {
      name: 'auth',        // localStorage key
      partialize: (state) => ({ token: state.token, user: state.user }),
    },
  ),
)
