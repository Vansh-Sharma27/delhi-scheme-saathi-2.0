"""Private RDS bootstrap must not fall back to the local PostgreSQL connection."""

import json
import ssl
from unittest.mock import AsyncMock, MagicMock, Mock

import boto3
import pytest

from scripts import aws_seed_handler
from src.dss.bootstrap import runtime
from src.dss.settings import Settings


@pytest.fixture
def managed_pg(monkeypatch):
    env = {
        "AWS_REGION": "ap-south-1",
        "DATABASE_HOST": "trial.example.rds.amazonaws.com",
        "DATABASE_SECRET_ARN": "test-secret",
        "DATABASE_NAME": "trial_db",
        "DATABASE_URL": "postgresql://local:local@localhost/local",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    secret = {"username": "trial_admin", "password": "test:%/+'[]=password"}
    client = Mock(spec=["get_secret_value", "close"])
    client.get_secret_value.return_value = {"SecretString": json.dumps(secret)}
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: client)
    return client, {
        "host": env["DATABASE_HOST"], "database": env["DATABASE_NAME"],
        "user": secret["username"], "password": secret["password"], "port": 5432,
    }


async def test_runtime_pool_uses_verified_rds_tls_and_explicit_args(monkeypatch, managed_pg):
    client, expected = managed_pg
    pool = AsyncMock()
    monkeypatch.setattr(runtime.asyncpg, "create_pool", pool)
    await runtime.open_pool(Settings(_env_file=None))
    args, kwargs = pool.await_args
    assert not args
    assert {key: kwargs[key] for key in expected} == expected
    assert kwargs["ssl"].verify_mode == ssl.CERT_REQUIRED
    assert kwargs["ssl"].check_hostname
    assert kwargs["ssl"].cert_store_stats()["x509_ca"] >= 1
    client.close.assert_called_once()


async def test_runtime_pool_rejects_incomplete_managed_settings(monkeypatch, managed_pg):
    monkeypatch.delenv("DATABASE_HOST")
    pool = AsyncMock()
    monkeypatch.setattr(runtime.asyncpg, "create_pool", pool)
    with pytest.raises(ValueError, match="DATABASE_HOST"):
        await runtime.open_pool(Settings(_env_file=None))
    pool.assert_not_awaited()


async def test_managed_pool_uses_injected_settings_not_a_second_environment_read(monkeypatch, managed_pg):
    pool = AsyncMock()
    monkeypatch.setattr(runtime.asyncpg, "create_pool", pool)
    settings = Settings(
        _env_file=None, database_host="injected.example.rds.amazonaws.com",
        database_secret_arn="injected-secret", database_name="injected_db",
    )
    await runtime.open_pool(settings)
    assert pool.await_args.kwargs["host"] == "injected.example.rds.amazonaws.com"
    assert pool.await_args.kwargs["database"] == "injected_db"
    managed_pg[0].get_secret_value.assert_called_once_with(SecretId="injected-secret")


@pytest.mark.parametrize("already_initialized", [False, True])
async def test_seeder_reuses_verified_connection(monkeypatch, managed_pg, already_initialized):
    client, expected = managed_pg
    connection = AsyncMock()
    connection.transaction = MagicMock()
    connection.fetchval.side_effect = [already_initialized, True]
    connect = AsyncMock(return_value=connection)
    monkeypatch.setattr(aws_seed_handler.asyncpg, "connect", connect)
    counts = {"schemes": 1, "documents": 2, "offices": 3, "rejection_rules": 4}
    seed_catalogue = AsyncMock(return_value=counts)
    monkeypatch.setattr(aws_seed_handler, "seed_catalogue", seed_catalogue, raising=False)

    assert await aws_seed_handler.initialize() == {**counts, "tls": True}
    connect.assert_awaited_once()
    assert {key: connect.await_args.kwargs[key] for key in expected} == expected
    assert connect.await_args.kwargs["ssl"].check_hostname
    assert connection.execute.await_count == (0 if already_initialized else 1)
    seed_catalogue.assert_awaited_once_with(connection)
    client.close.assert_called_once()
    connection.close.assert_awaited_once()


async def test_seeder_rolls_back_and_closes_connection_without_tls(monkeypatch, managed_pg):
    connection = AsyncMock()
    connection.transaction = MagicMock()
    connection.fetchval.side_effect = [True, False]
    monkeypatch.setattr(aws_seed_handler.asyncpg, "connect", AsyncMock(return_value=connection))
    monkeypatch.setattr(aws_seed_handler, "seed_catalogue", AsyncMock(return_value={}))
    with pytest.raises(RuntimeError, match="did not use TLS"):
        await aws_seed_handler.initialize()
    assert connection.transaction.return_value.__aexit__.await_args.args[0] is RuntimeError
    connection.close.assert_awaited_once()
