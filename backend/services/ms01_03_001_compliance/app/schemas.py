"""合规审查请求/响应 DTO（字段与 DD01 §3.2.4 一致）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class _Camel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class ReviewAddRequest(_Camel):
    """I-COMP-001 审查单创建入参。"""

    prod_no: str = Field(alias="prodNo", min_length=1, max_length=30)
    applicant_user: str | None = Field(default=None, alias="applicantUser", max_length=20)


class ReviewAddResponse(_Camel):
    """I-COMP-001 创建结果。"""

    review_no: str = Field(alias="reviewNo")
    status: str
    submit_time: str = Field(alias="submitTime")


class ReviewAuditRequest(_Camel):
    """I-COMP-002 审查结论提交入参（DD01 §3.2.4.2）。"""

    review_no: str = Field(alias="reviewNo", min_length=1, max_length=30)
    review_result: str = Field(alias="reviewResult")
    reject_reason: str | None = Field(default=None, alias="rejectReason", max_length=1000)
    reviewer_user: str | None = Field(default=None, alias="reviewerUser", max_length=20)


class ReviewAuditResponse(_Camel):
    """I-COMP-002 结论结果（DD01 §3.2.4.3 四字段）。"""

    review_no: str = Field(alias="reviewNo")
    status: str
    review_time: str = Field(alias="reviewTime")
    event_flag: str = Field(alias="eventFlag")
