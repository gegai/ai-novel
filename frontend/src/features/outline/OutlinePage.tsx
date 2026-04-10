/**
 * 大纲管理页。
 *
 * 功能：
 * - 大纲列表（可手动排序）
 * - AI 流式生成大纲
 * - 展开单条大纲为多章节
 * - 手动创建/编辑/删除大纲条目
 */
import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { apiFetch, apiStream, type SseEvent } from '@/api/client'
import styles from './OutlinePage.module.css'

interface Outline {
  id: string
  title: string
  content: string | null
  order_index: number
  structure: string | null
}

export function OutlinePage() {
  const { projectId } = useParams<{ projectId: string }>()
  const [outlines, setOutlines] = useState<Outline[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Outline | null>(null)
  const [editing, setEditing] = useState(false)
  const [editForm, setEditForm] = useState({ title: '', content: '' })

  // AI 生成状态
  const [generating, setGenerating] = useState(false)
  const [genProgress, setGenProgress] = useState(0)
  const [genMsg, setGenMsg] = useState('')
  const [genStream, setGenStream] = useState('')

  // 展开大纲状态
  const [expanding, setExpanding] = useState<string | null>(null)
  const [expandMsg, setExpandMsg] = useState('')

  const load = async () => {
    if (!projectId) return
    const data = await apiFetch<Outline[]>(`/outlines/project/${projectId}`)
    setOutlines(data.sort((a, b) => a.order_index - b.order_index))
  }

  useEffect(() => {
    load().finally(() => setLoading(false))
  }, [projectId])

  // AI 生成大纲
  const handleAIGenerate = async () => {
    setGenerating(true)
    setGenProgress(0)
    setGenMsg('准备中...')
    setGenStream('')
    try {
      for await (const event of apiStream<SseEvent & { count?: number }>(
        '/outlines/generate',
        { project_id: projectId, target_count: 20 },
      )) {
        if (event.type === 'progress') {
          setGenProgress(event.progress)
          setGenMsg(event.message)
        } else if (event.type === 'chunk') {
          setGenStream((p) => p + event.content)
        } else if (event.type === 'done') {
          setGenMsg(`已生成 ${event.count ?? 0} 条大纲`)
          await load()
        } else if (event.type === 'error') {
          setGenMsg(`错误：${event.message}`)
        }
      }
    } finally {
      setGenerating(false)
    }
  }

  // 展开单条大纲为多章节
  const handleExpand = async (outline: Outline) => {
    setExpanding(outline.id)
    setExpandMsg('AI 规划章节...')
    try {
      for await (const event of apiStream<SseEvent & { chapter_numbers?: number[] }>(
        `/outlines/${outline.id}/expand?target_chapters=3`,
      )) {
        if (event.type === 'progress') setExpandMsg(event.message)
        else if (event.type === 'done') {
          const nums = event.chapter_numbers
          setExpandMsg(`已创建第 ${nums?.join('、') ?? ''} 章`)
        } else if (event.type === 'error') {
          setExpandMsg(`错误：${event.message}`)
        }
      }
    } finally {
      setExpanding(null)
    }
  }

  // 创建大纲条目
  const handleCreate = async () => {
    const title = prompt('大纲标题：')
    if (!title) return
    await apiFetch('/outlines', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, title, content: '' }),
    })
    await load()
  }

  // 保存编辑
  const handleSave = async () => {
    if (!selected) return
    await apiFetch(`/outlines/${selected.id}`, {
      method: 'PATCH',
      body: JSON.stringify(editForm),
    })
    setEditing(false)
    await load()
    // 刷新 selected
    setSelected((prev) => prev ? { ...prev, ...editForm } : null)
  }

  // 删除大纲
  const handleDelete = async (id: string, title: string) => {
    if (!confirm(`删除大纲"${title}"？`)) return
    await apiFetch(`/outlines/${id}`, { method: 'DELETE' })
    if (selected?.id === id) setSelected(null)
    await load()
  }

  if (loading) return <div className={styles.loading}>加载大纲...</div>

  return (
    <div className={styles.root}>
      {/* ── 左栏：大纲列表 ── */}
      <div className={styles.list}>
        <div className={styles.listHeader}>
          <span className={styles.listTitle}>大纲 ({outlines.length})</span>
          <div className={styles.listActions}>
            <button
              className={styles.iconBtn}
              onClick={handleAIGenerate}
              disabled={generating}
              title="AI 生成大纲"
            >
              ✦
            </button>
            <button className={styles.iconBtn} onClick={handleCreate} title="手动添加">
              +
            </button>
          </div>
        </div>

        {/* AI 生成进度 */}
        {generating && (
          <div className={styles.genArea}>
            <div className={styles.genBar}>
              <div className={styles.genFill} style={{ width: `${genProgress}%` }} />
            </div>
            <div className={styles.genMsg}>{genMsg}</div>
          </div>
        )}
        {!generating && genMsg && (
          <div className={styles.genDone}>{genMsg}</div>
        )}

        {/* 展开反馈 */}
        {expandMsg && (
          <div className={styles.expandMsg}>{expandMsg}</div>
        )}

        {outlines.length === 0 && !generating ? (
          <div className={styles.empty}>
            <p>暂无大纲</p>
            <button className={styles.btnAI} onClick={handleAIGenerate}>AI 一键生成</button>
          </div>
        ) : (
          outlines.map((o, idx) => (
            <div
              key={o.id}
              className={`${styles.outlineItem} ${selected?.id === o.id ? styles.outlineActive : ''}`}
              onClick={() => { setSelected(o); setEditing(false) }}
            >
              <div className={styles.outlineIdx}>{String(idx + 1).padStart(2, '0')}</div>
              <div className={styles.outlineBody}>
                <div className={styles.outlineTitle}>{o.title}</div>
                {o.content && (
                  <div className={styles.outlinePreview}>{o.content.slice(0, 60)}...</div>
                )}
              </div>
            </div>
          ))
        )}
      </div>

      {/* ── 右栏：大纲详情 ── */}
      <div className={styles.detail}>
        {selected ? (
          <>
            <div className={styles.detailHeader}>
              {editing ? (
                <input
                  className={styles.titleInput}
                  value={editForm.title}
                  onChange={(e) => setEditForm((f) => ({ ...f, title: e.target.value }))}
                  autoFocus
                />
              ) : (
                <h2 className={styles.detailTitle}>{selected.title}</h2>
              )}
              <div className={styles.detailActions}>
                {!editing ? (
                  <>
                    <button
                      className={styles.btnExpand}
                      onClick={() => handleExpand(selected)}
                      disabled={!!expanding}
                      title="展开为多个章节"
                    >
                      {expanding === selected.id ? '展开中...' : '展开为章节'}
                    </button>
                    <button
                      className={styles.btnEdit}
                      onClick={() => { setEditing(true); setEditForm({ title: selected.title, content: selected.content ?? '' }) }}
                    >
                      编辑
                    </button>
                    <button
                      className={styles.btnDel}
                      onClick={() => handleDelete(selected.id, selected.title)}
                    >
                      删除
                    </button>
                  </>
                ) : (
                  <>
                    <button className={styles.btnCancel} onClick={() => setEditing(false)}>取消</button>
                    <button className={styles.btnSave} onClick={handleSave}>保存</button>
                  </>
                )}
              </div>
            </div>

            <div className={styles.detailBody}>
              {editing ? (
                <textarea
                  className={styles.editor}
                  value={editForm.content}
                  onChange={(e) => setEditForm((f) => ({ ...f, content: e.target.value }))}
                  placeholder="大纲内容、关键事件、情感基调..."
                />
              ) : (
                <div className={styles.content}>
                  {selected.content || <span className={styles.noContent}>暂无内容，点击编辑</span>}
                </div>
              )}

              {/* 结构数据展示 */}
              {!editing && selected.structure && (() => {
                try {
                  const s = JSON.parse(selected.structure)
                  return (
                    <div className={styles.structure}>
                      {s.key_events?.length > 0 && (
                        <div className={styles.structSection}>
                          <div className={styles.structLabel}>关键事件</div>
                          {s.key_events.map((e: string, i: number) => (
                            <div key={i} className={styles.structItem}>· {e}</div>
                          ))}
                        </div>
                      )}
                      {s.character_focus && (
                        <div className={styles.structSection}>
                          <div className={styles.structLabel}>聚焦角色</div>
                          <div className={styles.structItem}>{s.character_focus}</div>
                        </div>
                      )}
                      {s.emotional_tone && (
                        <div className={styles.structSection}>
                          <div className={styles.structLabel}>情感基调</div>
                          <div className={styles.structItem}>{s.emotional_tone}</div>
                        </div>
                      )}
                    </div>
                  )
                } catch {
                  return null
                }
              })()}
            </div>
          </>
        ) : (
          <div className={styles.noSelection}>← 选择大纲条目查看详情</div>
        )}
      </div>

      {/* AI 生成流式预览（右下角浮动） */}
      {generating && genStream && (
        <div className={styles.streamPreview}>
          <div className={styles.streamLabel}>AI 生成预览</div>
          <div className={styles.streamText}>{genStream.slice(-500)}</div>
        </div>
      )}
    </div>
  )
}
