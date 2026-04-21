---
name: edge-central-agent-collaboration-design
description: edge-agent 与 central-agent 分层协作、案件 loop、补证协议与纠错沉淀
type: project
status: completed
completed_at: 2026-04-12
archived_at: 2026-04-13
---

# Edge-Central Agent Collaboration Design (已完成)

## 核心成果

- **双层 Agent Loop**: `edge-agent: sense -> assess -> cache -> act`, `central-agent: ingest -> triage -> investigation -> resolution`
- **Event Package 契约**: `EventPackageIn` 成为案件协作主契约
- **Retrieval Handle**: 四级证据回拉 (`summary_plus`, `evidence_plus`, `correlated_flows`, `raw_window`)
- **Central-to-Edge Actions**: `increase_observation`, `track_entity`

## 关键决策

1. 禁止原始 pcap/payload 上云
2. central 不重跑边缘检测主链
3. correction record 作为纠错事实库

## 代码落地

- `edge-agent/app/central_reporter.py`: 异步上报客户端
- `edge-agent/app/report_mapper.py`: 结构化事件包构建
- `edge-agent/app/evidence_cache.py`: TTL 证据缓存
- `central-agent/app/review_loop.py`: 案件四阶段审查
- `central-agent/app/edge_client.py`: central-to-edge 回拉

## 测试覆盖

- `central-agent/tests/test_contract_governance.py`: 端云契约校验

## 归档记录

Phase 1 于 2026-04-13 归档至 `docs/exec-plans/completed/2026-04-edge-central-collab-phase1.md`
