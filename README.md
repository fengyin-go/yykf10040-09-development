# 施工作业日志台

施工员、监理和项目经理协同填报每日作业日志、核对工序验收、追踪材料进场与设备调度。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 作业日志 | `daily_log` | 日志 | 施工日期、施工部位、作业内容 |
| 材料进场 | `material_in` | 材料进场 | 材料名称、规格型号、进场数量 |
| 设备调度 | `equipment` | 设备 | 设备名称、设备型号、调度时间 |
| 工序验收 | `inspection` | 工序验收 | 工序名称、验收日期、验收结果 |
| 安全检查 | `safety` | 安全检查 | 检查日期、检查部位、隐患描述 |
| 班组登记 | `worker` | 班组 | 班组名称、值班日期、出勤人数 |
| 砼浇筑记录 | `concrete` | 砼浇筑 | 浇筑部位、浇筑方量、配合比编号 |
| 钢筋验收 | `rebar` | 钢筋验收 | 验收部位、规格等级、绑扎间距 |
| 模板拆除 | `formwork` | 模板拆除 | 拆除部位、浇筑日期、养护天数 |
| 检测报告 | `test_report` | 检测报告 | 报告编号、检测项目、检测结果 |
| 变更签证 | `change_order` | 变更签证 | 变更内容、变更原因、工程量增减 |
| 气象观测 | `weather_log` | 气象观测 | 观测时间、温度读数、风速等级 |
| 余料退场 | `material_out` | 余料退场 | 材料名称、退场数量、退场原因 |
| 节点计划 | `milestone` | 节点计划 | 节点名称、计划日期、实际日期 |
| 现场影像 | `photo_log` | 现场影像 | 拍摄日期、拍摄部位、影像描述 |
| 分包管理 | `subcontractor` | 分包管理 | 分包单位、承包范围、进场日期 |
| 工器具领用 | `tooling` | 工器具 | 工具名称、规格型号、领用数量 |
| 止水节点 | `water_stop` | 止水节点 | 节点部位、止水材料、施工日期 |
| 整改记录 | `rectify` | 整改记录 | 整改事项、责任班组、整改期限 |
| 竣工移交 | `completion` | 竣工移交 | 移交项目、移交日期、接收单位 |

## S11 签证计量单 / 施工执行交割单（分段交割专项）

题设场景：**17 号签证给 L4 原批准 12 米（[0,12]）**；测量员确认实测起点到第 4 米 `[0,4]`；
另一班组（第二施工班 B-02）已领 `[4,10]` 施工执行交割单，并经作业日志确认 `[4,7]` 已施工；
减量到 **9 米**的审批按已确认的 `[4,7]` 回报发起并确认，现行生效范围调整为 `[0,9]`。
随后班组在交接页提交尚未核实的 `[7,9]` 申报，迟到的纸质交班记录补报 `[6,8]`
（与 `[4,7]` 相交于 `[6,7]`），重送补报按去重键合并。核对 `[7,9]` 后：
`[7,8]` 有纸质来源覆盖、`[8,9]` 为唯一可续办区间，由同一班组按新单 `SG-JG-17-02` 续办。
**最终不变量：完工并集 `[0,8]` 共 8 米（重传不累加）；可续办 `[8,9]` 1 米；
已完成/已交办有效范围最大终点 9 米；L40 的同名班组及其记录挂第 40 号签证链路，全程排除。**

两张专用页面（侧边导航进入）：

| 页面 | 路由 | 职责 |
| --- | --- | --- |
| 签证计量单 | `/visa-measure` | 旧签证 12 米依据、减量 9 米审批、分段台账与每段原测来源、L40 排除清单、流转记录、PM 动作 |
| 施工执行交割单 | `/execution-handover` | 交割单清单（旧单 4-10 裁切到生效范围）、可续办区间、待核核对区、7-9 核对结论、班组自定义段落提交 |

后端领域实现：

- `backend/app/services/segments.py`：半开区间并集/交集/差集/切分（相交段落按现场记量）。
- `backend/app/services/settlement.py`：场景夹具、减量发起/确认、回报入账与去重、段落核对、
  交办守卫（越界、与已实测相交、未核实申报外派均拒绝）、两页快照与一键流程。
- `backend/app/routers/settlement.py`：`/api/settlement/*` 专用接口（注册顺序先于通用 `/api/{module}`）。
- `backend/app/services/visa_measure.py`、`execution_handover.py`：把同一领域投影到通用资源契约
  `/api/visa_measure`、`/api/execution_handover`（含动作分派）。
- 数据保存在 `backend/runtime/workbench.sqlite3` 的 `visa_settlement` 聚合文档中；
  新模块键 `visa_measure`、`execution_handover` 已加入 `app/seed.py`。

一键执行题设全流程并自检（重置→按序动作→断言全部硬约束→打印两页核对）：

```bash
cd backend
.venv/bin/python scripts/s11_scenario.py        # 退出码 0 表示全部不变量通过
.venv/bin/python -m pytest tests/test_settlement_s11.py -q   # 若环境装有 pytest
```

HTTP 核验示例：

```bash
curl http://127.0.0.1:8000/api/settlement/snapshot
curl -X POST http://127.0.0.1:8000/api/settlement/run-flow   # 重置并重放规定动作
```

前端类型检查与构建：`cd frontend && npm run build`。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
