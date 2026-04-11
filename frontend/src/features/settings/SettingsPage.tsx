/**
 * 系统设置页。
 * 管理 AI 提供商、模型、API Key 等配置。
 */
import { useEffect, useState } from 'react'
import { apiFetch } from '@/api/client'
import styles from './SettingsPage.module.css'

interface AISettings {
  ai_provider: string
  ai_model: string
  ai_base_url: string
  ai_api_key_set: boolean
  temperature: number
  max_tokens: number
  system_prompt: string | null
}

const PROVIDER_MODELS: Record<string, string[]> = {
  openai: ['gpt-4o', 'gpt-4o-mini', 'gpt-4-turbo', 'gpt-3.5-turbo'],
  anthropic: [
    'claude-3-5-sonnet-20241022',
    'claude-3-5-haiku-20241022',
    'claude-3-opus-20240229',
  ],
}

export function SettingsPage() {
  const [settings, setSettings] = useState<AISettings | null>(null)
  const [draft, setDraft] = useState<Partial<AISettings & { ai_api_key: string }>>({})
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<{ success: boolean; message: string } | null>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    apiFetch<AISettings>('/settings/ai').then((data) => {
      setSettings(data)
      setDraft(data)
    })
  }, [])

  const handleSave = async () => {
    setSaving(true)
    setSaved(false)
    try {
      const updated = await apiFetch<AISettings>('/settings/ai', {
        method: 'PATCH',
        body: JSON.stringify(draft),
      })
      setSettings(updated)
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } finally {
      setSaving(false)
    }
  }

  const handleTest = async () => {
    setTesting(true)
    setTestResult(null)
    try {
      const result = await apiFetch<{ success: boolean; response?: string; error?: string }>(
        '/settings/ai/test',
        { method: 'POST' },
      )
      setTestResult({
        success: result.success,
        message: result.success ? (result.response ?? '连接正常') : (result.error ?? '连接失败'),
      })
    } catch (e) {
      setTestResult({ success: false, message: String(e) })
    } finally {
      setTesting(false)
    }
  }

  if (!settings) return <div className={styles.loading}>加载设置...</div>

  const models = PROVIDER_MODELS[draft.ai_provider ?? settings.ai_provider] ?? []

  return (
    <div className={styles.root}>
      <div className={styles.inner}>
        <h1 className={styles.title}>系统设置</h1>

        {/* ── AI 配置 ── */}
        <section className={styles.section}>
          <h2 className={styles.sectionTitle}>AI 配置</h2>

          <div className={styles.grid}>
            {/* 提供商 */}
            <div className={styles.field}>
              <label className={styles.label}>AI 提供商</label>
              <select
                className={styles.select}
                value={draft.ai_provider ?? ''}
                onChange={(e) =>
                  setDraft((d) => ({
                    ...d,
                    ai_provider: e.target.value,
                    ai_model: PROVIDER_MODELS[e.target.value]?.[0] ?? '',
                  }))
                }
              >
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic</option>
              </select>
            </div>

            {/* 模型 */}
            <div className={styles.field}>
              <label className={styles.label}>模型</label>
              <select
                className={styles.select}
                value={draft.ai_model ?? ''}
                onChange={(e) => setDraft((d) => ({ ...d, ai_model: e.target.value }))}
              >
                {models.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>

            {/* API Key */}
            <div className={styles.field} style={{ gridColumn: '1 / -1' }}>
              <label className={styles.label}>
                API Key
                {settings.ai_api_key_set && !draft.ai_api_key && (
                  <span className={styles.hint}> （已设置，留空表示不修改）</span>
                )}
              </label>
              <input
                type="password"
                className={styles.input}
                value={draft.ai_api_key ?? ''}
                onChange={(e) => setDraft((d) => ({ ...d, ai_api_key: e.target.value }))}
                placeholder={settings.ai_api_key_set ? '••••••••（已设置，如需修改请重新输入）' : 'sk-...'}
                autoComplete="off"
              />
            </div>

            {/* Base URL */}
            <div className={styles.field} style={{ gridColumn: '1 / -1' }}>
              <label className={styles.label}>
                自定义 API 地址
                <span className={styles.hint}>（可选，用于国内中转或本地部署）</span>
              </label>
              <input
                className={styles.input}
                value={draft.ai_base_url ?? ''}
                onChange={(e) => setDraft((d) => ({ ...d, ai_base_url: e.target.value }))}
                placeholder="https://api.openai.com/v1"
              />
            </div>

            {/* Temperature */}
            <div className={styles.field}>
              <label className={styles.label}>
                Temperature
                <span className={styles.hint}> {draft.temperature?.toFixed(1)}</span>
              </label>
              <input
                type="range"
                min="0"
                max="2"
                step="0.1"
                value={draft.temperature ?? 0.7}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, temperature: parseFloat(e.target.value) }))
                }
                className={styles.range}
              />
              <div className={styles.rangeLabels}>
                <span>精确</span>
                <span>平衡</span>
                <span>创意</span>
              </div>
            </div>

            {/* Max Tokens */}
            <div className={styles.field}>
              <label className={styles.label}>最大输出 Token</label>
              <input
                type="number"
                className={styles.input}
                value={draft.max_tokens ?? 4096}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, max_tokens: parseInt(e.target.value) || 4096 }))
                }
                min={1024}
                max={128000}
                step={1024}
              />
            </div>
          </div>

          {/* 系统提示词 */}
          <div className={styles.field} style={{ marginTop: 16 }}>
            <label className={styles.label}>
              全局系统提示词
              <span className={styles.hint}>（每次 AI 调用都会注入）</span>
            </label>
            <textarea
              className={styles.textarea}
              value={draft.system_prompt ?? ''}
              onChange={(e) => setDraft((d) => ({ ...d, system_prompt: e.target.value }))}
              placeholder="可在此定义 AI 的默认角色和写作风格..."
              rows={4}
            />
          </div>

          {/* 操作按钮 */}
          <div className={styles.actions}>
            <button
              className={styles.btnTest}
              onClick={handleTest}
              disabled={testing}
            >
              {testing ? '测试中...' : '测试连接'}
            </button>
            <button
              className={styles.btnSave}
              onClick={handleSave}
              disabled={saving}
            >
              {saving ? '保存中...' : saved ? '已保存 ✓' : '保存配置'}
            </button>
          </div>

          {/* 测试结果 */}
          {testResult && (
            <div
              className={`${styles.testResult} ${
                testResult.success ? styles.testOk : styles.testFail
              }`}
            >
              {testResult.success ? '✓ ' : '✗ '}
              {testResult.message}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
