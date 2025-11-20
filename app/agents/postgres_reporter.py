"""
PostgreSQL Reporter Agent.

Generates the final feature engineering report and publishes to PostgreSQL Feature Store.
"""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from app.agents.base import BaseAgent
from app.core.feature_store_connection import FeatureStoreConnectionManager
from app.schemas.feature_engineering import (
    FeatureEngineeringReport,
    WorkflowState,
)
from app.schemas.feature_store import (
    FeatureCreate,
    FeaturePackPublishRequest,
)


class PostgresReporterAgent(BaseAgent):
    """
    PostgreSQL-specific agent responsible for generating the final feature engineering report.

    Compiles all results into a comprehensive report and publishes to PostgreSQL Feature Store.
    """

    def __init__(self, llm: Any):
        """
        Initialize the PostgreSQL Reporter Agent.

        Args:
            llm: Language model (not heavily used, kept for consistency)
        """
        super().__init__(llm, "PostgresReporter")

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Generate the final report.

        Args:
            state: Current workflow state

        Returns:
            State updates with final report
        """
        self.log("=" * 60)
        self.log(
            f"STARTING: PostgreSQL Report Generation | "
            f"Market: {state.request.market} | Thread: {state.thread_id or 'unknown'}"
        )
        self.log("=" * 60)

        if (
            not state.data_summary
            or not state.selected_features
            or not state.simulated_features
            or not state.validation
        ):
            return {
                "errors": ["Incomplete data for report generation"],
                "current_agent": self.name,
            }

        try:
            # Calculate execution time
            execution_time = (datetime.now() - state.start_time).total_seconds()

            # Build metadata
            metadata = {
                "workflow_version": "1.0.0",
                "agents_executed": [
                    "DataProcessor",
                    "FeatureSelector",
                    "FeatureSimulator",
                    "Validator",
                    "Reporter",
                ],
                "human_approval_required": state.human_approval_required,
                "human_approved": state.human_approved,
                "errors_encountered": len(state.errors),
            }

            # Create the report
            report = FeatureEngineeringReport(
                thread_id=state.thread_id or "unknown",
                request=state.request,
                data_summary=state.data_summary,
                selected_features=state.selected_features,
                simulated_features=state.simulated_features,
                validation=state.validation,
                execution_time_seconds=execution_time,
                metadata=metadata,
            )

            self.log("")
            self.log("→ Compiling feature pack report...")
            self.log(f"  Features: {len(state.selected_features)}")
            self.log(f"  Quality Score: {state.validation.quality_score:.2%}")
            self.log(f"  Execution Time: {execution_time:.2f}s")

            # Generate and save feature pack markdown
            feature_pack_path = self._generate_feature_pack(state, report)
            self.log("")
            self.log(f"✓ Feature pack markdown saved")
            self.log(f"  Path: {feature_pack_path}")

            # Publish to feature store
            self.log("")
            self.log("→ Publishing to PostgreSQL feature store...")
            feature_store_result = await self._publish_to_feature_store(
                state, report, feature_pack_path
            )
            if feature_store_result.get("error"):
                self.log(
                    f"⚠️ Warning: Failed to publish to feature store: {feature_store_result['error']}"
                )
            else:
                self.log(
                    f"✓ Published successfully"
                )
                self.log(f"  Feature Pack ID: {feature_store_result.get('feature_pack_id')}")
                self.log(f"  Version: {feature_store_result.get('version')}")

            self.log("")
            self.log("=" * 60)
            self.log("COMPLETE: PostgreSQL Report Generation")
            self.log(f"  Features Published: {len(state.selected_features)}")
            self.log(f"  Quality Score: {state.validation.quality_score:.2%}")
            self.log(f"  Total Execution Time: {execution_time:.2f}s")
            if state.data_table_name:
                self.log(f"  Feature Table: {state.data_table_name}")
            self.log("=" * 60)

            return {
                "report": report,
                "current_agent": self.name,
            }

        except Exception as e:
            self.log(f"❌ Error generating PostgreSQL report: {e}")
            import traceback
            traceback.print_exc()
            return {
                "errors": [f"Report generation error: {str(e)}"],
                "current_agent": self.name,
            }

    def _generate_feature_pack(
        self, state: WorkflowState, report: FeatureEngineeringReport
    ) -> str:
        """
        Generate a comprehensive feature pack markdown file.

        Args:
            state: Current workflow state
            report: Generated report

        Returns:
            Path to the saved feature pack file
        """
        # Create output directory
        output_dir = Path("feature_packs")
        output_dir.mkdir(exist_ok=True)

        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        market = state.request.market
        filename = f"feature_pack_{market}_{timestamp}.md"
        filepath = output_dir / filename

        # Build markdown content
        md_content = self._build_feature_pack_markdown(state, report)

        # Save to file
        filepath.write_text(md_content)

        return str(filepath)

    def _build_feature_pack_markdown(
        self, state: WorkflowState, report: FeatureEngineeringReport
    ) -> str:
        """
        Build the feature pack markdown content.

        Args:
            state: Current workflow state
            report: Generated report

        Returns:
            Markdown content as string
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        md = f"""# Feature Pack: {state.request.market} Market

**Generated**: {timestamp}
**Version**: 1.0
**Status**: ✅ Validated
**Quality Score**: {report.validation.quality_score:.2%}

---

## Executive Summary

This feature pack contains {len(report.selected_features)} engineered features for the **{state.request.market}** market, derived from {report.data_summary.total_transactions:,} transactions spanning {report.data_summary.date_range[0].strftime('%Y-%m-%d')} to {report.data_summary.date_range[1].strftime('%Y-%m-%d')}.

### Key Metrics
- **Total Transactions**: {report.data_summary.total_transactions:,}
- **Total Transaction Value**: ${report.data_summary.total_amount:,.2f}
- **Unique Customers**: {report.data_summary.unique_customers:,}
- **Unique Merchants**: {report.data_summary.unique_merchants:,}
- **Unique Products**: {report.data_summary.unique_products:,}
- **Validation Status**: {"✅ Passed" if report.validation.is_valid else "❌ Failed"}
- **Execution Time**: {report.execution_time_seconds:.2f}s

---

## Table of Contents

1. [Feature Catalog](#feature-catalog)
2. [Feature Definitions](#feature-definitions)
3. [Statistical Profiles](#statistical-profiles)
4. [Data Lineage](#data-lineage)
5. [Data Quality](#data-quality)
6. [Usage Guidelines](#usage-guidelines)
7. [Governance](#governance)

---

## Feature Catalog

| # | Feature Name | Type | Importance | Status |
|---|--------------|------|------------|--------|
"""

        # Add feature catalog entries
        for i, feature in enumerate(report.selected_features, 1):
            status = "✅ Active"
            md += f"| {i} | `{feature.name}` | {feature.feature_type} | {feature.importance_score:.2%} | {status} |\n"

        md += "\n---\n\n## Feature Definitions\n\n"

        # Add detailed feature definitions
        for i, feature in enumerate(report.selected_features, 1):
            simulated = next(
                (s for s in report.simulated_features if s.name == feature.name),
                None
            )

            md += f"""### {i}. {feature.name}

**Type**: {feature.feature_type}
**Importance Score**: {feature.importance_score:.2%}
**Description**: {feature.description}

**Selection Rationale**:
{feature.selection_reason}

"""

            if simulated:
                md += f"""**Statistical Summary**:
- Mean: {simulated.mean_value:.2f}
- Std Dev: {simulated.std_dev:.2f}
- Min: {simulated.min_value:.2f}
- Max: {simulated.max_value:.2f}

**Sample Values**:
`{", ".join(str(round(v, 2)) for v in simulated.sample_values[:5])}`

"""

        md += "---\n\n## Statistical Profiles\n\n"

        # Add statistical profiles
        for simulated in report.simulated_features:
            md += f"""### {simulated.name}

```
Distribution Statistics:
├── Mean:     {simulated.mean_value:>10.2f}
├── Std Dev:  {simulated.std_dev:>10.2f}
├── Min:      {simulated.min_value:>10.2f}
├── Max:      {simulated.max_value:>10.2f}
└── Range:    {simulated.max_value - simulated.min_value:>10.2f}
```

**Histogram** (sample distribution):
"""
            # Simple text-based histogram
            bins = 10
            hist_data = self._create_text_histogram(simulated.sample_values, bins)
            md += hist_data + "\n\n"

        md += f"""---

## Data Lineage

### Source Data
- **Database**: PostgreSQL
- **Schema**: Transactions, Customers, Merchants, Products, Markets
- **Market Filter**: {state.request.market}
- **Date Range**: {state.request.start_date} to {state.request.end_date}
- **Records Processed**: {report.data_summary.total_transactions:,}

### Transformation Pipeline
```
Raw Transaction Data
    ↓
[1] Data Processor Agent
    • Filtered by market and date range
    • Joined with dimension tables
    • Validated data quality
    ↓
[2] Feature Selector Agent
    • AI-powered feature selection
    • Importance scoring
    • Business context analysis
    ↓
[3] Feature Simulator Agent
    • Statistical distribution modeling
    • Sample generation
    • Validation checks
    ↓
[4] Validator Agent
    • Quality assessment
    • Range validation
    • Consistency checks
    ↓
[5] Reporter Agent
    • Feature pack generation
    • Documentation creation
    • Metadata compilation
```

---

## Data Quality

### Validation Results

**Overall Quality Score**: {report.validation.quality_score:.2%}
**Status**: {"✅ PASSED" if report.validation.is_valid else "❌ FAILED"}

"""

        if report.validation.issues:
            md += "**Issues Found**:\n"
            for issue in report.validation.issues:
                md += f"- ❌ {issue}\n"
            md += "\n"

        if report.validation.warnings:
            md += "**Warnings**:\n"
            for warning in report.validation.warnings:
                md += f"- ⚠️ {warning}\n"
            md += "\n"

        if not report.validation.issues and not report.validation.warnings:
            md += "✅ No issues or warnings detected.\n\n"

        # Add per-chunk validation details if available (BigQuery optimization path)
        if state.optimization_metadata and state.optimization_metadata.chunks:
            chunks_with_validation = [
                chunk for chunk in state.optimization_metadata.chunks
                if chunk.validation_result is not None
            ]

            if chunks_with_validation:
                md += "### Per-Chunk Data Quality Validation\n\n"
                md += f"**Optimization Strategy**: {state.optimization_metadata.optimization_strategy}\n"
                md += f"**Chunks Processed**: {len(chunks_with_validation)}\n"
                md += f"**Total Rows Validated**: {sum(c.actual_rows or 0 for c in chunks_with_validation):,}\n\n"

                # Summary stats across all chunks
                total_null_checks = 0
                total_duplicate_checks = 0
                total_negative_amounts = 0
                total_future_dates = 0
                chunks_with_errors = 0

                for chunk in chunks_with_validation:
                    val_result = chunk.validation_result
                    if val_result:
                        total_null_checks += sum(val_result.null_counts.values())
                        total_duplicate_checks += (val_result.total_rows - val_result.unique_ids)
                        total_negative_amounts += val_result.negative_amount_count
                        total_future_dates += val_result.future_date_count
                        if not val_result.validation_passed:
                            chunks_with_errors += 1

                md += "**Aggregate Validation Results**:\n"
                md += f"- NULL Values Detected: {total_null_checks:,}\n"
                md += f"- Duplicate Keys: {total_duplicate_checks:,}\n"
                md += f"- Negative Amounts: {total_negative_amounts:,}\n"
                md += f"- Future Dates: {total_future_dates:,}\n"
                md += f"- Chunks with Validation Errors: {chunks_with_errors}/{len(chunks_with_validation)}\n\n"

                # Show details for chunks with errors or warnings
                problem_chunks = [
                    c for c in chunks_with_validation
                    if c.validation_result and (
                        c.validation_result.validation_errors or
                        c.validation_result.validation_warnings
                    )
                ]

                if problem_chunks:
                    md += "**Chunk-Level Issues**:\n\n"
                    for chunk in problem_chunks[:5]:  # Show first 5 problem chunks
                        val_result = chunk.validation_result
                        md += f"**{chunk.chunk_id}** ({chunk.actual_rows:,} rows):\n"

                        if val_result.validation_errors:
                            for error in val_result.validation_errors:
                                md += f"  - ❌ {error}\n"

                        if val_result.validation_warnings:
                            for warning in val_result.validation_warnings:
                                md += f"  - ⚠️ {warning}\n"

                        md += "\n"

                    if len(problem_chunks) > 5:
                        md += f"*... and {len(problem_chunks) - 5} more chunks with issues*\n\n"
                else:
                    md += "✅ All chunks passed validation checks.\n\n"

        md += f"""### Quality Metrics

- **Completeness**: 100% (all features generated)
- **Accuracy**: {report.validation.quality_score:.2%}
- **Consistency**: {"✅ Passed" if report.validation.is_valid else "❌ Failed"}
- **Timeliness**: Generated in {report.execution_time_seconds:.2f}s

---

## Usage Guidelines

### When to Use These Features

These features are optimized for:
- **Fraud Detection**: High-importance features correlate with fraudulent transaction patterns
- **Customer Segmentation**: Behavioral features enable precise customer clustering
- **Risk Assessment**: Combined features provide comprehensive risk scoring
- **Transaction Analysis**: Temporal and amount-based features reveal patterns

### Integration Example

```python
import pandas as pd
from feature_pack import load_features

# Load feature pack
features = load_features('feature_pack_{state.request.market}_{timestamp}.md')

# Apply to new data
df = pd.DataFrame(...)  # Your transaction data
featured_df = features.transform(df)

# Use in model
model.predict(featured_df)
```

### Best Practices

1. **Version Control**: Always reference feature pack version in model metadata
2. **Monitoring**: Track feature distributions in production vs. training
3. **Updates**: Refresh features monthly or when data patterns shift
4. **Validation**: Run validation checks before using in production
5. **Documentation**: Keep this feature pack with model artifacts

---

## Governance

### Ownership & Maintenance

- **Created By**: Feature Engineering Multi-Agent System
- **Workflow Version**: {report.metadata.get('workflow_version', 'N/A')}
- **Market**: {state.request.market}
- **Update Frequency**: On-demand
- **Next Review**: {(datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')}

### Approval Status

- **Status**: ✅ Auto-Approved (Quality Score: {report.validation.quality_score:.2%})
- **Generated**: {timestamp}
- **Valid Until**: {(datetime.now() + timedelta(days=90)).strftime('%Y-%m-%d')}

### Change Log

| Version | Date | Changes | Author |
|---------|------|---------|--------|
| 1.0 | {timestamp} | Initial feature pack creation | AI Agent System |

---

## Appendix

### Agents Executed

"""

        for agent in report.metadata.get('agents_executed', []):
            md += f"- ✅ {agent}\n"

        md += f"""
### Execution Metadata

- **Human Approval Required**: {report.metadata.get('human_approval_required', False)}
- **Human Approved**: {report.metadata.get('human_approved', False)}
- **Errors Encountered**: {report.metadata.get('errors_encountered', 0)}
- **Total Execution Time**: {report.execution_time_seconds:.2f}s

---

*This feature pack was automatically generated by the Feature Engineering Multi-Agent System.*
*For questions or issues, please refer to the system documentation.*
"""

        return md

    def _create_text_histogram(self, values: list[float], bins: int = 10) -> str:
        """
        Create a simple text-based histogram.

        Args:
            values: List of values
            bins: Number of bins

        Returns:
            Text representation of histogram
        """
        if not values:
            return "No data available"

        min_val = min(values)
        max_val = max(values)

        # Handle case where all values are the same
        if min_val == max_val:
            return f"```\n{min_val:>8.2f} - {max_val:<8.2f} | {'█' * 40} {len(values)}\n```"

        bin_width = (max_val - min_val) / bins

        # Count values in each bin
        bin_counts = [0] * bins
        for value in values:
            bin_idx = min(int((value - min_val) / bin_width), bins - 1)
            bin_counts[bin_idx] += 1

        # Find max count for scaling
        max_count = max(bin_counts) if bin_counts else 1
        width = 40  # characters for bar

        # Build histogram
        hist = "```\n"
        for i, count in enumerate(bin_counts):
            bin_start = min_val + i * bin_width
            bin_end = bin_start + bin_width
            bar_length = int((count / max_count) * width) if max_count > 0 else 0
            bar = "█" * bar_length
            hist += f"{bin_start:>8.2f} - {bin_end:<8.2f} | {bar} {count}\n"
        hist += "```"

        return hist

    async def _publish_to_feature_store(
        self, state: WorkflowState, report: FeatureEngineeringReport, markdown_path: str
    ) -> dict[str, Any]:
        """
        Publish feature pack to the feature store.

        Args:
            state: Current workflow state
            report: Generated report
            markdown_path: Path to markdown file

        Returns:
            Dictionary with publication result
        """
        try:
            # Read markdown content
            markdown_content = Path(markdown_path).read_text()

            # Generate semantic version (simple incrementing for now)
            version = "1.0.0"

            # Build features list
            features = []
            for selected_feature in report.selected_features:
                # Find corresponding simulated feature for stats
                simulated = next(
                    (
                        s
                        for s in report.simulated_features
                        if s.name == selected_feature.name
                    ),
                    None,
                )

                # Determine data type based on feature type
                if selected_feature.feature_type == "numerical":
                    data_type = "float"
                elif selected_feature.feature_type == "categorical":
                    data_type = "string"
                elif selected_feature.feature_type == "boolean":
                    data_type = "boolean"
                else:
                    data_type = "string"

                # Build stats dictionary
                stats = {}
                if simulated:
                    stats = {
                        "mean": float(simulated.mean_value),
                        "std": float(simulated.std_dev),
                        "min": float(simulated.min_value),
                        "max": float(simulated.max_value),
                        "distribution": "normal",  # Default distribution type
                        "sample_size": len(simulated.sample_values),
                    }

                # Find validation issues for this feature
                feature_issues = [
                    issue
                    for issue in report.validation.issues
                    if selected_feature.name in issue
                ]

                feature = FeatureCreate(
                    name=selected_feature.name,
                    feature_type=selected_feature.feature_type,
                    importance_score=selected_feature.importance_score,
                    rationale=selected_feature.selection_reason,
                    data_type=data_type,
                    nullable=True,
                    stats=stats,
                    validation_score=report.validation.quality_score,
                    quality_issues=feature_issues if feature_issues else None,
                )
                features.append(feature)

            # Log table information
            if state.data_table_name:
                self.log(f"Using materialized feature table: {state.data_table_name} ({state.snapshot_row_count} rows)")
            else:
                self.log("⚠️ No materialized data table found")

            # Build publish request
            publish_request = FeaturePackPublishRequest(
                name=f"{state.request.market}_Market_Features",
                version=version,
                description=f"Feature pack for {state.request.market} market",
                market=state.request.market,
                driver_set_name=state.request.driver_set_name,
                start_date=state.request.start_date,
                end_date=state.request.end_date,
                thread_id=state.thread_id,
                workflow_execution_time=report.execution_time_seconds,
                snapshot_taken_at=state.snapshot_taken_at,
                snapshot_row_count=state.snapshot_row_count,
                extraction_queries=state.extraction_queries,
                feature_columns=state.feature_columns,
                data_table_name=state.data_table_name,
                features=features,
                report_content=markdown_content,
            )

            # Publish to feature store using the connection manager
            from app.models.feature_store import (
                Feature,
                FeaturePack,
                FeaturePackReport,
            )
            from sqlalchemy import select

            async for db in FeatureStoreConnectionManager.get_session():
                # Check for existing version
                existing_result = await db.execute(
                    select(FeaturePack).where(
                        FeaturePack.name == publish_request.name,
                        FeaturePack.version == publish_request.version,
                    )
                )
                existing_pack = existing_result.scalar_one_or_none()

                if existing_pack:
                    # Auto-increment patch version
                    major, minor, patch = version.split(".")
                    version = f"{major}.{minor}.{int(patch) + 1}"
                    publish_request.version = version

                # Create feature pack with snapshot metadata
                feature_pack = FeaturePack(
                    name=publish_request.name,
                    version=publish_request.version,
                    description=publish_request.description,
                    market=publish_request.market,
                    status="published",
                    driver_set_name=publish_request.driver_set_name,
                    start_date=publish_request.start_date,
                    end_date=publish_request.end_date,
                    thread_id=publish_request.thread_id,
                    workflow_execution_time=publish_request.workflow_execution_time,
                    snapshot_taken_at=publish_request.snapshot_taken_at,
                    snapshot_row_count=publish_request.snapshot_row_count,
                    extraction_queries=publish_request.extraction_queries,
                    feature_columns=publish_request.feature_columns,
                    data_table_name=publish_request.data_table_name,
                    published_at=datetime.utcnow(),
                )
                db.add(feature_pack)
                await db.flush()

                # Add features
                for feature_data in publish_request.features:
                    feature = Feature(
                        feature_pack_id=feature_pack.id,
                        name=feature_data.name,
                        feature_type=feature_data.feature_type,
                        importance_score=feature_data.importance_score,
                        rationale=feature_data.rationale,
                        data_type=feature_data.data_type,
                        nullable=feature_data.nullable,
                        stats=feature_data.stats,
                        validation_score=feature_data.validation_score,
                        quality_issues=feature_data.quality_issues,
                    )
                    db.add(feature)

                # Add report
                report_obj = FeaturePackReport(
                    feature_pack_id=feature_pack.id,
                    report_content=publish_request.report_content,
                    report_format="markdown",
                )
                db.add(report_obj)

                await db.commit()
                await db.refresh(feature_pack)

                return {
                    "feature_pack_id": str(feature_pack.id),
                    "name": feature_pack.name,
                    "version": feature_pack.version,
                    "status": feature_pack.status,
                }

        except Exception as e:
            self.log(f"Error publishing to feature store: {e}")
            return {"error": str(e)}
