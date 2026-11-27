"""ms09-03-003 跨服务同步调用（订单状态推进）。

订单状态只能由 ms09-03-002 写入，本服务通过 I-ORDER-002 同步推进，
失败仅记录日志，不阻塞本地凭证落库（DD03 §3.2.5.7 重试约定）。
"""

from __future__ import annotations

import logging

from decp_common.config import get_settings
from decp_common.context import get_context
from decp_common.errors import BizError
from decp_common.internal import call_service
from decp_common.security import create_access_token

logger = logging.getLogger("ms09-03-003.client")

ORDER_PATH = "/api.decp/ms09-03-002/trade-order/update/v1"


async def advance_order(*, order_no: str, target_status: str, voucher_no: str) -> bool:
    """调用交易服务推进订单状态（PAID→DELIVERING、DELIVERING→FINISHED、DELAY 催办）。"""

    ctx = get_context()
    user_no = (ctx.user_no if ctx else None) or "SYSTEM"
    org_no = (ctx.org_no if ctx else None) or "SYSTEM"
    role_code = (ctx.role_code if ctx else None) or "SYS_ADMIN"
    user_name = (ctx.user_name if ctx else None) or "SYSTEM"
    token = create_access_token(
        user_no=user_no,
        org_no=org_no,
        role_code=role_code,
        data_scope="ALL",
        user_name=user_name,
    )
    headers = {
        "bizCode": "ms09-03-003",
        "reqID": f"DLV-{target_status}-{order_no}-{voucher_no}",
        "channelCode": "20",
        "priorityLevel": "5",
        "orgNo": org_no,
        "userNo": user_no,
        "userName": user_name,
        "roleCode": role_code,
        "version": "1.0",
        "authorization": f"Bearer {token}",
    }
    payload = {"orderNo": order_no, "action": target_status, "voucherNo": voucher_no}
    try:
        await call_service(
            get_settings().svc_trade,
            ORDER_PATH,
            payload,
            headers=headers,
            timeout=3.0,
        )
        return True
    except BizError as exc:
        # 订单已处于目标态或已流转时下游返回状态码，视为幂等成功
        if exc.code in {"091114", "000409"}:
            return True
        logger.warning("advance order failed order=%s target=%s code=%s", order_no, target_status, exc.code)
        return False
    except Exception as exc:  # noqa: BLE001 - 跨服务失败不阻塞本地事务
        logger.warning("advance order error order=%s target=%s error=%s", order_no, target_status, exc)
        return False
