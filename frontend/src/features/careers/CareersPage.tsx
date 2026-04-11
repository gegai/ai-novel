/**
 * 职业体系管理页面。
 *
 * 左侧：职业列表（主职 / 副职 分组）
 * 右侧：新建或编辑表单，含阶段列表编辑
 */
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { apiFetch } from '@/api/client'
import styles from './CareersPage.module.css'

interface CareerStage {
  level: number
  name: string
  description: string
}

interface Career {
  id: string
  project_id: string
  name: string
  career_type: string       // 'main' | 'sub'
  description: string | null
  category: string | null
  stages: CareerStage[]
  max_stage: number
  requirements: string | null
  special_abilities: string | null
}

interface FormState {
  name: string
  career_type: string
  description: string
  category: string
  stages: CareerStage[]
  max_stage: number
  requirements: string
  special_abilities: string
}

const EMPTY_FORM: FormState = {
  name: '',
  career_type: 'main',
  description: '',
  category: '',
  stages: [],
  max_stage: 10,
  requirements: '',
  special_abilities: '',
}

export function CareersPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const [list, setList] = useState<Career[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Career | null>(null)
  const [mode, setMode] = useState<'view' | 'edit' | 'create'>('view')
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!projectId) return
    loadCareers()
  }, [projectId])

  async function loadCareers() {
    setLoading(true)
    try {
      const data = await apiFetch<Career[]>(`/careers/project/${projectId}`)
      setList(data)
    } finally {
      setLoading(false)
    }
  }

  function handleSelect(c: Career) {
    setSelected(c)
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
      career_type: selected.career_type,
      description: selected.description ?? '',
      category: selected.category ?? '',
      stages: selected.stages,
      max_stage: selected.max_stage,
      requirements: selected.requirements ?? '',
      special_abilities: selected.special_abilities ?? '',
    })
    setMode('edit')
  }

  function handleCancel() {
    setMode('view')
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!form.name.trim()) return
    setSubmitting(true)
    try {
      const payload = {
        name: form.name,
        career_type: form.career_type,
        description: form.description || null,
        category: form.category || null,
        stages: form.stages,
        max_stage: form.max_stage,
        requirements: form.requirements || null,
        special_abilities: form.special_abilities || null,
      }
      if (mode === 'create') {
        const created = await apiFetch<Career>('/careers', {
          method: 'POST',
          body: JSON.stringify({ ...payload, project_id: projectId }),
        })
        setList((prev) => [...prev, created])
        setSelected(created)
        setMode('view')
      } else if (mode === 'edit' && selected) {
        const updated = await apiFetch<Career>(`/careers/${selected.id}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        })
        setList((prev) => prev.map((c) => (c.id === updated.id ? updated : c)))
        setSelected(updated)
        setMode('view')
      }
    } finally {
      setSubmitting(false)
    }
  }

  async function handleDelete() {
    if (!selected) return
    if (!window.confirm(`确认删除职业「${selected.name}」？`)) return
    await apiFetch(`/careers/${selected.id}`, { method: 'DELETE' })
    setList((prev) => prev.filter((c) => c.id !== selected.id))
    setSelected(null)
    setMode('view')
  }

  const mainCareers = list.filter((c) => c.career_type === 'main')
  const subCareers = list.filter((c) => c.career_type === 'sub')

  if (loading) {
    return <div className={styles.loading}>加载职业体系...</div>
  }

  return (
    <div className={styles.root}>
      {/* ── 左侧列表 ── */}
      <aside className={styles.list}>
        <div className={styles.listHeader}>
          <span className={styles.listTitle}>职业体系</span>
          <button className={styles.iconBtn} onClick={handleNewClick} title="新建职业">＋</button>
        </div>

        {list.length === 0 ? (
          <div className={styles.empty}>
            <span>暂无职业</span>
            <span className={styles.emptyHint}>点击右上角「＋」新建</span>
          </div>
        ) : (
          <>
            {mainCareers.length > 0 && (
              <>
                <div className={styles.groupLabel}>主职业</div>
                {mainCareers.map((c) => (
                  <CareerItem
                    key={c.id}
                    career={c}
                    active={selected?.id === c.id}
                    onClick={() => handleSelect(c)}
                  />
                ))}
              </>
            )}
            {subCareers.length > 0 && (
              <>
                <div className={styles.groupLabel}>副职业</div>
                {subCareers.map((c) => (
                  <CareerItem
                    key={c.id}
                    career={c}
                    active={selected?.id === c.id}
                    onClick={() => handleSelect(c)}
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
          <CareerDetail
            career={selected}
            onEdit={handleEditClick}
            onDelete={handleDelete}
          />
        )}
        {(mode === 'create' || mode === 'edit') && (
          <CareerForm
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
            从左侧选择一个职业，或点击「＋」新建
          </div>
        )}
      </div>
    </div>
  )
}

// ── 子组件 ────────────────────────────────────────────────────

function CareerItem({
  career,
  active,
  onClick,
}: {
  career: Career
  active: boolean
  onClick: () => void
}) {
  return (
    <div
      className={`${styles.careerItem} ${active ? styles.careerActive : ''}`}
      onClick={onClick}
    >
      <div className={styles.careerItemName}>{career.name}</div>
      <div className={styles.careerItemMeta}>
        {career.category && <span className={styles.tag}>{career.category}</span>}
        <span className={styles.stageCount}>{career.stages.length} 阶段</span>
      </div>
    </div>
  )
}

function CareerDetail({
  career,
  onEdit,
  onDelete,
}: {
  career: Career
  onEdit: () => void
  onDelete: () => void
}) {
  return (
    <div className={styles.careerDetail}>
      <div className={styles.detailHeader}>
        <div>
          <h2 className={styles.detailName}>{career.name}</h2>
          <div className={styles.detailMeta}>
            <span className={`${styles.typeBadge} ${career.career_type === 'main' ? styles.badgeMain : styles.badgeSub}`}>
              {career.career_type === 'main' ? '主职业' : '副职业'}
            </span>
            {career.category && <span className={styles.categoryBadge}>{career.category}</span>}
          </div>
        </div>
        <div className={styles.detailActions}>
          <button className={styles.btnEdit} onClick={onEdit}>编辑</button>
          <button className={styles.btnDel} onClick={onDelete}>删除</button>
        </div>
      </div>

      {career.description && (
        <div className={styles.field}>
          <div className={styles.fieldLabel}>简介</div>
          <div className={styles.fieldValue}>{career.description}</div>
        </div>
      )}

      {career.stages.length > 0 && (
        <div className={styles.field}>
          <div className={styles.fieldLabel}>境界阶段（共 {career.stages.length} 阶）</div>
          <div className={styles.stageList}>
            {career.stages.map((s) => (
              <div key={s.level} className={styles.stageItem}>
                <div className={styles.stageLevelBadge}>第 {s.level} 阶</div>
                <div className={styles.stageContent}>
                  <div className={styles.stageName}>{s.name}</div>
                  {s.description && (
                    <div className={styles.stageDesc}>{s.description}</div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {career.requirements && (
        <div className={styles.field}>
          <div className={styles.fieldLabel}>修炼条件</div>
          <div className={styles.fieldValue}>{career.requirements}</div>
        </div>
      )}

      {career.special_abilities && (
        <div className={styles.field}>
          <div className={styles.fieldLabel}>特殊能力</div>
          <div className={styles.fieldValue}>{career.special_abilities}</div>
        </div>
      )}
    </div>
  )
}

function CareerForm({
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
  function set<K extends keyof FormState>(key: K) {
    return (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => {
      const val = key === 'max_stage' ? Number(e.target.value) : e.target.value
      onChange({ ...form, [key]: val })
    }
  }

  function addStage() {
    const nextLevel = (form.stages[form.stages.length - 1]?.level ?? 0) + 1
    onChange({
      ...form,
      stages: [...form.stages, { level: nextLevel, name: '', description: '' }],
    })
  }

  function removeStage(idx: number) {
    onChange({ ...form, stages: form.stages.filter((_, i) => i !== idx) })
  }

  function updateStage(idx: number, field: keyof CareerStage, value: string | number) {
    const updated = form.stages.map((s, i) =>
      i === idx ? { ...s, [field]: value } : s
    )
    onChange({ ...form, stages: updated })
  }

  return (
    <form className={styles.form} onSubmit={onSubmit}>
      <div className={styles.formTitle}>
        {mode === 'create' ? '新建职业' : '编辑职业'}
      </div>

      <div className={styles.formRow}>
        <div className={styles.formField}>
          <label>职业名称 *</label>
          <input value={form.name} onChange={set('name')} placeholder="如：剑修、炼丹师" required />
        </div>
        <div className={styles.formField}>
          <label>类型</label>
          <select value={form.career_type} onChange={set('career_type')}>
            <option value="main">主职业</option>
            <option value="sub">副职业</option>
          </select>
        </div>
      </div>

      <div className={styles.formRow}>
        <div className={styles.formField}>
          <label>分类（可选）</label>
          <input value={form.category} onChange={set('category')} placeholder="如：战斗系、辅助系" />
        </div>
        <div className={styles.formField}>
          <label>最高阶数</label>
          <input type="number" value={form.max_stage} onChange={set('max_stage')} min={1} />
        </div>
      </div>

      <div className={styles.formField}>
        <label>简介</label>
        <textarea value={form.description} onChange={set('description')} rows={2} placeholder="职业背景和特点..." />
      </div>

      {/* 境界阶段编辑器 */}
      <div className={styles.stagesEditor}>
        <div className={styles.stagesHeader}>
          <label>境界阶段</label>
          <button type="button" className={styles.addStageBtn} onClick={addStage}>＋ 添加阶段</button>
        </div>
        {form.stages.length === 0 ? (
          <div className={styles.noStages}>暂无阶段，点击「＋ 添加阶段」</div>
        ) : (
          <div className={styles.stageEditList}>
            {form.stages.map((s, i) => (
              <div key={i} className={styles.stageEditItem}>
                <div className={styles.stageEditLevel}>
                  <input
                    type="number"
                    value={s.level}
                    onChange={(e) => updateStage(i, 'level', Number(e.target.value))}
                    min={1}
                    className={styles.levelInput}
                  />
                </div>
                <div className={styles.stageEditFields}>
                  <input
                    value={s.name}
                    onChange={(e) => updateStage(i, 'name', e.target.value)}
                    placeholder="阶段名称（如：练气期）"
                    className={styles.stageNameInput}
                  />
                  <input
                    value={s.description}
                    onChange={(e) => updateStage(i, 'description', e.target.value)}
                    placeholder="简短描述..."
                    className={styles.stageDescInput}
                  />
                </div>
                <button
                  type="button"
                  className={styles.removeStageBtn}
                  onClick={() => removeStage(i)}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className={styles.formField}>
        <label>修炼条件（可选）</label>
        <textarea value={form.requirements} onChange={set('requirements')} rows={2} placeholder="修炼该职业的先决条件..." />
      </div>

      <div className={styles.formField}>
        <label>特殊能力（可选）</label>
        <textarea value={form.special_abilities} onChange={set('special_abilities')} rows={2} placeholder="该职业独有的能力或特权..." />
      </div>

      <div className={styles.formActions}>
        <button type="button" className={styles.btnCancel} onClick={onCancel}>取消</button>
        <button type="submit" className={styles.btnSubmit} disabled={submitting}>
          {submitting ? '保存中...' : '保存'}
        </button>
      </div>
    </form>
  )
}
