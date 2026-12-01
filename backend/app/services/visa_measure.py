"""「签证计量单」通用模块服务。

分段计量的完整领域逻辑在 ``app.services.settlement``，本服务把 17 号签证
计量单投影成统一资源路由可列表/可动作的记录，兼容工作台通用接口
``/api/visa_measure`` 与 ``/api/visa_measure/{id}/actions``。
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.services.base import BaseModuleService
from app.services.settlement import settlement


class VisaMeasureService(BaseModuleService):
    MODULE = "visa_measure"
    ENTITY = "签证计量单"
    LIST_FIELDS = [
        "计量单号", "签证编号", "批准对象", "原批准长度(米)", "现行长度(米)",
        "生效范围", "减量审批", "计量状态", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["计量单号", "签证编号", "批准对象"]
    STATUS_ORDER = ["已建立", "减量确认中", "减量已确认·计量交割中", "已交割"]
    ACTION_RULES: dict[str, str] = {}

    def _project(self) -> list[dict[str, Any]]:
        snap = settlement.snapshot()
        page = snap["visa_page"]
        visa = page["visa"]
        inv = page["invariants"]
        reductions = page["reductions"]
        latest = reductions[-1] if reductions else None
        reduction_text = (
            f"{latest['from_length']}→{latest['to_length']}米（{latest['status']}）"
            if latest else "未发起减量"
        )
        sheet = page["sheet"]
        row = {
            "id": 1,
            "status": sheet.get("status", visa.get("status", "已建立")),
            "pending": latest is not None and latest.get("status") == "确认中",
            "abnormal": False,
            "计量单号": sheet.get("sheet_no", "JLD-17-01"),
            "签证编号": visa.get("visa_no", "17"),
            "批准对象": f"{visa.get('approved_crew_code', 'L4')} {visa.get('approved_crew_name', 'L4施工班')}",
            "原批准长度(米)": visa.get("original_length", 12),
            "现行长度(米)": visa.get("current_length", 12),
            "生效范围": f"0-{visa['current_range'][1]}米",
            "减量审批": reduction_text,
            "计量状态": sheet.get("status", ""),
            "负责人": sheet.get("pm", "项目经理"),
            "附注": (
                f"旧签证原批12米依据保留；已实测完工{inv['completed_length']}米"
                f"{inv['completed_union']}；可续办{inv['continuable_length']}米{inv['continuable_ranges']}；"
                f"L40同名班组记录已排除"
            ),
            "visa_id": "V17",
            "completed_length": inv["completed_length"],
            "completed_union": inv["completed_union"],
            "continuable_ranges": inv["continuable_ranges"],
            "cap_9_holds": inv["cap_9_holds"],
        }
        return [row]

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
            detail="签证计量单的分段计量请使用专用页面或 /api/settlement 接口办理",
        )

    def run_action(self, entry_id: int, action: str):
        if self.get_entry(entry_id) is None:
            return None, f"{self.ENTITY} {entry_id} 不存在"
        if "发起减量" in action:
            result = settlement.initiate_reduction(9, ["RP-17-L01"], actor="项目经理")
        elif "确认减量" in action or "确认变更" in action or "确认生效" in action:
            result = settlement.confirm_reduction(actor="项目经理")
        elif "交割" in action or "计量" in action:
            result = settlement.settle_sheet(actor="项目经理")
        else:
            return None, f"动作「{action}」不属于签证计量单可执行范围"
        if not result.get("ok"):
            return None, result.get("message", "操作失败")
        row = self.get_entry(entry_id)
        return row, result.get("message", f"{self.ENTITY}已{action}")
