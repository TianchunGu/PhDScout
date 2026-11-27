---
type: system-spec
version: 1.0
updated: 2026-11-27
tags:
  - phdscout/system
  - phdscout/decision-support
---

# Discovery & Matching Optimization（DM Track）摘要

DM Track 为 PhDScout 提供只读、离线、确定性的辅助决策工具（不创造第二套 truth，不生成概率或新排名模型）：

- **DM-1 决策支持报表**（`tools/validate/investigation_queue.py`、`match_quality_report.py`、`deep_dive_health_report.py`）：按既有 canonical 字段展示 P0/P1 backlog、Trigger Watch、Selective P2 Expansion Pool 与核验健康度；`P2_NO_AUTO_PROMOTION` 恒为真。
- **DM-2 候选发现检索**（`tools/discovery/`）：基于 OpenAlex 快照的离线/有界线索整理，严格区分候选线索与正式建档。
- **DM-3/DM-4 初筛账本与批次规划**（`tools/validate/screening_report.py`、`screening_batch_plan.py`）：仅在 `regional-scan` 中记录 append-only 初筛决策事件。
- **DM-5 能力桥接**（`tools/validate/capability_bridge_report.py`）：显式记录申请人 `capability_inventory` 与导师要求之间的映射与缺口，不做黑盒自动打分。
