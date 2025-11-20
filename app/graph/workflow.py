"""
LangGraph workflow for feature engineering.

Orchestrates all agents with state management and checkpointing.
"""

from datetime import datetime
from typing import Any

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import (
    PostgresDataProcessorAgent,
    FeatureSelectorAgent,
    FeatureSimulatorAgent,
    ValidatorAgent,
    PostgresFeatureMaterializerAgent,
    PostgresReporterAgent,
)
from app.agents.bigquery_data_processor import BigQueryDataProcessorAgent
from app.agents.bigquery_feature_materializer import BigQueryFeatureMaterializerAgent
from app.agents.bigquery_reporter import BigQueryReporterAgent
from app.agents.bigquery_query_optimizer import BigQueryQueryOptimizerAgent
from app.models import DriverSet
from sqlalchemy import select
from app.schemas.feature_engineering import WorkflowState
from app.core.config import settings


class FeatureEngineeringWorkflow:
    """
    LangGraph workflow for feature engineering.

    Orchestrates the multi-agent system with state management.
    """

    # Class-level connection pool for checkpoint persistence
    _checkpoint_pool: AsyncConnectionPool | None = None

    def __init__(self, db: AsyncSession):
        """
        Initialize the workflow.

        Args:
            db: Database session for data access
        """
        self.db = db
        self.llm = self._initialize_llm()
        self.graph = self._build_graph()
        self._pool_initialized = False

    def _initialize_llm(self) -> Any:
        """
        Initialize the language model based on configuration.

        Returns:
            Configured language model
        """
        if settings.llm_provider == "openai":
            return ChatOpenAI(
                model=settings.llm_model,
                api_key=settings.openai_api_key,
                temperature=0.7,
            )
        elif settings.llm_provider == "anthropic":
            return ChatAnthropic(
                model=settings.llm_model,
                api_key=settings.anthropic_api_key,
                temperature=0.7,
            )
        else:
            raise ValueError(f"Unsupported LLM provider: {settings.llm_provider}")

    @classmethod
    async def _initialize_checkpoint_pool(cls) -> None:
        """
        Initialize the PostgreSQL async connection pool for checkpointing.

        Uses psycopg async connection pool. This is a class method so the
        pool is shared across all workflow instances.
        """
        # Convert asyncpg URL to psycopg URL
        db_url = str(settings.database_url)
        # Replace postgresql+asyncpg:// with postgresql://
        async_db_url = db_url.replace("postgresql+asyncpg://", "postgresql://")

        # Create async connection pool
        cls._checkpoint_pool = AsyncConnectionPool(
            conninfo=async_db_url,
            min_size=1,
            max_size=10,
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
            },
            open=False,  # Don't auto-open in constructor
        )

        # Open the pool properly using async
        await cls._checkpoint_pool.open()

        print(f"✓ Initialized checkpoint connection pool: {async_db_url.split('@')[1]}")

    def _build_graph(self) -> StateGraph:
        """
        Build the LangGraph state graph with conditional routing for PostgreSQL and BigQuery.

        Returns:
            Configured state graph
        """
        # Initialize PostgreSQL agents
        postgres_data_processor = PostgresDataProcessorAgent(self.llm, self.db)
        postgres_feature_materializer = PostgresFeatureMaterializerAgent(self.llm, self.db)
        postgres_reporter = PostgresReporterAgent(self.llm)

        # Initialize BigQuery agents
        bigquery_query_optimizer = BigQueryQueryOptimizerAgent(self.llm, self.db)
        bigquery_data_processor = BigQueryDataProcessorAgent(self.llm, self.db)
        bigquery_feature_materializer = BigQueryFeatureMaterializerAgent(self.llm, self.db)
        bigquery_reporter = BigQueryReporterAgent(self.llm, self.db)

        # Initialize database-agnostic agents
        feature_selector = FeatureSelectorAgent(self.llm)
        feature_simulator = FeatureSimulatorAgent(self.llm)
        validator = ValidatorAgent(self.llm)

        # Create the graph
        workflow = StateGraph(WorkflowState)

        # Define PostgreSQL agent nodes
        workflow.add_node("postgres_data_processor", postgres_data_processor.execute)
        workflow.add_node("postgres_feature_materializer", postgres_feature_materializer.execute)
        workflow.add_node("postgres_reporter", postgres_reporter.execute)

        # Define BigQuery agent nodes (with optimizer)
        workflow.add_node("bigquery_query_optimizer", bigquery_query_optimizer.execute)
        workflow.add_node("bigquery_data_processor", bigquery_data_processor.execute)
        workflow.add_node("bigquery_feature_materializer", bigquery_feature_materializer.execute)
        workflow.add_node("bigquery_reporter", bigquery_reporter.execute)

        # Define database-agnostic agent nodes
        workflow.add_node("feature_selector", feature_selector.execute)
        workflow.add_node("human_approval", self._human_approval_node)
        workflow.add_node("feature_simulator", feature_simulator.execute)
        workflow.add_node("validator", validator.execute)

        # Entry point: Conditional routing based on driver set type
        # PostgreSQL -> data processor directly
        # BigQuery -> query optimizer first
        workflow.add_conditional_edges(
            "__start__",
            self._route_to_optimizer_or_processor,
            {
                "postgres_data_processor": "postgres_data_processor",
                "bigquery_query_optimizer": "bigquery_query_optimizer",
            },
        )

        # Query optimizer -> Conditional: Check if should proceed
        workflow.add_conditional_edges(
            "bigquery_query_optimizer",
            self._check_optimization_result,
            {
                "bigquery_data_processor": "bigquery_data_processor",
                "END": END,
            },
        )

        # Both data processors -> Feature Selector
        workflow.add_edge("postgres_data_processor", "feature_selector")
        workflow.add_edge("bigquery_data_processor", "feature_selector")

        # Feature Selector -> Conditional: Human Approval or Simulator
        workflow.add_conditional_edges(
            "feature_selector",
            self._should_get_approval,
            {
                "human_approval": "human_approval",
                "feature_simulator": "feature_simulator",
            },
        )

        # Human Approval -> Feature Simulator
        workflow.add_edge("human_approval", "feature_simulator")

        # Feature Simulator -> Validator
        workflow.add_edge("feature_simulator", "validator")

        # Validator -> Conditional routing to feature materializer
        workflow.add_conditional_edges(
            "validator",
            self._route_to_materializer,
            {
                "postgres_feature_materializer": "postgres_feature_materializer",
                "bigquery_feature_materializer": "bigquery_feature_materializer",
            },
        )

        # Both materializers -> Conditional routing to reporter
        workflow.add_conditional_edges(
            "postgres_feature_materializer",
            self._route_to_reporter,
            {
                "postgres_reporter": "postgres_reporter",
                "bigquery_reporter": "bigquery_reporter",
            },
        )
        workflow.add_conditional_edges(
            "bigquery_feature_materializer",
            self._route_to_reporter,
            {
                "postgres_reporter": "postgres_reporter",
                "bigquery_reporter": "bigquery_reporter",
            },
        )

        # Both reporters -> END
        workflow.add_edge("postgres_reporter", END)
        workflow.add_edge("bigquery_reporter", END)

        return workflow

    def _get_driver_set_type(self, driver_set_name: str) -> str:
        """
        Get driver set type from database (with simple caching).

        Args:
            driver_set_name: Name of the driver set

        Returns:
            Driver set type ('postgres' or 'bigquery')
        """
        # Simple cache at class level
        if not hasattr(self, '_driver_set_cache'):
            self._driver_set_cache = {}

        if driver_set_name in self._driver_set_cache:
            return self._driver_set_cache[driver_set_name]

        # Synchronously query the driver set type
        # This is called from routing functions which are synchronous
        # We use run_sync to execute async code synchronously
        import asyncio
        from sqlalchemy.ext.asyncio import async_sessionmaker

        async def get_type():
            # Create a temporary session
            async with async_sessionmaker(self.db.get_bind(), expire_on_commit=False)() as temp_session:
                result = await temp_session.execute(
                    select(DriverSet.type).where(DriverSet.name == driver_set_name)
                )
                return result.scalar_one_or_none() or "postgres"

        # Run the async function synchronously
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # If event loop is already running, use pattern matching
                if "bigquery" in driver_set_name.lower():
                    driver_type = "bigquery"
                else:
                    driver_type = "postgres"
            else:
                driver_type = loop.run_until_complete(get_type())
        except RuntimeError:
            # No event loop exists (e.g., called from thread pool)
            # Fall back to pattern matching
            if "bigquery" in driver_set_name.lower():
                driver_type = "bigquery"
            else:
                driver_type = "postgres"

        self._driver_set_cache[driver_set_name] = driver_type
        return driver_type

    def _route_to_optimizer_or_processor(self, state: WorkflowState) -> str:
        """
        Route to optimizer (for BigQuery) or data processor (for PostgreSQL).

        Args:
            state: Current workflow state

        Returns:
            Next node name
        """
        driver_type = self._get_driver_set_type(state.request.driver_set_name)
        return (
            "bigquery_query_optimizer"
            if driver_type == "bigquery"
            else "postgres_data_processor"
        )

    def _check_optimization_result(self, state: WorkflowState) -> str:
        """
        Check optimization result and route accordingly.

        If optimization succeeded (should_proceed=True): Continue to data processor
        If optimization failed (should_proceed=False): End workflow (fail-fast)

        Args:
            state: Current workflow state

        Returns:
            Next node name or END
        """
        if state.optimization_metadata and state.optimization_metadata.should_proceed:
            return "bigquery_data_processor"
        return "END"

    def _route_to_materializer(self, state: WorkflowState) -> str:
        """
        Route to appropriate materializer based on driver set type.

        Uses the same backend for feature store as the source data backend.

        Args:
            state: Current workflow state

        Returns:
            Next node name
        """
        # Use driver set type to determine feature store backend
        driver_type = self._get_driver_set_type(state.request.driver_set_name)
        return (
            "bigquery_feature_materializer"
            if driver_type == "bigquery"
            else "postgres_feature_materializer"
        )

    def _route_to_reporter(self, state: WorkflowState) -> str:
        """
        Route to appropriate reporter based on driver set type.

        Uses the same backend for feature store as the source data backend.

        Args:
            state: Current workflow state

        Returns:
            Next node name
        """
        # Use driver set type to determine feature store backend
        driver_type = self._get_driver_set_type(state.request.driver_set_name)
        return (
            "bigquery_reporter"
            if driver_type == "bigquery"
            else "postgres_reporter"
        )

    def _should_get_approval(self, state: WorkflowState) -> str:
        """
        Determine if human approval is needed.

        Args:
            state: Current workflow state

        Returns:
            Next node name
        """
        if state.human_approval_required and not state.human_approved:
            return "human_approval"
        return "feature_simulator"

    async def _human_approval_node(self, state: WorkflowState) -> dict[str, Any]:
        """
        Human-in-the-loop approval node.

        In a real system, this would pause for human input.
        For the POC, we auto-approve.

        Args:
            state: Current workflow state

        Returns:
            State updates
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"\n[{timestamp}] [HumanApproval] " + "=" * 60)
        print(f"[{timestamp}] [HumanApproval] HUMAN APPROVAL REQUIRED")
        print(f"[{timestamp}] [HumanApproval] " + "=" * 60)
        print(f"[{timestamp}] [HumanApproval]")
        print(f"[{timestamp}] [HumanApproval] Selected Features ({len(state.selected_features or [])} total):")
        for i, feature in enumerate(state.selected_features or [], 1):
            print(
                f"[{timestamp}] [HumanApproval]   {i}. {feature.name} | "
                f"Importance: {feature.importance_score:.2f} | Type: {feature.feature_type}"
            )
            print(f"[{timestamp}] [HumanApproval]      Rationale: {feature.selection_reason}")

        # Auto-approve for POC
        print(f"[{timestamp}] [HumanApproval]")
        print(f"[{timestamp}] [HumanApproval] ✓ Auto-approved (POC Mode)")
        print(f"[{timestamp}] [HumanApproval] " + "=" * 60 + "\n")

        return {
            "human_approved": True,
            "current_agent": "HumanApproval",
        }

    async def compile(self) -> Any:
        """
        Compile the workflow with PostgreSQL checkpointing.

        Returns:
            Compiled workflow with checkpoint persistence
        """
        # Initialize pool if not already done
        if self._checkpoint_pool is None and not self._pool_initialized:
            await self._initialize_checkpoint_pool()
            self._pool_initialized = True

        if self._checkpoint_pool is None:
            raise RuntimeError("Checkpoint pool not initialized")

        # Create PostgreSQL async checkpoint saver
        checkpointer = AsyncPostgresSaver(self._checkpoint_pool)

        # Setup checkpoint tables (creates tables if they don't exist)
        await checkpointer.setup()

        print("✓ Workflow compiled with PostgreSQL checkpointing enabled")
        return self.graph.compile(checkpointer=checkpointer)

    async def execute(
        self, state: WorkflowState, thread_id: str = "default"
    ) -> WorkflowState:
        """
        Execute the workflow.

        Args:
            state: Initial workflow state
            thread_id: Thread ID for checkpointing

        Returns:
            Final workflow state
        """
        start_time = datetime.now()
        timestamp = start_time.strftime("%H:%M:%S")

        compiled = await self.compile()

        # Execute with checkpointing
        config = {"configurable": {"thread_id": thread_id}}

        # Stream the execution with enhanced logging
        print("\n" + "=" * 80)
        print(f"[{timestamp}] STARTING FEATURE ENGINEERING WORKFLOW")
        print("=" * 80)
        print(f"[{timestamp}] Workflow Configuration:")
        print(f"[{timestamp}]   Thread ID: {thread_id}")
        print(f"[{timestamp}]   Market: {state.request.market}")
        print(f"[{timestamp}]   Driver Set: {state.request.driver_set_name}")
        print(f"[{timestamp}]   Date Range: {state.request.start_date.date()} to {state.request.end_date.date()}")
        date_range_days = (state.request.end_date - state.request.start_date).days
        print(f"[{timestamp}]   Duration: {date_range_days} days")
        print(f"[{timestamp}]   Max Features: {state.request.max_features}")
        print(f"[{timestamp}]   LLM Provider: {settings.llm_provider}")
        print(f"[{timestamp}]   LLM Model: {settings.llm_model}")
        print("=" * 80 + "\n")

        node_count = 0
        final_state = state
        async for event in compiled.astream(state, config=config):
            # Each event is a dict with node name as key
            for node_name, node_state in event.items():
                if node_name != END:
                    node_count += 1
                    timestamp = datetime.now().strftime("%H:%M:%S")
                    elapsed = (datetime.now() - start_time).total_seconds()

                    print(f"[{timestamp}] [Workflow] → Node {node_count}: {node_name} (elapsed: {elapsed:.1f}s)")

                    if "errors" in node_state and node_state["errors"]:
                        print(f"[{timestamp}] [Workflow]   ❌ Errors detected: {len(node_state['errors'])} error(s)")
                        for error in node_state["errors"]:
                            print(f"[{timestamp}] [Workflow]      - {error}")

                    # Update final state with latest changes
                    final_state = WorkflowState(**{**final_state.model_dump(), **node_state})

        # Workflow completion summary
        end_time = datetime.now()
        timestamp = end_time.strftime("%H:%M:%S")
        total_duration = (end_time - start_time).total_seconds()

        print("\n" + "=" * 80)
        print(f"[{timestamp}] WORKFLOW COMPLETED")
        print("=" * 80)
        print(f"[{timestamp}] Execution Summary:")
        print(f"[{timestamp}]   Total Nodes Executed: {node_count}")
        print(f"[{timestamp}]   Total Duration: {total_duration:.2f}s ({total_duration/60:.2f} minutes)")

        # Show final metrics if available
        if final_state.data_summary:
            print(f"[{timestamp}]   Transactions Processed: {final_state.data_summary.total_transactions:,}")
            print(f"[{timestamp}]   Total Amount: ${final_state.data_summary.total_amount:,.2f}")

        if final_state.selected_features:
            print(f"[{timestamp}]   Features Selected: {len(final_state.selected_features)}")
            avg_importance = sum(f.importance_score for f in final_state.selected_features) / len(final_state.selected_features)
            print(f"[{timestamp}]   Average Importance: {avg_importance:.2f}")

        if final_state.validation:
            print(f"[{timestamp}]   Validation Status: {'✓ PASSED' if final_state.validation.is_valid else '❌ FAILED'}")
            print(f"[{timestamp}]   Quality Score: {final_state.validation.quality_score:.1%}")

        if final_state.errors:
            print(f"[{timestamp}]   ⚠️  Errors Encountered: {len(final_state.errors)}")
        else:
            print(f"[{timestamp}]   ✓ No Errors")

        print(f"[{timestamp}]   Thread ID: {thread_id}")
        print("=" * 80 + "\n")

        return final_state


async def create_workflow(db: AsyncSession) -> FeatureEngineeringWorkflow:
    """
    Factory function to create a workflow instance.

    Args:
        db: Database session

    Returns:
        Configured workflow instance
    """
    return FeatureEngineeringWorkflow(db)
