/**
 * 章节分析结果展示页。
 *
 * 左侧：章节列表（显示是否已有分析）
 * 右侧：分析结果面板（hooks / 伏笔 / 角色事件 / 矛盾 / 建议）
 *       或触发新分析的按钮
 */
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { apiFetch } from '@/api/client'
import { ApiError } from '@/api/client'
import styles from './AnalysisPage.module.css'

interface Chapter {
  id: string
  chapter_number: number
  title: string
  status: string
  word_count: number
}

interface AnalysisResult {
  id: string
  chapter_id: string
  project_id: string
  hooks: string[]
  foreshadows_planted: PlantedForeshadow[]
  foreshadows_resolved: ResolvedForeshadow[]
  character_events: CharacterEvent[]
  contradictions: string[]
  suggestions: string[]
  created_at: string
}

interface PlantedForeshadow {
  title: string
  content: string
  hint_text?: string
}

interface ResolvedForeshadow {
  title: string
  resolution: string
}

interface CharacterEvent {
  character: string
  event: string
  impact?: string
}

export function AnalysisPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const [chapters, setChapters] = useState<Chapter[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Chapter | null>(null)
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null)
  const [analysisLoading, setAnalysisLoading] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const [noAnalysis, setNoAnalysis] = useState(false)

  useEffect(() => {
    if (!projectId) return
    apiFetch<Chapter[]>(`/chapters/project/${projectId}`)
      .then((data) => setChapters(data))
      .finally(() => setLoading(false))
  }, [projectId])

  async function handleSelectChapter(chapter: Chapter) {
    setSelected(chapter)
    setAnalysis(null)
    setNoAnalysis(false)
    setAnalysisLoading(true)
    try {
      const result = await apiFetch<AnalysisResult>(`/chapters/${chapter.id}/analysis`)
      setAnalysis(result)
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setNoAnalysis(true)
      }
    } finally {
      setAnalysisLoading(false)
    }
  }

  async function handleAnalyze() {
    if (!selected) return
    setAnalyzing(true)
    try {
      const result = await apiFetch<AnalysisResult>(`/chapters/${selected.id}/analyze`, {
        method: 'POST',
      })
      setAnalysis(result)
      setNoAnalysis(false)
    } finally {
      setAnalyzing(false)
    }
  }

  if (loading) {
    return <div className={styles.loading}>加载章节列表...</div>
  }

  return (
    <div className={styles.root}>
      {/* ── 左侧章节列表 ── */}
      <aside className={styles.list}>
        <div className={styles.listHeader}>章节分析</div>
        {chapters.length === 0 ? (
          <div className={styles.empty}>暂无章节</div>
        ) : (
          chapters.map((c) => (
            <div
              key={c.id}
              className={`${styles.chapterItem} ${selected?.id === c.id ? styles.chapterActive : ''}`}
              onClick={() => handleSelectChapter(c)}
            >
              <div className={styles.chapterNum}>第 {c.chapter_number} 章</div>
              <div className={styles.chapterTitle}>{c.title || '（未命名）'}</div>
              <div className={styles.chapterMeta}>
                <span className={`${styles.statusDot} ${styles[`status_${c.status}`]}`} />
                <span className={styles.chapterWords}>{c.word_count.toLocaleString()}字</span>
              </div>
            </div>
          ))
        )}
      </aside>

      {/* ── 右侧分析面板 ── */}
      <div className={styles.panel}>
        {!selected && (
          <div className={styles.placeholder}>← 选择左侧章节查看分析结果</div>
        )}

        {selected && analysisLoading && (
          <div className={styles.loading}>加载分析结果...</div>
        )}

        {selected && !analysisLoading && noAnalysis && (
          <div className={styles.noAnalysis}>
            <div className={styles.noAnalysisIcon}>≋</div>
            <div className={styles.noAnalysisTitle}>第 {selected.chapter_number} 章尚未分析</div>
            <div className={styles.noAnalysisDesc}>
              章节分析会提取钩子、伏笔、角色事件等关键信息，并同步写入记忆库。
            </div>
            <button
              className={styles.btnAnalyze}
              onClick={handleAnalyze}
              disabled={analyzing}
            >
              {analyzing ? '分析中...' : '立即分析'}
            </button>
          </div>
        )}

        {selected && !analysisLoading && analysis && (
          <AnalysisDetail
            chapter={selected}
            analysis={analysis}
            onReAnalyze={handleAnalyze}
            analyzing={analyzing}
          />
        )}
      </div>
    </div>
  )
}

