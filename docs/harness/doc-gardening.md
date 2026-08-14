# 文档维护与上下文治理

文档维护的目标是提高 agent 的决策密度，不是增加完整感。

## 默认动作

- 当前事实错误：在唯一真源纠正。
- 同一事实重复：保留 owner，其他位置改为链接或删除。
- 代码可派生细节：删除，交给 CodeGraph/schema/测试。
- 历史过程或阶段状态：删除，交给 Git history。
- 未解决且影响行动：写入 debt、Active Pointer 或未来 Roadmap。
- 稳定但不可变产物依赖的证据：保留最短 evidence reference。

## 阶段退出清理

按[交付生命周期](delivery-lifecycle.md#退出阶段)收敛阶段工件；本页只定义下面的删除门和索引约束。

## 删除门

删除前检查：

- 唯一仍有效事实已经晋升或明确判定为可派生；
- inbound link、脚本、测试和不可变 artifact 引用已检查；
- 文件不是未提交的他人工作；
- 删除后 Active Pointer、Current Truth、debt 和全局路线仍足以行动；
- targeted link/harness test 能发现断裂。

Git-tracked 过程文件可由历史恢复，不因“以后也许要看”长期保留。

## 索引规则

索引只列当前入口、全局路线、债务和例外证据。超过一屏通常表示正在枚举历史，而不是导航。

## 验证

结构变更至少运行：

```powershell
python -m pytest tests/test_harness_contracts.py -q
git diff --check
```

同时确认变更范围、断链和非文档文件为零。文档变更不能借机修改代码。
