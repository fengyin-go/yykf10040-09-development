#!/usr/bin/env python3
"""S11 题设流程执行 + 不变量自检脚本（仅依赖标准库与本仓 app 代码）。

用法（在 backend 目录或任意目录均可）：
    .venv/bin/python scripts/s11_scenario.py

它会：
1. 重置结算聚合数据为 17 号签证题设初始夹具；
2. 按题面顺序执行：发起减量→确认 9 米→提交 7-9 待核→纸质补报 6-8→重送去重
   →核对 7-9→按 8-9 出新单→计量交割；
3. 断言所有题设硬约束（完工总长 8 米、可续 [8,9]、有效范围不越 9 米、
   相交回报不累加、L40 排除、未核实段落不得外派等）；
4. 打印“两张页面”核对结果。
退出码非 0 表示验收失败。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
os.environ.setdefault("WORKBENCH_DB", str(BACKEND_DIR / "runtime" / "workbench.sqlite3"))
sys.path.insert(0, str(BACKEND_DIR))

from app.services.settlement import settlement  # noqa: E402

FAILURES: list[str] = []


def check(name: str, actual, expected) -> None:
    ok = actual == expected
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: actual={actual!r} expected={expected!r}")
    if not ok:
        FAILURES.append(f"{name}: actual={actual!r} expected={expected!r}")


def check_true(name: str, value: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if value else 'FAIL'}] {name} {detail}")
    if not value:
        FAILURES.append(name)


def print_two_pages(snap: dict) -> None:
    inv = snap["invariants"]
    visa = snap["visa_page"]["visa"]
    print("\n================ 页面一：签证计量单 ================")
    print(f"签证：第{visa['visa_no']}号  批准对象：{visa['approved_crew_code']} "
          f"{visa['approved_crew_name']}")
    print(f"旧签证原批准：{inv['original_length']} 米 {inv['original_range']}（依据保留）")
    print(f"本次生效范围：{inv['effective_length']} 米 {inv['effective_range']}")
    print(f"已实测完工并集：{inv['completed_length']} 米 {inv['completed_union']}")
    print("分段来源台账：")
    for row in snap["visa_page"]["ledger"]:
        src = "；".join(f"{s['report_id']}({s['kind']} {s['range'][0]}-{s['range'][1]})"
                        for s in row["completed_sources"]) or "—"
        print(f"  {row['range'][0]:>2}-{row['range'][1]:<2} {row['state']:<6} 来源: {src}")
    print(f"排除的 L40/异链记录：{inv['excluded_count']} 条")
    print("\n================ 页面二：施工执行交割单 ================")
    for order in snap["handover_page"]["orders"]:
        print(f"交割单 {order['order_no']}：{order['crew_code']} {order['crew_name']} "
              f"范围 {order['range']} 状态 {order['status']}（{order.get('kind','')}）")
    print("待核核对区：")
    for item in snap["handover_page"]["pending_verification"]:
        print(f"  - [{item['type']}] {item['ref']} {item['range']} 状态={item['status']}")
        print(f"      结论：{item['finding']}")
    for chk in snap["handover_page"]["checks"]:
        print(f"核对单 {chk['id']}：{chk['conclusion']}")
    print(f"\n当前结转：完工 {inv['completed_length']} 米 {inv['completed_union']}")
    print(f"可续办区间：{inv['continuable_length']} 米 {inv['continuable_ranges']}")
    print(f"已完成/已交办有效并集：{inv['effective_covered_union']} "
          f"最大终点={inv['effective_covered_max_end']}（不得越过 9）")


def main() -> int:
    print("== 执行题设规定流程（重置 -> 全流程） ==")
    flow = settlement.run_prescribed_flow(reset=True)
    for step in flow["steps"]:
        print(f"  - {step['step']}: ok={step['ok']} | {step['message']}")
    snap = flow["snapshot"]
    inv = snap["invariants"]

    print("\n== 硬约束断言 ==")
    check("旧签证原批长度", inv["original_length"], 12)
    check("旧签证原批范围", inv["original_range"], [0, 12])
    check("现行生效长度（减量到9）", inv["effective_length"], 9)
    check("现行生效范围", inv["effective_range"], [0, 9])
    check("完工总长（并集去重后为8米）", inv["completed_length"], 8)
    check("完工并集段落", inv["completed_union"], [[0, 8]])
    check("可续办长度", inv["continuable_length"], 1)
    check("可续办区间", inv["continuable_ranges"], [[8, 9]])
    check("有效覆盖最大终点不越9", inv["effective_covered_max_end"], 9)
    check_true("cap_9_holds", inv["cap_9_holds"] is True)
    check("L40 等异链记录排除条数", inv["excluded_count"], 5)

    ledger = {(r["start"], r["end"]): r for r in snap["visa_page"]["ledger"]}
    check("6-7 米为两份相交回报共盖",
          sorted(s["report_id"] for s in ledger[(6, 7)]["completed_sources"]),
          ["RP-17-L01", "RP-17-P01"])
    check("7-8 米仅纸质补报覆盖",
          [s["report_id"] for s in ledger[(7, 8)]["completed_sources"]], ["RP-17-P01"])
    check("8-9 米核对后为可续办", ledger[(8, 9)]["state"], "可续办")
    check("9-10 米属减量后范围外", ledger[(9, 10)]["state"], "现行范围外")
    check("0-4 米来源为测量员实测",
          [s["report_id"] for s in ledger[(0, 4)]["completed_sources"]], ["RP-17-S01"])

    reductions = snap["visa_page"]["reductions"]
    check("减量审批状态", reductions[-1]["status"], "已确认")
    check("减量依据", reductions[-1]["basis_report_ids"], ["RP-17-L01"])
    orders = {o["id"]: o for o in snap["handover_page"]["orders"]}
    check("减量后新单为 8-9 米", orders["JG-17-02"]["range"], [8, 9])
    check("旧交割单 4-10 保留原依据", orders["JG-17-01"]["range"], [4, 10])
    paper = next(r for r in snap["visa_page"]["sources"] if r["id"] == "RP-17-P01")
    check("纸质补报重传次数被计数但不新增段落", paper["retransmit_count"], 2)

    print("\n== 守卫：违规交办必须被拒绝且不落库 ==")
    before_orders = len(settlement.snapshot()["handover_page"]["orders"])
    r1 = settlement.issue_handover({"start": 7, "end": 9, "crew_code": "C-03", "crew_name": "第三班组"})
    check_true("含已实测段落不得派给下一班", r1["ok"] is False and "已实测完成" in r1["message"], r1.get("message", ""))
    r2 = settlement.issue_handover({"start": 8, "end": 10, "crew_code": "B-02"})
    check_true("越过9米生效范围拒绝", r2["ok"] is False and "越过" in r2["message"], r2.get("message", ""))
    r3 = settlement.issue_handover({"start": 9, "end": 10, "crew_code": "B-02"})
    check_true("9-10 范围外拒绝", r3["ok"] is False, r3.get("message", ""))
    r4 = settlement.issue_handover({"start": 7, "end": 8, "crew_code": "B-02"})
    check_true("已完成段不得重复交办", r4["ok"] is False, r4.get("message", ""))
    after_orders = len(settlement.snapshot()["handover_page"]["orders"])
    check("拒绝的交办不落库", after_orders, before_orders)

    print("\n== 守卫：未核实申报只能由申报班组自身续办 ==")
    settlement.bootstrap(reset=True)
    settlement.ingest_report({
        "id": "RP-GUARD-C", "doc_no": "JB-GUARD", "kind": "班组执行交割申报",
        "crew_code": "B-02", "crew_name": "第二施工班", "start": 8, "end": 9,
        "status": "待核实", "counted": False, "dedup_key": "guard:claim:8-9",
    })
    g1 = settlement.issue_handover({"start": 8, "end": 9, "crew_code": "C-03", "crew_name": "第三班组"})
    check_true("未核实段落派给其他班组被拒", g1["ok"] is False and "不能再派给下一班" in g1["message"], g1.get("message", ""))
    g2 = settlement.issue_handover({"id": "JG-GUARD-SELF", "start": 8, "end": 9, "crew_code": "B-02", "crew_name": "第二施工班"})
    check_true("申报班组自身续办允许", g2["ok"] is True, g2.get("message", ""))

    print("\n== 恢复并重新执行 canonical 全流程，保证落库为最终状态 ==")
    final_flow = settlement.run_prescribed_flow(reset=True)
    final_inv = final_flow["snapshot"]["invariants"]
    check("重放后完工总长仍为8", final_inv["completed_length"], 8)
    check("重放后可续区间仍为[8,9]", final_inv["continuable_ranges"], [[8, 9]])
    check_true("重放后 cap_9_holds", final_inv["cap_9_holds"] is True)

    print_two_pages(final_flow["snapshot"])

    if FAILURES:
        print(f"\n❌ 验收失败 {len(FAILURES)} 项：")
        for item in FAILURES:
            print(f"  - {item}")
        return 1
    print("\n✅ S11 全部不变量断言通过：旧签证12米依据保留、减量生效9米、"
          "完工并集8米（重传不累加）、可续办[8,9]、L40 已排除、违规交办被拦截。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