// ── 分析结果展示 ──────────────────────────────────────────────

function AnalysisDetail({
  chapter,
  analysis,
  onReAnalyze,
  analyzing,
}: {
  chapter: Chapter
  analysis: AnalysisResult
  onReAnalyze: () => void
  analyzing: boolean
}) {
  const date = new Date(analysis.created_at).toLocaleString('zh-CN', {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
  })

  return (
    <div className={styles.analysisDetail}>
      <div className={styles.analysisHeader}>
        <div>
          <h2 className={styles.analysisTitle}>第 {chapter.chapter_number} 章：{chapter.title || '（未命名）'}</h2>
          <div className={styles.analysisMeta}>分析时间：{date}</div>
        </div>
        <button
          className={styles.btnReAnalyze}
          onClick={onReAnalyze}
          disabled={analyzing}
        >
          {analyzing ? '分析中...' : '重新分析'}
        </button>
      </div>

      {analysis.hooks.length > 0 && (
        <Section title="悬念钩子" icon="🪝">
          <ul className={styles.stringList}>
            {analysis.hooks.map((h, i) => (
              <li key={i}>{h}</li>
            ))}
          </ul>
        </Section>
      )}

      {analysis.foreshadows_planted.length > 0 && (
        <Section title="本章埋下的伏笔" icon="⚡">
          {analysis.foreshadows_planted.map((f, i) => (
            <div key={i} className={styles.foreshadowCard}>
              <div className={styles.foreshadowTitle}>{f.title}</div>
              <div className={styles.foreshadowContent}>{f.content}</div>
              {f.hint_text && <div className={styles.foreshadowHint}>原文提示：{f.hint_text}</div>}
            </div>
          ))}
        </Section>
      )}

      {analysis.foreshadows_resolved.length > 0 && (
        <Section title="本章回收的伏笔" icon="✓">
          {analysis.foreshadows_resolved.map((f, i) => (
            <div key={i} className={styles.foreshadowCard}>
              <div className={styles.foreshadowTitle}>{f.title}</div>
              <div className={styles.foreshadowContent}>{f.resolution}</div>
            </div>
          ))}
        </Section>
      )}

      {analysis.character_events.length > 0 && (
        <Section title="角色重要事件" icon="♟">
          {analysis.character_events.map((e, i) => (
            <div key={i} className={styles.eventCard}>
              <span className={styles.eventChar}>{e.character}</span>
              <span className={styles.eventDesc}>{e.event}</span>
              {e.impact && <span className={styles.eventImpact}>{e.impact}</span>}
            </div>
          ))}
        </Section>
      )}

      {analysis.contradictions.length > 0 && (
        <Section title="潜在矛盾" icon="⚠">
          <ul className={`${styles.stringList} ${styles.contradictionList}`}>
            {analysis.contradictions.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </Section>
      )}

      {analysis.suggestions.length > 0 && (
        <Section title="改进建议" icon="💡">
          <ul className={styles.stringList}>
            {analysis.suggestions.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  )
}

function Section({
  title,
  icon,
  children,
}: {
  title: string
  icon: string
  children: React.ReactNode
}) {
  return (
    <div className={styles.section}>
      <div className={styles.sectionTitle}>
        <span className={styles.sectionIcon}>{icon}</span>
        {title}
      </div>
      <div className={styles.sectionBody}>{children}</div>
    </div>
  )
}
