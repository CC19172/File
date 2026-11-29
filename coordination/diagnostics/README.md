# V4 运行诊断（仅技术执行记录）
路径：coordination/diagnostics/<worker>/<run_token>.json。每轮唯一文件，不覆盖其他运行。使用实际UTC时间与可核实的工具回执；诊断本身不算审核成果。不写入访问凭证、token秘密、PDF正文或其他不必要的敏感信息。run_token是普通任务运行标识，不是认证凭证。
推荐结构（以下仅为字段规范，不是运行记录）：
- schema_version: 4
- worker: A/B/C/D/E（实际任务）
- assignment_groups: 对应两个逻辑分区
- run_token, started_at_utc, finished_at_utc
- reviewer_provider, reviewer_platform, reviewer_model, reviewer_model_version
- stages: [{stage, started_at_utc, finished_at_utc, status, tool, path, blob_sha, commit_sha, error_code, error_message}]
- stage: connect, queue, claim, pdf_fetch, pdf_visual, review, submit, release, sync
- status: OK, FAILED, BLOCKED, NOT_ATTEMPTED, PENDING
- counts: candidates, claimed, pdf_attempted, substantive_review, include, exclude, uncertain, submitted, synced, incomplete
- result_paths: 本轮实际提交的独立批次路径
- final_status: SUCCESS, PARTIAL, BLOCKED
未知值填null/UNKNOWN；只对真实调用记录成功和SHA。工具未提供则记录tool_unavailable；调用失败记录实际返回错误，不猜测权限或时限。若无法写诊断文件，将同样内容输出到该任务运行报告。sync=PENDING表示独立批次已提交等待Actions，并非同步失败。
