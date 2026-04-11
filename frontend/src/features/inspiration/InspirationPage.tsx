/**
 * 灵感模式 — 对话式向导创建项目。
 *
 * 步骤：idea → title → description → theme → genre
 *       → perspective → outline_mode → confirm → 创建项目
 *
 * 特性：
 * - AI 生成 title/description/theme/genre 的 6 个候选选项
 * - 每步支持"重新生成"反馈
 * - 对话进度自动保存到 localStorage（24h 有效期）
 */
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiFetch } from '@/api/client'
import styles from './InspirationPage.module.css'

// ── 类型定义 ──────────────────────────────────────────────────

type Step =
  | 'idea'
  | 'title'
  | 'description'
  | 'theme'
  | 'genre'
  | 'perspective'
  | 'outline_mode'
  | 'confirm'

interface Message {
  type: 'ai' | 'user'
  content: string
  options?: string[]
  isMultiSelect?: boolean
  optionsDisabled?: boolean
  canRefine?: boolean
  step?: Step
}

interface WizardData {
  title: string
  description: string
  theme: string
  genre: string[]
  narrative_perspective: string
  outline_mode: 'one-to-one' | 'one-to-many'
}

interface CacheData {
  messages: Message[]
  currentStep: Step
  wizardData: Partial<WizardData>
  initialIdea: string
  timestamp: number
}

// ── 静态配置 ──────────────────────────────────────────────────

const CACHE_KEY = 'inspiration_cache_v1'
const CACHE_TTL = 24 * 60 * 60 * 1000

const PERSPECTIVE_OPTIONS = [
  '第一人称（我）',
  '第三人称有限视角',
  '第三人称全知视角',
  '多人称交替叙事',
]

const OUTLINE_MODE_OPTIONS = [
  { value: 'one-to-many' as const, label: '一章多节（深度创作）', desc: '每章分多个场景，适合长篇' },
  { value: 'one-to-one' as const, label: '一章一节（快速创作）', desc: '章节即场景，适合中短篇' },
]

// ── 工具函数 ──────────────────────────────────────────────────

function stepLabel(step: Step): string {
  const map: Record<string, string> = {
    title: '书名',
    description: '简介',
    theme: '主题',
    genre: '类型',
  }
  return map[step] ?? step
}

// ── 主组件 ───────────────────────────────────────────────────

