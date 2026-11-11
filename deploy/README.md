# SOE Reform OS 部署准备（静态示例）

**本沙盒没有 Docker/Nginx 容器运行时，以下仅静态校验，未实测运行。** 当前认证是本地单机演示，不是生产级SSO/等保；本交付不代表生产上线验收。整个开发过程没有依赖安装、镜像拉取或第三方API调用。

## 配置

| 环境变量 | 默认 | 用途 |
| --- | --- | --- |
| SOE_DATABASE_URL | `sqlite:///.../backend/data/soe.db` 绝对路径 | SQLAlchemy数据库连接串；显式create_app参数优先 |
| SOE_STORAGE_ROOT | SQLite数据库目录；其他数据库用backend/data | uploads、reports、backups所在目录 |
| SOE_SECURE_COOKIES | 0 | HTTPS入口设1，Cookie启用Secure；本地HTTP演示用0 |
| SOE_BACKEND_BASE | soe-python-deps:3.12-offline | 预先准备好的离线Python3.12运行镜像，必须含runtime-requirements.txt及其完整依赖 |
| SOE_FRONTEND_BASE | nginx:alpine | 已在本机具备的静态资源服务器镜像 |
| POSTGRES_PASSWORD | 仅本地占位值 | PG示例口令，启用前必须从受控环境注入强密码 |

根目录 `.env.example` 提供 Compose 配置模板，可复制为 `.env` 后修改；`.env`、本地备份包与运行日志已加入忽略规则。不要提交真实凭据，也不要在日志输出完整连接串。`.env` 由 Compose 读取；直接运行本地 Python/Uvicorn 时需由 shell 导出环境变量，应用不自动加载 `.env`。容器文件目录固定为 `/data`，修改宿主机的 `SOE_STORAGE_ROOT` 不会改变 Compose 中的挂载位置。

## 离线镜像与本地SQLite示例

Dockerfile不下载、不安装任何依赖。后端基础镜像由部署方在其受控供应链预先准备并离线导入，不是一个已随仓库提供的成品镜像；镜像名可通过SOE_BACKEND_BASE覆盖。不能直接使用没有依赖的裸python镜像。前端先使用现有node_modules构建dist，再将dist复制进Nginx镜像。镜像缺失时先离线准备，本沙盒不拉取。

```bash
cd frontend
npm run build
cd ..
docker compose config
docker compose build --pull=false
# 只在首次虚构演示实例初始化；确保现有后端已停止，避免并发写库。
docker compose stop frontend backend
docker compose run --rm --no-deps --pull never backend python -m backend.seed
docker compose up -d --pull never
```

访问 `http://127.0.0.1:8080`。Compose文件使用JSON形式（合法YAML），无需额外YAML解析依赖。后端不向宿主机暴露8000端口；Nginx同源代理/api，保留Host用于跨站请求检查；前端路径回退index.html。默认仅绑定宿主机回环地址。正式入口应由可信反向代理提供HTTPS，设置SOE_SECURE_COOKIES=1，并保留真实Host；不要把HTTP演示配置直接暴露公网。

容器以UID/GID 10001运行后端；命名卷soe-data挂载/data，含soe.db、uploads、reports、backups。绑定现有目录时需预先确保该UID有写权限。只运行一个后端worker；不要在服务运行期间并发执行种子/维护脚本写库。已有库升级前停服务并复制整个数据目录，启动时执行新增表/列迁移，不清空数据。

首次初始化步骤仅适用于演示环境；已有账号的数据卷可跳过种子命令。普通停止使用 `docker compose down`，不要追加 `-v`（会删除命名数据卷）。Compose 默认给卷名加项目名前缀；部署目录或项目名变化时，应显式沿用原项目名，避免误连接到空卷。`docker compose config` 的完整输出可能含连接凭据，仅在受控终端查看，不要公开日志。

演示账号见根README；初始化后修改全部演示密码，退出未使用账号。此交付没有生产用户生命周期管理、SSO/MFA/等保设施，商业上线须补齐身份接入、账号治理、容量及浏览器验收。

## 备份和恢复建议

- SQLite内置备份通过实例管理员生成全库ZIP，先下载并保留异地副本；至少每日备份，升级/迁移前再备份。备份含密码哈希、账号和全部租户业务，需受控访问与存储加密。
- 内置恢复先产生safety包，注销所有会话；应在维护窗口单实例执行。数据库和存储目录需位于同一文件系统以支持替换回滚；未覆盖断电级事务恢复，异常时可停服务后从安全包人工恢复。
- 定期在独立空目录演练恢复，核对数据库记录、证明文件及报告校验和。保留已验证版本和数据副本，升级脚本不是跨任意版本回滚工具。
- PostgreSQL使用原生备份/恢复工具与uploads、reports文件快照配套；内置SQLite备份API会拒绝PG。多worker/多副本协调、对象存储、RLS和分布式文件一致性未实现。

## PostgreSQL迁移说明（未运行验证）

配置可切换连接串；需部署方预装与SQLAlchemy兼容的PG DBAPI驱动，例如 `postgresql+psycopg://soe:<encoded-password>@postgres:5432/soe` 使用psycopg。本沙盒没有安装或验证该驱动及数据库。Compose的postgres profile只启动可选PG服务，不会自动复制SQLite数据，也不会自动更改后端连接串。

在已离线导入PG镜像、配置强口令及连接串后，可先执行 `docker compose --profile postgres up -d --pull never postgres`，通过 `docker compose --profile postgres ps` 确认PG健康，再启动后端。后端未设置对可选PG服务的自动依赖，启动顺序需部署方管理。切回SQLite必须显式恢复连接串；仅关闭profile不会修改连接配置。PG口令写入URL时需进行百分号编码；真实凭据不要放进命令历史。

建议迁移步骤：

1. 停止业务写入，备份SQLite及uploads/reports，记录各租户各表行数、关键业务汇总和文件SHA256。
2. 在隔离环境启动PG profile并通过原生连接确认数据库可用；注入强密码，预先提供匹配驱动的运行镜像。把SOE_DATABASE_URL改为PG连接串，SOE_STORAGE_ROOT继续指向持久文件卷。
3. 在空库以当前模型建表；现有additive迁移会补齐列，并为保留的默认租户ID校准tenant序列。不要把SQLite文件当作PG导入文件。
4. 编写并审阅一次性离线ETL，按依赖顺序迁移：tenants → companies/shareholders → users → projects及子表 → structures/templates及子表 → kpi_schemes/indicators → report_records/approvals/operation_logs。保留原ID和tenant_id，精确转换Decimal、日期/UTC时间、布尔、JSON，检查所有外键；sessions不迁移，要求重新登录。
5. 对每个显式导入ID的自增表，用PG的 `setval(pg_get_serial_sequence(...), MAX(id))` 校准序列，空表需正确处理is_called；重新检查唯一索引和待审批部分唯一索引。信用代码仍是全库唯一，不能在迁移中悄悄改口径。
6. 复制uploads/reports并保持storage_name，核对所有引用文件存在、内容哈希一致；历史JSON快照不得重新生成。
7. 对比逐租户行数、金额/进度与快照，运行独立PG回归（本仓库当前验收使用SQLite），重点覆盖租户隔离、事务失败回滚、并发审批及日期数值语义。通过后维护窗口切换；失败则恢复原连接配置和旧数据副本。

**未交付自动SQLite→PG数据搬迁器，未宣称PG兼容实测通过。** 本阶段只提供可配置连接、按数据库类型处理连接选项、可选服务示例与迁移步骤。
