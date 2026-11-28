"""Connection settings for the private RDS PostgreSQL deployment."""

import json
import ssl
from contextlib import closing
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config

from src.dss.settings import Settings


def rds_connection_kwargs(settings: Settings, *, region: str) -> dict[str, Any]:
    if not (settings.database_host and settings.database_secret_arn):
        raise ValueError("Private RDS needs both DATABASE_HOST and DATABASE_SECRET_ARN")
    with closing(boto3.client(
        "secretsmanager", region_name=region,
        config=Config(connect_timeout=3, read_timeout=4, retries={"total_max_attempts": 2}),
    )) as client:
        secret = json.loads(client.get_secret_value(SecretId=settings.database_secret_arn)["SecretString"])
    # RDS uses AWS's regional trust bundle, not the Lambda system trust store.
    ca_bundle = Path(__file__).with_name("rds-ap-south-1-bundle.pem")
    return {
        "host": settings.database_host,
        "port": 5432,
        "user": secret["username"],
        "password": secret["password"],
        "database": settings.database_name,
        "ssl": ssl.create_default_context(cafile=str(ca_bundle)),
        "timeout": 8,
    }
