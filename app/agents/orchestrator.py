"""
Orchestrator Agent.

Coordinates the workflow and manages agent routing.
"""

from typing import Any

from app.agents.base import BaseAgent
from app.schemas.feature_engineering import WorkflowState


class OrchestratorAgent(BaseAgent):
    """
    Agent responsible for orchestrating the entire workflow.

    Manages agent routing, error handling, and workflow coordination.
    """

    def __init__(self, llm: Any):
        """
        Initialize the Orchestrator Agent.

        Args:
            llm: Language model for orchestration decisions
        """
        super().__init__(llm, "Orchestrator")

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Determine the next agent to execute.

        Args:
            state: Current workflow state

        Returns:
            State updates with routing information
        """
        self.log("Orchestrating workflow...")

        # Check for errors
        if state.errors:
            self.log(f"Errors detected: {state.errors}")
            return {"current_agent": "Orchestrator"}

        # Determine next step
        if not state.data_summary:
            next_agent = "DataProcessor"
        elif not state.selected_features:
            next_agent = "FeatureSelector"
        elif state.human_approval_required and not state.human_approved:
            next_agent = "HumanApproval"
        elif not state.simulated_features:
            next_agent = "FeatureSimulator"
        elif not state.validation:
            next_agent = "Validator"
        elif not state.report:
            next_agent = "Reporter"
        else:
            next_agent = "END"

        self.log(f"Next agent: {next_agent}")

        return {
            "current_agent": "Orchestrator",
        }
