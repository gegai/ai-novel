"""
LangChain AI 服务层。

使用 LCEL（LangChain Expression Language）构建 Chain：
    prompt_template | llm | output_parser

支持：
- 流式输出（用于 SSE）
- 结构化输出（Function Call / with_structured_output）
- 多提供商切换（OpenAI / Anthropic）
- MCP 工具集成

设计：
    LangChainService 是无状态的，每次调用时接收配置参数。
    调用方（Service 层）负责从数据库读取用户配置并传入。
"""
import json
from collections.abc import AsyncGenerator
from typing import Any

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI

from app.core.config import settings


# ── 提供商工厂 ────────────────────────────────────────────────

def build_llm(
    provider: str,
    model: str,
    api_key: str,
    base_url: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    streaming: bool = False,
) -> BaseChatModel:
    """
    根据配置构建 LangChain LLM 实例。

    Args:
        provider: "openai" 或 "anthropic"
        model: 模型名称
        api_key: API 密钥
        base_url: 自定义 API 地址（空字符串使用默认值）
        temperature: 温度参数
        max_tokens: 最大输出 token 数
        streaming: 是否启用流式模式

    Returns:
        BaseChatModel 实例
    """
    common = dict(
        temperature=temperature,
        max_tokens=max_tokens,
        streaming=streaming,
    )

    if provider == "openai":
        return ChatOpenAI(
            model=model,
            api_key=api_key or settings.openai_api_key,
            base_url=base_url or settings.openai_base_url or None,
            **common,
        )
    elif provider == "anthropic":
        return ChatAnthropic(
            model=model,
            api_key=api_key or settings.anthropic_api_key,
            **common,
        )
    else:
        raise ValueError(f"不支持的 AI 提供商: {provider}")


# ── 核心 AI 服务 ──────────────────────────────────────────────

