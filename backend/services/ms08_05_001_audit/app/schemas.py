"""审计查询/导出请求 DTO（字段与 DD01 §3.2.5.2 一致）。"""

from __future__ import annotations

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class _Camel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class AuditQueryRequest(_Camel):
    """I-AUDIT-001 查询入参：时间必填，跨度≤1 年，可按业务域/单号过滤。"""

    start_time: str = Field(alias="startTime", min_length=19, max_length=19)
    end_time: str = Field(alias="endTime", min_length=19, max_length=19)
    biz_domain: str | None = Field(default=None, alias="bizDomain", max_length=2)
    biz_no: str | None = Field(default=None, alias="bizNo", max_length=30)
    page_no: int = Field(default=1, ge=1, validation_alias=AliasChoices("pageNum", "pageNo"))
    page_size: int = Field(default=20, ge=1, le=200, validation_alias=AliasChoices("pageSize", "page_size"))


class AuditExportRequest(_Camel):
    """I-AUDIT-002 导出入参：与查询同条件。"""

    start_time: str = Field(alias="startTime", min_length=19, max_length=19)
    end_time: str = Field(alias="endTime", min_length=19, max_length=19)
    biz_domain: str | None = Field(default=None, alias="bizDomain", max_length=2)
    biz_no: str | None = Field(default=None, alias="bizNo", max_length=30)
