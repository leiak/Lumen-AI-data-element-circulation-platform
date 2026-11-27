"""分页请求与返回。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PageQuery(BaseModel):
    """通用分页入参（字段名与文档一致）。"""

    model_config = ConfigDict(populate_by_name=True)

    page_no: int = Field(default=1, ge=1, alias="pageNo")
    page_size: int = Field(default=20, ge=1, le=200, alias="pageSize")


def page_result(total: int, page_no: int, page_size: int, rows: list[Any]) -> dict[str, Any]:
    """统一分页返回（SP04 §三）。"""

    return {
        "totalCount": total,
        "pageNo": page_no,
        "pageSize": page_size,
        "list": rows,
    }
