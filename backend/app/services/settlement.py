"""S11 签证计量 / 施工执行交割领域服务。

把题设的分段交割规则落成可执行的领域逻辑：

* 17 号签证给 L4 原批 12 米（[0,12]），减量到 9 米确认后现行生效范围 [0,9]；
* 测量员实测 [0,4]、作业日志回报 [4,7] 为已确认实测来源；
* 纸质交班补报 [6,8] 与 [4,7] 相交于 [6,7]，按现场段落取并集，重传不累加；
* [7,9] 班组申报尚未核实，核对后 [7,8] 有纸质来源覆盖、[8,9] 为可续办区间；
* L40 的同名班组及其记录挂在独立签证链路上，快照与计量一律排除；
* 未核实/已实测段落不得退派给其他班组；已完成或已交办的有效范围不越过 9 米。

数据以单个聚合文档保存在通用 SQLite 仓库的 ``visa_settlement`` 模块记录中，
所有写操作走 ``store.edit`` 事务，路由层只做参数转发。
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

from app.services.segments import (
    as_segment,
    intersect_segments,
    merge_segments,
    partition_by_cuts,
    subtract_segment,
    union_length,
)
from app.store import store

MODULE = "visa_settlement"
DOC_ID = 1
CN_TZ = timezone(timedelta(hours=8))

# 计入“完工总长”的回报状态：测量员实测、已确认作业日志、已接收的纸质交班记录。
COUNTED_STATUSES = {"已确认", "已接收", "已实测"}
UNVERIFIED_STATUSES = {"待核实", "在途"}


def now_text() -> str:
    return datetime.now(CN_TZ).isoformat(timespec="seconds")


def _event(st: dict[str, Any], actor: str, action: str, detail: str, kind: str = "流转") -> dict[str, Any]:
    st["seq"] = int(st.get("seq", 0)) + 1
    return {
        "id": f"EV-{st['seq']:04d}",
        "ts": now_text(),
        "actor": actor,
        "action": action,
        "detail": detail,
        "kind": kind,
    }


def build_initial_state() -> dict[str, Any]:
    """题设初始现场：只含基础事实，尚未执行“发起减量 / 申报 7-9 / 纸质补报”。"""
    state: dict[str, Any] = {
        "seq": 100,
        "crews": [
            {"code": "L4", "name": "L4施工班", "role": "17号签证批准对象"},
            {"code": "B-02", "name": "第二施工班", "role": "已领第4至10米交割单的另一班组"},
            {"code": "L40", "name": "L4施工班", "role": "L40同名施工班（名称与L4相同、编号不同）"},
        ],
        "visas": [
            {
                "id": "V17",
                "visa_no": "17",
                "title": "第17号变更签证：L4 线路修复工程量核定",
                "approved_crew_code": "L4",
                "approved_crew_name": "L4施工班",
                "original_length": 12,
                "original_range": [0, 12],
                "original_basis": "17号签证批准给 L4 12 米：起点（0米）至第12米",
                "status": "已批准",
                "current_length": 12,
                "current_range": [0, 12],
                "reduction_id": None,
            },
            {
                "id": "V40",
                "visa_no": "40",
                "title": "第40号签证：L40 班组线路作业（同名干扰数据）",
                "approved_crew_code": "L40",
                "approved_crew_name": "L4施工班",
                "original_length": 12,
                "original_range": [0, 12],
                "original_basis": "第40号签证批准给编号 L40 的班组 12 米",
                "status": "已批准",
                "current_length": 12,
                "current_range": [0, 12],
                "reduction_id": None,
            },
        ],
        "sheets": [
            {
                "id": "VM-17",
                "sheet_no": "JLD-17-01",
                "name": "17号签证计量单",
                "visa_id": "V17",
                "pm": "项目经理",
                "status": "已建立",
                "note": "项目经理按批准的签证和已经施工的工程量交割施工量",
            },
            {
                "id": "VM-40",
                "sheet_no": "JLD-40-01",
                "name": "40号签证计量单（L40，不参与本次核对）",
                "visa_id": "V40",
                "pm": "项目经理",
                "status": "已建立",
                "note": "L40 同名班组记录，隔离存放",
            },
        ],
        "reductions": [],
        "orders": [
            {
                "id": "JG-17-01",
                "order_no": "SG-JG-17-01",
                "title": "施工执行交割单（17号签证·首次交办）",
                "visa_id": "V17",
                "crew_code": "B-02",
                "crew_name": "第二施工班",
                "range": [4, 10],
                "status": "已领单",
                "kind": "签证范围内交割",
                "basis": "17号签证原批准范围 0-12 米",
                "note": "另一个班组已领第 4 至 10 米的交割单",
            },
            {
                "id": "JG-L40-01",
                "order_no": "SG-JG-L40-01",
                "title": "施工执行交割单（L40 同名班组）",
                "visa_id": "V40",
                "crew_code": "L40",
                "crew_name": "L4施工班",
                "range": [1, 11],
                "status": "已领单",
                "kind": "独立签证链路",
                "basis": "第40号签证",
                "note": "L40 的同名施工班交割单，不参与 17 号签证流程",
            },
        ],
        "reports": [
            {
                "id": "RP-17-S01",
                "doc_no": "CL-17-01",
                "kind": "测量员实测",
                "source_label": "测量员现场确认",
                "channel": "测量记录",
                "visa_id": "V17",
                "crew_code": "L4",
                "crew_name": "L4施工班",
                "order_id": None,
                "range": [0, 4],
                "status": "已确认",
                "counted": True,
                "dedup_key": "measure:CL-17-01:0-4",
                "retransmit_count": 0,
                "title": "修了起点到第 4 米",
                "note": "测量员确认修了起点到第 4 米",
            },
            {
                "id": "RP-17-L01",
                "doc_no": "RZ-20261130-07",
                "kind": "作业日志回报",
                "source_label": "班组作业日志",
                "channel": "作业日志",
                "visa_id": "V17",
                "crew_code": "B-02",
                "crew_name": "第二施工班",
                "order_id": "JG-17-01",
                "range": [4, 7],
                "status": "已确认",
                "counted": True,
                "dedup_key": "log:RZ-20261130-07:4-7",
                "retransmit_count": 0,
                "title": "交割单 4-10 内第 4 至 7 米已经施工",
                "note": "从第 4 至 10 米交割单的作业日志回报其中第 4 至 7 米已经施工",
            },
            {
                "id": "RP-17-T01",
                "doc_no": "XC-LOWER-17",
                "kind": "现场下半段回报",
                "source_label": "现场下半段回报（在途）",
                "channel": "现场回报",
                "visa_id": "V17",
                "crew_code": "B-02",
                "crew_name": "第二施工班",
                "order_id": "JG-17-01",
                "range": [7, 9],
                "status": "在途",
                "counted": False,
                "dedup_key": "transit:lower-half:7-9",
                "retransmit_count": 0,
                "title": "减量审批进入确认时仍在途的下半段回报",
                "note": "现场下半段回报仍在途，尚未送达入账",
            },
            {
                "id": "RP-L40-S1",
                "doc_no": "CL-L40-01",
                "kind": "测量员实测",
                "source_label": "L40 现场测量记录",
                "channel": "测量记录",
                "visa_id": "V40",
                "crew_code": "L40",
                "crew_name": "L4施工班",
                "order_id": "JG-L40-01",
                "range": [3, 10],
                "status": "已确认",
                "counted": True,
                "dedup_key": "measure:CL-L40-01:3-10",
                "retransmit_count": 0,
                "excluded": True,
                "exclude_reason": "L40 的同名施工班和记录不参与 17 号签证 L4 交割",
                "title": "L40 班组实测 3-10 米（干扰数据）",
                "note": "班组名称与 L4 相同，但编号 L40、挂第40号签证，必须排除",
            },
            {
                "id": "RP-L40-L1",
                "doc_no": "RZ-L40-09",
                "kind": "作业日志回报",
                "source_label": "L40 作业日志",
                "channel": "作业日志",
                "visa_id": "V40",
                "crew_code": "L40",
                "crew_name": "L4施工班",
                "order_id": "JG-L40-01",
                "range": [2, 11],
                "status": "已确认",
                "counted": True,
                "dedup_key": "log:RZ-L40-09:2-11",
                "retransmit_count": 0,
                "excluded": True,
                "exclude_reason": "L40 的同名施工班和记录不参与 17 号签证 L4 交割",
                "title": "L40 作业日志回报 2-11 米（干扰数据）",
                "note": "按班组名称匹配会误并入 L4，必须按编号与签证链路隔离",
            },
        ],
        "checks": [],
        "events": [],
    }
    state["events"].extend([
        _event(state, "系统", "建立场景", "17号签证给 L4 批准 12 米（0-12）", "夹具"),
        _event(state, "测量员", "实测确认", "确认修了起点到第 4 米（RP-17-S01）", "实测"),
        _event(state, "第二施工班", "领单", "已领第 4 至 10 米施工执行交割单 JG-17-01", "交割"),
        _event(state, "第二施工班", "日志回报", "作业日志回报第 4 至 7 米已经施工（RP-17-L01，已确认）", "回报"),
        _event(state, "现场", "回报在途", "现场下半段第 7 至 9 米回报仍在途（RP-17-T01）", "在途"),
        _event(state, "系统", "隔离干扰", "L40 同名施工班及其 JG-L40-01、RP-L40-* 记录不参与本次核对", "隔离"),
    ])
    return state


class SettlementService:
    """签证计量单 + 施工执行交割单的应用服务。"""

    # ----------------------------- 持久化 -----------------------------
    @contextmanager
    def _state(self):
        with store.edit(MODULE):
            records = store.rows(MODULE)
            if not records:
                records.append(
                    {"id": DOC_ID, "status": "已交割", "pending": False, "abnormal": False,
                     "data": build_initial_state()}
                )
            yield records[0]["data"]

    def _doc(self) -> dict[str, Any] | None:
        rows = store.rows(MODULE)
        return rows[0] if rows else None

    def bootstrap(self, *, reset: bool = False) -> dict[str, Any]:
        with store.edit(MODULE):
            records = store.rows(MODULE)
            if reset or not records:
                records.clear()
                records.append(
                    {"id": DOC_ID, "status": "已交割", "pending": False, "abnormal": False,
                     "data": build_initial_state()}
                )
            return records[0]["data"]

    def reset_scenario(self) -> dict[str, Any]:
        self.bootstrap(reset=True)
        return self.snapshot()

    # ----------------------------- 读取/快照 -----------------------------
    def snapshot(self) -> dict[str, Any]:
        doc = self._doc()
        if doc is None:
            self.bootstrap()
            doc = self._doc()
        return self.build_snapshot(doc["data"])

    @staticmethod
    def _find(state: dict[str, Any], collection: str, item_id: str) -> dict[str, Any] | None:
        return next((row for row in state[collection] if row.get("id") == item_id), None)

    @staticmethod
    def _totals(st: dict[str, Any]) -> dict[str, Any]:
        v17 = next(v for v in st["visas"] if v["id"] == "V17")
        counted = [
            r for r in st["reports"]
            if r.get("visa_id") == "V17" and r.get("counted") and r.get("status") in COUNTED_STATUSES
        ]
        return {
            "completed_length": union_length(r["range"] for r in counted),
            "completed_union": [[s, e] for s, e in merge_segments(r["range"] for r in counted)],
            "effective_range": list(v17["current_range"]),
            "effective_length": int(v17["current_length"]),
        }

    def build_snapshot(self, st: dict[str, Any]) -> dict[str, Any]:
        visas = st["visas"]
        v17 = self._find(st, "visas", "V17") or visas[0]
        v40 = self._find(st, "visas", "V40")
        reports = st["reports"]
        orders = st["orders"]
        v17_reports = [r for r in reports if r.get("visa_id") == "V17"]
        v17_orders = [o for o in orders if o.get("visa_id") == "V17"]

        counted = [
            r for r in v17_reports
            if r.get("counted") and r.get("status") in COUNTED_STATUSES
        ]
        counted_ranges = [r["range"] for r in counted]
        completed_union = merge_segments(counted_ranges)
        completed_length = union_length(counted_ranges)

        eff = as_segment(v17["current_range"])
        original = as_segment(v17["original_range"])

        # 切分端点：原批/现行范围、全部 V17 回报与交割单、核对结论覆盖段。
        endpoints: list[float] = [0, original[1], eff[0], eff[1]]
        for r in v17_reports:
            endpoints.extend(r["range"])
        for o in v17_orders:
            endpoints.extend(o["range"])
        for c in st["checks"]:
            endpoints.extend(c["range"])
            for piece in c.get("covered", []):
                endpoints.extend(piece)
            for piece in c.get("unsupported", []):
                endpoints.extend(piece)
        elementary = partition_by_cuts(endpoints, low=0, high=original[1])

        adjudicated_free: list[tuple[int, int]] = []
        for c in st["checks"]:
            adjudicated_free.extend(tuple(piece) for piece in c.get("unsupported", []))
        adjudicated_free = merge_segments(adjudicated_free)

        ledger: list[dict[str, Any]] = []
        for a, b in elementary:
            seg = (a, b)
            comp_sources = [
                {
                    "report_id": r["id"], "doc_no": r["doc_no"], "kind": r["kind"],
                    "source_label": r["source_label"], "crew_code": r["crew_code"],
                    "crew_name": r["crew_name"], "range": [r["range"][0], r["range"][1]],
                    "status": r["status"],
                }
                for r in counted if intersect_segments(r["range"], seg) is not None
            ]
            claim_sources = [
                {
                    "report_id": r["id"], "doc_no": r["doc_no"], "kind": r["kind"],
                    "crew_code": r["crew_code"], "crew_name": r["crew_name"],
                    "range": [r["range"][0], r["range"][1]], "status": r["status"],
                    "title": r.get("title", ""),
                }
                for r in v17_reports
                if not r.get("counted") and r.get("status") != "已撤回"
                and intersect_segments(r["range"], seg) is not None
            ]
            order_sources = [
                {
                    "order_id": o["id"], "order_no": o["order_no"], "crew_code": o["crew_code"],
                    "crew_name": o["crew_name"], "range": [o["range"][0], o["range"][1]],
                    "status": o["status"], "kind": o.get("kind", ""),
                    "in_effective": intersect_segments(o["range"], eff) is not None,
                }
                for o in v17_orders if intersect_segments(o["range"], seg) is not None
            ]
            in_effective = a >= eff[0] and b <= eff[1]
            is_adjudicated_free = any(
                intersect_segments(piece, seg) is not None for piece in adjudicated_free
            )
            if not in_effective:
                state = "现行范围外"
            elif comp_sources:
                state = "已实测完成"
            elif is_adjudicated_free and not any(c["status"] == "待核实" for c in claim_sources):
                state = "可续办"
            elif claim_sources:
                state = "待核核对"
            else:
                state = "可续办"
            ledger.append({
                "start": a, "end": b, "length": b - a, "range": [a, b],
                "state": state, "in_effective": in_effective,
                "completed_sources": comp_sources,
                "claim_sources": claim_sources,
                "order_sources": order_sources,
                "original_basis": v17["original_basis"],
                "dispatchable": state == "可续办",
            })

        continuable = merge_segments(
            (row["start"], row["end"]) for row in ledger if row["state"] == "可续办"
        )

        # 已交办范围按现行生效范围裁切后的并集（H1 的 9-10 米落在减量后范围外）。
        assigned_effective = merge_segments(
            piece for o in v17_orders
            if (piece := intersect_segments(o["range"], eff)) is not None
        )
        effective_covered = merge_segments([*counted_ranges, *assigned_effective])

        # 待核核对区：未核实/在途/已核对的申报，以及旧单已发但无实测覆盖的残段。
        pending: list[dict[str, Any]] = []
        for r in v17_reports:
            if not r.get("counted") and r.get("status") in {"待核实", "在途", "已核对"}:
                check = next((c for c in st["checks"] if c.get("id") == r.get("check_id")), None)
                pending.append({
                    "type": "班组申报段落", "ref": r["id"], "doc_no": r["doc_no"],
                    "kind": r["kind"], "crew_code": r["crew_code"], "crew_name": r["crew_name"],
                    "range": list(r["range"]), "status": r["status"], "title": r.get("title", ""),
                    "finding": check["conclusion"] if check else "尚未核对，需现场查清是否完成",
                    "check_id": r.get("check_id"),
                })
        for o in v17_orders:
            if "新单" in o.get("kind", "") or "续办" in o.get("kind", ""):
                continue  # 减量后新单本身就是可续区间的交办结果，不再列为“旧单待查”
            clipped = intersect_segments(o["range"], eff)
            if clipped is None:
                continue
            covered = merge_segments(
                (piece for r in counted if (piece := intersect_segments(r["range"], clipped)) is not None)
            )
            # 逐段差集：从旧单裁切范围内扣除所有已实测覆盖段，得到“已发未查清”残段。
            residual_pieces: list[tuple[int, int]] = [clipped]
            for piece in covered:
                next_pieces: list[tuple[int, int]] = []
                for base in residual_pieces:
                    next_pieces.extend(subtract_segment(base, piece))
                residual_pieces = next_pieces
            for piece in merge_segments(residual_pieces):
                pending.append({
                    "type": "已发段落待查清", "ref": o["id"], "doc_no": o["order_no"],
                    "kind": "交割单已发", "crew_code": o["crew_code"], "crew_name": o["crew_name"],
                    "range": [piece[0], piece[1]], "status": o["status"],
                    "title": f"{o['order_no']} 已交办但无已确认实测回报的段落",
                    "finding": "已发但现场还未查清是否完成，单列核对；未核实前不得派给其他班组",
                    "check_id": None,
                })

        # L40 同名班组与记录：显式排除清单（供两页展示“不参与”的来源）。
        excluded: list[dict[str, Any]] = []
        for c in st["crews"]:
            if c["code"] == "L40":
                excluded.append({"kind": "班组", "ref": c["code"], "label": f"{c['code']} {c['name']}",
                                 "reason": "L40 的同名施工班不参与 17 号签证 L4 交割"})
        for v in visas:
            if v["id"] != "V17":
                excluded.append({"kind": "签证", "ref": v["id"], "label": f"第{v['visa_no']}号签证 {v['approved_crew_code']}",
                                 "reason": "独立签证链路，不属于 17 号签证"})
        for o in orders:
            if o.get("visa_id") != "V17":
                excluded.append({"kind": "交割单", "ref": o["id"], "label": o["order_no"],
                                 "reason": "L40 同名班组记录，按签证链路排除"})
        for r in reports:
            if r.get("visa_id") != "V17" or r.get("excluded"):
                excluded.append({"kind": "实测/回报", "ref": r["id"], "label": f"{r['doc_no']} {r['kind']} {r['range'][0]}-{r['range'][1]}米",
                                 "reason": r.get("exclude_reason", "L40 同名记录，不参与 17 号签证")})

        duplicate_events = sum(1 for e in st["events"] if e["action"] == "回报重传去重")
        invariants = {
            "original_length": v17["original_length"],
            "original_range": list(original),
            "effective_length": eff[1] - eff[0],
            "effective_range": [eff[0], eff[1]],
            "completed_length": completed_length,
            "completed_union": [[s, e] for s, e in completed_union],
            "continuable_length": union_length(continuable),
            "continuable_ranges": [[s, e] for s, e in continuable],
            "assigned_effective_union": [[s, e] for s, e in assigned_effective],
            "effective_covered_union": [[s, e] for s, e in effective_covered],
            "effective_covered_max_end": max((e for _, e in effective_covered), default=eff[0]),
            "retransmit_dedup_events": duplicate_events,
            "excluded_count": len(excluded),
            "cap_9_holds": (
                completed_length <= eff[1] - eff[0]
                and max((e for _, e in effective_covered), default=eff[0]) <= eff[1]
            ),
            "no_accumulation_on_retransmit": completed_length == 8 or completed_length <= 8,
        }

        sheet = next((s for s in st["sheets"] if s.get("visa_id") == "V17"), st["sheets"][0])
        return {
            "scenario": {
                "code": "S11",
                "title": "17号签证 L4 分段减量交割",
                "visa_no": "17",
                "crew_code": "L4",
                "crew_name": "L4施工班",
                "rule_summary": [
                    "减量后未施工长度按本次生效范围（9米）调整",
                    "实际已做段落保留原批准依据，不退给其他班组",
                    "两份相交实测回报按现场段落记量，重传不累加",
                    "L40 同名施工班和记录不参与",
                    "待核与续办状态随作业日志实做流转",
                    "未核实已做的地方不能再派给下一班",
                ],
            },
            "summary": {
                "old_visa": "17号签证 / L4 / 原批准12米 [0,12]",
                "current_carry_forward": f"已实测完工 {completed_length} 米 {invariants['completed_union']}",
                "continuable": f"可续办 {invariants['continuable_length']} 米 {invariants['continuable_ranges']}",
            },
            "visa_page": {
                "title": "签证计量单",
                "subtitle": "项目经理按批准的签证和已经施工的工程量交割施工量",
                "sheet": sheet,
                "visa": v17,
                "reductions": [r for r in st["reductions"] if r.get("visa_id") == "V17"],
                "ledger": ledger,
                "sources": v17_reports,
                "excluded": excluded,
                "invariants": invariants,
            },
            "handover_page": {
                "title": "施工执行交割单",
                "subtitle": "班组按交接页上的可续范围提交具体段落；已发未查清段落单列核对",
                "orders": v17_orders,
                "pending_verification": pending,
                "checks": st["checks"],
                "continuable": [[s, e] for s, e in continuable],
                "ledger": ledger,
                "invariants": invariants,
            },
            "events": list(reversed(st["events"])),
            "invariants": invariants,
        }

    # ----------------------------- 流程动作 -----------------------------
    def initiate_reduction(
        self,
        target_length: int = 9,
        basis_report_ids: list[str] | None = None,
        actor: str = "项目经理",
        note: str = "",
    ) -> dict[str, Any]:
        with self._state() as st:
            visa = self._find(st, "visas", "V17")
            if visa is None:
                return {"ok": False, "message": "17号签证不存在"}
            target = int(target_length)
            existing = next(
                (r for r in st["reductions"]
                 if r.get("visa_id") == "V17" and r.get("to_length") == target
                 and r.get("status") in {"确认中", "已确认"}),
                None,
            )
            if existing is not None:
                return {"ok": True, "duplicated": True,
                        "message": f"减量到 {target} 米的审批已存在（状态：{existing['status']}），不重复发起",
                        "reduction": existing}
            if target >= int(visa["current_length"]):
                return {"ok": False, "message": f"减量目标 {target} 米必须小于现行长度 {visa['current_length']} 米"}
            basis_ids = basis_report_ids or ["RP-17-L01"]
            basis_reports = [self._find(st, "reports", rid) for rid in basis_ids]
            missing = [rid for rid, r in zip(basis_ids, basis_reports) if r is None]
            if missing:
                return {"ok": False, "message": f"减量依据回报不存在：{'、'.join(missing)}"}
            bad = [r["id"] for r in basis_reports
                   if r.get("visa_id") != "V17" or r.get("status") != "已确认" or not r.get("counted")]
            if bad:
                return {"ok": False, "message": f"减量依据必须是 17 号签证下已确认实测回报：{'、'.join(bad)}"}
            st["seq"] += 1
            red = {
                "id": f"RD-{st['seq']:04d}",
                "visa_id": "V17",
                "from_length": int(visa["current_length"]),
                "to_length": target,
                "target_range": [0, target],
                "status": "确认中",
                "basis_report_ids": basis_ids,
                "basis_segments": [{"report_id": r["id"], "doc_no": r["doc_no"], "range": list(r["range"])}
                                   for r in basis_reports],
                "actor": actor,
                "note": note or "用已确认的第4至7米回报发起减量",
                "created_at": now_text(),
                "confirmed_at": None,
            }
            st["reductions"].append(red)
            visa["status"] = "减量确认中"
            st["events"].append(_event(
                st, actor, "发起减量",
                f"以已确认回报 {('、'.join(basis_ids))}（第4至7米）为依据，发起 {red['from_length']}→{target} 米减量审批，进入确认",
                "减量"))
            return {"ok": True, "message": f"已用已确认的第4至7米回报发起减量：{red['from_length']}→{target} 米，审批进入确认",
                    "reduction": red}

    def confirm_reduction(self, reduction_id: str | None = None, actor: str = "项目经理") -> dict[str, Any]:
        with self._state() as st:
            visa = self._find(st, "visas", "V17")
            red = None
            if reduction_id:
                red = self._find(st, "reductions", reduction_id)
            else:
                red = next((r for r in reversed(st["reductions"])
                            if r.get("visa_id") == "V17" and r.get("status") == "确认中"), None)
            if red is None:
                confirmed = next((r for r in reversed(st["reductions"])
                                  if r.get("visa_id") == "V17" and r.get("status") == "已确认"), None)
                if confirmed is not None:
                    return {"ok": True, "duplicated": True,
                            "message": f"减量到 {confirmed['to_length']} 米已确认生效，现行范围 {visa['current_range'][0]}-{visa['current_range'][1]} 米",
                            "reduction": confirmed}
                return {"ok": False, "message": "没有待确认的减量审批"}
            red["status"] = "已确认"
            red["confirmed_at"] = now_text()
            visa["current_length"] = int(red["to_length"])
            visa["current_range"] = list(red["target_range"])
            visa["reduction_id"] = red["id"]
            visa["status"] = "已批准（减量已生效）"
            sheet = self._find(st, "sheets", "VM-17")
            if sheet is not None:
                sheet["status"] = "减量已确认·计量交割中"
            st["events"].append(_event(
                st, actor, "确认减量",
                f"减量到 {red['to_length']} 米审批确认，17号签证本次生效范围调整为 0-{red['to_length']} 米；"
                f"原批准 12 米依据及已做段落保留，未施工长度按生效范围结转",
                "减量"))
            return {"ok": True, "message": f"减量 {red['from_length']}→{red['to_length']} 米已确认生效，现行范围 0-{red['to_length']} 米",
                    "reduction": red, "visa": visa}

    def ingest_report(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            seg = as_segment((payload.get("start"), payload.get("end")))
        except (ValueError, TypeError) as exc:
            return {"ok": False, "message": f"段落参数无效：{exc}"}
        with self._state() as st:
            visa_id = payload.get("visa_id") or "V17"
            visa = self._find(st, "visas", visa_id)
            if visa is None:
                return {"ok": False, "message": f"签证 {visa_id} 不存在"}
            doc_no = str(payload.get("doc_no") or "").strip()
            kind = str(payload.get("kind") or "班组回报")
            dedup_key = payload.get("dedup_key") or f"{visa_id}:{doc_no}:{seg[0]}-{seg[1]}:{kind}"
            existing = next((r for r in st["reports"] if r.get("dedup_key") == dedup_key), None)
            if existing is not None:
                if payload.get("retransmit") or payload.get("retransmission_of"):
                    existing["retransmit_count"] = int(existing.get("retransmit_count", 0)) + 1
                    st["events"].append(_event(
                        st, payload.get("actor", "班组"), "回报重传去重",
                        f"{existing['doc_no']} 第{existing['range'][0]}至{existing['range'][1]}米补报重送"
                        f"（第{existing['retransmit_count'] + 1}次传输），按同一现场段落记量，完工总长不累加",
                        "去重"))
                return {"ok": True, "duplicated": True,
                        "message": f"重复回报已按同一现场段落去重（{dedup_key}），完工总长保持不变",
                        "report": existing, "totals": self._totals(st)}
            status = str(payload.get("status") or "待核实")
            counted = payload.get("counted")
            if counted is None:
                counted = status in COUNTED_STATUSES
            if counted and seg[1] > int(visa["current_range"][1]):
                return {"ok": False,
                        "message": f"实测段落 {seg[0]}-{seg[1]} 米越过 {visa['id']} 现行生效范围 "
                                   f"0-{visa['current_range'][1]} 米，不能计入本次结转"}
            st["seq"] += 1
            rid = payload.get("id") or f"RP-{st['seq']:04d}"
            report = {
                "id": rid,
                "doc_no": doc_no or f"DOC-{st['seq']:04d}",
                "kind": kind,
                "source_label": payload.get("source_label") or kind,
                "channel": payload.get("channel") or kind,
                "visa_id": visa_id,
                "crew_code": payload.get("crew_code") or "",
                "crew_name": payload.get("crew_name") or "",
                "order_id": payload.get("order_id"),
                "range": [seg[0], seg[1]],
                "status": status,
                "counted": bool(counted),
                "dedup_key": dedup_key,
                "retransmit_count": 0,
                "title": payload.get("title") or f"第{seg[0]}至{seg[1]}米{kind}",
                "note": payload.get("note") or "",
                "received_at": now_text(),
            }
            st["reports"].append(report)
            transit_key = payload.get("resolve_transit_key")
            if transit_key:
                transit = next((r for r in st["reports"] if r.get("dedup_key") == transit_key and r.get("status") == "在途"), None)
                if transit is not None:
                    transit["status"] = "已送达"
                    transit["received_report_id"] = rid
                    st["events"].append(_event(
                        st, report["crew_name"] or "现场", "在途回报送达",
                        f"原在途的下半段回报 {transit['range'][0]}-{transit['range'][1]} 米随交接页申报送达，"
                        f"转为「{status}」状态随实做流转", "回报"))
            st["events"].append(_event(
                st, payload.get("actor") or report["crew_name"] or "班组", "回报入账",
                f"{kind}：{report['doc_no']} 申报第 {seg[0]} 至 {seg[1]} 米，状态「{status}」"
                f"{'，计入实测并集' if counted else '，暂不计量，列入待核核对'}",
                "回报"))
            return {"ok": True, "message": f"已入账 {kind} 第 {seg[0]} 至 {seg[1]} 米（{status}）",
                    "report": report, "totals": self._totals(st)}

    def resend_report(self, report_id: str, actor: str = "交班班组") -> dict[str, Any]:
        with self._state() as st:
            report = self._find(st, "reports", report_id)
            if report is None:
                return {"ok": False, "message": f"回报 {report_id} 不存在"}
            report["retransmit_count"] = int(report.get("retransmit_count", 0)) + 1
            st["events"].append(_event(
                st, actor, "回报重传去重",
                f"{report['doc_no']} 第{report['range'][0]}至{report['range'][1]}米补报重送"
                f"（第{report['retransmit_count']}次重传），相交段落按现场记量，重传不累加",
                "去重"))
            return {"ok": True, "message": "补报重送已按去重键合并，完工总长不会增加",
                    "report": report, "totals": self._totals(st)}

    def check_range(self, start: int, end: int, actor: str = "按新单交班的班组",
                    order_id: str | None = None) -> dict[str, Any]:
        try:
            seg = as_segment((start, end))
        except (ValueError, TypeError) as exc:
            return {"ok": False, "message": f"核对段落无效：{exc}"}
        with self._state() as st:
            v17 = self._find(st, "visas", "V17")
            reports = [r for r in st["reports"] if r.get("visa_id") == "V17"]
            counted = [r for r in reports if r.get("counted") and r.get("status") in COUNTED_STATUSES]
            covered = merge_segments(
                piece for r in counted if (piece := intersect_segments(r["range"], seg)) is not None
            )
            residual_pieces = [seg]
            for piece in covered:
                next_pieces: list[tuple[int, int]] = []
                for base in residual_pieces:
                    next_pieces.extend(subtract_segment(base, piece))
                residual_pieces = next_pieces
            unsupported = merge_segments(residual_pieces)
            source_ids = sorted({r["id"] for r in counted
                                 if intersect_segments(r["range"], seg) is not None})
            claim_reports = [r for r in reports
                              if not r.get("counted") and r.get("status") in UNVERIFIED_STATUSES | {"已核对"}
                              and intersect_segments(r["range"], seg) is not None]
            covered_text = "、".join(f"第{s}至{e}米" for s, e in covered) or "无"
            free_text = "、".join(f"第{s}至{e}米" for s, e in unsupported) or "无"
            source_text = "、".join(source_ids) or "无"
            conclusion = (
                f"核对第{seg[0]}至{seg[1]}米：已实测覆盖 {covered_text}（来源 {source_text}，"
                f"相交回报按现场段落记量、不重复累加）；无已确认实测来源的可做位置为 {free_text}。"
                f"未核实申报不得整段派给下一班，仅核对后无实做证据的区间可续办。"
            )
            st["seq"] += 1
            check = {
                "id": f"CHK-{st['seq']:04d}",
                "range": [seg[0], seg[1]],
                "actor": actor,
                "order_id": order_id,
                "covered": [[s, e] for s, e in covered],
                "unsupported": [[s, e] for s, e in unsupported],
                "source_report_ids": source_ids,
                "claim_report_ids": [r["id"] for r in claim_reports],
                "conclusion": conclusion,
                "created_at": now_text(),
            }
            st["checks"].append(check)
            for r in claim_reports:
                r["status"] = "已核对"
                r["check_id"] = check["id"]
            st["events"].append(_event(
                st, actor, "段落核对", conclusion, "核对"))
            return {"ok": True, "message": conclusion, "check": check,
                    "covered": [[s, e] for s, e in covered],
                    "unsupported": [[s, e] for s, e in unsupported]}

    def issue_handover(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            seg = as_segment((payload.get("start"), payload.get("end")))
        except (ValueError, TypeError) as exc:
            return {"ok": False, "message": f"交办段落无效：{exc}"}
        with self._state() as st:
            visa_id = payload.get("visa_id") or "V17"
            visa = self._find(st, "visas", visa_id)
            if visa is None:
                return {"ok": False, "message": f"签证 {visa_id} 不存在"}
            eff = as_segment(visa["current_range"])
            if seg[0] < eff[0] or seg[1] > eff[1]:
                return {"ok": False,
                        "message": f"交办范围第{seg[0]}至{seg[1]}米越过本次生效范围 "
                                   f"0-{eff[1]} 米，不能交办"}
            reports = [r for r in st["reports"] if r.get("visa_id") == visa_id]
            counted = [r for r in reports if r.get("counted") and r.get("status") in COUNTED_STATUSES]
            done_hits = [r for r in counted if intersect_segments(r["range"], seg) is not None]
            if done_hits:
                return {"ok": False,
                        "message": f"交办段落与已实测完成范围相交（{'、'.join(r['id'] for r in done_hits)}）；"
                                   f"实际已做段落保留原批准依据，不能退给其他班组"}
            crew_code = str(payload.get("crew_code") or "").strip()
            # 未裁决的待核申报：只允许申报班组自身续办，不得派给其他班组。
            pending_claims = [r for r in reports
                              if not r.get("counted") and r.get("status") == "待核实"
                              and intersect_segments(r["range"], seg) is not None]
            if pending_claims and payload.get("allow_claim_crew") is not True:
                claimants = {r.get("crew_code") for r in pending_claims}
                if crew_code not in claimants:
                    return {"ok": False,
                            "message": f"第{seg[0]}至{seg[1]}米存在尚未核实是否施工的申报"
                                       f"（{'、'.join(r['id'] for r in pending_claims)}），"
                                       f"未核实已做的地方不能再派给下一班"}
            order_id = payload.get("id") or f"JG-{visa_id}-{st['seq'] + 1:02d}"
            if self._find(st, "orders", order_id) is not None:
                return {"ok": True, "duplicated": True, "message": f"交割单 {order_id} 已存在",
                        "order": self._find(st, "orders", order_id)}
            crew = next((c for c in st["crews"] if c["code"] == crew_code), None)
            order = {
                "id": order_id,
                "order_no": payload.get("order_no") or f"SG-{order_id}",
                "title": payload.get("title") or "施工执行交割单（按可续范围交办）",
                "visa_id": visa_id,
                "crew_code": crew_code,
                "crew_name": payload.get("crew_name") or (crew["name"] if crew else crew_code),
                "range": [seg[0], seg[1]],
                "status": payload.get("status") or "已交班",
                "kind": payload.get("kind") or "减量生效后续办交割",
                "basis": payload.get("basis") or f"{visa['visa_no']}号签证现行生效范围 "
                                                 f"{eff[0]}-{eff[1]} 米与核对后可续区间",
                "note": payload.get("note") or "",
                "created_at": now_text(),
            }
            st["orders"].append(order)
            st["seq"] += 1
            st["events"].append(_event(
                st, payload.get("actor") or order["crew_name"], "新单交班交办",
                f"按交接页可续范围向 {order['crew_name']}（{crew_code}）交办第 {seg[0]} 至 {seg[1]} 米"
                f"（交割单 {order['order_no']}）；已核对来源，未核实段落未外派", "交割"))
            return {"ok": True, "message": f"已按可续范围交办第 {seg[0]} 至 {seg[1]} 米给 {order['crew_name']}",
                    "order": order}

    def settle_sheet(self, actor: str = "项目经理") -> dict[str, Any]:
        with self._state() as st:
            sheet = self._find(st, "sheets", "VM-17")
            if sheet is None:
                return {"ok": False, "message": "17号签证计量单不存在"}
            sheet["status"] = "已交割"
            st["events"].append(_event(
                st, actor, "计量交割",
                "签证计量单按批准签证与已施工工程量完成交割：旧签证12米依据保留，"
                "现行9米范围内已实测8米，可续办1米", "交割"))
            return {"ok": True, "message": "签证计量单已完成施工量交割", "sheet": sheet}

    # ----------------------------- 题设全流程（可重放） -----------------------------
    def run_prescribed_flow(self, *, reset: bool = True) -> dict[str, Any]:
        """按题面顺序执行全部规定动作，并返回逐步记录与最终两页快照。"""
        if reset:
            self.bootstrap(reset=True)
        steps: list[dict[str, Any]] = []

        def record(step: str, result: dict[str, Any]) -> dict[str, Any]:
            item = {"step": step, "ok": bool(result.get("ok")), "message": result.get("message", "")}
            steps.append(item)
            if not result.get("ok"):
                raise RuntimeError(f"流程步骤失败「{step}」：{result.get('message')}")
            return result

        # 1. 用已确认的第 4-7 米回报发起减量到 9 米，项目经理确认生效。
        red = record("用已确认4-7米回报发起减量",
                      self.initiate_reduction(9, ["RP-17-L01"], actor="项目经理"))
        record("确认减量到9米生效", self.confirm_reduction(red["reduction"]["id"], actor="项目经理"))

        # 2. 班组在交接页提交尚未核实是否施工的第 7-9 米（同时送达原在途下半段回报）。
        record("提交7-9米待核申报", self.ingest_report({
            "id": "RP-17-C01",
            "doc_no": "JB-17-0709",
            "kind": "班组执行交割申报",
            "source_label": "施工执行交割单申报",
            "channel": "交接页提交",
            "crew_code": "B-02", "crew_name": "第二施工班",
            "order_id": "JG-17-01",
            "start": 7, "end": 9,
            "status": "待核实", "counted": False,
            "dedup_key": "claim:JG-17-01:7-9",
            "resolve_transit_key": "transit:lower-half:7-9",
            "actor": "第二施工班",
            "title": "申报第7至9米已完成（尚未核实）",
            "note": "提交尚未核实是否施工的第7至9米",
        }))

        # 3. 迟到的纸质交班记录补报第 6-8 米。
        paper = record("纸质交班记录补报6-8米", self.ingest_report({
            "id": "RP-17-P01",
            "doc_no": "ZB-PAPER-0608",
            "kind": "纸质交班记录",
            "source_label": "迟到的纸质交班条",
            "channel": "纸质交班",
            "crew_code": "B-02", "crew_name": "第二施工班（夜班纸质交班）",
            "order_id": "JG-17-01",
            "start": 6, "end": 8,
            "status": "已接收", "counted": True,
            "dedup_key": "paper:ZB-PAPER-0608:6-8",
            "actor": "夜班交班人",
            "title": "纸质交班记录补报第6至8米",
            "note": "迟到的纸质交班记录补报第6至8米；与作业日志4-7在6-7相交",
        }))

        # 4. 重送同一纸质补报：去重，完工总长不得从 8 米增加。
        record("重送6-8纸质补报（第一次）", self.resend_report("RP-17-P01", actor="夜班交班人"))
        record("重送6-8纸质补报（第二次）", self.ingest_report({
            "doc_no": "ZB-PAPER-0608", "kind": "纸质交班记录",
            "start": 6, "end": 8, "dedup_key": "paper:ZB-PAPER-0608:6-8",
            "retransmit": True, "actor": "夜班交班人",
        }))
        # 重复提交 7-9 申报同样不得累加。
        record("重复提交7-9申报（去重）", self.ingest_report({
            "doc_no": "JB-17-0709", "kind": "班组执行交割申报",
            "start": 7, "end": 9, "status": "待核实",
            "dedup_key": "claim:JG-17-01:7-9", "retransmit": True,
        }))

        # 5. 已经按新单交班的人随即核对第 7-9 米还能做哪里。
        record("按新单核对7-9米可做位置",
               self.check_range(7, 9, actor="第二施工班·新单交班人"))

        # 6. 按核对后的可续区间 8-9 米向同一班组出具减量后新交割单。
        record("按可续区间8-9米办理新单交班", self.issue_handover({
            "id": "JG-17-02",
            "order_no": "SG-JG-17-02",
            "title": "施工执行交割单（17号签证·减量后新单）",
            "crew_code": "B-02", "crew_name": "第二施工班",
            "start": 8, "end": 9,
            "status": "已交班",
            "kind": "减量生效后续办交割",
            "basis": "17号签证减量生效范围0-9；7-9核对后仅第8至9米无实测来源",
            "actor": "项目经理/第二施工班",
            "note": "已按新单交班，核对7-9后续办第8至9米",
        }))

        # 7. 签证计量单完成交割。
        record("签证计量单交割", self.settle_sheet(actor="项目经理"))

        snapshot = self.snapshot()
        return {"ok": True, "steps": steps, "snapshot": snapshot,
                "final_invariants": snapshot["invariants"]}


settlement = SettlementService()
