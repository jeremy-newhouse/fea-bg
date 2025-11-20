"""
Feature Selector Agent.

Uses LLM to select relevant features from transaction data.
"""

import json
from typing import Any

from app.agents.base import BaseAgent
from app.schemas.feature_engineering import SelectedFeature, WorkflowState


class FeatureSelectorAgent(BaseAgent):
    """
    Agent responsible for selecting relevant features from transaction data.

    Uses an LLM to analyze the data and select the most important features
    for the given market and use case.
    """

    def __init__(self, llm: Any):
        """
        Initialize the Feature Selector Agent.

        Args:
            llm: Language model for feature selection
        """
        super().__init__(llm, "FeatureSelector")

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Select relevant features from the transaction data.

        Args:
            state: Current workflow state

        Returns:
            State updates with selected features
        """
        # Determine available columns count
        available_columns = 10  # Default count from context

        self.log("=" * 60)
        self.log(
            f"STARTING: Feature Selection | Market: {state.request.market} | "
            f"Available Columns: {available_columns}"
        )
        self.log("=" * 60)

        if not state.data_summary:
            return {
                "errors": ["No data summary available"],
                "current_agent": self.name,
            }

        try:
            # Build context for LLM
            self.log("")
            self.log("→ Building context for LLM...")
            self.log(f"  Total Transactions: {state.data_summary.total_transactions:,}")
            self.log(f"  Total Amount: ${state.data_summary.total_amount:,.2f}")
            self.log(f"  Unique Customers: {state.data_summary.unique_customers:,}")
            self.log(f"  Unique Merchants: {state.data_summary.unique_merchants:,}")
            self.log(f"  Unique Products: {state.data_summary.unique_products:,}")

            context = f"""
            Market: {state.request.market}
            Date Range: {state.request.start_date} to {state.request.end_date}

            Data Summary:
            - Total Transactions: {state.data_summary.total_transactions}
            - Total Amount: ${state.data_summary.total_amount}
            - Unique Customers: {state.data_summary.unique_customers}
            - Unique Merchants: {state.data_summary.unique_merchants}
            - Unique Products: {state.data_summary.unique_products}

            Sample transaction fields available:
            - transaction_date, amount, quantity, payment_method
            - status, risk_score, is_fraudulent
            - customer_id, merchant_id, product_id
            """

            system_prompt = """
            You are a feature engineering expert. Your task is to select the most
            important features for transaction analysis and fraud detection.

            Consider features that would be useful for:
            - Fraud detection
            - Customer behavior analysis
            - Transaction pattern recognition
            - Risk assessment

            Return a JSON array of features with this structure:
            [
                {
                    "name": "feature_name",
                    "feature_type": "numerical|categorical|temporal",
                    "description": "what this feature represents",
                    "importance_score": 0.0-1.0,
                    "selection_reason": "why this feature is important"
                }
            ]

            Select up to 5 features. Return ONLY the JSON array, no other text.
            """

            user_prompt = f"""
            Based on this transaction data summary, select the {state.request.max_features}
            most important features:

            {context}
            """

            self.log("")
            self.log("→ Invoking LLM for feature selection...")
            self.log(f"  Max Features: {state.request.max_features}")
            self.log(f"  LLM Model: {self.llm.__class__.__name__}")

            # Get LLM response
            response = await self.invoke_llm(system_prompt, user_prompt)

            # Parse response
            # Remove markdown code blocks if present
            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]
            if response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]
            response = response.strip()

            features_data = json.loads(response)

            # Convert to SelectedFeature objects
            selected_features = [
                SelectedFeature(**feature) for feature in features_data
            ]

            self.log("")
            self.log("→ Parsing LLM response...")
            self.log(f"  Features Selected: {len(selected_features)}")

            # Log selected features with importance scores
            for feature in selected_features:
                self.log(
                    f"  - {feature.name} ({feature.feature_type}): "
                    f"importance={feature.importance_score:.2f}"
                )

            # Check if human approval is needed
            human_approval_required = any(
                f.importance_score < 0.6 for f in selected_features
            )

            low_score_count = sum(
                1 for f in selected_features if f.importance_score < 0.6
            )
            if human_approval_required:
                self.log("")
                self.log(
                    f"⚠ Human approval required: {low_score_count} feature(s) "
                    f"with importance < 0.6"
                )

            avg_importance = sum(f.importance_score for f in selected_features) / len(selected_features)

            self.log("")
            self.log("=" * 60)
            self.log("COMPLETE: Feature Selection")
            self.log(f"  Features Selected: {len(selected_features)}")
            self.log(f"  Average Importance: {avg_importance:.2f}")
            self.log(f"  Human Approval Required: {human_approval_required}")
            self.log("=" * 60)

            return {
                "selected_features": selected_features,
                "current_agent": self.name,
                "human_approval_required": human_approval_required,
            }

        except Exception as e:
            self.log(f"Error selecting features: {e}")
            return {
                "errors": [f"Feature selection error: {str(e)}"],
                "current_agent": self.name,
            }
