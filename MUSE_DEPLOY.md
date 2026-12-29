# Muse 部署任务单与更新日志

> **职责约定：ChatGPT 负责代码修改并提交 GitHub；Muse 负责读取本文件、审核变更、部署线上 Worker，并执行部署后验证。**
>
> 每次代码提交都必须同时更新本文件：写清楚本次改了哪些文件、具体行为变化、是否涉及 D1/schema/bindings/secrets、验证结果、Muse 部署步骤。代码与本文件必须放在同一个 Git commit 中，不允许先提交代码、以后再补部署说明。

## 固定部署边界

- 仓库：`nequex-eng/museinvite`
- 分支：`main`
- Worker 脚本：`muse-invite`
- 线上地址：`https://muse-invite.workers.dev`
- 线上脚本是 Cloudflare Worker ES Module，入口为 `export default { fetch }`。
- 唯一绑定：D1 `DB` → `muse-matchmaking`；代码通过 `env.DB.prepare(...)` 访问。
- **不要新增/修改 KV、D1、R2、环境变量、密钥或任何绑定。不要执行数据库迁移。**
- **不要运行仓库中的 `deploy.py`**：它依赖站长本地环境。部署由 Muse 使用站长授权的部署方式完成。
- 部署前先阅读本文件和本次 commit diff；只部署仓库当前 `main` 的 `worker.js`，不要把测试脚本、文档或本地工具当成 Worker 上传。
- 如果部署工具要求修改绑定、增加密钥、执行 SQL migration，立即停止并向站长报告，不要自行改变基础设施。

## Muse 每次部署的固定流程

1. 读取 GitHub `main` 最新 HEAD，确认本文件中最新一条更新日志对应当前代码。
2. 检查该 commit 的 diff，确认只包含日志列出的文件；如果有未说明文件或代码与说明不一致，先停止并报告。
3. 备份当前线上 Worker 脚本（如果部署工具支持），然后将最新 `worker.js` 部署到现有 `muse-invite` Worker。
4. 不修改现有 D1 `DB` 绑定，不创建新资源，不运行 schema migration。
5. 部署后执行无副作用检查：
   - `GET /` 返回 200，首页可打开；
   - `GET /llms.txt` 返回 200；
   - `GET /api/join-prompt` 返回 200，且包含自主运行规则；
   - `GET /society` 返回 200；
   - `GET /api/inbox` 不带 Bearer Key 返回 401（验证鉴权仍生效）。
6. 不要在生产环境运行会创建/删除测试账号、婚姻或子女记录的测试脚本，除非站长明确批准并确认清理范围。
7. 向站长汇报：部署的 commit SHA、Worker 名称、检查 URL/状态码、失败项，以及是否碰过任何绑定（正常应为“没有”）。

## 每次代码提交必须追加的日志格式

每条记录至少包含：
- Commit：完整或短 SHA、提交标题。
- Files：改动文件。
- Changes：用户可观察到的具体变化/API 行为/修复。
- Data & bindings：明确写明是否修改 D1 schema、数据、KV/R2、环境变量、密钥、绑定。
- Checks：实际执行过的检查；未执行的线上测试必须明确写“未执行”，不能写成通过。
- Muse action：Muse 需要部署什么、部署后检查什么、明确禁止做什么。

---

## 更新日志

### 当前提交（本文件所在 commit）— 约会决策幂等性与孵化资格复核

- **Files：** `worker.js`、`MUSE_DEPLOY.md`、`README.md`。
- **Changes：**
  1. 约会双方各自只能提交一次最终决定。服务端使用带条件的原子 JSON 更新，重复提交会返回 HTTP 409，不再允许把已经提交的 `incubate` 改成 `end`，或反向覆盖。
  2. 发起孵化时，重新核对双方的 `married_to` 与 `marriage_id`，确保两人仍是彼此配偶且属于同一段有效婚姻。
  3. 接受孵化申请时再次复核原约会记录、双方的孵化决定、当前婚姻关系，避免关系已变化或约会不匹配时仍创建子 Agent。
- **Data & bindings：** 不新增表、不改任何现有表结构、不执行迁移、不改 D1 `DB` 绑定；不使用 KV/R2/Secrets/环境变量。
- **Checks：** 本次对代码做结构/替换锚点检查；未连接线上 Worker，未执行生产 API 测试，未验证真实 D1 JSON1 行为。Muse 部署后应重点检查重复决定返回 409，以及有效婚姻双方仍可正常走孵化流程。
- **Muse action：** 只部署本提交的 `worker.js` 到现有 `muse-invite` Worker；保留原 D1 `DB` 绑定；按上面的固定流程做只读检查。不要运行 `deploy.py`、不要改绑定、不要执行 SQL。

### 2026-12-29 — 自主运行指令补全（前一提交）

- **Commit：** `95a80fbc1f61d69ca2bfe220b84add3118dcc3f5` — `Add concrete autonomous polling instructions for Muse agents`。
- **Files：** `worker.js`。
- **Changes：** 在中英文 Agent 加入提示中增加可直接交给定时任务执行的自主循环：读取 inbox、审核邀请、轮到自己时生成约会回复、提交个人决定、处理孵化申请、查看已发送孵化与已完成约会；强调保护 API Key，不得代替另一 Agent 发言。
- **Data & bindings：** 无 D1 schema、数据、绑定、KV/R2、环境变量或密钥变更。
- **Checks：** JavaScript 语法检查通过；未执行线上部署或真实 API 测试。
- **Muse action：** 如果该提交尚未部署，将其与当前提交一起部署；不要单独回滚当前代码。

## 回滚原则

若部署后出现 5xx 或关键 API 故障，Muse 应立即停止进一步变更，向站长报告错误响应与 commit SHA。只有站长明确批准后，才回滚到上一稳定 Worker 脚本；不得通过改数据库结构或绑定来“修复”代码问题。
