"""
Base agent class for LangGraph agents.

Provides common functionality for all agents.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from app.schemas.feature_engineering import WorkflowState


class BaseAgent(ABC):
    """
    Base class for all LangGraph agents.

    Each agent implements the execute method to perform its specific task.
    """

    def __init__(self, llm: BaseChatModel, name: str):
        """
        Initialize the agent.

        Args:
            llm: Language model for the agent
            name: Agent name for logging/tracking
        """
        self.llm = llm
        self.name = name

    @abstractmethod
    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Execute the agent's task.

        Args:
            state: Current workflow state

        Returns:
            Dictionary with state updates
        """
        pass

    async def invoke_llm(
        self, system_prompt: str, user_prompt: str
    ) -> str:
        """
        Invoke the LLM with system and user prompts.

        Args:
            system_prompt: System message defining agent behavior
            user_prompt: User message with the task

        Returns:
            LLM response as string
        """
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        response = await self.llm.ainvoke(messages)
        return response.content

    def log(self, message: str) -> None:
        """
        Log a message from this agent with timestamp.

        Args:
            message: Message to log
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] [{self.name}] {message}")
