"""ms03-03-004 下游调用：对账不平结果只读查询（差异冻结后置步骤用）。

服务间只走内网 HTTP，不直连他服务数据库。
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from decp_common.config import get_settings
from decp_common.errors import BizError
from decp_common.internal import build_internal_headers, call_service

logger = logging.getLogger("decp.settlement.clients")


async def query_unbalanced_reports(recon_date: dt.date) -> list[dict[str, Any]]:
    """查询指定账务日的不平对账报表；下游不可用时降级为空列表。"""

    day = recon_date.isoformat()
    payload = {
        "startDate": day,
        "endDate": day,
        "status": "UNBALANCED",
        "pageNo": 1,
        "pageSize": 200,
    }
    headers = build_internal_headers(
        None, role_code="FIN_MGR", org_no="000001", user_no="SYSTEM"
    )
    headers.update(
        {
            "reqID": f"RCFREEZE{day.replace('-', '')}",
            "channelCode": "20",
            "version": "1.0",
        }
    )
    try:
        data = await call_service(
            get_settings().svc_recon,
            "/api.decp/ms03-04-001/recon/query/v1",
            payload,
            headers=headers,
        )
    except BizError as exc:
        logger.warning("对账结果查询失败 code=%s message=%s", exc.code, exc.message)
        return []
    return list((data or {}).get("list") or [])
