/**
 * 项目列表页（首页）。
 */
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiFetch } from '@/api/client'
import styles from './ProjectListPage.module.css'

interface Project {
  id: string
  title: string
  genre: string | null
  description: string | null
  current_words: number
  target_words: number
  status: string
  updated_at: string
}

/** 字数格式化：1234 → 1.2K，12345 → 1.2W */
function formatWords(n: number): string {
  if (n < 1000) return String(n)
  if (n < 10000) return (n / 1000).toFixed(1).replace(/\.0$/, '') + 'K'
  return (n / 10000).toFixed(1).replace(/\.0$/, '') + 'W'
}

export function ProjectListPage() {
  const navigate = useNavigate()
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [showForm, setShowForm] = useState(false)

  // 新建项目表单状态
  const [form, setForm] = useState({ title: '', genre: '', description: '' })

  useEffect(() => {
    apiFetch<Project[]>('/projects')
      .then(setProjects)
      .finally(() => setLoading(false))
  }, [])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.title.trim()) return
    setCreating(true)
    try {
      const project = await apiFetch<Project>('/projects', {
        method: 'POST',
        body: JSON.stringify(form),
      })
      navigate(`/projects/${project.id}`)
    } finally {
      setCreating(false)
    }
  }

  const handleDelete = async (id: string, title: string) => {
    if (!confirm(`确认删除《${title}》？此操作不可撤销。`)) return
    await apiFetch(`/projects/${id}`, { method: 'DELETE' })
    setProjects((prev) => prev.filter((p) => p.id !== id))
  }

  if (loading) {
    return <div className={styles.center}>加载中...</div>
  }

  return (
    <div className={styles.root}>
      {/* ── 顶部标题栏 ── */}
      <div className={styles.header}>
        <div>
          <h1 className={styles.title}>我的作品</h1>
          <p className={styles.sub}>{projects.length} 部作品</p>
        </div>
        <div className={styles.headerActions}>
          <button
            className={styles.btnInspiration}
            onClick={() => navigate('/inspiration')}
          >
            ✦ 灵感模式
          </button>
          <button className={styles.btnCreate} onClick={() => setShowForm(true)}>
            + 新建作品
          </button>
        </div>
      </div>

      {/* ── 新建表单（内嵌展开式）── */}
      {showForm && (
        <div className={styles.formCard}>
          <form onSubmit={handleCreate} className={styles.form}>
            <h2 className={styles.formTitle}>新建作品</h2>
            <div className={styles.formRow}>
              <div className={styles.field}>
                <label className={styles.label}>作品名称 *</label>
                <input
                  className={styles.input}
                  value={form.title}
                  onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
                  placeholder="输入作品名称"
                  autoFocus
                  required
                />
              </div>
              <div className={styles.field}>
                <label className={styles.label}>类型</label>
                <input
                  className={styles.input}
                  value={form.genre}
                  onChange={(e) => setForm((f) => ({ ...f, genre: e.target.value }))}
                  placeholder="如：玄幻、都市、科幻"
                />
              </div>
            </div>
            <div className={styles.field}>
              <label className={styles.label}>简介</label>
              <textarea
                className={styles.textarea}
                value={form.description}
                onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                placeholder="一句话描述故事核心..."
                rows={2}
              />
            </div>
            <div className={styles.formActions}>
              <button
                type="button"
                className={styles.btnCancel}
                onClick={() => setShowForm(false)}
              >
                取消
              </button>
              <button type="submit" className={styles.btnSubmit} disabled={creating}>
                {creating ? '创建中...' : '创建'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* ── 项目列表 ── */}
      {projects.length === 0 && !showForm ? (
        <div className={styles.empty}>
          <p>还没有任何作品</p>
          <button className={styles.btnCreate} onClick={() => setShowForm(true)}>
            创建第一部作品
          </button>
        </div>
      ) : (
        <div className={styles.grid}>
          {projects.map((p) => (
            <div
              key={p.id}
              className={styles.card}
              onClick={() => navigate(`/projects/${p.id}`)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => e.key === 'Enter' && navigate(`/projects/${p.id}`)}
            >
              {/* 状态色条 */}
              <div
                className={styles.statusBar}
                data-status={p.status}
              />

              <div className={styles.cardBody}>
                <div className={styles.cardHeader}>
                  <h2 className={styles.cardTitle}>{p.title}</h2>
                  {p.genre && (
                    <span className={styles.genreTag}>{p.genre}</span>
                  )}
                </div>

                {p.description && (
                  <p className={styles.cardDesc}>{p.description}</p>
                )}

                <div className={styles.cardMeta}>
                  <span className={styles.wordCount}>
                    {formatWords(p.current_words)}字
                    {p.target_words > 0 && (
                      <span className={styles.target}>
                        {' '}/ {formatWords(p.target_words)}字
                      </span>
                    )}
                  </span>

                  {/* 进度条 */}
                  {p.target_words > 0 && (
                    <div className={styles.progressTrack}>
                      <div
                        className={styles.progressFill}
                        style={{
                          width: `${Math.min(
                            (p.current_words / p.target_words) * 100,
                            100,
                          )}%`,
                        }}
                      />
                    </div>
                  )}

                  <button
                    className={styles.deleteBtn}
                    onClick={(e) => {
                      e.stopPropagation()
                      handleDelete(p.id, p.title)
                    }}
                    title="删除作品"
                  >
                    ×
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
