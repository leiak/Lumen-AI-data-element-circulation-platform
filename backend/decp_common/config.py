"""服务级配置。

配置项统一使用 DECP_ 前缀的环境变量覆盖，例如 DECP_DB_URL。
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全部微服务共用的运行配置。"""

    model_config = SettingsConfigDict(env_prefix="DECP_", env_file=".env", extra="ignore")

    env: str = "dev"
    service_code: str = "ms00-00-000"
    service_name: str = "decp-service"
    port: int = 8080

    db_url: str = "mysql+asyncmy://decp_app:decp_app_pwd@127.0.0.1:3306/decp?charset=utf8mb4"
    # 审计归档专用账号（空则复用 db_url；生产应配置 decp_arch）
    archive_db_url: str = ""
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20

    redis_url: str = "redis://127.0.0.1:6379/0"

    kafka_bootstrap: str = "127.0.0.1:9092"
    kafka_enabled: bool = False
    kafka_group_prefix: str = "decp"

    scheduler_enabled: bool = False

    jwt_secret: str = "decp-dev-secret-please-change"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 120
    refresh_token_days: int = 7
    jwt_issuer: str = "decp"
    # 仅本地联调使用：开启后允许以报文头身份访问，生产必须为 False
    auth_disabled: bool = False

    # SM4 密钥：32 位十六进制字符（16 字节）
    sm4_key: str = "0123456789abcdeffedcba9876543210"

    storage_backend: str = "local"  # local / minio
    storage_local_dir: str = "/tmp/decp-storage"
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "decp-private"
    minio_secure: bool = False
    presign_expire_seconds: int = 600

    snowflake_worker_id: int = 1
    log_level: str = "INFO"

    # 内部服务地址（同步 HTTP 调用）
    svc_user_org: str = "http://127.0.0.1:8090"
    svc_product: str = "http://127.0.0.1:8091"
    svc_compliance: str = "http://127.0.0.1:8110"
    svc_trade: str = "http://127.0.0.1:8111"
    svc_delivery: str = "http://127.0.0.1:8112"
    svc_settlement: str = "http://127.0.0.1:8113"
    svc_recon: str = "http://127.0.0.1:8120"
    svc_audit: str = "http://127.0.0.1:8130"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """进程内单例配置。"""

    return Settings()
