"""对象存储（MinIO 私有桶 / 本地开发目录）。

样本与交付文件一律私有，读取通过预签名 URL 或服务端中转，
禁止生成公开读链接。
"""

from __future__ import annotations

import asyncio
import os
import uuid
from pathlib import Path

from .config import get_settings


class StorageClient:
    """存储抽象：local 用于本地联调，minio 用于部署环境。"""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._minio = None

    @property
    def backend(self) -> str:
        return self._settings.storage_backend.lower()

    def _local_path(self, key: str) -> Path:
        root = Path(self._settings.storage_local_dir).resolve()
        path = (root / key.lstrip("/")).resolve()
        if root not in path.parents and path != root:
            raise ValueError("非法的存储路径")
        return path

    async def put(self, data: bytes, *, key: str | None = None, content_type: str = "application/octet-stream") -> str:
        """写入对象，返回对象键。"""

        object_key = key or f"{uuid.uuid4().hex}"
        if self.backend == "minio":
            await asyncio.to_thread(self._minio_put, object_key, data, content_type)
        else:
            path = self._local_path(object_key)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return object_key

    async def get(self, key: str) -> bytes:
        """读取对象字节。"""

        if self.backend == "minio":
            return await asyncio.to_thread(self._minio_get, key)
        return self._local_path(key).read_bytes()

    async def url(self, key: str) -> str:
        """生成限时访问链接。"""

        if self.backend == "minio":
            return await asyncio.to_thread(
                self._client().presigned_get_object,
                self._settings.minio_bucket,
                key,
                expires=int(self._settings.presign_expire_seconds),
            )
        # 本地模式由下载接口中转，返回逻辑键
        return f"/api.decp/local-file/{key}"

    def local_path(self, key: str) -> str | None:
        """本地模式下返回文件绝对路径，供 FileResponse 使用。"""

        if self.backend == "minio":
            return None
        return str(self._local_path(key))

    def _client(self):
        if self._minio is None:
            from minio import Minio

            self._minio = Minio(
                self._settings.minio_endpoint,
                access_key=self._settings.minio_access_key,
                secret_key=self._settings.minio_secret_key,
                secure=self._settings.minio_secure,
            )
            bucket = self._settings.minio_bucket
            if not self._minio.bucket_exists(bucket):
                self._minio.make_bucket(bucket)
        return self._minio

    def _minio_put(self, key: str, data: bytes, content_type: str) -> None:
        import io

        self._client().put_object(
            self._settings.minio_bucket,
            key,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )

    def _minio_get(self, key: str) -> bytes:
        response = self._client().get_object(self._settings.minio_bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()


_storage: StorageClient | None = None


def get_storage() -> StorageClient:
    """获取存储客户端单例。"""

    global _storage
    if _storage is None:
        os.makedirs(get_settings().storage_local_dir, exist_ok=True)
        _storage = StorageClient()
    return _storage
