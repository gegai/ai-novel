/**
 * 全局应用布局。
 *
 * 结构：
 * ┌────────────────────────────┐
 * │       TopNav               │ 52px
 * ├──────────┬─────────────────┤
 * │ Sidebar  │  <Outlet />     │
 * │ 220px    │  主内容区       │
 * └──────────┴─────────────────┘
 *
 * 侧边栏内容根据是否在项目内动态变化：
 * - 项目列表页：显示全局导航（项目/设置/Prompt）
 * - 项目详情页：显示项目内导航（章节/大纲/角色等）
 */
import { useState } from 'react'
import { NavLink, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { useAuthStore } from '@/features/auth/store'
import { PromptEditor } from '@/features/prompts/PromptEditor'
import styles from './AppLayout.module.css'

// 懒加载页面组件（减小首屏体积）
import { lazy, Suspense } from 'react'
const ProjectListPage = lazy(() =>
  import('@/features/projects/ProjectListPage').then((m) => ({ default: m.ProjectListPage })),
)
const ProjectDetailLayout = lazy(() =>
  import('@/features/projects/ProjectDetailLayout').then((m) => ({
    default: m.ProjectDetailLayout,
  })),
)
const SettingsPage = lazy(() =>
  import('@/features/settings/SettingsPage').then((m) => ({ default: m.SettingsPage })),
)
const InspirationPage = lazy(() =>
  import('@/features/inspiration/InspirationPage').then((m) => ({ default: m.InspirationPage })),
)

export function AppLayout() {
  const [darkMode, setDarkMode] = useState(false)
  const logout = useAuthStore((s) => s.logout)
  const navigate = useNavigate()

  const toggleTheme = () => {
    setDarkMode((d) => !d)
    document.documentElement.setAttribute('data-theme', darkMode ? '' : 'dark')
  }

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className={styles.root}>
      {/* ── 顶部导航栏 ── */}
      <header className={styles.topnav}>
        <div className={styles.logo}>
          <span className={styles.logoMain}>墨</span>
          <span className={styles.logoAccent}>写</span>
        </div>
        <nav className={styles.navLinks}>
          <NavLink
            to="/"
            end
            className={({ isActive }) => `${styles.navLink} ${isActive ? styles.navActive : ''}`}
          >
            作品
          </NavLink>
          <NavLink
            to="/inspiration"
            className={({ isActive }) => `${styles.navLink} ${isActive ? styles.navActive : ''}`}
          >
            灵感
          </NavLink>
          <NavLink
            to="/prompts"
            className={({ isActive }) => `${styles.navLink} ${isActive ? styles.navActive : ''}`}
          >
            Prompt
          </NavLink>
          <NavLink
            to="/settings"
            className={({ isActive }) => `${styles.navLink} ${isActive ? styles.navActive : ''}`}
          >
            设置
          </NavLink>
        </nav>
        <div className={styles.navRight}>
          <button className={styles.iconBtn} onClick={toggleTheme} title="切换主题">
            {darkMode ? '☀' : '☽'}
          </button>
          <button className={styles.iconBtn} onClick={handleLogout} title="退出登录">
            ⎋
          </button>
        </div>
      </header>

      {/* ── 主内容区 ── */}
      <main className={styles.main}>
        <Suspense fallback={<div className={styles.loading}>加载中...</div>}>
          <Routes>
            <Route index element={<ProjectListPage />} />
            <Route path="projects/:projectId/*" element={<ProjectDetailLayout />} />
            <Route path="inspiration" element={<InspirationPage />} />
            <Route path="prompts" element={<PromptEditor />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </main>
    </div>
  )
}
