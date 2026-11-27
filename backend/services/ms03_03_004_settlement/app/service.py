"""ms03-03-004 业务实现（DD04 §3.2.1~§3.2.3、§4）。

事务边界：制单与审计同事务；分账明细与结算单状态同事务；
付账与明细 PAID 同事务，付账事件在提交点之后事务外发布。
"""

from __future__ import annotations

import datetime as dt
import logging
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.audit import record_audit, to_snapshot
from decp_common.errors import BizError
from decp_common.events import TOPIC_SETTLEMENT_PAID, publisher
from decp_common.headers import DecpHeaders
from decp_common.idempotency import DbIdempotencyStore
from decp_common.ids import next_business_no, next_id
from decp_common.redis_client import get_redis

from .models import DeliveryVoucher, Settlement, SplitDetail, SplitRule, TradeOrder
from .schemas import (
    SettlementAddRequest,
    SettlementAuditRequest,
    SettlementCommitRequest,
    SplitCallRequest,
    SplitRuleAddRequest,
    SplitRuleUpdateRequest,
)

logger = logging.getLogger("decp.settlement")

BIZ_DOMAIN = "03"
BIZ_SETTLE_ADD = "SETTLE_ADD"
BIZ_SPLIT_CALL = "SPLIT_CALL"
BIZ_SETTLE_AUDIT = "SETTLE_AUDIT"
BIZ_SETTLE_COMMIT = "SETTLE_COMMIT"
BIZ_RULE_ADD = "SPLIT_RULE_ADD"
BIZ_RULE_UPDATE = "SPLIT_RULE_UPDATE"

CENT = Decimal("0.01")
RATIO_UNIT = Decimal("0.0001")
ONE_RATIO = Decimal("1.0000")
SPLIT_LOCK_PREFIX = "decp:settle:lock:"
SPLIT_LOCK_TTL = 30
NON_TERMINAL_STATUS = ("DRAFT", "PENDING", "APPROVED")


def money(value: object) -> Decimal:
    """金额四舍五入到分。"""

    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def ratio4(value: object) -> Decimal:
    """比例四舍五入到 4 位小数。"""

    return Decimal(str(value or 0)).quantize(RATIO_UNIT, rounding=ROUND_HALF_UP)


def _parse_date(value: str, label: str = "日期") -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise BizError("000400", message=f"{label}格式应为 yyyy-MM-dd") from exc


def _fmt(value: dt.datetime | None) -> str | None:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else None


async def _commit(session: AsyncSession, *, duplicate_code: str = "000409") -> None:
    """提交并翻译唯一约束冲突。"""

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise BizError(duplicate_code, detail=str(exc.orig)) from exc
    except BizError:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        raise


async def _replay(session: AsyncSession, biz_type: str, headers: DecpHeaders) -> dict | None:
    """reqID 幂等重放首次应答。"""

    if not headers.req_id:
        return None
    return await DbIdempotencyStore.get(session, biz_type, headers.req_id)


async def _save_idem(
    session: AsyncSession, biz_type: str, headers: DecpHeaders, biz_no: str, response: dict
) -> None:
    """保存首次应答，供 7 天内重复请求直接重放。"""

    await DbIdempotencyStore.save(
        session,
        biz_type=biz_type,
        req_id=headers.req_id or "",
        biz_no=biz_no[:30],
        response=response,
    )


def _settle_date(voucher_confirm_time: dt.datetime | None) -> dt.date:
    """T+1 账务日期：交付确认日次日。"""

    confirm_day = voucher_confirm_time.date() if voucher_confirm_time else dt.date.today()
    return confirm_day + dt.timedelta(days=1)


