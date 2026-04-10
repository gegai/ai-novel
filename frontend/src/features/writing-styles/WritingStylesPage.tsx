/**
 * 写作风格管理页面。
 *
 * 左侧：风格列表（preset 系统预设 / custom 用户自定义）
 * 右侧：新建或编辑表单
 *
 * 风格是全局资源（无 project_id），prompt_content 会在章节生成时注入 Prompt。
 */
import { useEffect, useState } from 'react'
import { apiFetch } from '@/api/client'
import styles from './WritingStylesPage.module.css'

interface WritingStyle {
  id: number
  name: string
  style_type: string   // 'preset' | 'custom'
  description: string | null
  prompt_content: string
  order_index: number
}

interface FormState {
  name: string
  description: string
  prompt_content: string
  order_index: number
}

const EMPTY_FORM: FormState = {
  name: '',
  description: '',
  prompt_content: '',
  order_index: 0,
}

export function WritingStylesPage() {
  const [list, setList] = useState<WritingStyle[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<WritingStyle | null>(null)
  const [mode, setMode] = useState<'view' | 'edit' | 'create'>('view')
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [submitting, setSubmitting] = useState(false)
  const [seeding, setSeeding] = useState(false)

  useEffect(() => {
    loadStyles()
  }, [])

  async function loadStyles() {
    setLoading(true)
    try {
      const data = await apiFetch<WritingStyle[]>('/writing-styles')
      setList(data)
    } finally {
      setLoading(false)
    }
  }

  function handleSelect(style: WritingStyle) {
    setSelected(style)
    setMode('view')
  }

  function handleNewClick() {
    setSelected(null)
    setForm(EMPTY_FORM)
    setMode('create')
  }

  function handleEditClick() {
    if (!selected) return
    setForm({
      name: selected.name,
      description: selected.description ?? '',
      prompt_content: selected.prompt_content,
      order_index: selected.order_index,
    })
    setMode('edit')
  }

  function handleCancel() {
    setMode(selected ? 'view' : 'view')
    if (!selected) setMode('view')
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!form.name.trim() || !form.prompt_content.trim()) return
    setSubmitting(true)
    try {
      if (mode === 'create') {
        const created = await apiFetch<WritingStyle>('/writing-styles', {
          method: 'POST',
          body: JSON.stringify({
            name: form.name,
            description: form.description || null,
            prompt_content: form.prompt_content,
            order_index: form.order_index,
          }),
        })
        setList((prev) => [...prev, created])
        setSelected(created)
        setMode('view')
      } else if (mode === 'edit' && selected) {
        const updated = await apiFetch<WritingStyle>(`/writing-styles/${selected.id}`, {
          method: 'PATCH',
          body: JSON.stringify({
            name: form.name,
            description: form.description || null,
            prompt_content: form.prompt_content,
            order_index: form.order_index,
          }),
        })
        setList((prev) => prev.map((s) => (s.id === updated.id ? updated : s)))
        setSelected(updated)
        setMode('view')
      }
    } finally {
      setSubmitting(false)
    }
  }

  async function handleDelete() {
    if (!selected || selected.style_type === 'preset') return
    if (!window.confirm(`确认删除风格「${selected.name}」？`)) return
    await apiFetch(`/writing-styles/${selected.id}`, { method: 'DELETE' })
    setList((prev) => prev.filter((s) => s.id !== selected.id))
    setSelected(null)
    setMode('view')
  }

  async function handleSeed() {
    setSeeding(true)
    try {
      const created = await apiFetch<WritingStyle[]>('/writing-styles/seed', {
        method: 'POST',
      })
      if (created.length === 0) {
        alert('预设风格已存在，无需重复初始化')
      } else {
        setList((prev) => [...prev, ...created])
      }
    } finally {
      setSeeding(false)
    }
  }

  const presets = list.filter((s) => s.style_type === 'preset')
  const customs = list.filter((s) => s.style_type === 'custom')

  if (loading) {
    return <div className={styles.loading}>加载写作风格...</div>
  }

  return (
    <div className={styles.root}>
      {/* ── 左侧列表 ── */}
      <aside className={styles.list}>
        <div className={styles.listHeader}>
          <span className={styles.listTitle}>写作风格</span>
          <div className={styles.listActions}>
            <button className={styles.iconBtn} onClick={handleNewClick} title="新建风格">＋</button>
            <button
              className={styles.iconBtn}
              onClick={handleSeed}
              disabled={seeding}
              title="初始化系统预设风格"
            >
              {seeding ? '…' : '⊕'}
            </button>
          </div>
        </div>

        {list.length === 0 ? (
          <div className={styles.empty}>
            <span>暂无风格</span>
            <button className={styles.btnSeed} onClick={handleSeed} disabled={seeding}>
              初始化预设
            </button>
          </div>
        ) : (
          <>
            {presets.length > 0 && (
              <>
                <div className={styles.groupLabel}>系统预设</div>
                {presets.map((s) => (
                  <StyleItem
                    key={s.id}
                    style={s}
                    active={selected?.id === s.id}
                    onClick={() => handleSelect(s)}
                  />
                ))}
              </>
            )}
            {customs.length > 0 && (
              <>
                <div className={styles.groupLabel}>自定义</div>
                {customs.map((s) => (
                  <StyleItem
                    key={s.id}
                    style={s}
                    active={selected?.id === s.id}
                    onClick={() => handleSelect(s)}
                  />
                ))}
              </>
            )}
          </>
        )}
      </aside>

      {/* ── 右侧内容区 ── */}
      <div className={styles.detail}>
        {mode === 'view' && selected && (
          <StyleDetail
            style={selected}
            onEdit={handleEditClick}
            onDelete={handleDelete}
          />
        )}

        {(mode === 'create' || mode === 'edit') && (
          <StyleForm
            mode={mode}
            form={form}
            submitting={submitting}
            onChange={setForm}
            onSubmit={handleSubmit}
            onCancel={handleCancel}
          />
        )}

        {mode === 'view' && !selected && (
          <div className={styles.noSelection}>
            从左侧选择一个风格，或点击「＋」新建
          </div>
        )}
      </div>
    </div>
  )
}

