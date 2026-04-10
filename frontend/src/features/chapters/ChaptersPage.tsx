/**
 * 章节管理页面。
 *
 * 功能：
 * - 章节列表（按序号排列，显示状态/字数）
 * - 新建章节
 * - 单章 AI 流式生成（SSE 进度条）
 * - 批量生成入口
 */
import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { apiFetch, apiStream, type SseEvent } from '@/api/client'
import styles from './ChaptersPage.module.css'

interface Chapter {
  id: string
  chapter_number: number
  title: string
  content: string | null
  word_count: number
  status: string  // draft / generated / published
  outline_id: string | null
}

/** 生成进度状态 */
interface GenerationState {
  chapterId: string
  progress: number
  message: string
  content: string
  done: boolean
  error: string | null
}

export function ChaptersPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const [chapters, setChapters] = useState<Chapter[]>([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [newTitle, setNewTitle] = useState('')
  const [showNew, setShowNew] = useState(false)

  // 正在生成的章节状态（同时只允许一章生成）
  const [generating, setGenerating] = useState<GenerationState | null>(null)
  const abortRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    if (!projectId) return
    apiFetch<Chapter[]>(`/chapters/project/${projectId}`)
      .then(setChapters)
      .finally(() => setLoading(false))
  }, [projectId])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newTitle.trim() || !projectId) return
    setCreating(true)
    try {
      const chapter = await apiFetch<Chapter>('/chapters', {
        method: 'POST',
        body: JSON.stringify({ title: newTitle, project_id: projectId, chapter_number: 0 }),
      })
      setChapters((prev) => [...prev, chapter])
      setNewTitle('')
      setShowNew(false)
    } finally {
      setCreating(false)
    }
  }

  const handleDelete = async (id: string) => {
    if (!confirm('确认删除这一章？')) return
    await apiFetch(`/chapters/${id}`, { method: 'DELETE' })
    setChapters((prev) => prev.filter((c) => c.id !== id))
  }

  /** 启动单章 SSE 流式生成 */
  const handleGenerate = async (chapter: Chapter) => {
    if (generating) return  // 已有生成任务

    setGenerating({
      chapterId: chapter.id,
      progress: 0,
      message: '准备生成...',
      content: '',
      done: false,
      error: null,
    })

    let cancelled = false
    abortRef.current = () => { cancelled = true }

    try {
      for await (const event of apiStream<SseEvent>(
        `/chapters/${chapter.id}/generate`,
      )) {
        if (cancelled) break

        if (event.type === 'progress') {
          setGenerating((prev) =>
            prev ? { ...prev, progress: event.progress, message: event.message } : null,
          )
        } else if (event.type === 'chunk') {
          setGenerating((prev) =>
            prev ? { ...prev, content: prev.content + event.content } : null,
          )
        } else if (event.type === 'done') {
          setGenerating((prev) =>
            prev ? { ...prev, progress: 100, done: true } : null,
          )
          // 刷新章节列表，更新字数和状态
          const updated = await apiFetch<Chapter>(`/chapters/${chapter.id}`)
          setChapters((prev) =>
            prev.map((c) => (c.id === chapter.id ? updated : c)),
          )
          setTimeout(() => setGenerating(null), 1500)
        } else if (event.type === 'error') {
          setGenerating((prev) =>
            prev ? { ...prev, error: event.message, done: true } : null,
          )
          setTimeout(() => setGenerating(null), 3000)
        }
      }
    } catch (err) {
      setGenerating((prev) =>
        prev ? { ...prev, error: String(err), done: true } : null,
      )
      setTimeout(() => setGenerating(null), 3000)
    }
  }

  const handleAbort = () => {
    abortRef.current?.()
    setGenerating(null)
  }

  const statusLabel: Record<string, string> = {
    draft: '草稿',
    generated: '已生成',
    published: '已发布',
  }

  if (loading) return <div className={styles.loading}>加载中...</div>

  return (
    <div className={styles.root}>
      {/* 顶部工具栏 */}
      <div className={styles.toolbar}>
        <div>
          <h2 className={styles.title}>章节管理</h2>
          <p className={styles.sub}>
            共 {chapters.length} 章 · 已生成 {chapters.filter((c) => c.status !== 'draft').length} 章
          </p>
        </div>
        <button className={styles.btnCreate} onClick={() => setShowNew(true)}>
          + 新建章节
        </button>
      </div>

      {/* 新建章节表单 */}
      {showNew && (
        <form onSubmit={handleCreate} className={styles.newForm}>
          <input
            className={styles.input}
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="章节标题"
            autoFocus
          />
          <button type="submit" className={styles.btnSubmit} disabled={creating}>
            {creating ? '创建中...' : '创建'}
          </button>
          <button type="button" className={styles.btnCancel} onClick={() => setShowNew(false)}>
            取消
          </button>
        </form>
      )}

      {/* 生成进度覆盖层 */}
      {generating && (
        <div className={styles.genOverlay}>
          <div className={styles.genCard}>
            <div className={styles.genHeader}>
              <span>{generating.message}</span>
              <button onClick={handleAbort} className={styles.btnAbort}>取消</button>
            </div>
            <div className={styles.progressTrack}>
              <div
                className={styles.progressFill}
                style={{ width: `${generating.progress}%` }}
              />
            </div>
            {generating.error && (
              <p className={styles.genError}>{generating.error}</p>
            )}
            {generating.content && (
              <div className={styles.genPreview}>
                {generating.content.slice(-300)}
              </div>
            )}
          </div>
        </div>
      )}

      {/* 章节列表 */}
      {chapters.length === 0 ? (
        <div className={styles.empty}>还没有章节，点击「新建章节」开始创作</div>
      ) : (
        <div className={styles.list}>
          {chapters.map((chapter) => {
            const isGenerating = generating?.chapterId === chapter.id

            return (
              <div
                key={chapter.id}
                className={`${styles.item} ${isGenerating ? styles.itemGenerating : ''}`}
                data-status={chapter.status}
              >
                {/* 左侧状态条 */}
                <div className={styles.statusBar} data-status={chapter.status} />

                <div className={styles.itemMain}>
                  <div className={styles.itemHeader}>
                    <span className={styles.chNum}>第 {chapter.chapter_number} 章</span>
                    <span className={styles.chTitle}>{chapter.title}</span>
                    <span
                      className={styles.chStatus}
                      data-status={chapter.status}
                    >
                      {statusLabel[chapter.status] ?? chapter.status}
                    </span>
                  </div>

                  {chapter.word_count > 0 && (
                    <p className={styles.wordCount}>{chapter.word_count.toLocaleString()} 字</p>
                  )}

                  {chapter.content && (
                    <p className={styles.preview}>
                      {chapter.content.slice(0, 80)}...
                    </p>
                  )}
                </div>

                {/* 操作按钮 */}
                <div className={styles.itemActions}>
                  <button
                    className={styles.btnGen}
                    onClick={() => handleGenerate(chapter)}
                    disabled={!!generating}
                    title={chapter.status === 'draft' ? '生成章节' : '重新生成'}
                  >
                    {chapter.status === 'draft' ? '生成' : '重生成'}
                  </button>
                  <button
                    className={styles.btnDel}
                    onClick={() => handleDelete(chapter.id)}
                    title="删除章节"
                  >
                    ×
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