async def create_settlement(
    session: AsyncSession,
    *,
    voucher_no: str,
    order_no: str,
    total_amount: object,
    currency: str | None,
    settle_date: dt.date,
    prepared_user: str,
    org_code: str,
    headers: DecpHeaders | None = None,
) -> dict:
    """生成一张结算单并写 ADD 审计（一单一结由 ORDER_NO 唯一键兜底）。"""

    exists = await session.scalar(
        select(Settlement.ID)
        .where(Settlement.ORDER_NO == order_no)
        .execution_options(skip_org_scope=True)
    )
    if exists is not None:
        raise BizError("030003")

    settle_no = await next_business_no("ST", width=6)
    now = dt.datetime.now()
    row = Settlement(
        ID=next_id(),
        SETTLE_NO=settle_no,
        ORDER_NO=order_no,
        VOUCHER_NO=voucher_no,
        TOTAL_AMOUNT=money(total_amount),
        CURRENCY=currency or "CNY",
        SETTLE_DATE=settle_date,
        PREPARED_USER=prepared_user,
        FREEZE_FLAG="0",
        STATUS="DRAFT",
        ORG_CODE=org_code,
        MGT_ORG_CODE=org_code,
        VALID_FLAG="1",
        CRT_USER=prepared_user,
        CRT_TIME=now,
    )
    session.add(row)
    await session.flush()
    await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=settle_no,
        action_type="ADD",
        before={},
        after=to_snapshot(row),
        headers=headers,
        oper_user=prepared_user,
        oper_org=org_code,
    )
    return {
        "settleNo": settle_no,
        "orderNo": order_no,
        "status": "DRAFT",
        "totalAmount": str(row.TOTAL_AMOUNT),
        "settleDate": settle_date.isoformat(),
        "preparedUser": prepared_user,
    }


