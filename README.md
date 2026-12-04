# 锈录

锈录给社区修理讲堂查找已入藏的齿轮标本和有来源页行的讲义片段。对于同叫 spur 的两件齿轮，系统优先按标本号确认实物，也支持近似拼写搜索。管理员审核后发布有标签样例覆盖的检索版本，课堂现场重新检查手记修订与接触许可。

手记挂错齿轮时走改挂链路：`relink-open` 另开一版挂到正确且可展示的标本，`relink-sign` 由独立校阅签认并快照保管修订，`relink-publish` 复核签认有效性后事务内切换检索；发布失败保留旧版归属且重试不重复登记，签认后目标保管状态变化则旧签认失效。已确认课堂通过 `kit-citation` 仍可查当时引用的标本与原文。详见 [手记改挂](docs/relink.md)。

## 演示和测试

用 Python 3.11.2 直接运行：

    python3 -m app demo
    python3 -m unittest
    python3 -m app seed
    python3 -m app call search --role viewer --body '{"query":"hobbnig watermill","contact":true}'
    python3 -m app call edition-report --role operator --body '{"edition":"ED-FIRST"}'

demo 在临时数据库演示字母换位、实物隔离后的课堂签认拒绝、替代展示，以及手记改挂的签认失效、检索切换和课堂历史引用。SQLite WAL 保留正常运行的展签、手记、搜索及课堂状态。索引流程见 [检索发布](docs/edition.md)，改挂流程见 [手记改挂](docs/relink.md)，日常器材操作见 [课堂实物](docs/lesson.md)。

## Docker

    docker compose up -d --build --wait
    docker compose exec -T api python3 -m app seed
    curl -fsS http://127.0.0.1:18718/health
    docker compose exec -T api python3 -m unittest

用 POST /session 登录，调用 POST /commands/search 获取当前手记。viewer 读取开放检索，operator 修订手记和编课堂资料，admin 可核验接触资格、标注评价查询和发布索引。详细部署与持久化见 [运行手册](docs/operating.md)。
