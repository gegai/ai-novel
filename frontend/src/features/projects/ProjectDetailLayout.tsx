/**
 * 项目详情布局（嵌套路由）。
 *
 * 左侧：项目内导航（章节/大纲/角色/世界观/伏笔/分析）
 * 右侧：<Outlet /> 渲染具体页面
 */
import { useEffect, useState } from 'react'
import {
  NavLink,
  Navigate,
  Outlet,
  Route,
  Routes,
  useNavigate,
  useParams,
} from 'react-router-dom'
import { apiFetch } from '@/api/client'
import { ChaptersPage } from '@/features/chapters/ChaptersPage'
import { CharactersPage } from '@/features/characters/CharactersPage'
import { ForeshadowsPage } from '@/features/foreshadows/ForeshadowsPage'
import { OutlinePage } from '@/features/outline/OutlinePage'
import { WorldSettingPage } from './WorldSettingPage'
import { WritingStylesPage } from '@/features/writing-styles/WritingStylesPage'
import { CareersPage } from '@/features/careers/CareersPage'
import { AnalysisPage } from '@/features/analysis/AnalysisPage'
import styles from './ProjectDetailLayout.module.css'

interface Project {
  id: string
  title: string
  genre: string | null
  current_words: number
  target_words: number
  wizard_status: string
}

/** 侧边栏导航项配置 */
const NAV_ITEMS = [
  { section: '创作' },
  { to: 'chapters', label: '章节管理', icon: '≡' },
  { to: 'outline', label: '大纲', icon: '◎' },
  { to: 'writing-styles', label: '写作风格', icon: '✍' },
  { section: '角色' },
  { to: 'characters', label: '角色档案', icon: '♟' },
  { to: 'careers', label: '职业体系', icon: '✦' },
  { section: '世界' },
  { to: 'world', label: '世界观', icon: '◈' },
  { section: '分析' },
  { to: 'foreshadows', label: '伏笔管理', icon: '⚡' },
  { to: 'analysis', label: '章节分析', icon: '≋' },
]

export function ProjectDetailLayout() {
  const { projectId } = useParams<{ projectId: string }>()
  const navigate = useNavigate()
  const [project, setProject] = useState<Project | null>(null)

  useEffect(() => {
    if (!projectId) return
    apiFetch<Project>(`/projects/${projectId}`).then(setProject).catch(() => {
      navigate('/', { replace: true })
    })
  }, [projectId])

  if (!project) {
    return <div className={styles.loading}>加载项目...</div>
  }

  const progressPct =
    project.target_words > 0
      ? Math.min((project.current_words / project.target_words) * 100, 100)
      : 0

  const formatWords = (n: number) => {
    if (n < 10000) return n.toLocaleString() + '字'
    return (n / 10000).toFixed(1) + 'W字'
  }

  return (
    <div className={styles.root}>
      {/* ── 左侧导航 ── */}
      <aside className={styles.sidebar}>
        {/* 项目信息 */}
        <div className={styles.projectInfo}>
          <button
            className={styles.backBtn}
            onClick={() => navigate('/')}
            title="返回项目列表"
          >
            ← 返回
          </button>
          <h2 className={styles.projectTitle}>{project.title}</h2>
          <div className={styles.projectMeta}>
            {project.genre && (
              <span className={styles.genreTag}>{project.genre}</span>
            )}
            <span className={styles.wordCount}>{formatWords(project.current_words)}</span>
          </div>
          {/* 进度条 */}
          {project.target_words > 0 && (
            <div className={styles.progressWrap}>
              <div className={styles.progressTrack}>
                <div
                  className={styles.progressFill}
                  style={{ width: `${progressPct}%` }}
                />
              </div>
              <span className={styles.progressPct}>{progressPct.toFixed(0)}%</span>
            </div>
          )}
        </div>

        {/* 导航菜单 */}
        <nav className={styles.nav}>
          {NAV_ITEMS.map((item, i) => {
            if ('section' in item) {
              return (
                <div key={i} className={styles.navSection}>
                  {item.section}
                </div>
              )
            }
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `${styles.navItem} ${isActive ? styles.navActive : ''}`
                }
              >
                <span className={styles.navIcon}>{item.icon}</span>
                {item.label}
              </NavLink>
            )
          })}
        </nav>
      </aside>

      {/* ── 右侧内容区 ── */}
      <div className={styles.content}>
        <Routes>
          <Route index element={<Navigate to="chapters" replace />} />
          <Route path="chapters" element={<ChaptersPage />} />
          <Route path="outline" element={<OutlinePage />} />
          <Route path="writing-styles" element={<WritingStylesPage />} />
          <Route path="characters" element={<CharactersPage />} />
          <Route path="careers" element={<CareersPage />} />
          <Route path="world" element={<WorldSettingPage />} />
          <Route path="foreshadows" element={<ForeshadowsPage />} />
          <Route path="analysis" element={<AnalysisPage />} />
        </Routes>
      </div>
    </div>
  )
}

/** 占位页面（各功能页面后续独立实现） */
function PlaceholderPage({ name }: { name: string }) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100%',
        color: 'var(--ink-30)',
        fontSize: 16,
        fontFamily: 'var(--font-serif)',
      }}
    >
      {name} — 开发中
    </div>
  )
}
