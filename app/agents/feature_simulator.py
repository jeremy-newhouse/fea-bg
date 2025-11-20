"""
Feature Simulator Agent.

Simulates feature values and distributions based on selected features.
"""

import json
import random
from typing import Any

from app.agents.base import BaseAgent
from app.schemas.feature_engineering import SimulatedFeature, WorkflowState
from app.core.config import settings


class FeatureSimulatorAgent(BaseAgent):
    """
    Agent responsible for simulating feature values and distributions.

    Uses statistical analysis and LLM guidance to create realistic
    feature distributions.
    """

    def __init__(self, llm: Any):
        """
        Initialize the Feature Simulator Agent.

        Args:
            llm: Language model for simulation guidance
        """
        super().__init__(llm, "FeatureSimulator")

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Simulate feature values and distributions.

        Args:
            state: Current workflow state

        Returns:
            State updates with simulated features
        """
        feature_count = len(state.selected_features) if state.selected_features else 0

        self.log("=" * 60)
        self.log(
            f"STARTING: Feature Simulation | Market: {state.request.market} | "
            f"Features: {feature_count}"
        )
        self.log("=" * 60)

        if not state.selected_features:
            return {
                "errors": ["No selected features available"],
                "current_agent": self.name,
            }

        try:
            self.log("")
            self.log("→ Preparing features for simulation...")
            for feature in state.selected_features:
                self.log(
                    f"  - {feature.name} ({feature.feature_type}): "
                    f"importance={feature.importance_score:.2f}"
                )

            # Build context for LLM
            features_list = "\n".join(
                [
                    f"- {f.name} ({f.feature_type}): {f.description}"
                    for f in state.selected_features
                ]
            )

            system_prompt = """
            You are a data scientist expert in feature engineering and statistical simulation.
            Your task is to generate realistic statistical parameters for feature distributions.

            For each feature, provide:
            - Realistic mean and standard deviation
            - Appropriate min/max bounds
            - Distribution type

            Return a JSON array with this structure:
            [
                {
                    "name": "feature_name",
                    "mean_value": float,
                    "std_dev": float,
                    "min_value": float,
                    "max_value": float
                }
            ]

            Return ONLY the JSON array, no other text.
            """

            user_prompt = f"""
            Based on transaction data for market {state.request.market}, generate
            statistical parameters for these features:

            {features_list}

            Consider realistic ranges for e-commerce/payment transactions.
            """

            self.log("")
            self.log("→ Invoking LLM for statistical parameter generation...")
            self.log(f"  Features to Simulate: {len(state.selected_features)}")
            self.log(f"  Sample Size: {settings.simulation_samples}")

            # Get LLM response
            response = await self.invoke_llm(system_prompt, user_prompt)

            # Parse response
            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]
            if response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]
            response = response.strip()

            params_data = json.loads(response)

            self.log("")
            self.log("→ Generating statistical distributions...")

            # Generate simulated features with sample values
            simulated_features = []
            num_samples = settings.simulation_samples

            for params in params_data:
                # Generate sample values using normal distribution
                mean = params.get("mean_value") or 0.0
                std = params.get("std_dev") or 1.0
                min_val = params.get("min_value") or 0.0
                max_val = params.get("max_value") or 100.0

                # Ensure all values are floats and not None
                mean = float(mean) if mean is not None else 0.0
                std = float(std) if std is not None and std > 0 else 1.0
                min_val = float(min_val) if min_val is not None else 0.0
                max_val = float(max_val) if max_val is not None else 100.0

                # Ensure min < max
                if min_val >= max_val:
                    max_val = min_val + 100.0

                samples = []
                for _ in range(num_samples):
                    # Generate value with normal distribution
                    value = random.gauss(mean, std)
                    # Clamp to min/max
                    value = max(min_val, min(max_val, value))
                    samples.append(round(value, 2))

                simulated_feature = SimulatedFeature(
                    name=params["name"],
                    mean_value=mean,
                    std_dev=std,
                    min_value=min_val,
                    max_value=max_val,
                    sample_values=samples[:10],  # Store only first 10 for display
                )
                simulated_features.append(simulated_feature)

                # Log simulation details
                self.log(
                    f"  - {params['name']}: mean={mean:.2f}, std={std:.2f}, "
                    f"range=[{min_val:.2f}, {max_val:.2f}]"
                )

            # Calculate aggregate statistics
            total_samples = len(simulated_features) * num_samples
            avg_mean = sum(f.mean_value for f in simulated_features) / len(simulated_features)
            avg_std = sum(f.std_dev for f in simulated_features) / len(simulated_features)

            self.log("")
            self.log("=" * 60)
            self.log("COMPLETE: Feature Simulation")
            self.log(f"  Features Simulated: {len(simulated_features)}")
            self.log(f"  Total Sample Values: {total_samples:,}")
            self.log(f"  Average Mean: {avg_mean:.2f}")
            self.log(f"  Average Std Dev: {avg_std:.2f}")
            self.log("=" * 60)

            return {
                "simulated_features": simulated_features,
                "current_agent": self.name,
            }

        except Exception as e:
            self.log(f"Error simulating features: {e}")
            return {
                "errors": [f"Feature simulation error: {str(e)}"],
                "current_agent": self.name,
            }