async def add_settlement(session: AsyncSession, req: SettlementAddRequest, headers: DecpHeaders) -> dict:
    """F-SETTLE-001 结算单生成：凭证确认态与一单一结守卫。"""

    cached = await _replay(session, BIZ_SETTLE_ADD, headers)
    if cached is not None:
        return cached

    voucher = await session.scalar(
        select(DeliveryVoucher)
        .where(DeliveryVoucher.VOUCHER_NO == req.voucher_no, DeliveryVoucher.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )
    if voucher is None or voucher.STATUS != "CONFIRMED":
        raise BizError("030001")
    if voucher.ORDER_NO != req.order_no:
        raise BizError("000400", message="交付凭证与订单不匹配")

    order = await session.scalar(
        select(TradeOrder)
        .where(TradeOrder.ORDER_NO == req.order_no, TradeOrder.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )
    if order is None:
        raise BizError("000404", message="订单不存在")

    prepared_user = headers.user_no or "SYSTEM"
    result = await create_settlement(
        session,
        voucher_no=voucher.VOUCHER_NO,
        order_no=order.ORDER_NO,
        total_amount=order.TOTAL_AMOUNT,
        currency=order.CURRENCY,
        settle_date=_settle_date(voucher.CONFIRM_TIME),
        prepared_user=prepared_user,
        org_code=headers.org_no or voucher.ORG_CODE,
        headers=headers,
    )
    await _save_idem(session, BIZ_SETTLE_ADD, headers, result["settleNo"], result)
    await _commit(session, duplicate_code="030003")
    return result


async def _active_rule(session: AsyncSession) -> SplitRule:
    """取当前生效的 ACTIVE 分账规则（R-SETTLE-007）。"""

    today = dt.date.today()
    rule = await session.scalar(
        select(SplitRule)
        .where(
            SplitRule.STATUS == "ACTIVE",
            SplitRule.VALID_FLAG == "1",
            SplitRule.EFFECTIVE_DATE <= today,
            SplitRule.EXPIRE_DATE >= today,
        )
        .order_by(SplitRule.EFFECTIVE_DATE.desc())
        .limit(1)
    )
    if rule is None:
        raise BizError("030002", message="无生效的分账规则")
    return rule


async def split_call(session: AsyncSession, req: SplitCallRequest, headers: DecpHeaders) -> dict:
    """F-SETTLE-002 分账执行：Redis 分布式锁防重，明细金额守恒。"""

    cached = await _replay(session, BIZ_SPLIT_CALL, headers)
    if cached is not None:
        return cached

    lock_key = f"{SPLIT_LOCK_PREFIX}{req.settle_no}"
    acquired = True
    try:
        acquired = bool(await get_redis().set(lock_key, headers.req_id or "1", nx=True, ex=SPLIT_LOCK_TTL))
    except Exception:  # noqa: BLE001 - Redis 不可用时由状态机与唯一键兜底
        acquired = True
    if not acquired:
        raise BizError("030005", message="结算单分账处理中，请稍后重试")

    try:
        settlement = await session.scalar(
            select(Settlement)
            .where(Settlement.SETTLE_NO == req.settle_no, Settlement.VALID_FLAG == "1")
            .execution_options(skip_org_scope=True)
        )
        if settlement is None:
            raise BizError("000404", message="结算单不存在")
        if settlement.FREEZE_FLAG == "1":
            raise BizError("030005", message="结算单已冻结，禁止分账")
        if settlement.STATUS != "DRAFT":
            raise BizError("030005", message="仅 DRAFT 结算单可分账")

        duplicate = await session.scalar(
            select(SplitDetail.ID).where(SplitDetail.SETTLE_NO == req.settle_no)
        )
        if duplicate is not None:
            raise BizError("030005", message="结算单已分账")

        rule = await _active_rule(session)
        supplier_ratio = ratio4(rule.SUPPLIER_RATIO)
        platform_ratio = ratio4(rule.PLATFORM_RATIO)
        if supplier_ratio + platform_ratio != ONE_RATIO:
            raise BizError("030002")
        if supplier_ratio < 0 or platform_ratio < 0:
            raise BizError("030002")

        order = await session.scalar(
            select(TradeOrder)
            .where(TradeOrder.ORDER_NO == settlement.ORDER_NO, TradeOrder.VALID_FLAG == "1")
            .execution_options(skip_org_scope=True)
        )
        supplier_org = order.SUPPLIER_ORG if order is not None else settlement.ORG_CODE
        platform_org = settlement.ORG_CODE

        total = money(settlement.TOTAL_AMOUNT)
        supplier_amount = money(total * supplier_ratio)
        platform_amount = money(total - supplier_amount)

        now = dt.datetime.now()
        operator = headers.user_no or "SYSTEM"
        supplier_row = SplitDetail(
            ID=next_id(),
            SETTLE_NO=settlement.SETTLE_NO,
            PAYEE_ORG=supplier_org,
            PAYEE_ROLE="SUPPLIER",
            RATIO=supplier_ratio,
            AMOUNT=supplier_amount,
            CURRENCY=settlement.CURRENCY,
            STATUS="PENDING",
            ORG_CODE=supplier_org,
            VALID_FLAG="1",
            CRT_USER=operator,
            CRT_TIME=now,
        )
        platform_row = SplitDetail(
            ID=next_id(),
            SETTLE_NO=settlement.SETTLE_NO,
            PAYEE_ORG=platform_org,
            PAYEE_ROLE="PLATFORM",
            RATIO=platform_ratio,
            AMOUNT=platform_amount,
            CURRENCY=settlement.CURRENCY,
            STATUS="PENDING",
            ORG_CODE=platform_org,
            VALID_FLAG="1",
            CRT_USER=operator,
            CRT_TIME=now,
        )
        session.add_all([supplier_row, platform_row])

        before = to_snapshot(settlement)
        settlement.STATUS = "PENDING"
        settlement.UPD_USER = operator
        settlement.UPD_TIME = now
        await session.flush()
        await record_audit(
            session,
            biz_domain=BIZ_DOMAIN,
            biz_no=settlement.SETTLE_NO,
            action_type="SPLIT",
            before=before,
            after={
                "settlement": to_snapshot(settlement),
                "splitDetails": [to_snapshot(supplier_row), to_snapshot(platform_row)],
            },
            headers=headers,
        )

        result = {
            "settleNo": settlement.SETTLE_NO,
            "splitDetails": [
                {
                    "payeeOrg": supplier_row.PAYEE_ORG,
                    "payeeRole": supplier_row.PAYEE_ROLE,
                    "ratio": str(supplier_row.RATIO),
                    "amount": str(supplier_row.AMOUNT),
                    "status": supplier_row.STATUS,
                },
                {
                    "payeeOrg": platform_row.PAYEE_ORG,
                    "payeeRole": platform_row.PAYEE_ROLE,
                    "ratio": str(platform_row.RATIO),
                    "amount": str(platform_row.AMOUNT),
                    "status": platform_row.STATUS,
                },
            ],
            "ratioSum": str(supplier_ratio + platform_ratio),
            "settleStatus": "PENDING",
        }
        # 分账阶段不回写订单、不发付账事件；付账提交成功后才发布 o-decp-settlement-paid
        await _save_idem(session, BIZ_SPLIT_CALL, headers, settlement.SETTLE_NO, result)
        await _commit(session)
        return result
    finally:
        try:
            await get_redis().delete(lock_key)
        except Exception:  # noqa: BLE001 - 锁释放失败由 TTL 兜底
            pass


async def audit_settlement(
    session: AsyncSession, req: SettlementAuditRequest, headers: DecpHeaders
) -> dict:
    """F-SETTLE-003 结算复核：制单人≠复核人，仅 DRAFT/PENDING 可复核。"""

    cached = await _replay(session, BIZ_SETTLE_AUDIT, headers)
    if cached is not None:
        return cached

    settlement = await session.scalar(
        select(Settlement)
        .where(Settlement.SETTLE_NO == req.settle_no, Settlement.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )
    if settlement is None:
        raise BizError("000404", message="结算单不存在")
    if settlement.STATUS not in ("DRAFT", "PENDING"):
        raise BizError("030005")
    if settlement.FREEZE_FLAG == "1":
        raise BizError("030005", message="结算单已冻结，禁止复核")

    audited_user = (req.audited_user or headers.user_no or "").strip()
    if not audited_user or audited_user == settlement.PREPARED_USER:
        raise BizError("030004")

    action = req.audit_result.upper()
    if action == "REJECTED" and not (req.reject_reason and req.reject_reason.strip()):
        raise BizError("000400", message="复核拒绝必须填写拒绝原因")

    before = to_snapshot(settlement)
    now = dt.datetime.now()
    settlement.AUDITED_USER = audited_user
    settlement.AUDIT_TIME = now
    settlement.STATUS = "APPROVED" if action == "APPROVED" else "REJECTED"
    settlement.UPD_USER = headers.user_no
    settlement.UPD_TIME = now
    await session.flush()

    after = to_snapshot(settlement)
    if action == "REJECTED":
        after["REJECT_REASON"] = req.reject_reason
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=settlement.SETTLE_NO,
        action_type="AUDIT",
        before=before,
        after=after,
        headers=headers,
    )
    result = {
        "settleNo": settlement.SETTLE_NO,
        "status": settlement.STATUS,
        "auditedUser": audited_user,
        "auditTime": _fmt(now),
        "auditLogNo": log_no,
    }
    await _save_idem(session, BIZ_SETTLE_AUDIT, headers, settlement.SETTLE_NO, result)
    await _commit(session)
    return result


async def commit_settlement(
    session: AsyncSession, req: SettlementCommitRequest, headers: DecpHeaders
) -> dict:
    """F-SETTLE-003 结算付账：APPROVED 且未冻结，明细置 PAID 并发付账事件。"""

    cached = await _replay(session, BIZ_SETTLE_COMMIT, headers)
    if cached is not None:
        return cached

    settlement = await session.scalar(
        select(Settlement)
        .where(Settlement.SETTLE_NO == req.settle_no, Settlement.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )
    if settlement is None:
        raise BizError("000404", message="结算单不存在")
    if settlement.STATUS != "APPROVED" or settlement.FREEZE_FLAG != "0":
        raise BizError("030005")

    details = (
        await session.scalars(
            select(SplitDetail)
            .where(SplitDetail.SETTLE_NO == settlement.SETTLE_NO, SplitDetail.VALID_FLAG == "1")
            .order_by(SplitDetail.PAYEE_ROLE)
        )
    ).all()
    if not details:
        raise BizError("030005", message="分账明细缺失，禁止付账")
    detail_total = sum((money(item.AMOUNT) for item in details), Decimal("0.00"))
    if detail_total != money(settlement.TOTAL_AMOUNT):
        raise BizError("030005", message="分账明细金额不守恒")

    now = dt.datetime.now()
    operator = headers.user_no or "SYSTEM"
    before = {
        "settlement": to_snapshot(settlement),
        "splitDetails": [to_snapshot(item) for item in details],
    }
    settlement.STATUS = "SETTLED"
    settlement.PAY_TIME = now
    settlement.UPD_USER = operator
    settlement.UPD_TIME = now
    for item in details:
        item.STATUS = "PAID"
        item.PAID_TIME = now
        item.UPD_USER = operator
        item.UPD_TIME = now
    await session.flush()

    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=settlement.SETTLE_NO,
        action_type="PAY",
        before=before,
        after={
            "settlement": to_snapshot(settlement),
            "splitDetails": [to_snapshot(item) for item in details],
        },
        headers=headers,
    )
    result = {
        "settleNo": settlement.SETTLE_NO,
        "status": "SETTLED",
        "payTime": _fmt(now),
        "amount": str(money(settlement.TOTAL_AMOUNT)),
        "auditLogNo": log_no,
    }
    await _save_idem(session, BIZ_SETTLE_COMMIT, headers, settlement.SETTLE_NO, result)
    await _commit(session)

    supplier_org = next(
        (item.PAYEE_ORG for item in details if item.PAYEE_ROLE == "SUPPLIER"), settlement.ORG_CODE
    )
    await publisher.publish(
        TOPIC_SETTLEMENT_PAID,
        {
            "reqID": headers.req_id,
            "settleNo": settlement.SETTLE_NO,
            "orderNo": settlement.ORDER_NO,
            "amount": str(money(settlement.TOTAL_AMOUNT)),
            "currency": settlement.CURRENCY,
            "supplierOrg": supplier_org,
            "payTime": _fmt(now),
            "traceId": headers.trace_id,
        },
        key=settlement.SETTLE_NO,
    )
    return result


def _validate_rule(
    effective: dt.date, expire: dt.date, supplier_ratio: object, platform_ratio: object
) -> tuple[Decimal, Decimal]:
    """规则日期与比例校验（R-SETTLE-002、R-SETTLE-006）。"""

    if expire < effective:
        raise BizError("030006")
    try:
        supplier = ratio4(supplier_ratio)
        platform = ratio4(platform_ratio)
    except (InvalidOperation, ValueError) as exc:
        raise BizError("030002", message="分账比例格式非法") from exc
    if supplier < 0 or supplier > 1 or platform < 0 or platform > 1:
        raise BizError("030002")
    if supplier + platform != ONE_RATIO:
        raise BizError("030002")
    return supplier, platform


async def add_split_rule(
    session: AsyncSession, req: SplitRuleAddRequest, headers: DecpHeaders
) -> dict:
    """I-SETTLE-005 分账规则新增：同期间仅一条 ACTIVE。"""

    cached = await _replay(session, BIZ_RULE_ADD, headers)
    if cached is not None:
        return cached

    effective = _parse_date(req.effective_date, "生效日")
    expire = _parse_date(req.expire_date, "到期日")
    supplier_ratio, platform_ratio = _validate_rule(
        effective, expire, req.supplier_ratio, req.platform_ratio
    )
    status = (req.status or "ACTIVE").upper()

    if status == "ACTIVE":
        conflict = await session.scalar(
            select(SplitRule.ID).where(
                SplitRule.STATUS == "ACTIVE",
                SplitRule.VALID_FLAG == "1",
                SplitRule.EFFECTIVE_DATE <= expire,
                SplitRule.EXPIRE_DATE >= effective,
            )
        )
        if conflict is not None:
            raise BizError("030007")

    rule_code = await next_business_no("SR", width=6)
    now = dt.datetime.now()
    row = SplitRule(
        ID=next_id(),
        RULE_CODE=rule_code,
        RULE_NAME=req.rule_name,
        SUPPLIER_RATIO=supplier_ratio,
        PLATFORM_RATIO=platform_ratio,
        EFFECTIVE_DATE=effective,
        EXPIRE_DATE=expire,
        STATUS=status,
        VALID_FLAG="1",
        CRT_USER=headers.user_no or "SYSTEM",
        CRT_TIME=now,
    )
    session.add(row)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=rule_code,
        action_type="ADD",
        before={},
        after=to_snapshot(row),
        headers=headers,
    )
    result = {
        "ruleCode": rule_code,
        "status": status,
        "supplierRatio": str(supplier_ratio),
        "platformRatio": str(platform_ratio),
        "effectiveDate": effective.isoformat(),
        "expireDate": expire.isoformat(),
        "auditLogNo": log_no,
    }
    await _save_idem(session, BIZ_RULE_ADD, headers, rule_code, result)
    await _commit(session, duplicate_code="030007")
    return result


async def update_split_rule(
    session: AsyncSession, req: SplitRuleUpdateRequest, headers: DecpHeaders
) -> dict:
    """I-SETTLE-006 分账规则修改：INVALID 保留备查，记录前后快照。"""

    cached = await _replay(session, BIZ_RULE_UPDATE, headers)
    if cached is not None:
        return cached

    rule = await session.scalar(
        select(SplitRule).where(SplitRule.RULE_CODE == req.rule_code, SplitRule.VALID_FLAG == "1")
    )
    if rule is None:
        raise BizError("000404", message="分账规则不存在")

    before = to_snapshot(rule)
    action = (req.action or "UPDATE").upper()
    now = dt.datetime.now()

    if action == "INVALID":
        rule.STATUS = "INVALID"
        rule.UPD_USER = headers.user_no
        rule.UPD_TIME = now
        await session.flush()
        log_no = await record_audit(
            session,
            biz_domain=BIZ_DOMAIN,
            biz_no=rule.RULE_CODE,
            action_type="UPDATE",
            before=before,
            after=to_snapshot(rule),
            headers=headers,
        )
        result = {
            "ruleCode": rule.RULE_CODE,
            "status": rule.STATUS,
            "supplierRatio": str(rule.SUPPLIER_RATIO),
            "platformRatio": str(rule.PLATFORM_RATIO),
            "effectiveDate": rule.EFFECTIVE_DATE.isoformat(),
            "expireDate": rule.EXPIRE_DATE.isoformat(),
            "auditLogNo": log_no,
        }
        await _save_idem(session, BIZ_RULE_UPDATE, headers, rule.RULE_CODE, result)
        await _commit(session, duplicate_code="030007")
        return result

    effective = (
        _parse_date(req.effective_date, "生效日") if req.effective_date else rule.EFFECTIVE_DATE
    )
    expire = _parse_date(req.expire_date, "到期日") if req.expire_date else rule.EXPIRE_DATE
    supplier_ratio, platform_ratio = _validate_rule(
        effective,
        expire,
        req.supplier_ratio if req.supplier_ratio is not None else rule.SUPPLIER_RATIO,
        req.platform_ratio if req.platform_ratio is not None else rule.PLATFORM_RATIO,
    )
    status = (req.status or rule.STATUS).upper()
    if status not in {"DRAFT", "ACTIVE", "INVALID"}:
        raise BizError("000400", message="规则状态非法")

    if status == "ACTIVE":
        conflict = await session.scalar(
            select(SplitRule.ID).where(
                SplitRule.RULE_CODE != rule.RULE_CODE,
                SplitRule.STATUS == "ACTIVE",
                SplitRule.VALID_FLAG == "1",
                SplitRule.EFFECTIVE_DATE <= expire,
                SplitRule.EXPIRE_DATE >= effective,
            )
        )
        if conflict is not None:
            raise BizError("030007")

    rule.RULE_NAME = req.rule_name or rule.RULE_NAME
    rule.SUPPLIER_RATIO = supplier_ratio
    rule.PLATFORM_RATIO = platform_ratio
    rule.EFFECTIVE_DATE = effective
    rule.EXPIRE_DATE = expire
    rule.STATUS = status
    rule.UPD_USER = headers.user_no
    rule.UPD_TIME = now
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=rule.RULE_CODE,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(rule),
        headers=headers,
    )
    result = {
        "ruleCode": rule.RULE_CODE,
        "status": rule.STATUS,
        "supplierRatio": str(rule.SUPPLIER_RATIO),
        "platformRatio": str(rule.PLATFORM_RATIO),
        "effectiveDate": rule.EFFECTIVE_DATE.isoformat(),
        "expireDate": rule.EXPIRE_DATE.isoformat(),
        "auditLogNo": log_no,
    }
    await _save_idem(session, BIZ_RULE_UPDATE, headers, rule.RULE_CODE, result)
    await _commit(session, duplicate_code="030007")
    return result


