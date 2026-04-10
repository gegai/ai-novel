/**
 * 伏笔管理页面。
 *
 * 三列看板视图：
 * - 已埋入（planted）
 * - 计划回收（planned）
 * - 已回收（resolved）
 */
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { apiFetch } from '@/api/client'
import styles from './ForeshadowsPage.module.css'

interface Foreshadow {
  id: string
  project_id: string
  title: string
  content: string
  hint_text: string | null
  status: string
  resolution_text: string | null
  planted_chapter_number: number | null
  planned_resolution_chapter: number | null
  is_long_term: boolean
  source_type: string
}

const STATUS_LABELS: Record<string, string> = {
  planted: '已埋入',
  planned: '计划回收',
  resolved: '已回收',
}

export function ForeshadowsPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const [foreshadows, setForeshadows] = useState<Foreshadow[]>([])
  const [loading, setLoading] = useState(true)
  const [showAdd, setShowAdd] = useState(false)
  const [resolving, setResolving] = useState<string | null>(null)  // 正在回收的 id
  const [resolutionText, setResolutionText] = useState('')

  // 新增表单
  const [form, setForm] = useState({ title: '', content: '', hint_text: '' })
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!projectId) return
    apiFetch<Foreshadow[]>(`/foreshadows/project/${projectId}`)
      .then(setForeshadows)
      .finally(() => setLoading(false))
  }, [projectId])

  const grouped = {
    planted: foreshadows.filter((f) => f.status === 'planted'),
    planned: foreshadows.filter((f) => f.status === 'planned'),
    resolved: foreshadows.filter((f) => f.status === 'resolved'),
  }

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.title.trim() || !projectId) return
    setSubmitting(true)
    try {
      const f = await apiFetch<Foreshadow>('/foreshadows', {
        method: 'POST',
        body: JSON.stringify({ ...form, project_id: projectId }),
      })
      setForeshadows((prev) => [f, ...prev])
      setForm({ title: '', content: '', hint_text: '' })
      setShowAdd(false)
    } finally {
      setSubmitting(false)
    }
  }

  const handleResolve = async (id: string) => {
    if (!resolutionText.trim()) return
    const updated = await apiFetch<Foreshadow>(`/foreshadows/${id}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ resolution_text: resolutionText }),
    })
    setForeshadows((prev) => prev.map((f) => (f.id === id ? updated : f)))
    setResolving(null)
    setResolutionText('')
  }

  const handleDelete = async (id: string) => {
    if (!confirm('确认删除这条伏笔？')) return
    await apiFetch(`/foreshadows/${id}`, { method: 'DELETE' })
    setForeshadows((prev) => prev.filter((f) => f.id !== id))
  }

  if (loading) return <div className={styles.loading}>加载中...</div>

  return (
    <div className={styles.root}>
      {/* 顶部 */}
      <div className={styles.header}>
        <div>
          <h2 className={styles.title}>伏笔管理</h2>
          <p className={styles.sub}>
            已埋 {grouped.planted.length} · 计划回收 {grouped.planned.length} · 已回收 {grouped.resolved.length}
          </p>
        </div>
        <button className={styles.btnAdd} onClick={() => setShowAdd(true)}>
          + 手动添加
        </button>
      </div>

      {/* 新增表单 */}
      {showAdd && (
        <form onSubmit={handleAdd} className={styles.addForm}>
          <div className={styles.formRow}>
            <input
              className={styles.input}
              value={form.title}
              onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
              placeholder="伏笔标题 *"
              required
              autoFocus
            />
          </div>
          <textarea
            className={styles.textarea}
            value={form.content}
            onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
            placeholder="伏笔内容描述..."
            rows={2}
          />
          <textarea
            className={styles.textarea}
            value={form.hint_text}
            onChange={(e) => setForm((f) => ({ ...f, hint_text: e.target.value }))}
            placeholder="原文暗示摘录（可选）"
            rows={2}
          />
          <div className={styles.formActions}>
            <button type="button" className={styles.btnCancel} onClick={() => setShowAdd(false)}>取消</button>
            <button type="submit" className={styles.btnSubmit} disabled={submitting}>
              {submitting ? '添加中...' : '添加'}
            </button>
          </div>
        </form>
      )}

      {/* 回收输入弹窗 */}
      {resolving && (
        <div className={styles.resolveDialog}>
          <div className={styles.resolveCard}>
            <h3 className={styles.resolveTitle}>回收伏笔</h3>
            <textarea
              className={styles.textarea}
              value={resolutionText}
              onChange={(e) => setResolutionText(e.target.value)}
              placeholder="描述伏笔是如何被揭示/回收的..."
              rows={3}
              autoFocus
            />
            <div className={styles.formActions}>
              <button className={styles.btnCancel} onClick={() => { setResolving(null); setResolutionText('') }}>取消</button>
              <button className={styles.btnSubmit} onClick={() => handleResolve(resolving)}>
                确认回收
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 三列看板 */}
      <div className={styles.kanban}>
        {(['planted', 'planned', 'resolved'] as const).map((col) => (
          <div key={col} className={styles.column}>
            <div className={styles.colHeader} data-status={col}>
              {STATUS_LABELS[col]}
              <span className={styles.colCount}>{grouped[col].length}</span>
            </div>
            <div className={styles.colBody}>
              {grouped[col].length === 0 ? (
                <p className={styles.colEmpty}>暂无</p>
              ) : (
                grouped[col].map((f) => (
                  <div key={f.id} className={styles.card}>
                    <div className={styles.cardHeader}>
                      <span className={styles.cardTitle}>{f.title}</span>
                      {f.is_long_term && <span className={styles.longTag}>长线</span>}
                      {f.source_type === 'auto' && (
                        <span className={styles.autoTag}>自动</span>
                      )}
                    </div>

                    <p className={styles.cardContent}>{f.content}</p>

                    {f.hint_text && (
                      <p className={styles.hintText}>「{f.hint_text}」</p>
                    )}

                    {f.resolution_text && (
                      <p className={styles.resolveText}>回收：{f.resolution_text}</p>
                    )}

                    <div className={styles.cardFooter}>
                      {f.planted_chapter_number && (
                        <span className={styles.chapterRef}>
                          第{f.planted_chapter_number}章埋入
                        </span>
                      )}
                      <div className={styles.cardActions}>
                        {f.status !== 'resolved' && (
                          <button
                            className={styles.btnResolve}
                            onClick={() => setResolving(f.id)}
                          >
                            回收
                          </button>
                        )}
                        <button
                          className={styles.btnDel}
                          onClick={() => handleDelete(f.id)}
                        >
                          ×
                        </button>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
