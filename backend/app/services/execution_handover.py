"""「施工执行交割单」通用模块服务。

投影 ``app.services.settlement`` 中 17 号签证链路上的交割单，
并把题设规定的班组动作映射为领域服务的幂等步骤，兼容通用资源接口
``/api/execution_handover`` 与 ``/api/execution_handover/{id}/actions``。
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.services.base import BaseModuleService
from app.services.settlement import settlement


class ExecutionHandoverService(BaseModuleService):
    MODULE = "execution_handover"
    ENTITY = "施工执行交割单"
    LIST_FIELDS = [
        "交割单号", "签证编号", "班组编号", "班组名称", "交办起点(米)", "交办终点(米)",
        "交办范围", "单据状态", "已完成段落", "待核段落", "附注",
    ]
    REQUIRED_FIELDS = ["交割单号", "签证编号", "班组名称"]
    STATUS_ORDER = ["已领单", "已交班", "核对中", "已办结"]
    ACTION_RULES: dict[str, str] = {}

    def _project(self) -> list[dict[str, Any]]:
        snap = settlement.snapshot()
        page = snap["handover_page"]
        inv = page["invariants"]
        pending_ranges = [item["range"] for item in page["pending_verification"]]
        rows: list[dict[str, Any]] = []
        for index, order in enumerate(page["orders"], start=1):
            start, end = order["range"]
            rows.append({
                "id": index,
                "order_id": order["id"],
                "status": order.get("status", ""),
                "pending": order.get("status") in {"已领单", "核对中"},
                "abnormal": False,
                "交割单号": order.get("order_no", order["id"]),
                "签证编号": "17",
                "班组编号": order.get("crew_code", ""),
                "班组名称": order.get("crew_name", ""),
                "交办起点(米)": start,
                "交办终点(米)": end,
                "交办范围": f"第{start}至{end}米",
                "单据状态": order.get("status", ""),
                "已完成段落": f"实测并集 {inv['completed_union']}（共{inv['completed_length']}米）",
                "待核段落": "；".join(f"第{s}至{e}米" for s, e in pending_ranges) or "无",
                "附注": order.get("note") or order.get("basis", ""),
                "kind": order.get("kind", ""),
            })
        return rows

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        rows = self._project()
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [r for r in rows if expected.casefold() in str(r.get(field, "")).casefold()]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [r for r in rows if keyword.casefold() in str(r.get(field, "")).casefold()]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        rows = self._project()
        return next((r for r in rows if int(r["id"]) == int(entry_id)), None)

    def create_entry(self, values: dict[str, Any]):
        raise HTTPException(
            status_code=400,
            detail="施工执行交割单的段落申报请使用专用页面或 /api/settlement 接口办理",
        )

    def run_action(self, entry_id: int, action: str):
        if self.get_entry(entry_id) is None:
            return None, f"{self.ENTITY} {entry_id} 不存在"
        text = action
        if "核对" in text:
            result = settlement.check_range(7, 9, actor="第二施工班·新单交班人")
        elif "重送" in text or "重传" in text:
            result = settlement.resend_report("RP-17-P01", actor="夜班交班人")
        elif "6-8" in text or "6至8" in text or "纸质" in text or "补报" in text:
            existing = next(
                (r for r in settlement.snapshot()["visa_page"]["sources"] if r["id"] == "RP-17-P01"),
                None,
            )
            if existing is None:
                result = settlement.ingest_report({
                    "id": "RP-17-P01", "doc_no": "ZB-PAPER-0608", "kind": "纸质交班记录",
                    "source_label": "迟到的纸质交班条", "channel": "纸质交班",
                    "crew_code": "B-02", "crew_name": "第二施工班（夜班纸质交班）",
                    "order_id": "JG-17-01", "start": 6, "end": 8,
                    "status": "已接收", "counted": True,
                    "dedup_key": "paper:ZB-PAPER-0608:6-8", "actor": "夜班交班人",
                    "title": "纸质交班记录补报第6至8米",
                })
            else:
                result = settlement.resend_report("RP-17-P01", actor="夜班交班人")
        elif "7-9" in text or "7至9" in text or ("申报" in text and "待核" in text):
            result = settlement.ingest_report({
                "id": "RP-17-C01", "doc_no": "JB-17-0709", "kind": "班组执行交割申报",
                "source_label": "施工执行交割单申报", "channel": "交接页提交",
                "crew_code": "B-02", "crew_name": "第二施工班", "order_id": "JG-17-01",
                "start": 7, "end": 9, "status": "待核实", "counted": False,
                "dedup_key": "claim:JG-17-01:7-9",
                "resolve_transit_key": "transit:lower-half:7-9",
                "actor": "第二施工班", "title": "申报第7至9米已完成（尚未核实）",
            })
        elif "续办" in text or "交办8-9" in text or "8-9" in text or "8至9" in text:
            result = settlement.issue_handover({
                "id": "JG-17-02", "order_no": "SG-JG-17-02",
                "title": "施工执行交割单（17号签证·减量后新单）",
                "crew_code": "B-02", "crew_name": "第二施工班",
                "start": 8, "end": 9, "status": "已交班",
                "kind": "减量生效后续办交割",
                "basis": "17号签证减量生效范围0-9；7-9核对后仅第8至9米无实测来源",
                "actor": "项目经理/第二施工班",
            })
        else:
            return None, f"动作「{action}」不属于施工执行交割单可执行范围"
        if not result.get("ok"):
            return None, result.get("message", "操作失败")
        return self.get_entry(entry_id), result.get("message", f"{self.ENTITY}已{action}")