// ── 子组件 ────────────────────────────────────────────────────

function StyleItem({
  style,
  active,
  onClick,
}: {
  style: WritingStyle
  active: boolean
  onClick: () => void
}) {
  return (
    <div
      className={`${styles.styleItem} ${active ? styles.styleActive : ''}`}
      onClick={onClick}
    >
      <div className={styles.styleItemName}>{style.name}</div>
      {style.description && (
        <div className={styles.styleItemDesc}>{style.description}</div>
      )}
    </div>
  )
}

function StyleDetail({
  style,
  onEdit,
  onDelete,
}: {
  style: WritingStyle
  onEdit: () => void
  onDelete: () => void
}) {
  return (
    <div className={styles.styleDetail}>
      <div className={styles.detailHeader}>
        <div>
          <h2 className={styles.detailName}>{style.name}</h2>
          <span className={`${styles.typeBadge} ${style.style_type === 'preset' ? styles.badgePreset : styles.badgeCustom}`}>
            {style.style_type === 'preset' ? '系统预设' : '自定义'}
          </span>
        </div>
        <div className={styles.detailActions}>
          <button className={styles.btnEdit} onClick={onEdit}>编辑</button>
          {style.style_type === 'custom' && (
            <button className={styles.btnDel} onClick={onDelete}>删除</button>
          )}
        </div>
      </div>

      {style.description && (
        <div className={styles.field}>
          <div className={styles.fieldLabel}>简介</div>
          <div className={styles.fieldValue}>{style.description}</div>
        </div>
      )}

      <div className={styles.field}>
        <div className={styles.fieldLabel}>风格指令（注入章节生成 Prompt）</div>
        <div className={`${styles.fieldValue} ${styles.promptBox}`}>
          {style.prompt_content}
        </div>
      </div>

      <div className={styles.field}>
        <div className={styles.fieldLabel}>排序权重</div>
        <div className={styles.fieldValue}>{style.order_index}</div>
      </div>
    </div>
  )
}

function StyleForm({
  mode,
  form,
  submitting,
  onChange,
  onSubmit,
  onCancel,
}: {
  mode: 'create' | 'edit'
  form: FormState
  submitting: boolean
  onChange: (f: FormState) => void
  onSubmit: (e: React.FormEvent) => void
  onCancel: () => void
}) {
  const set = (key: keyof FormState) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>
  ) => onChange({ ...form, [key]: key === 'order_index' ? Number(e.target.value) : e.target.value })

  return (
    <form className={styles.form} onSubmit={onSubmit}>
      <div className={styles.formTitle}>
        {mode === 'create' ? '新建写作风格' : '编辑写作风格'}
      </div>

      <div className={styles.formField}>
        <label>风格名称 *</label>
        <input
          value={form.name}
          onChange={set('name')}
          placeholder="如：白描写实、快节奏爽文"
          required
        />
      </div>

      <div className={styles.formField}>
        <label>简介</label>
        <input
          value={form.description}
          onChange={set('description')}
          placeholder="一句话描述这种风格的特点"
        />
      </div>

      <div className={styles.formField}>
        <label>
          风格指令 *
          <span className={styles.labelHint}>（此内容将注入章节生成 Prompt，用于指定叙事风格）</span>
        </label>
        <textarea
          value={form.prompt_content}
          onChange={set('prompt_content')}
          rows={6}
          placeholder="请以...风格写作：..."
          required
        />
      </div>

      <div className={styles.formField}>
        <label>排序权重（数字越小越靠前）</label>
        <input
          type="number"
          value={form.order_index}
          onChange={set('order_index')}
          min={0}
        />
      </div>

      <div className={styles.formActions}>
        <button type="button" className={styles.btnCancel} onClick={onCancel}>
          取消
        </button>
        <button type="submit" className={styles.btnSubmit} disabled={submitting}>
          {submitting ? '保存中...' : '保存'}
        </button>
      </div>
    </form>
  )
}
