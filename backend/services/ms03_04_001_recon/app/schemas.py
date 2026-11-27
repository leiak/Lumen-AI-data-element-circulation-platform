"""对账统计请求 DTO（DD04 §3.2.4、§3.2.5）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from decp_common.pagination import PageQuery


class _Camel(BaseModel):
    """驼峰别名基类。"""

    model_config = ConfigDict(populate_by_name=True)


class ReconCallRequest(_Camel):
    """I-RECON-001 对账执行入参。"""

    recon_date: str = Field(alias="reconDate", max_length=10)
    channel: str = Field(alias="channel", pattern=r"^(WECHAT|ALIPAY|BANK)$")
    bill_file_path: str | None = Field(default=None, alias="billFilePath", max_length=500)
    handle_note: str | None = Field(default=None, alias="handleNote", max_length=1000)


class ReconQueryRequest(PageQuery):
    """I-RECON-002 对账结果查询入参。"""

    start_date: str | None = Field(default=None, alias="startDate", max_length=10)
    end_date: str | None = Field(default=None, alias="endDate", max_length=10)
    channel: str | None = Field(default=None, alias="channel", max_length=20)
    status: str | None = Field(default=None, alias="status", pattern=r"^(BALANCED|UNBALANCED)$")


class TradeStatRequest(_Camel):
    """I-RECON-003/004 交易统计查询与导出入参。"""

    start_date: str = Field(alias="startDate", max_length=10)
    end_date: str = Field(alias="endDate", max_length=10)
    group_by: str = Field(default="DAY", alias="groupBy", pattern=r"^(DAY|MONTH|CHANNEL|ORG)$")
    org_code: str | None = Field(default=None, alias="orgCode", max_length=20)
    export_flag: str = Field(default="0", alias="exportFlag", pattern=r"^[01]$")