async def freeze_settlements(
    session: AsyncSession,
    *,
    settle_date: dt.date | None = None,
    settle_nos: list[str] | None = None,
    recon_no: str = "RECON",
    operator: str = "SYSTEM",
    org_code: str = "SYSTEM",
) -> int:
    """对账差异冻结内部函数：把指定结算单 FREEZE_FLAG 置 1（R-RECON-002）。

    仅冻结非终态单据；冻结不改状态，解冻后继续流转。
    """

    if not settle_date and not settle_nos:
        return 0
    stmt = select(Settlement).where(
        Settlement.VALID_FLAG == "1",
        Settlement.FREEZE_FLAG == "0",
        Settlement.STATUS.in_(NON_TERMINAL_STATUS),
    )
    if settle_date is not None:
        stmt = stmt.where(Settlement.SETTLE_DATE == settle_date)
    if settle_nos:
        stmt = stmt.where(Settlement.SETTLE_NO.in_(settle_nos))

    rows = (await session.scalars(stmt.execution_options(skip_org_scope=True))).all()
    now = dt.datetime.now()
    for row in rows:
        before = to_snapshot(row)
        row.FREEZE_FLAG = "1"
        row.UPD_USER = operator
        row.UPD_TIME = now
        await record_audit(
            session,
            biz_domain=BIZ_DOMAIN,
            biz_no=row.SETTLE_NO,
            action_type="UPDATE",
            before=before,
            after={**to_snapshot(row), "FREEZE_REASON": recon_no},
            headers=None,
            oper_user=operator,
            oper_org=org_code,
        )
    await session.flush()
    return len(rows)
