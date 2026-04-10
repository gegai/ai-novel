/**
 * 世界观设定页。
 * 编辑项目的时间背景、地理位置、氛围基调、世界规则。
 */
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { apiFetch } from '@/api/client'
import styles from './WorldSettingPage.module.css'

interface WorldSetting {
  world_time_period: string | null
  world_location: string | null
  world_atmosphere: string | null
  world_rules: string | null
}

const FIELDS: { key: keyof WorldSetting; label: string; placeholder: string; rows: number }[] = [
  { key: 'world_time_period', label: '时间背景', placeholder: '如：封建王朝末期、近未来2087年、架空上古时代...', rows: 3 },
  { key: 'world_location', label: '地理背景', placeholder: '如：东方大陆、九州、星际联邦辖区...', rows: 3 },
  { key: 'world_atmosphere', label: '氛围基调', placeholder: '如：宏大史诗、阴暗压抑、轻松奇幻、硬核科幻...', rows: 3 },
  { key: 'world_rules', label: '世界规则', placeholder: '如修炼体系、魔法法则、科技规则、特殊设定...', rows: 8 },
]

export function WorldSettingPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const [form, setForm] = useState<WorldSetting>({
    world_time_period: null,
    world_location: null,
    world_atmosphere: null,
    world_rules: null,
  })
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (!projectId) return
    apiFetch<WorldSetting>(`/projects/${projectId}`)
      .then((data) => setForm({
        world_time_period: data.world_time_period,
        world_location: data.world_location,
        world_atmosphere: data.world_atmosphere,
        world_rules: data.world_rules,
      }))
      .finally(() => setLoading(false))
  }, [projectId])

  const handleSave = async () => {
    setSaving(true)
    setSaved(false)
    try {
      await apiFetch(`/projects/${projectId}`, {
        method: 'PATCH',
        body: JSON.stringify(form),
      })
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className={styles.loading}>加载世界观...</div>

  return (
    <div className={styles.root}>
      <div className={styles.inner}>
        <div className={styles.header}>
          <h1 className={styles.title}>世界观设定</h1>
          <button
            className={styles.btnSave}
            onClick={handleSave}
            disabled={saving}
          >
            {saving ? '保存中...' : saved ? '已保存 ✓' : '保存'}
          </button>
        </div>

        <p className={styles.desc}>
          世界观设定会在章节生成时自动注入上下文，帮助 AI 保持设定一致性。
        </p>

        {FIELDS.map(({ key, label, placeholder, rows }) => (
          <div key={key} className={styles.field}>
            <label className={styles.label}>{label}</label>
            <textarea
              className={styles.textarea}
              rows={rows}
              value={form[key] ?? ''}
              onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
              placeholder={placeholder}
            />
          </div>
        ))}
      </div>
    </div>
  )
}