export function InspirationPage() {
  const navigate = useNavigate()
  const [messages, setMessages] = useState<Message[]>([
    {
      type: 'ai',
      content: '你好！我是你的 AI 创作助手。让我们一起创作一部精彩的小说吧！\n\n请告诉我，你想写一本什么样的小说？',
    },
  ])
  const [currentStep, setCurrentStep] = useState<Step>('idea')
  const [wizardData, setWizardData] = useState<Partial<WizardData>>({})
  const [initialIdea, setInitialIdea] = useState('')
  const [inputValue, setInputValue] = useState('')
  const [loading, setLoading] = useState(false)
  const [creating, setCreating] = useState(false)

  // 反馈
  const [feedbackTarget, setFeedbackTarget] = useState<number | null>(null)
  const [feedbackValue, setFeedbackValue] = useState('')
  const [refining, setRefining] = useState(false)

  // 多选（genre 步骤）
  const [multiSelected, setMultiSelected] = useState<string[]>([])

  const chatRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const [cacheLoaded, setCacheLoaded] = useState(false)

  // ── 缓存 ────────────────────────────────────────────────────

  useEffect(() => {
    if (cacheLoaded) return
    try {
      const raw = localStorage.getItem(CACHE_KEY)
      if (!raw) return
      const data: CacheData = JSON.parse(raw)
      if (Date.now() - data.timestamp > CACHE_TTL) {
        localStorage.removeItem(CACHE_KEY)
        return
      }
      if (data.messages.length > 1) {
        setMessages(data.messages)
        setCurrentStep(data.currentStep)
        setWizardData(data.wizardData)
        setInitialIdea(data.initialIdea)
      }
    } catch {
      localStorage.removeItem(CACHE_KEY)
    } finally {
      setCacheLoaded(true)
    }
  }, [cacheLoaded])

  useEffect(() => {
    if (!cacheLoaded) return
    if (currentStep === 'confirm') return
    const t = setTimeout(() => {
      if (messages.length <= 1) return
      const data: CacheData = {
        messages,
        currentStep,
        wizardData,
        initialIdea,
        timestamp: Date.now(),
      }
      localStorage.setItem(CACHE_KEY, JSON.stringify(data))
    }, 500)
    return () => clearTimeout(t)
  }, [messages, currentStep, wizardData, initialIdea, cacheLoaded])

  // ── 自动滚动 ─────────────────────────────────────────────────

  useEffect(() => {
    setTimeout(() => {
      chatRef.current?.scrollTo({ top: chatRef.current.scrollHeight, behavior: 'smooth' })
    }, 80)
  }, [messages])

  // ── AI 调用 ──────────────────────────────────────────────────

  async function fetchOptions(
    step: Step,
    context: Record<string, unknown>,
  ): Promise<{ prompt: string; options: string[]; error?: string }> {
    return apiFetch('/inspiration/generate-options', {
      method: 'POST',
      body: JSON.stringify({ step, context }),
    })
  }

  async function fetchRefine(
    step: Step,
    context: Record<string, unknown>,
    feedback: string,
    previousOptions: string[],
  ): Promise<{ prompt: string; options: string[]; error?: string }> {
    return apiFetch('/inspiration/refine-options', {
      method: 'POST',
      body: JSON.stringify({ step, context, feedback, previous_options: previousOptions }),
    })
  }

  // ── 发送消息 ─────────────────────────────────────────────────

  function addMessage(msg: Message) {
    setMessages((prev) => [...prev, msg])
  }

  async function handleSend() {
    const text = inputValue.trim()
    if (!text) return
    setInputValue('')
    addMessage({ type: 'user', content: text })
    await processUserInput(text)
  }

  async function processUserInput(text: string) {
    if (currentStep === 'idea') {
      setInitialIdea(text)
      await callAiStep('title', { initial_idea: text })
    }
  }

  async function callAiStep(
    step: Step,
    extraContext?: Record<string, unknown>,
  ) {
    setLoading(true)
    try {
      const context = buildContext(extraContext)
      const res = await fetchOptions(step, context)
      const aiMsg: Message = {
        type: 'ai',
        content: res.prompt || `请选择一个${stepLabel(step)}：`,
        options: res.options ?? [],
        isMultiSelect: step === 'genre',
        canRefine: true,
        step,
      }
      addMessage(aiMsg)
      setCurrentStep(step)
    } catch {
      addMessage({ type: 'ai', content: 'AI 生成失败，请点击重新生成或手动输入。' })
    } finally {
      setLoading(false)
    }
  }

  function buildContext(extra?: Record<string, unknown>): Record<string, unknown> {
    return {
      initial_idea: initialIdea,
      title: wizardData.title ?? '',
      description: wizardData.description ?? '',
      theme: wizardData.theme ?? '',
      ...extra,
    }
  }

  // ── 选项选择 ─────────────────────────────────────────────────

  function handleOptionClick(msgIdx: number, option: string) {
    const msg = messages[msgIdx]
    if (!msg || msg.optionsDisabled) return

    if (msg.isMultiSelect) {
      setMultiSelected((prev) =>
        prev.includes(option) ? prev.filter((o) => o !== option) : [...prev, option],
      )
      return
    }

    // 单选：禁用当前消息选项
    setMessages((prev) =>
      prev.map((m, i) => (i === msgIdx ? { ...m, optionsDisabled: true, canRefine: false } : m)),
    )
    addMessage({ type: 'user', content: option })
    handleStepSelection(msg.step!, option)
  }

  function handleMultiSelectConfirm(msgIdx: number) {
    if (multiSelected.length === 0) return
    const selected = [...multiSelected]
    setMultiSelected([])
    setMessages((prev) =>
      prev.map((m, i) => (i === msgIdx ? { ...m, optionsDisabled: true, canRefine: false } : m)),
    )
    addMessage({ type: 'user', content: `类型：${selected.join('、')}` })
    handleStepSelection('genre', selected)
  }

  async function handleStepSelection(step: Step, value: string | string[]) {
    if (step === 'perspective') {
      const updated = { ...wizardData, narrative_perspective: value as string }
      setWizardData(updated)
      addMessage({
        type: 'ai',
        content: '选择创作模式：',
        options: OUTLINE_MODE_OPTIONS.map((o) => `${o.label}（${o.desc}）`),
        step: 'outline_mode',
      })
      setCurrentStep('outline_mode')
    } else if (step === 'outline_mode') {
      const mode: 'one-to-many' | 'one-to-one' = (value as string).includes('多节')
        ? 'one-to-many'
        : 'one-to-one'
      const updated = { ...wizardData, outline_mode: mode }
      setWizardData(updated)
      showConfirm(updated)
    } else if (step === 'genre') {
      const updated = { ...wizardData, genre: value as string[] }
      setWizardData(updated)
      addMessage({
        type: 'ai',
        content: '选择叙事视角：',
        options: PERSPECTIVE_OPTIONS,
        step: 'perspective',
      })
      setCurrentStep('perspective')
    } else {
      // title / description / theme
      const updated = { ...wizardData, [step]: value as string }
      setWizardData(updated)
      const nextStep: Partial<Record<Step, Step>> = {
        title: 'description',
        description: 'theme',
        theme: 'genre',
      }
      const next = nextStep[step]
      if (next) await callAiStep(next)
    }
  }

  function showConfirm(data: Partial<WizardData>) {
    const genreStr = Array.isArray(data.genre) ? data.genre.join('、') : data.genre ?? ''
    addMessage({
      type: 'ai',
      content:
        `一切准备就绪！以下是你的小说设定：\n\n` +
        `**书名**：${data.title ?? ''}\n` +
        `**类型**：${genreStr}\n` +
        `**简介**：${data.description ?? ''}\n` +
        `**主题**：${data.theme ?? ''}\n` +
        `**视角**：${data.narrative_perspective ?? ''}\n` +
        `**模式**：${data.outline_mode === 'one-to-many' ? '一章多节' : '一章一节'}\n\n` +
        `点击下方按钮创建项目，或点击"重新开始"修改设定。`,
    })
    setCurrentStep('confirm')
  }

  // ── 反馈优化 ─────────────────────────────────────────────────

  async function handleRefine(msgIdx: number) {
    const feedback = feedbackValue.trim()
    if (!feedback) return

    const msg = messages[msgIdx]
    if (!msg || !msg.options || !msg.step) return
    const step = msg.step as 'title' | 'description' | 'theme' | 'genre'
    const prevOptions = msg.options

    setFeedbackTarget(null)
    setFeedbackValue('')
    setRefining(true)

    setMessages((prev) =>
      prev.map((m, i) =>
        i === msgIdx ? { ...m, optionsDisabled: true, canRefine: false } : m,
      ),
    )
    addMessage({ type: 'user', content: `💭 ${feedback}` })

    try {
      const res = await fetchRefine(step, buildContext(), feedback, prevOptions)
      addMessage({
        type: 'ai',
        content: res.prompt || `根据反馈重新生成了${stepLabel(step)}选项：`,
        options: res.options ?? [],
        isMultiSelect: step === 'genre',
        canRefine: true,
        step,
      })
    } catch {
      addMessage({ type: 'ai', content: '优化失败，请重试。' })
    } finally {
      setRefining(false)
    }
  }

  // ── 创建项目 ─────────────────────────────────────────────────

  async function handleCreate() {
    setCreating(true)
    try {
      const genre = Array.isArray(wizardData.genre)
        ? wizardData.genre.join('、')
        : wizardData.genre ?? ''
      const project = await apiFetch<{ id: string }>('/projects', {
        method: 'POST',
        body: JSON.stringify({
          title: wizardData.title ?? '未命名作品',
          genre,
          description: wizardData.description ?? '',
          theme: wizardData.theme ?? '',
          narrative_perspective: wizardData.narrative_perspective ?? '',
          wizard_status: 'new',
        }),
      })
      localStorage.removeItem(CACHE_KEY)
      navigate(`/projects/${project.id}`)
    } catch {
      addMessage({ type: 'ai', content: '创建项目失败，请重试。' })
    } finally {
      setCreating(false)
    }
  }

  // ── 重置 ──────────────────────────────────────────────────────

  function handleReset() {
    localStorage.removeItem(CACHE_KEY)
    setMessages([
      {
        type: 'ai',
        content: '你好！我是你的 AI 创作助手。让我们一起创作一部精彩的小说吧！\n\n请告诉我，你想写一本什么样的小说？',
      },
    ])
    setCurrentStep('idea')
    setWizardData({})
    setInitialIdea('')
    setMultiSelected([])
    setFeedbackTarget(null)
  }

  // ── 渲染 ──────────────────────────────────────────────────────

  const isInputVisible = currentStep === 'idea'

  return (
    <div className={styles.root}>
      {/* 顶部工具栏 */}
      <div className={styles.toolbar}>
        <h2 className={styles.toolbarTitle}>灵感创作向导</h2>
        <button className={styles.resetBtn} onClick={handleReset}>
          重新开始
        </button>
      </div>

      {/* 对话区 */}
      <div className={styles.chat} ref={chatRef}>
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`${styles.msgRow} ${msg.type === 'user' ? styles.msgUser : styles.msgAi}`}
          >
            {msg.type === 'ai' && <div className={styles.avatar}>✦</div>}

            <div className={styles.bubble}>
              {/* 消息文本（支持换行和加粗） */}
              <div
                className={styles.bubbleText}
                dangerouslySetInnerHTML={{
                  __html: msg.content
                    .replace(/\n/g, '<br/>')
                    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>'),
                }}
              />

              {/* 选项列表 */}
              {msg.options && msg.options.length > 0 && (
                <div className={styles.optionArea}>
                  <div
                    className={`${styles.options} ${msg.isMultiSelect ? styles.optionsMulti : ''}`}
                  >
                    {msg.options.map((opt, oi) => {
                      const isSelected = msg.isMultiSelect && multiSelected.includes(opt)
                      return (
                        <button
                          key={oi}
                          className={`${styles.optionBtn} ${isSelected ? styles.optionSelected : ''} ${msg.optionsDisabled ? styles.optionDisabled : ''}`}
                          onClick={() => handleOptionClick(i, opt)}
                          disabled={msg.optionsDisabled && !msg.isMultiSelect}
                        >
                          {msg.isMultiSelect && (
                            <span className={styles.checkbox}>{isSelected ? '✓' : '○'}</span>
                          )}
                          {opt}
                        </button>
                      )
                    })}
                  </div>

                  {/* 多选确认按钮 */}
                  {msg.isMultiSelect && !msg.optionsDisabled && (
                    <button
                      className={styles.confirmBtn}
                      onClick={() => handleMultiSelectConfirm(i)}
                      disabled={multiSelected.length === 0}
                    >
                      确认选择 ({multiSelected.length})
                    </button>
                  )}

                  {/* 反馈区域 */}
                  {msg.canRefine && !msg.optionsDisabled && (
                    <div className={styles.refineArea}>
                      {feedbackTarget === i ? (
                        <div className={styles.feedbackInput}>
                          <input
                            className={styles.feedbackField}
                            value={feedbackValue}
                            onChange={(e) => setFeedbackValue(e.target.value)}
                            placeholder="描述你的需求，例如：更有张力一些..."
                            onKeyDown={(e) => e.key === 'Enter' && handleRefine(i)}
                            autoFocus
                          />
                          <button
                            className={styles.feedbackSubmit}
                            onClick={() => handleRefine(i)}
                            disabled={refining}
                          >
                            {refining ? '...' : '发送'}
                          </button>
                          <button
                            className={styles.feedbackCancel}
                            onClick={() => setFeedbackTarget(null)}
                          >
                            取消
                          </button>
                        </div>
                      ) : (
                        <button
                          className={styles.refineBtn}
                          onClick={() => setFeedbackTarget(i)}
                        >
                          ↺ 不满意？重新生成
                        </button>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* 确认步骤按钮 */}
              {currentStep === 'confirm' && i === messages.length - 1 && (
                <div className={styles.confirmArea}>
                  <button
                    className={styles.createBtn}
                    onClick={handleCreate}
                    disabled={creating}
                  >
                    {creating ? '创建中...' : '创建项目 →'}
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}

        {/* 加载提示 */}
        {(loading || refining) && (
          <div className={`${styles.msgRow} ${styles.msgAi}`}>
            <div className={styles.avatar}>✦</div>
            <div className={`${styles.bubble} ${styles.bubbleLoading}`}>
              <span className={styles.dots}>
                <span />
                <span />
                <span />
              </span>
            </div>
          </div>
        )}
      </div>

      {/* 输入框（仅 idea 步骤显示） */}
      {isInputVisible && (
        <div className={styles.inputArea}>
          <textarea
            ref={inputRef}
            className={styles.input}
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="描述你的创意想法..."
            rows={2}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                handleSend()
              }
            }}
          />
          <button
            className={styles.sendBtn}
            onClick={handleSend}
            disabled={loading || !inputValue.trim()}
          >
            发送
          </button>
        </div>
      )}
    </div>
  )
}
