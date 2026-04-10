/**
 * 角色档案页。
 *
 * 功能：
 * - 角色卡片列表（主角/配角/反派分组）
 * - 创建/编辑/删除角色
 * - AI 批量生成角色（SSE）
 */
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { apiFetch, apiStream, type SseEvent } from '@/api/client'
import styles from './CharactersPage.module.css'

interface Character {
  id: string
  name: string
  age: string | null
  gender: string | null
  role_type: string | null
  personality: string | null
  background: string | null
  appearance: string | null
  is_organization: boolean
}

const ROLE_LABELS: Record<string, string> = {
  protagonist: '主角',
  supporting: '配角',
  antagonist: '反派',
}

const ROLE_ORDER = ['protagonist', 'antagonist', 'supporting']

export function CharactersPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const [characters, setCharacters] = useState<Character[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Character | null>(null)
  const [editing, setEditing] = useState(false)
  const [showCreate, setShowCreate] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [genLog, setGenLog] = useState('')

  // 新建/编辑表单
  const [form, setForm] = useState<Partial<Character>>({})

  const load = async () => {
    if (!projectId) return
    const data = await apiFetch<Character[]>(`/characters/project/${projectId}`)
    setCharacters(data)
  }

  useEffect(() => {
    load().finally(() => setLoading(false))
  }, [projectId])

  const grouped = ROLE_ORDER.reduce<Record<string, Character[]>>((acc, role) => {
    acc[role] = characters.filter((c) => (c.role_type ?? 'supporting') === role)
    return acc
  }, {})

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    await apiFetch('/characters', {
      method: 'POST',
      body: JSON.stringify({ ...form, project_id: projectId }),
    })
    setShowCreate(false)
    setForm({})
    await load()
  }

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selected) return
    const updated = await apiFetch<Character>(`/characters/${selected.id}`, {
      method: 'PATCH',
      body: JSON.stringify(form),
    })
    setSelected(updated)
    setEditing(false)
    await load()
  }

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`删除角色"${name}"？`)) return
    await apiFetch(`/characters/${id}`, { method: 'DELETE' })
    if (selected?.id === id) setSelected(null)
    await load()
  }

  const handleAIGenerate = async () => {
    setGenerating(true)
    setGenLog('')
    try {
      for await (const event of apiStream<SseEvent & { names?: string[] }>(
        `/characters/generate`,
        { project_id: projectId, count: 5 },
      )) {
        if (event.type === 'progress') setGenLog(event.message)
        else if (event.type === 'done') {
          const names = (event as any).names as string[] | undefined
          setGenLog(`已生成角色：${names?.join('、') ?? ''}`)
          await load()
        } else if (event.type === 'error') {
          setGenLog(`错误：${event.message}`)
        }
      }
    } finally {
      setGenerating(false)
    }
  }

  if (loading) return <div className={styles.loading}>加载角色...</div>

  return (
    <div className={styles.root}>
      {/* ── 左栏：角色列表 ── */}
      <div className={styles.list}>
        <div className={styles.listHeader}>
          <span className={styles.listTitle}>角色档案</span>
          <div className={styles.listActions}>
            <button
              className={styles.iconBtn}
              onClick={handleAIGenerate}
              disabled={generating}
              title="AI 批量生成角色"
            >
              ✦
            </button>
            <button
              className={styles.iconBtn}
              onClick={() => { setShowCreate(true); setForm({ role_type: 'supporting' }) }}
              title="手动添加角色"
            >
              +
            </button>
          </div>
        </div>

        {generating && (
          <div className={styles.genBanner}>{genLog || 'AI 生成中...'}</div>
        )}
        {!generating && genLog && (
          <div className={styles.genBanner} style={{ color: 'var(--success, #4a7c59)' }}>
            {genLog}
          </div>
        )}

        {ROLE_ORDER.map((role) => {
          const group = grouped[role] ?? []
          if (group.length === 0) return null
          return (
            <div key={role}>
              <div className={styles.groupLabel}>{ROLE_LABELS[role]}</div>
              {group.map((c) => (
                <div
                  key={c.id}
                  className={`${styles.charItem} ${selected?.id === c.id ? styles.charActive : ''}`}
                  onClick={() => { setSelected(c); setEditing(false) }}
                >
                  <div className={`${styles.avatar} ${styles[role]}`}>
                    {c.name.slice(0, 1)}
                  </div>
                  <div className={styles.charInfo}>
                    <div className={styles.charName}>{c.name}</div>
                    <div className={styles.charAge}>
                      {[c.gender, c.age ? c.age + '岁' : null].filter(Boolean).join(' · ')}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )
        })}

        {characters.length === 0 && !generating && (
          <div className={styles.empty}>
            <p>暂无角色</p>
            <button className={styles.btnAI} onClick={handleAIGenerate}>
              AI 一键生成
            </button>
          </div>
        )}
      </div>

      {/* ── 右栏：角色详情 / 表单 ── */}
      <div className={styles.detail}>
        {/* 新建表单 */}
        {showCreate && (
          <CharacterForm
            title="新建角色"
            form={form}
            onFormChange={setForm}
            onSubmit={handleCreate}
            onCancel={() => setShowCreate(false)}
          />
        )}

        {/* 角色详情 / 编辑 */}
        {!showCreate && selected && (
          editing ? (
            <CharacterForm
              title={`编辑：${selected.name}`}
              form={form}
              onFormChange={setForm}
              onSubmit={handleUpdate}
              onCancel={() => setEditing(false)}
            />
          ) : (
            <CharacterDetail
              character={selected}
              onEdit={() => { setEditing(true); setForm(selected) }}
              onDelete={() => handleDelete(selected.id, selected.name)}
            />
          )
        )}

        {!showCreate && !selected && (
          <div className={styles.noSelection}>← 选择角色查看详情</div>
        )}
      </div>
    </div>
  )
}

// ── 子组件：角色详情展示 ──────────────────────────────────────

function CharacterDetail({
  character: c,
  onEdit,
  onDelete,
}: {
  character: Character
  onEdit: () => void
  onDelete: () => void
}) {
  return (
    <div className={styles.charDetail}>
      <div className={styles.charDetailHeader}>
        <div className={`${styles.avatarLg} ${styles[c.role_type ?? 'supporting']}`}>
          {c.name.slice(0, 1)}
        </div>
        <div>
          <h2 className={styles.charDetailName}>{c.name}</h2>
          <div className={styles.charDetailRole}>
            {ROLE_LABELS[c.role_type ?? 'supporting']}
            {c.gender && ` · ${c.gender}`}
            {c.age && ` · ${c.age}岁`}
          </div>
        </div>
        <div className={styles.charDetailActions}>
          <button className={styles.btnEdit} onClick={onEdit}>编辑</button>
          <button className={styles.btnDel} onClick={onDelete}>删除</button>
        </div>
      </div>

      {c.personality && (
        <div className={styles.field}>
          <div className={styles.fieldLabel}>性格特点</div>
          <div className={styles.fieldValue}>{c.personality}</div>
        </div>
      )}
      {c.background && (
        <div className={styles.field}>
          <div className={styles.fieldLabel}>背景故事</div>
          <div className={styles.fieldValue}>{c.background}</div>
        </div>
      )}
      {c.appearance && (
        <div className={styles.field}>
          <div className={styles.fieldLabel}>外貌描述</div>
          <div className={styles.fieldValue}>{c.appearance}</div>
        </div>
      )}
    </div>
  )
}

// ── 子组件：角色表单 ──────────────────────────────────────────

function CharacterForm({
  title,
  form,
  onFormChange,
  onSubmit,
  onCancel,
}: {
  title: string
  form: Partial<Character>
  onFormChange: (f: Partial<Character>) => void
  onSubmit: (e: React.FormEvent) => void
  onCancel: () => void
}) {
  const set = (k: keyof Character, v: string) => onFormChange({ ...form, [k]: v })

  return (
    <form className={styles.form} onSubmit={onSubmit}>
      <div className={styles.formTitle}>{title}</div>

      <div className={styles.formRow}>
        <div className={styles.formField}>
          <label>角色名称 *</label>
          <input required value={form.name ?? ''} onChange={(e) => set('name', e.target.value)} />
        </div>
        <div className={styles.formField}>
          <label>角色类型</label>
          <select value={form.role_type ?? 'supporting'} onChange={(e) => set('role_type', e.target.value)}>
            <option value="protagonist">主角</option>
            <option value="supporting">配角</option>
            <option value="antagonist">反派</option>
          </select>
        </div>
      </div>

      <div className={styles.formRow}>
        <div className={styles.formField}>
          <label>性别</label>
          <input value={form.gender ?? ''} onChange={(e) => set('gender', e.target.value)} placeholder="男/女/未知" />
        </div>
        <div className={styles.formField}>
          <label>年龄</label>
          <input value={form.age ?? ''} onChange={(e) => set('age', e.target.value)} placeholder="如：25岁" />
        </div>
      </div>

      <div className={styles.formField}>
        <label>性格特点</label>
        <textarea rows={3} value={form.personality ?? ''} onChange={(e) => set('personality', e.target.value)} />
      </div>
      <div className={styles.formField}>
        <label>背景故事</label>
        <textarea rows={4} value={form.background ?? ''} onChange={(e) => set('background', e.target.value)} />
      </div>
      <div className={styles.formField}>
        <label>外貌描述</label>
        <textarea rows={3} value={form.appearance ?? ''} onChange={(e) => set('appearance', e.target.value)} />
      </div>

      <div className={styles.formActions}>
        <button type="button" className={styles.btnCancel} onClick={onCancel}>取消</button>
        <button type="submit" className={styles.btnSubmit}>保存</button>
      </div>
    </form>
  )
}
