# 研究、实施与交接生命周期

流程只为降低风险和支持恢复，不是永久文档产线。

## 按风险选择工件

| 工作 | 最小工件 |
|---|---|
| 小 bug / 文案 / 局部修复 | 复现 + 修改 + 针对性验证 |
| 边界清晰的单服务功能 | 短 Spec 或 issue + 验收命令 |
| 跨服务 / 契约 / 迁移 | Master Roadmap + active Milestone + bounded Research + approved Spec + Validation |
| 难逆转决策 | 短 ADR / decision record |

## 活跃阶段

```text
roadmap -> research -> approved spec -> implementation -> validation
```

- Master Roadmap 维护全局关系，不复制实现过程。
- Research 只回答会改变当前决策的未知。
- Spec 只授权一个边界明确的实现切片。
- Validation 记录实际命令、revision、未运行项、证据等级和残余风险。
- 仓库最多一个 active Milestone；Lead 是状态和最终 Spec 的单写者。

## 开始与恢复

1. 读 AGENTS、Current Truth、Active Pointer 和相关 debt/roadmap；
2. 查看工作树、最近提交和当前验证基线；
3. 只推进一个可验证单元；
4. 更新当前行为、残余门和下一步；
5. 不从历史“完成文档”恢复当前事实。

## 退出阶段

Validation 通过不意味着文件要永久保留。Lead 必须：

1. 将实际行为写入 Current Truth；
2. 将未取得证据写入 debt；
3. 更新 Master Roadmap 的阶段边界和 Active Pointer；
4. 删除 Research、Spec、阶段 Validation 和重复 Roadmap。

Git history 保存过程。只有不可变 artifact 引用、独有审计要求或仍影响当前决策时，保留压缩后的 evidence file。

正文不要重复 status。Agent 需要知道的是当前行为、禁止项、剩余门和授权下一步，而不是“哪个 WP 已完成”。

## Validation 语义

- `static-inspection`：只读证据；
- `targeted`：指定命令在记录 revision 运行；
- `full`：规范入口完整通过。

测试文件存在、checkbox 或历史计数不等于当前证据；生产效果不能由同源或 mechanics 测试外推。
