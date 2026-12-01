"""S11 签证计量单 / 施工执行交割单专用接口。

路径前缀 ``/api/settlement`` 与通用资源路由 ``/api/{module}`` 不冲突的前提是
本路由在 ``app.routers.ROUTERS`` 中先于 resource 注册（见 routers/__init__.py）。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.settlement import settlement

router = APIRouter(prefix="/api/settlement", tags=["签证计量·施工交割"])


class ReductionBody(BaseModel):
    target_length: int = Field(default=9, ge=1, le=10000)
    basis_report_ids: list[str] | None = None
    actor: str | None = "项目经理"
    note: str | None = None


class ConfirmBody(BaseModel):
    reduction_id: str | None = None
    actor: str | None = "项目经理"


class ReportBody(BaseModel):
    id: str | None = None
    visa_id: str | None = "V17"
    kind: str = "班组回报"
    source_label: str | None = None
    channel: str | None = None
    doc_no: str = ""
    crew_code: str = ""
    crew_name: str = ""
    order_id: str | None = None
    start: int
    end: int
    status: str = "待核实"
    counted: bool | None = None
    dedup_key: str | None = None
    retransmit: bool = False
    retransmission_of: str | None = None
    resolve_transit_key: str | None = None
    actor: str | None = None
    title: str | None = None
    note: str | None = None


class CheckBody(BaseModel):
    start: int
    end: int
    actor: str | None = "按新单交班的班组"
    order_id: str | None = None


class HandoverBody(BaseModel):
    id: str | None = None
    order_no: str | None = None
    title: str | None = None
    visa_id: str | None = "V17"
    crew_code: str = ""
    crew_name: str | None = None
    start: int
    end: int
    status: str | None = "已交班"
    kind: str | None = None
    basis: str | None = None
    note: str | None = None
    actor: str | None = None
    allow_claim_crew: bool | None = None


@router.get("/snapshot")
def get_snapshot() -> dict[str, Any]:
    """两张页面的完整核对视图：旧签证、当前结转、可续办区间、来源台账与待核清单。"""
    return settlement.snapshot()


@router.post("/reset")
def reset_scenario() -> dict[str, Any]:
    """恢复题设初始夹具（清空已执行的流程动作）。"""
    snapshot = settlement.reset_scenario()
    return {"ok": True, "message": "已重置为 17 号签证题设初始现场", "snapshot": snapshot}


@router.post("/run-flow")
def run_prescribed_flow() -> dict[str, Any]:
    """按题面顺序一键执行全部规定动作并返回最终两页快照。"""
    return settlement.run_prescribed_flow(reset=True)


@router.post("/visas/{visa_id}/reductions")
def initiate_reduction(visa_id: str, body: ReductionBody) -> dict[str, Any]:
    result = settlement.initiate_reduction(
        target_length=body.target_length,
        basis_report_ids=body.basis_report_ids,
        actor=body.actor or "项目经理",
        note=body.note or "",
    )
    return result


@router.post("/reductions/{reduction_id}/confirm")
def confirm_reduction(reduction_id: str, body: ConfirmBody) -> dict[str, Any]:
    return settlement.confirm_reduction(reduction_id=reduction_id, actor=body.actor or "项目经理")


@router.post("/reductions/confirm")
def confirm_latest_reduction(body: ConfirmBody) -> dict[str, Any]:
    return settlement.confirm_reduction(reduction_id=body.reduction_id, actor=body.actor or "项目经理")


@router.post("/reports")
def ingest_report(body: ReportBody) -> dict[str, Any]:
    return settlement.ingest_report(body.model_dump(exclude_none=False))


@router.post("/reports/{report_id}/resend")
def resend_report(report_id: str) -> dict[str, Any]:
    return settlement.resend_report(report_id)


@router.post("/checks")
def check_range(body: CheckBody) -> dict[str, Any]:
    return settlement.check_range(body.start, body.end, actor=body.actor or "按新单交班的班组",
                                   order_id=body.order_id)


@router.post("/handover-orders")
def issue_handover(body: HandoverBody) -> dict[str, Any]:
    return settlement.issue_handover(body.model_dump(exclude_none=False))


@router.post("/sheet/settle")
def settle_sheet(body: ConfirmBody) -> dict[str, Any]:
    return settlement.settle_sheet(actor=body.actor or "项目经理")
