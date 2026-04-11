/**
 * Prompt 模板编辑器。
 *
 * 功能：
 * - 左侧：模板列表（按分类分组）
 * - 右侧：文本编辑区 + 变量提示栏 + 实时语法高亮预览
 * - 保存：写回服务器的 .jinja2 文件
 * - 高亮：{{ variable }} 用橙色标注
 */
import { useEffect, useRef, useState } from 'react'
import { apiFetch } from '@/api/client'
import styles from './PromptEditor.module.css'

// ── 类型定义 ──────────────────────────────────────────────────

interface TemplateVar {
  name: string
  description: string
  example: string
}

interface Template {
  key: string
  name: string
  category: string
  content: string
  variables: TemplateVar[]
}

// ── 语法高亮：将 {{ var }} 替换为 <mark> ─────────────────────

function highlightVars(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(
      /\{\{\s*(\w+)\s*\}\}/g,
      '<mark class="prompt-var">{{&thinsp;$1&thinsp;}}</mark>',
    )
}

// ── 主组件 ────────────────────────────────────────────────────

export function PromptEditor() {
  const [templates, setTemplates] = useState<Template[]>([])
  const [selected, setSelected] = useState<Template | null>(null)
  const [draft, setDraft] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [showPreview, setShowPreview] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // 加载所有模板
  useEffect(() => {
    apiFetch<Template[]>('/prompts').then((data) => {
      setTemplates(data)
      const first = data[0]
      if (first && !selected) {
        handleSelect(first)
      }
    })
  }, [])

  const handleSelect = (t: Template) => {
    setSelected(t)
    setDraft(t.content)
    setSaved(false)
  }

  const handleSave = async () => {
    if (!selected || draft === selected.content) return
    setSaving(true)
    try {
      const updated = await apiFetch<Template>(`/prompts/${selected.key}`, {
        method: 'PUT',
        body: JSON.stringify({ content: draft }),
      })
      // 更新本地状态
      setTemplates((prev) =>
        prev.map((t) => (t.key === updated.key ? updated : t)),
      )
      setSelected(updated)
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } finally {
      setSaving(false)
    }
  }

  // 按分类分组模板
  const grouped = templates.reduce<Record<string, Template[]>>((acc, t) => {
    const arr = acc[t.category] ?? []
    arr.push(t)
    acc[t.category] = arr
    return acc
  }, {})

  const isDirty = selected && draft !== selected.content

  // 插入变量到光标位置
  const insertVar = (varName: string) => {
    const ta = textareaRef.current
    if (!ta) return
    const start = ta.selectionStart
    const end = ta.selectionEnd
    const before = draft.slice(0, start)
    const after = draft.slice(end)
    const insert = `{{ ${varName} }}`
    const newDraft = before + insert + after
    setDraft(newDraft)
    // 恢复光标位置
    requestAnimationFrame(() => {
      ta.focus()
      ta.setSelectionRange(start + insert.length, start + insert.length)
    })
  }

  return (
    <div className={styles.root}>
      {/* ── 左侧：模板列表 ── */}
      <aside className={styles.sidebar}>
        <div className={styles.sidebarTitle}>Prompt 模板</div>
        {Object.entries(grouped).map(([category, items]) => (
          <div key={category}>
            <div className={styles.categoryLabel}>{category}</div>
            {items.map((t) => (
              <button
                key={t.key}
                className={`${styles.item} ${selected?.key === t.key ? styles.itemActive : ''}`}
                onClick={() => handleSelect(t)}
              >
                {t.name}
              </button>
            ))}
          </div>
        ))}
      </aside>

      {/* ── 右侧：编辑区 ── */}
      {selected ? (
        <div className={styles.editor}>
          {/* 顶部工具栏 */}
          <div className={styles.toolbar}>
            <div>
              <div className={styles.templateName}>{selected.name}</div>
              <div className={styles.templateCategory}>{selected.category}</div>
            </div>
            <div className={styles.toolbarActions}>
              <button
                className={styles.btnGhost}
                onClick={() => setShowPreview(!showPreview)}
              >
                {showPreview ? '关闭预览' : '高亮预览'}
              </button>
              <button
                className={`${styles.btnPrimary} ${!isDirty ? styles.btnDisabled : ''}`}
                onClick={handleSave}
                disabled={!isDirty || saving}
              >
                {saving ? '保存中...' : saved ? '已保存 ✓' : '保存'}
              </button>
            </div>
          </div>

          {/* 变量提示栏——点击可插入变量 */}
          {selected.variables.length > 0 && (
            <div className={styles.varBar}>
              <span className={styles.varBarLabel}>可用变量（点击插入）：</span>
              {selected.variables.map((v) => (
                <button
                  key={v.name}
                  className={styles.varChip}
                  onClick={() => insertVar(v.name)}
                  title={v.description + (v.example ? `  示例：${v.example}` : '')}
                >
                  {`{{ ${v.name} }}`}
                </button>
              ))}
            </div>
          )}

          {/* 编辑区 / 预览区 */}
          <div className={styles.editorBody}>
            <div className={`${styles.pane} ${showPreview ? styles.paneHalf : styles.paneFull}`}>
              <div className={styles.paneLabel}>编辑</div>
              <textarea
                ref={textareaRef}
                className={styles.textarea}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                spellCheck={false}
                placeholder="在此编辑 Prompt 模板内容..."
              />
            </div>

            {showPreview && (
              <div className={`${styles.pane} ${styles.paneHalf}`}>
                <div className={styles.paneLabel}>高亮预览</div>
                <div
                  className={styles.preview}
                  dangerouslySetInnerHTML={{ __html: highlightVars(draft) }}
                />
              </div>
            )}
          </div>

          {/* 变量说明表 */}
          {selected.variables.length > 0 && (
            <div className={styles.varTable}>
              <div className={styles.varTableTitle}>变量说明</div>
              <table>
                <thead>
                  <tr>
                    <th>变量名</th>
                    <th>说明</th>
                    <th>示例</th>
                  </tr>
                </thead>
                <tbody>
                  {selected.variables.map((v) => (
                    <tr key={v.name}>
                      <td><code>{`{{ ${v.name} }}`}</code></td>
                      <td>{v.description}</td>
                      <td className={styles.example}>{v.example || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className={styles.empty}>← 选择左侧模板开始编辑</div>
      )}
    </div>
  )
}
