"""S11 签证计量 / 施工执行交割领域的验收测试。

运行：cd backend && .venv/bin/pytest tests/test_settlement_s11.py -q
（验收环境若安装了 pytest 即可直接运行；核心自检另见 scripts/s11_scenario.py，
该脚本只用标准库 + app 代码，可直接用 .venv/bin/python 执行。）
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

_TMP_DB = Path(tempfile.mkdtemp(prefix="s11-test-")) / "test.sqlite3"
os.environ["WORKBENCH_DB"] = str(_TMP_DB)

from app.services.segments import merge_segments, union_length  # noqa: E402
from app.services.settlement import settlement  # noqa: E402


def test_segment_union_dedup_and_intersection() -> None:
    # 0-4 测量 + 4-7 日志 + 6-8 纸质：相交 [6,7] 只记一次，并集为 [0,8] 共 8 米。
    union = merge_segments([[0, 4], [4, 7], [6, 8]])
    assert union == [(0, 8)]
    assert union_length([[0, 4], [4, 7], [6, 8]]) == 8


def test_prescribed_flow_reaches_canonical_state() -> None:
    flow = settlement.run_prescribed_flow(reset=True)
    assert all(step["ok"] for step in flow["steps"])
    inv = flow["final_invariants"]
    assert inv["original_length"] == 12
    assert inv["original_range"] == [0, 12]          # 旧签证原批依据保留
    assert inv["effective_length"] == 9
    assert inv["effective_range"] == [0, 9]         # 减量到 9 生效
    assert inv["completed_length"] == 8
    assert inv["completed_union"] == [[0, 8]]        # 重传/相交不累加
    assert inv["continuable_length"] == 1
    assert inv["continuable_ranges"] == [[8, 9]]    # 最终可续办区间
    assert inv["effective_covered_max_end"] == 9
    assert inv["cap_9_holds"] is True
    assert inv["excluded_count"] == 5                # L40 同名班组及异链记录


def test_ledger_attributes_each_segment_source() -> None:
    snap = settlement.snapshot()
    ledger = {(row["start"], row["end"]): row for row in snap["visa_page"]["ledger"]}
    assert [s["report_id"] for s in ledger[(0, 4)]["completed_sources"]] == ["RP-17-S01"]
    assert {s["report_id"] for s in ledger[(6, 7)]["completed_sources"]} == {"RP-17-L01", "RP-17-P01"}
    assert [s["report_id"] for s in ledger[(7, 8)]["completed_sources"]] == ["RP-17-P01"]
    assert ledger[(8, 9)]["state"] == "可续办"
    assert ledger[(9, 10)]["state"] == "现行范围外"


def test_retransmit_does_not_increase_total() -> None:
    settlement.run_prescribed_flow(reset=True)
    before = settlement.snapshot()["invariants"]["completed_length"]
    result = settlement.ingest_report({
        "doc_no": "ZB-PAPER-0608", "kind": "纸质交班记录", "start": 6, "end": 8,
        "dedup_key": "paper:ZB-PAPER-0608:6-8", "retransmit": True,
    })
    after = settlement.snapshot()["invariants"]["completed_length"]
    assert result["duplicated"] is True
    assert before == after == 8


def test_unverified_segment_cannot_be_dispatched_to_other_crew() -> None:
    settlement.bootstrap(reset=True)
    settlement.ingest_report({
        "id": "RP-T-GUARD", "doc_no": "JB-T", "kind": "班组执行交割申报",
        "crew_code": "B-02", "crew_name": "第二施工班", "start": 8, "end": 9,
        "status": "待核实", "counted": False, "dedup_key": "guard:8-9",
    })
    denied = settlement.issue_handover({"start": 8, "end": 9, "crew_code": "C-03", "crew_name": "第三班组"})
    assert denied["ok"] is False
    assert "不能再派给下一班" in denied["message"]
    allowed = settlement.issue_handover({"id": "JG-T-SELF", "start": 8, "end": 9, "crew_code": "B-02"})
    assert allowed["ok"] is True


def test_scope_caps_and_done_segments_are_protected() -> None:
    settlement.run_prescribed_flow(reset=True)
    assert settlement.issue_handover({"start": 8, "end": 10, "crew_code": "B-02"})["ok"] is False
    assert settlement.issue_handover({"start": 9, "end": 10, "crew_code": "B-02"})["ok"] is False
    assert settlement.issue_handover({"start": 7, "end": 8, "crew_code": "B-02"})["ok"] is False
    # 规范终态下可续 [8,9] 已由 JG-17-02 交办给同班组，重复出具同号单幂等返回。
    again = settlement.issue_handover({
        "id": "JG-17-02", "start": 8, "end": 9, "crew_code": "B-02",
    })
    assert again["ok"] is True and again.get("duplicated") is True
