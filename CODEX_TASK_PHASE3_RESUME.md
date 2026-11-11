续跑任务：SOE Reform OS 第三阶段收尾。当前目录 ~/workspace/soe-reform-os。上一轮 Codex 运行因 websocket 连接中断被打断（不是额度问题），PHASE3_REPORT.md 的检查点显示 P0–P6 已全部完成（最后检查点：51 passed，前端构建成功）。

先核对现状：读 PHASE3_REPORT.md 全部检查点，运行 backend/.venv/bin/python -m pytest backend/tests -q（从项目根目录）确认测试仍全绿，确认 git 工作区/文件完整。

然后完成剩余工作：
1. P7 部署准备（若已部分完成则补齐）：数据库连接串环境变量配置（默认 SQLite 不变）、PostgreSQL 迁移说明、后端 Dockerfile、docker-compose 示例（前后端 + 可选 PostgreSQL）、生产部署 README 章节（环境变量、数据卷、备份建议）。沙盒无法实测容器运行，如实标注「仅静态校验，未实测运行」。
2. 最终收尾：全套测试再跑一遍确认全绿；前端 npm run build 确认成功；README 做最终核对（第三阶段的演示账号、导入、审批、备份恢复、部署说明齐全）；在 PHASE3_REPORT.md 末尾追加「第三阶段最终总结」：P0–P7 逐项完成状态、最终测试数、已知边界与未实现清单。
3. 红线不变：不引新依赖（沙盒无网络、严禁 install）、种子数据保持虚构、不调用第三方在线 API、不使用付费额度。遇到 429/额度限制立即把状态写入 PHASE3_REPORT.md 并停止。
