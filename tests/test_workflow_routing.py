"""
Tests for workflow routing logic between PostgreSQL and BigQuery agents.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from app.graph.workflow import FeatureEngineeringWorkflow
from app.schemas.feature_engineering import (
    WorkflowState,
    FeatureEngineeringRequest,
)
from app.models.driver_set import DriverSet


@pytest.fixture
def mock_db_session():
    """Mock async database session."""
    return AsyncMock()


@pytest.fixture
def mock_llm():
    """Mock LLM instance."""
    return MagicMock()


@pytest.fixture
def sample_request():
    """Sample feature engineering request."""
    return FeatureEngineeringRequest(
        market="US",
        start_date=datetime(2024, 1, 1),
        end_date=datetime(2024, 12, 31),
        driver_set_name="postgres_default",
        max_features=5,
    )


@pytest.fixture
def workflow_state(sample_request):
    """Sample workflow state."""
    return WorkflowState(
        request=sample_request,
        start_time=datetime.now(),
        thread_id="test_thread_123",
    )


class TestWorkflowRouting:
    """Test workflow routing between agent variants."""

    def test_route_to_postgres_data_processor(
        self, mock_db_session, workflow_state
    ):
        """Test routing to PostgreSQL data processor."""
        workflow = FeatureEngineeringWorkflow(mock_db_session)

        # Mock the driver set type lookup to return 'postgres'
        workflow._driver_set_cache = {"postgres_default": "postgres"}

        # Test routing
        node_name = workflow._route_to_data_processor(workflow_state)
        assert node_name == "postgres_data_processor"

    def test_route_to_bigquery_data_processor(
        self, mock_db_session, workflow_state
    ):
        """Test routing to BigQuery data processor."""
        workflow = FeatureEngineeringWorkflow(mock_db_session)

        # Mock the driver set type lookup to return 'bigquery'
        workflow._driver_set_cache = {"postgres_default": "bigquery"}

        # Test routing
        node_name = workflow._route_to_data_processor(workflow_state)
        assert node_name == "bigquery_data_processor"

    def test_route_to_postgres_materializer(
        self, mock_db_session, workflow_state
    ):
        """Test routing to PostgreSQL materializer when driver is postgres."""
        workflow = FeatureEngineeringWorkflow(mock_db_session)
        workflow._driver_set_cache = {"postgres_default": "postgres"}

        # Test routing (with default feature_store_type=postgres)
        node_name = workflow._route_to_materializer(workflow_state)
        assert node_name == "postgres_feature_materializer"

    def test_route_to_bigquery_materializer(
        self, mock_db_session, workflow_state
    ):
        """Test routing to BigQuery materializer when driver is bigquery."""
        workflow = FeatureEngineeringWorkflow(mock_db_session)
        workflow._driver_set_cache = {"postgres_default": "bigquery"}

        # Test routing
        node_name = workflow._route_to_materializer(workflow_state)
        assert node_name == "bigquery_feature_materializer"

    def test_route_to_postgres_reporter(
        self, mock_db_session, workflow_state
    ):
        """Test routing to PostgreSQL reporter when driver is postgres."""
        workflow = FeatureEngineeringWorkflow(mock_db_session)
        workflow._driver_set_cache = {"postgres_default": "postgres"}

        # Test routing
        node_name = workflow._route_to_reporter(workflow_state)
        assert node_name == "postgres_reporter"

    def test_route_to_bigquery_reporter(
        self, mock_db_session, workflow_state
    ):
        """Test routing to BigQuery reporter when driver is bigquery."""
        workflow = FeatureEngineeringWorkflow(mock_db_session)
        workflow._driver_set_cache = {"postgres_default": "bigquery"}

        # Test routing
        node_name = workflow._route_to_reporter(workflow_state)
        assert node_name == "bigquery_reporter"

    def test_graph_contains_all_agent_variants(self, mock_db_session):
        """Test that graph includes both PostgreSQL and BigQuery agent nodes."""
        workflow = FeatureEngineeringWorkflow(mock_db_session)
        graph = workflow._build_graph()

        # Check PostgreSQL nodes exist
        assert "postgres_data_processor" in graph.nodes
        assert "postgres_feature_materializer" in graph.nodes
        assert "postgres_reporter" in graph.nodes

        # Check BigQuery nodes exist
        assert "bigquery_data_processor" in graph.nodes
        assert "bigquery_feature_materializer" in graph.nodes
        assert "bigquery_reporter" in graph.nodes

        # Check database-agnostic nodes exist
        assert "feature_selector" in graph.nodes
        assert "feature_simulator" in graph.nodes
        assert "validator" in graph.nodes
        assert "human_approval" in graph.nodes

    def test_driver_set_type_caching(self, mock_db_session):
        """Test that driver set type is cached after first lookup."""
        workflow = FeatureEngineeringWorkflow(mock_db_session)

        # Mock the sync engine
        mock_sync_engine = MagicMock()
        mock_sync_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = "bigquery"
        mock_sync_session.execute.return_value = mock_result
        mock_sync_session.__enter__ = MagicMock(return_value=mock_sync_session)
        mock_sync_session.__exit__ = MagicMock(return_value=False)
        mock_sync_engine.begin.return_value.__enter__ = MagicMock(return_value=mock_sync_session)
        mock_db_session.get_bind.return_value.sync_engine = mock_sync_engine

        # First call should query database
        driver_type = workflow._get_driver_set_type("test_driver")
        assert driver_type == "bigquery"
        assert "test_driver" in workflow._driver_set_cache

        # Second call should use cache (no additional database query)
        driver_type_cached = workflow._get_driver_set_type("test_driver")
        assert driver_type_cached == "bigquery"


def test_workflow_initialization_with_mock_db(mock_db_session):
    """Test workflow can be initialized with a mock database session."""
    workflow = FeatureEngineeringWorkflow(mock_db_session)

    assert workflow.db == mock_db_session
    assert workflow.llm is not None
    assert workflow.graph is not None
