# 手记改挂（Relink）

手记挂错齿轮时，普通 `notebook-draft` 不允许更换实物标本号（"Notebook accession cannot be switched by editing"）。
改挂走独立的登记—签认—发布链路，所有步骤都在同一 SQLite 事务语义下落账。

## 流程

1. **另开一版登记** `relink-open`（别名 `notebook-relink`、`relink-register`、`relink-draft`）。
   入参带稳定登记码 `code`（缺省时按 `手记+原版本+正确标本` 生成确定性 `RL-` 码）、`notebook`、
   目标标本 `target`（也接受 `to_serial`/`target_serial`，或按 `notebook-draft` 习惯直接给与原归属不同的 `serial`）。
   - 原归属取该手记当前已签认的最新版本；目标标本必须处于可展示状态（`display` 或 `desktop`，即
     `specimens` 列表非 contact 模式可见），隔离或退役一律拒绝。
   - 同时插入一条 `notebook_entries` 新版本（`version` 递增、`specimen` 指向正确标本，状态 `draft`）
     和一条 `relink_orders` 登记（`state=registered`）。
   - 同一 `code` 重复提交且内容一致时返回原登记与原版本，**不重复登记、不新增版本**；同码不同内容返回 409。
2. **独立校阅签认** `relink-sign`（别名 `relink-review`、`relink-approve`、`notebook-relink-review`）。
   `reviewer` 不得与新版本作者同名；签认时快照目标标本的 `revision` 与保管状态，登记转为 `signed`。
   也可以直接用既有 `notebook-review` 批准该新版本——批准钩子会把同一 custody 基线写入改挂登记。
   签认只确立凭证，新版本在发布前仍是草稿，现行索引继续服务旧归属。
3. **改挂发布** `relink-publish`（别名 `relink-activate`、`relink-commit`、`notebook-relink-publish`）。
   - 发布前重新核对目标标本：`revision`/状态必须与签认快照一致且仍可展示。签认后目标保管状态一旦变化
     （任何 `conservation` 流转都会递增 revision），旧签认失效，命令以 `relink_signoff_stale` 拒绝改挂，
     登记停留在 `signed`，可查询 `relink-status` 的 `signoff_valid=false`。
   - 校验通过后在同一事务内批准新版本，并按当前生效索引的成员生成一个基准合格的新检索版
     （`ED-RL-<digest>`，复用 stage/grade/activate 闸门），事务内切换 active 版本。
   - 发布失败（含校验拒绝、基准不达标）整体回滚：旧 active 索引与旧版归属不变；用同一登记码或同一
     `Idempotency-Key` 重试不会产生第二条登记、第二个手记版本或第二个索引版本。已 `published` 的登记
     再次发布直接回放原结果（`publication.idempotent_replay=true`）。

## 发布后的检索与待发索引

- `search` 按原标本号精确查询不再返回该手记（新 active 版的成员已把旧 entry 替换为改挂新版本）；
  按正确标本号能命中新版本、新行号与原文。
- 发布前已经暂存（shadow/待发）的旧索引仍引用旧 entry；它在 `edition-activate` 时会因前驱世代不符或
  `notebooks.indexable` 失败而被拒绝，**不能把手记挂回原处**；`edition-impacts` 会标出
  "source edition is no longer signed and current" 等漂移原因。
- 旧版本行与审核历史永久保留，`notebook-timeline`、`notebook-sources`、`notebook-compare` 仍可复核。

## 已签认课堂的历史引用

课堂资料包确认（`kit-confirm`，状态 `used`）后，其 `kit_entries` 冻结了当时引用的
`notebook_entries.id` 与实物 `specimen_revision`，`search_hits` 保留名次与分数。
改挂与新索引世代之后，用 `kit-citation`（别名 `kit-record`、`kit-evidence`、`lesson-citation`）
仍可查到当时引用的标本号、展签、保管判定、版本、行号与原文；`kit-inspect` 对已确认课堂也附带
`citations` 冻结块（实时证据块仍会如实报告索引世代漂移）。

## 命令与角色

改挂登记、签认与发布在本地 CLI 接受 `operator` 或 `admin`（与 `notebook-review`/`edition-activate`
的 admin 限制相比，签认独立性由 reviewer 姓名与作者分离保证；远程 HTTP 仍走会话角色校验）。
查询用 `relink-status`、`relink-list`、`relink-timeline`/`relink-report`。
