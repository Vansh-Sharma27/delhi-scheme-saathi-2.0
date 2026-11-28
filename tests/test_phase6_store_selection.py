"""Store selection preserves the different API/script and worker predicates."""

import subprocess
import sys
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from src.dss.bootstrap import sessions
from src.dss.infrastructure.sessions.session_store import InMemorySessionStore
from src.dss.settings import Settings


@pytest.mark.parametrize("table,bedrock,dynamo", [
    ("", False, False), ("", True, False),
    ("dss-sessions", False, False), ("dss-sessions", True, True),
    ("synthetic-table", False, True), ("synthetic-table", True, True),
])
def test_api_and_script_store_predicate(monkeypatch, table, bedrock, dynamo) -> None:
    shared = Mock()
    factory = Mock(return_value=shared)
    monkeypatch.setattr(sessions, "DynamoDBSessionStore", factory)
    settings = Settings(_env_file=None, session_table_name=table, use_bedrock=bedrock)
    result = sessions.build_session_store(settings)
    assert (result is shared) is dynamo
    if dynamo:
        factory.assert_called_once_with(table_name=table, region=settings.aws_region, clock=None)
    else:
        assert isinstance(result, InMemorySessionStore)
        factory.assert_not_called()


def test_api_init_failure_falls_back_but_worker_failure_propagates(monkeypatch) -> None:
    settings = Settings(_env_file=None, session_table_name="synthetic-table")
    monkeypatch.setattr(sessions, "DynamoDBSessionStore", Mock(side_effect=RuntimeError("synthetic")))
    assert isinstance(sessions.build_session_store(settings), InMemorySessionStore)
    with pytest.raises(RuntimeError, match="synthetic"):
        sessions.build_worker_session_store(settings)
    with pytest.raises(RuntimeError, match="SESSION_TABLE_NAME is required"):
        sessions.build_worker_session_store(Settings(_env_file=None, session_table_name=""))


def test_fork_import_does_not_construct_web_application() -> None:
    result = subprocess.run(
        [sys.executable, "-c", "import sys; import scripts.fork_session; assert 'src.dss.bootstrap.api' not in sys.modules; assert 'src.dss.bootstrap.lambda_api' not in sys.modules; assert 'fastapi' not in sys.modules"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("bedrock", [False, True])
@pytest.mark.parametrize("table", ["", "dss-sessions", "synthetic-table"])
def test_explicit_memory_store_is_independent_of_llm_and_table(monkeypatch, bedrock, table):
    factory = Mock(side_effect=AssertionError("memory mode must not construct DynamoDB"))
    monkeypatch.setattr(sessions, "DynamoDBSessionStore", factory)
    settings = Settings(
        _env_file=None, session_store_backend="memory",
        use_bedrock=bedrock, session_table_name=table,
    )
    assert isinstance(sessions.build_session_store(settings), InMemorySessionStore)
    with pytest.raises(RuntimeError, match="requires.*DynamoDB"):
        sessions.build_worker_session_store(settings)
    factory.assert_not_called()


@pytest.mark.parametrize("bedrock", [False, True])
@pytest.mark.parametrize("table", ["dss-sessions", "synthetic-table"])
def test_explicit_dynamo_is_shared_by_api_worker_and_scripts(monkeypatch, bedrock, table):
    shared = Mock()
    factory = Mock(return_value=shared)
    monkeypatch.setattr(sessions, "DynamoDBSessionStore", factory)
    settings = Settings(
        _env_file=None, session_store_backend="dynamodb",
        use_bedrock=bedrock, session_table_name=table,
    )
    for build in (sessions.build_session_store, sessions.build_worker_session_store):
        assert build(settings) is shared
    assert factory.call_count == 2
    factory.assert_called_with(table_name=table, region=settings.aws_region, clock=None)


@pytest.mark.parametrize("build", [sessions.build_session_store, sessions.build_worker_session_store])
def test_explicit_shared_store_never_falls_back_on_failure(monkeypatch, build):
    factory = Mock(side_effect=RuntimeError("synthetic-construction-failure"))
    monkeypatch.setattr(sessions, "DynamoDBSessionStore", factory)
    settings = Settings(
        _env_file=None, session_store_backend="dynamodb", session_table_name="dss-sessions",
    )
    with pytest.raises(RuntimeError, match="synthetic-construction-failure"):
        build(settings)
    factory.assert_called_once()


@pytest.mark.parametrize("build", [sessions.build_session_store, sessions.build_worker_session_store])
def test_explicit_shared_store_requires_a_table(monkeypatch, build):
    factory = Mock()
    monkeypatch.setattr(sessions, "DynamoDBSessionStore", factory)
    settings = Settings(_env_file=None, session_store_backend="dynamodb", session_table_name="")
    with pytest.raises(RuntimeError, match="SESSION_TABLE_NAME is required"):
        build(settings)
    factory.assert_not_called()


def test_backend_setting_is_validated_and_read_from_environment(monkeypatch):
    monkeypatch.setenv("SESSION_STORE_BACKEND", "dynamodb")
    assert Settings(_env_file=None).session_store_backend == "dynamodb"
    with pytest.raises(ValidationError, match="session_store_backend"):
        Settings(_env_file=None, session_store_backend="postgresql")
