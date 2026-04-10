/**
 * 应用路由配置。
 *
 * 结构：
 * - /login          公开路由
 * - /               受保护路由（需登录）
 *   - /             → 项目列表
 *   - /projects/:id → 项目详情（嵌套路由）
 *   - /settings     → 系统设置
 *   - /prompts      → Prompt 编辑器
 */
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { useAuthStore } from '@/features/auth/store'
import { LoginPage } from '@/features/auth/LoginPage'
import { AppLayout } from './AppLayout'

/** 受保护路由：未登录时跳转 /login */
function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated())
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }
  return <>{children}</>
}

export function AppRouter() {
  return (
    <BrowserRouter>
      <Routes>
        {/* 公开 */}
        <Route path="/login" element={<LoginPage />} />

        {/* 受保护：所有页面都在 AppLayout 内渲染 */}
        <Route
          path="/*"
          element={
            <ProtectedRoute>
              <AppLayout />
            </ProtectedRoute>
          }
        />
      </Routes>
    </BrowserRouter>
  )
}
