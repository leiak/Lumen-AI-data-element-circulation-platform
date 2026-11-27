"""ms01-01-001 启动入口（端口 8090）。"""

from __future__ import annotations

from decp_common.app import create_app

from .api import router

app = create_app(
    service_code="ms01-01-001",
    service_name="用户组织档案服务",
    routers=[router],
    description="统一身份、组织、角色与字典维护；JWT 签发与组织隔离依据。",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("services.ms01_01_001_user_org.app.main:app", host="0.0.0.0", port=8090, reload=False)