class LangChainService:
    """
    LangChain 统一 AI 服务。

    使用方式（在上层 Service 中）：
        ai = LangChainService(provider="openai", model="gpt-4o", ...)

        # 普通文本生成
        text = await ai.generate(prompt="...")

        # 流式生成（返回 AsyncGenerator，用于 SSE）
        async for chunk in ai.stream(prompt="..."):
            yield chunk

        # 结构化 JSON 输出（Function Call）
        data = await ai.generate_structured(prompt="...", schema=MyPydanticModel)

        # 带工具的 Agent
        result = await ai.run_with_tools(prompt="...", tools=[MyTool()])
    """

    def __init__(
        self,
        provider: str,
        model: str,
        api_key: str = "",
        base_url: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        system_prompt: str | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        self.system_prompt = system_prompt

        # 保存原始配置，供 generate() 直接调用 SDK 使用
        self._api_key = api_key
        self._base_url = base_url
        self._temperature = temperature
        self._max_tokens = max_tokens

        # 构建两种 LLM：一个流式，一个非流式
        self._llm = build_llm(provider, model, api_key, base_url, temperature, max_tokens)
        self._llm_stream = build_llm(
            provider, model, api_key, base_url, temperature, max_tokens, streaming=True
        )

    def _build_messages(self, prompt: str) -> list:
        """构建消息列表，自动注入系统提示词。"""
        messages = []
        if self.system_prompt:
            messages.append(SystemMessage(content=self.system_prompt))
        messages.append(HumanMessage(content=prompt))
        return messages

    async def generate(self, prompt: str) -> str:
        """
        非流式文本生成。

        直接调用 provider SDK，绕过 LangChain 的响应解析层，
        兼容自定义 base_url 的第三方 OpenAI 兼容接口。
        """
        if self.provider == "openai":
            from openai import AsyncOpenAI
            msgs: list[dict[str, str]] = []
            if self.system_prompt:
                msgs.append({"role": "system", "content": self.system_prompt})
            msgs.append({"role": "user", "content": prompt})
            client = AsyncOpenAI(
                api_key=self._api_key or settings.openai_api_key,
                base_url=self._base_url or settings.openai_base_url or None,
                timeout=300
            )
            resp = await client.chat.completions.create(
                model=self.model,
                messages=msgs,
                temperature=self._temperature,
                max_tokens=self._max_tokens,
            )
            return resp.choices[0].message.content or ""

        elif self.provider == "anthropic":
            from anthropic import AsyncAnthropic
            client = AsyncAnthropic(
                api_key=self._api_key or settings.anthropic_api_key,
            )
            resp = await client.messages.create(
                model=self.model,
                max_tokens=self._max_tokens,
                temperature=self._temperature,
                system=self.system_prompt or "",
                messages=[{"role": "user", "content": prompt}],
            )
            content = resp.content[0]
            return content.text if hasattr(content, "text") else ""

        else:
            raise ValueError(f"不支持的 AI 提供商: {self.provider}")

    async def stream(self, prompt: str) -> AsyncGenerator[str, None]:
        """
        流式文本生成，返回 AsyncGenerator[str]。

        用于 SSE 流式推送给前端：
            async for chunk in ai.stream(prompt):
                yield f"data: {chunk}\\n\\n"
        """
        messages = self._build_messages(prompt)
        chain = self._llm_stream | StrOutputParser()
        async for chunk in chain.astream(messages):
            yield chunk

    async def generate_structured(
        self,
        prompt: str,
        schema: type,
        max_retries: int = 3,
    ) -> Any:
        """
        结构化输出（Function Call / Tool Calling）。

        使用 LangChain 的 with_structured_output，
        让模型直接返回符合 Pydantic Schema 的结构化数据。

        Args:
            prompt: 用户提示词
            schema: Pydantic BaseModel 类，描述期望的输出结构
            max_retries: 解析失败时的最大重试次数

        Returns:
            schema 实例

        示例：
            class ChapterAnalysis(BaseModel):
                hooks: list[str]
                foreshadows: list[str]

            result = await ai.generate_structured(prompt, ChapterAnalysis)
        """
        # with_structured_output 内部使用 Function Call 或 JSON mode
        structured_llm = self._llm.with_structured_output(
            schema,
            method="function_calling",  # 强制使用 Function Call
        )
        messages = self._build_messages(prompt)
        return await structured_llm.ainvoke(messages)

    async def run_with_tools(
        self,
        prompt: str,
        tools: list[BaseTool],
        max_rounds: int | None = None,
    ) -> str:
        """
        带工具的 Agent 执行（ReAct 模式）。

        LLM 会决定是否调用工具，工具结果会回传给 LLM 继续处理，
        直到 LLM 给出最终回答或达到最大轮数。

        Args:
            prompt: 用户任务描述
            tools: LangChain Tool 列表
            max_rounds: 最大工具调用轮数（None 使用全局配置）

        Returns:
            最终文本回答
        """
        from langchain.agents import AgentExecutor, create_tool_calling_agent
        from langchain_core.prompts import MessagesPlaceholder

        _max_rounds = max_rounds or settings.mcp_max_rounds

        # 构建支持工具调用的 Prompt（需要包含 agent_scratchpad）
        prompt_template = ChatPromptTemplate.from_messages([
            ("system", self.system_prompt or "你是一个智能助手。"),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ])

        # 绑定工具到 LLM
        llm_with_tools = self._llm.bind_tools(tools)

        # 创建 Tool Calling Agent
        agent = create_tool_calling_agent(llm_with_tools, tools, prompt_template)

        executor = AgentExecutor(
            agent=agent,
            tools=tools,
            max_iterations=_max_rounds,
            verbose=settings.debug,   # debug 模式下打印 Agent 思考过程
            return_intermediate_steps=False,
        )

        result = await executor.ainvoke({"input": prompt})
        return str(result.get("output", ""))

    async def stream_with_tools(
        self,
        prompt: str,
        tools: list[BaseTool],
        max_rounds: int | None = None,
    ) -> AsyncGenerator[str, None]:
        """
        带工具的流式生成。

        工具调用阶段不流式，最终文本回答阶段流式输出。
        """
        from langchain.agents import AgentExecutor, create_tool_calling_agent
        from langchain_core.prompts import MessagesPlaceholder

        _max_rounds = max_rounds or settings.mcp_max_rounds

        prompt_template = ChatPromptTemplate.from_messages([
            ("system", self.system_prompt or "你是一个智能助手。"),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ])

        llm_with_tools = self._llm_stream.bind_tools(tools)
        agent = create_tool_calling_agent(llm_with_tools, tools, prompt_template)
        executor = AgentExecutor(
            agent=agent,
            tools=tools,
            max_iterations=_max_rounds,
            verbose=settings.debug,
        )

        # astream_events 可以监听所有事件，过滤出文本 chunk
        async for event in executor.astream_events(
            {"input": prompt}, version="v2"
        ):
            if (
                event["event"] == "on_chat_model_stream"
                and event["data"].get("chunk")
            ):
                chunk = event["data"]["chunk"]
                if hasattr(chunk, "content") and isinstance(chunk.content, str):
                    yield chunk.content
