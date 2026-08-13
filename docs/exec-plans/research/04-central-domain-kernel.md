---
name: ms04-central-domain-kernel-research
description: MS-04 Domain / Policy Kernel 所需事实
type: research
status: resolved
updated_at: 2026-08-13
---

# MS-04 Research：Domain / Policy Kernel

## 已核验事实

- F0 已有 `DomainCommandService`、`ResolutionPolicy` dry-run 与 audit envelope。
- dry-run 默认开启且不阻断现网写入（FND-02）。
- `AgentDeps.resolve_case` 已检查 `DomainResult.ok`。
- HTTP review / human-review 曾忽略 `ok`，会在策略拒绝后仍写 timeline/correction。
- Policy 已能拒绝终态 Case 再 resolve、缺字段与缺 snapshot。

## 已接受方向

- 新增 `CENTRAL_DOMAIN_POLICY_ENFORCE`，默认 `false`。
- enforce 开启且 `decision.allow=false` 时返回 `ok=false` / `DOMAIN_POLICY_DENIED`，不调用 store 写路径。
- HTTP 调用方必须检查 `ok`，失败以 409 返回，不追加 review timeline。
- 不在本切片替换 Case 状态机或引入 Graph。
