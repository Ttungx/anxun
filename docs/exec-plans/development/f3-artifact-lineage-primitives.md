---
name: msf0-artifact-lineage-primitives-development
description: FND-04 离线不可变 artifact manifest、hash、父引用和验证原语实施规格
type: development-spec
status: approved
updated_at: 2026-08-10
---

# FND-04 Development Spec：Artifact and Lineage Primitives

## 授权与目标

提供可被 ModelPackage、Context/Eval snapshot 和未来 Investigation Artifact 引用的离线不可变 manifest/验证原语。它不拥有任何领域对象的接受、部署或学习语义。

## 当前事实

- MS-00 evidence registry 保存部分 path/hash/metadata，但不是通用 artifact 实现。
- MS-01 approved Spec 定义未来 ModelPackage manifest，当前对应 `model_package.py`/builder 尚未成为 Current Truth。
- correction exporter 的 manifest 只有 profile/count/labels/source path，不绑定输出内容 hash、code revision、parents 或授权。
- 仓库没有公共 shared Python package；强行让多个 runtime 服务跨目录 import 会增加部署耦合。

## 设计边界

首版是 root-level offline library/CLI，供构建、验证和测试调用，不进入 Edge/Central 热路径。建议路径：

```text
scripts/artifact_manifest.py
scripts/verify_artifact_manifest.py
tests/test_artifact_manifest.py
```

若实现 agent发现已有更合适 owner，可在不引入 service runtime 依赖的前提下调整，并记录 Decision Log。

## Manifest v1 最小合同

```text
schema_version
artifact_id / artifact_type
created_at / producer / code_revision
content[]: logical_name, relative_path, sha256, size_bytes
parents[]: artifact_id, manifest_sha256, relation
evidence_refs[]
metadata: bounded structured values
manifest_sha256
```

规则：

- canonical JSON 使用 UTF-8、固定 key ordering 和稳定 separators；
- `manifest_sha256` 对排除自身字段后的 canonical payload 计算；
- content path 必须相对 artifact root，禁止绝对路径、`..` 和符号链接逃逸；
- hash 后原子写 manifest；已存在 identity 不覆盖；
- verifier 校验 manifest、自身 hash、全部 content、size、重复 logical name 和 parent descriptor；
- metadata 经过 raw/secret/path deny-list，不保存完整 prompt/response、API key、环境变量或 raw traffic。

## 状态与 lineage 边界

- 通用 manifest 只描述 identity/content/parents/evidence；
- `accepted/rejected/superseded` 若出现，只能是调用领域提供的外部记录，不由 generic verifier 决定；
- ModelPackage promotion 仍由 MS-01；
- Investigation Artifact 信任/Derived Claim 仍由 MS-05/MS-06；
- Learning Candidate 的 Unverified/Corroborated/Outcome-Grounded/Benchmark-Approved 仍由 MS-07；
- 不实现自动 pointer 切换、训练触发或部署。

## 范围

- canonical serialization/hash；
- safe path/content descriptor；
- parent/evidence refs；
- atomic create 与 verify CLI；
- deterministic error codes；
- fixture 和 tamper/path traversal/overwrite tests；
- 为 MS-01 builder、FND-03 fixture 和 MS-00 registry 提供 adapter 示例，但不迁移它们。

## 非目标

- 通用数据库 registry 服务；
- service runtime imports、网络 API、后台 watcher；
- 自动 promotion/rollback；
- 读取/扫描大训练目录；
- correction export 自动成为训练数据；
- 合并现有 MS-00 registry 或改写 MS-01 ModelPackage 专属字段。

## 实施任务

1. 写 canonical/hash/path/overwrite 失败测试。
2. 实现纯函数 manifest builder/validator。
3. 实现 artifact root 内原子写和 offline verifier CLI。
4. 添加 parent/evidence refs 校验；parent content 不递归复制。
5. 添加一个小型 synthetic fixture，证明 hash 可重放。
6. 为 FND-03 fixture manifest 提供调用 seam；不强制迁移。
7. 文档化 error codes 和不保证事项。

## 测试

- key/input order 不影响 canonical hash；
- content 改一字节即 verification fail；
- absolute/parent traversal/symlink escape 拒绝；
- duplicate id/logical name、missing file/parent、size mismatch 拒绝；
- existing manifest 不覆盖；临时写失败不留下半成品；
- denied metadata key/oversize block 拒绝；
- Windows 路径分隔符归一化后 identity 稳定。

建议命令：

```powershell
python -m pytest tests/test_artifact_manifest.py -q
python scripts/verify_artifact_manifest.py --help
git diff --check
```

## 完成门

- manifest/hash/path/atomicity 测试通过；
- 工具不依赖模型/GPU/服务 runtime；
- 不扫描大型训练数据；
- 不赋予 artifact 信任、事实、promotion 或 deployment 权限；
- FND-03 可选使用，同步保持无耦合回滚。

## 回滚

离线工具无人调用即无 runtime 影响；删除调用点即可回滚。已生成 manifest 保留审计价值，不覆盖或改写。
