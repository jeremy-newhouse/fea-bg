"""
Validator Agent.

Validates the quality and correctness of feature engineering results.
"""

from typing import Any

from app.agents.base import BaseAgent
from app.schemas.feature_engineering import ValidationResult, WorkflowState


class ValidatorAgent(BaseAgent):
    """
    Agent responsible for validating feature engineering results.

    Performs quality checks on selected and simulated features.
    """

    def __init__(self, llm: Any):
        """
        Initialize the Validator Agent.

        Args:
            llm: Language model for validation analysis
        """
        super().__init__(llm, "Validator")

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Validate feature engineering results.

        Args:
            state: Current workflow state

        Returns:
            State updates with validation results
        """
        selected_count = len(state.selected_features) if state.selected_features else 0
        simulated_count = len(state.simulated_features) if state.simulated_features else 0

        self.log("=" * 60)
        self.log(
            f"STARTING: Feature Validation | Market: {state.request.market} | "
            f"Features: {selected_count}"
        )
        self.log("=" * 60)

        if not state.selected_features or not state.simulated_features:
            return {
                "errors": ["Missing features for validation"],
                "current_agent": self.name,
            }

        try:
            self.log("")
            self.log("→ Performing validation checks...")
            self.log(f"  Selected Features: {len(state.selected_features)}")
            self.log(f"  Simulated Features: {len(state.simulated_features)}")

            issues = []
            warnings = []
            quality_score = 1.0

            self.log("")
            self.log("→ Check 1: Verifying feature count consistency...")
            # Check 1: Verify same number of features
            if len(state.selected_features) != len(state.simulated_features):
                issues.append(
                    "Mismatch between selected and simulated feature counts"
                )
                quality_score -= 0.3
                self.log(f"  ✗ Feature count mismatch (quality -0.3)")
            else:
                self.log(f"  ✓ Feature counts match")

            self.log("")
            self.log("→ Check 2: Verifying feature completeness...")
            # Check 2: Verify all selected features have simulations
            selected_names = {f.name for f in state.selected_features}
            simulated_names = {f.name for f in state.simulated_features}

            missing = selected_names - simulated_names
            if missing:
                issues.append(
                    f"Missing simulations for features: {', '.join(missing)}"
                )
                quality_score -= 0.2
                self.log(f"  ✗ Missing simulations: {', '.join(missing)} (quality -0.2)")
            else:
                self.log(f"  ✓ All features have simulations")

            self.log("")
            self.log("→ Check 3: Validating importance scores...")
            # Check 3: Validate importance scores
            low_importance = [
                f.name
                for f in state.selected_features
                if f.importance_score < 0.5
            ]
            if low_importance:
                warnings.append(
                    f"Low importance scores for: {', '.join(low_importance)}"
                )
                quality_score -= 0.1
                self.log(f"  ⚠ Low importance features: {', '.join(low_importance)} (quality -0.1)")
            else:
                self.log(f"  ✓ All features have acceptable importance scores")

            self.log("")
            self.log("→ Check 4: Validating simulation statistics...")
            # Check 4: Validate simulation statistics
            stat_issues = 0
            stat_warnings = 0
            for sim_feature in state.simulated_features:
                # Check for valid ranges
                if sim_feature.min_value >= sim_feature.max_value:
                    issues.append(
                        f"Invalid range for {sim_feature.name}: "
                        f"min >= max"
                    )
                    quality_score -= 0.1
                    stat_issues += 1

                # Check for reasonable std dev
                range_size = sim_feature.max_value - sim_feature.min_value
                if sim_feature.std_dev > range_size:
                    warnings.append(
                        f"Large std dev for {sim_feature.name} "
                        f"relative to range"
                    )
                    quality_score -= 0.05
                    stat_warnings += 1

                # Check mean is within range
                if not (
                    sim_feature.min_value
                    <= sim_feature.mean_value
                    <= sim_feature.max_value
                ):
                    issues.append(
                        f"Mean outside range for {sim_feature.name}"
                    )
                    quality_score -= 0.1
                    stat_issues += 1

            if stat_issues > 0:
                self.log(f"  ✗ Statistical issues found: {stat_issues}")
            if stat_warnings > 0:
                self.log(f"  ⚠ Statistical warnings: {stat_warnings}")
            if stat_issues == 0 and stat_warnings == 0:
                self.log(f"  ✓ All simulation statistics valid")

            # Clamp quality score
            quality_score = max(0.0, min(1.0, quality_score))

            # Determine overall validity
            is_valid = len(issues) == 0 and quality_score >= 0.6

            validation = ValidationResult(
                is_valid=is_valid,
                quality_score=quality_score,
                issues=issues,
                warnings=warnings,
            )

            self.log("")
            self.log("=" * 60)
            self.log("COMPLETE: Feature Validation")
            self.log(f"  Overall Valid: {is_valid}")
            self.log(f"  Quality Score: {quality_score:.1%}")
            self.log(f"  Issues Found: {len(issues)}")
            self.log(f"  Warnings: {len(warnings)}")
            self.log("=" * 60)

            return {
                "validation": validation,
                "current_agent": self.name,
            }

        except Exception as e:
            self.log(f"Error during validation: {e}")
            return {
                "errors": [f"Validation error: {str(e)}"],
                "current_agent": self.name,
            }
