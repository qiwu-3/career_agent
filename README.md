# 职业问答助手

面向苏州大学本科应届毕业生的职业问答 Agent，帮助学生了解历史岗位要求、查看本科应届生学历与经验字段初筛结果，并核对培养方案中的课程与岗位技能覆盖依据。

项目同时提供命令行入口和网页服务：

- 命令行适合本地开发、诊断和业务测试。
- 网页服务部署在 Render。
- FastAPI 提供后端接口。
- Supabase 提供邮箱登录、额度记录和私有数据存储。
- Moonshot 提供聊天模型。
- 阿里云百炼提供 Embedding 模型。

模型负责理解问题、补充必要条件和选择工具；Python 程序负责数据读取、筛选、统计、技能对照和结果校验。

## 产品目标

项目主要帮助学生回答：

1. 某个岗位方向在历史招聘样本中提及了哪些技能？
2. 哪些岗位的学历和经验字段初筛符合本科应届生条件？
3. 指定专业和入学年级的培养方案中，哪些课程有相关技能依据？
4. 岗位技能中，哪些有必修课程依据、仅有选修课程依据，哪些当前未找到课程覆盖依据？
5. 具体岗位、课程技能映射或研究文档的原文依据在哪里？

## 业务边界

项目当前：

- 不进行学生个人能力评估。
- 不生成个人能力评分、录用概率或岗位匹配分数。
- 不要求学生提供成绩、项目经历、技能水平或学习时间。
- 不进行实时招聘搜索。
- 不保证历史岗位仍在招聘。
- 不把历史岗位样本描述为当前完整市场。
- 不把技能提及解释为必须掌握。
- 不把课程覆盖解释为学生已经修读或掌握。
- 不把未找到课程依据解释为学校完全没有教授。
- 不把学历和经验字段初筛解释为完整申请资格审核。

详细业务规则见[业务契约](docs/business-contract.md)。

## 当前功能

| 功能 | 状态 |
| --- | --- |
| 命令行职业问答 | 已实现 |
| 网页聊天 | 已实现 |
| OpenAI 兼容聊天模型调用 | 已实现 |
| 流式命令行输出 | 已实现 |
| Supabase 邮箱 Magic Link 登录 | 已实现 |
| 浏览器持久登录和可选记住邮箱 | 已实现 |
| 用户身份验证 | 已实现 |
| 用户会话隔离 | 已实现 |
| 历史对话列表、刷新恢复和续聊 | 已实现 |
| 单条历史对话及续聊记录删除 | 已实现 |
| 用户自带 Moonshot API Key | 已实现 |
| Markdown 回答渲染与内容净化 | 已实现 |
| IP 级短时间限流 | 已实现 |
| 用户每日聊天额度 | 已实现 |
| 岗位技能查询 | 已实现 |
| 岗位类别和城市范围查询 | 已实现 |
| 本科应届生学历经验初筛 | 已实现 |
| 岗位原文详情核查 | 已实现 |
| 苏州大学课程查询 | 已实现 |
| 岗位与课程技能覆盖分析 | 已实现 |
| 课程技能原文证据查询 | 已实现 |
| 2024、2025、2026 级培养方案 | 已登记 |
| DOCX 研究文档检索 | 已实现 |
| 向量检索、BM25 和 RRF 融合 | 已实现 |
| MCP Server / Client | 已实现 |
| 离线岗位数据处理 | 已实现 |
| 业务回归测试 | 已实现 |
| 检索与技能提取评测 | 已实现 |

## 数据范围

### 招聘岗位

聊天助手读取的岗位工作簿由：

```text
app/infrastructure/job_dataset.py
```

指定，默认路径为：

```text
data/private/jobs/processed/merged_v1/outputs/merged_v1/岗位合并_处理后.xlsx
```

在线读取第一张工作表，默认工作表为“岗位数据”。

支持：

- 职位标题关键词筛选；
- 完整岗位类别筛选；
- 工作城市筛选；
- 学历与经验初筛状态筛选；
- 技能维度统计；
- 岗位原文和来源行号核查。

岗位技能主要来自离线词典匹配和规范化处理。技能字段不等于招聘方明确要求，也不判断必须、优先、否定或熟练程度。

### 苏州大学课程

当前登记四个专业的 2024、2025、2026 级培养方案：

- 人工智能；
- 数据科学与大数据技术；
- 机器人工程；
- 机械电子工程。

共 12 组专业与年级配置，注册信息位于：

```text
app/infrastructure/curriculum_registry.py
```

课程查询和岗位课程对照必须明确：

- 学校；
- 专业；
- 入学年级；
- 岗位标题关键词或岗位类别。

系统不会根据“应届生”“大几”或当前日期自行推断入学年级，也不会用其他年级的培养方案替代未接入的版本。

课程依据包括课程名称映射和同代码历史教学大纲参考。历史大纲与指定年级的适用性仍需确认。

### 研究文档

研究文档默认是：

```text
data/private/documents/research_paper.docx
```

读取器支持：

- DOCX 正文段落；
- DOCX 表格行；
- 文档来源位置；
- 文件 SHA256；
- 文本块字符位置。

可能遗漏图片、公式、文本框等信息。论文检索只用于研究方法、指标定义、结论和局限，不能代替岗位查询或课程覆盖计算。

## 业务流程

```text
用户提问
  ↓
Agent 理解问题并沿用会话条件
  ↓
必要时澄清学校、岗位、专业或入学年级
  ↓
选择岗位、课程、覆盖分析或论文检索工具
  ↓
业务服务读取数据并执行筛选、统计或检索
  ↓
返回结构化结果、状态和来源
  ↓
Agent 解释结果并说明限制
```

主要业务路径：

1. 岗位要求查询：岗位关键词或类别 → 城市和适用性筛选 → 技能统计 → 来源说明。
2. 应届生岗位初筛：岗位范围 → 学历经验字段分析 → 初筛符合、待核查、明确不符三组。
3. 课程查询：专业、入学年级、技能 → 课程列表、学分、必选修和来源。
4. 岗位课程对照：岗位范围、专业、年级 → 技能集合比较 → 必修覆盖、选修覆盖和未找到依据。
5. 课程证据查询：技能、专业、年级、课程代码 → 原文、证据类型和位置。
6. 研究文档检索：独立问题 → 向量和关键词检索 → 证据片段和来源位置。

## 项目结构

```text
career_agent/
├── chat.py                         # 命令行入口
├── app/
│   ├── agents/                     # Agent 创建和工具注册
│   ├── api/                        # FastAPI、登录、额度接口
│   ├── web/                        # 网页入口
│   ├── prompts/                    # 提示词模板和版本注册
│   ├── tools/                      # Agent 工具
│   ├── application/                # 应用服务
│   ├── domain/                     # 业务实体和规则
│   ├── infrastructure/             # 外部资源访问
│   ├── workflows/                  # 固定业务工作流
│   ├── schemas/                    # 结构化报告模型
│   ├── resources/                  # 技能注册表
│   └── mcp/                        # MCP Server
├── job_data_pipeline/              # 离线岗位数据处理
├── supabase/
│   └── migrations/                 # 数据库迁移 SQL
├── tests/                          # 业务回归测试
├── evals/                          # Agent、检索和技能评测
├── scripts/                        # 手动诊断脚本
├── docs/                           # 业务契约和数据处理说明
├── data/private/                   # 私有资料，不提交 Git
├── runtime/                        # 会话、日志和 RAG 缓存
├── .env.example                    # 环境变量示例
└── requirements.txt                # Python 依赖
```

当前是单 Agent 架构。岗位与课程对照使用固定 Workflow，避免模型代替程序执行统计和计算。

## 本地运行

### 创建环境

```powershell
python -m venv .venv
```

### 安装依赖

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 配置模型

复制配置示例：

```powershell
Copy-Item .env.example .env
```

本地 `.env` 需要配置：

```dotenv
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=

EMBEDDING_API_KEY=
EMBEDDING_BASE_URL=
EMBEDDING_MODEL=

SESSION_SIGNING_SECRET=

SUPABASE_URL=
SUPABASE_PUBLISHABLE_KEY=
```

聊天模型需要支持工具调用。论文检索需要 Embedding 配置。

### 启动命令行 Agent

```powershell
.\.venv\Scripts\python.exe chat.py --tools local
```

支持的命令：

| 命令 | 作用 |
| --- | --- |
| `/id` | 查看当前会话编号 |
| `/new` | 开始新会话 |
| `/resume 会话编号` | 恢复已有会话 |
| `/exit` | 退出 |

### 启动本地网页 API

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

浏览器打开：

```text
http://127.0.0.1:8000/
```

API 文档：

```text
http://127.0.0.1:8000/docs
```

健康检查：

```text
http://127.0.0.1:8000/health
```

## Render 部署

当前网页服务部署在：

```text
https://career-agent-yori.onrender.com/
```

API 文档：

```text
https://career-agent-yori.onrender.com/docs
```

Render Web Service 的启动命令：

```text
uvicorn app.api.main:app --host 0.0.0.0 --port $PORT
```

Render 环境变量需要配置：

```text
LLM_API_KEY
LLM_BASE_URL
LLM_MODEL
EMBEDDING_API_KEY
EMBEDDING_BASE_URL
EMBEDDING_MODEL
SESSION_SIGNING_SECRET
SUPABASE_URL
SUPABASE_PUBLISHABLE_KEY
SUPABASE_SECRET_KEY
SUPABASE_STORAGE_AUTH_TOKEN
SUPABASE_STORAGE_BUCKET
DOWNLOAD_PRIVATE_DATA=true
```

其中：

- `SUPABASE_PUBLISHABLE_KEY` 用于网页登录。
- `SUPABASE_SECRET_KEY` 仅由后端使用。
- `SUPABASE_STORAGE_AUTH_TOKEN` 用于后端读取私有 Storage。
- `SUPABASE_STORAGE_BUCKET` 是私有 Bucket 名称。
- `DOWNLOAD_PRIVATE_DATA=true` 表示启动时从私有 Storage 下载数据。

所有密钥只能放在 Render Environment Variables 或本机 `.env`，不能放入 GitHub、网页代码或 README。

## Supabase 登录和额度

网页使用 Supabase 邮箱 Magic Link 登录。

未登录用户不能调用 `/chat/stream`。网页通过该接口接收流式回答和工具执行状态。

用户会话编号包含签名和用户身份，后端会检查：

- 会话签名是否有效；
- 会话是否过期；
- 会话是否属于当前用户。

当前网页登录与额度规则：

- 平台模式每账号每天最多 10 次计入额度的请求，按北京时间日期计算；
- 自带 API Key 模式不扣平台每日次数；
- 单账号每分钟最多 3 次聊天请求；
- 单 IP 每分钟合计最多 30 次聊天请求；
- 单条问题最多 2000 字符；
- 单次模型生成最多输出 3000 token；
- 网页 Agent 的图执行步数上限为 30，不等于允许调用 30 次工具；
- 平台模式最多同时处理 5 轮，另允许 3 轮等待；
- 排队成功后才尝试扣减平台次数，扣减后失败也可能占用次数。

每日额度由 API 常量和数据库函数共同控制。原始 001 迁移保留历史配置；后续调整见 007 迁移。仓库中的文件名为 `007_chat_quota_20.sql`，当前函数内容实际限制为 10 次，应以代码和数据库已执行的函数为准。

并发配置、测试范围和部署限制见 [并发说明](docs/concurrency.md)。


## MCP 模式

```powershell
.\.venv\Scripts\python.exe chat.py --tools mcp
```

MCP 服务通过 stdio 启动。

当前 MCP 工具包括：

- `query_courses`
- `query_jobs`
- `analyze_coverage`
- `list_supported_curricula`
- `list_job_filters`
- `query_undergraduate_jobs`
- `get_job_detail`
- `get_course_skill_evidence`
- `search_research_paper`

HTTP 网页 API 当前使用本地工具装配，MCP 模式主要用于外部工具调用和独立诊断。

## 问答示例

```text
你能帮我了解哪些职业问题？
```

```text
查一下大模型开发在历史样本中提到了哪些技能？
```

```text
查一下大模型开发岗位中，哪些岗位的学历和经验字段初筛符合本科应届生条件？
```

```text
哪些课程涉及 Python？
```

```text
查询苏州大学人工智能专业2026级培养方案中涉及 Python 的课程。
```

```text
请把职位标题包含“大模型开发”的历史岗位，与苏州大学人工智能专业2026级培养方案做技能覆盖对照。
```

```text
请查一下 ARIN2006 神经网络与深度学习课程中，Python 对应的课程技能证据。
```

## 测试

业务回归测试：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

测试覆盖：

- 岗位标题和类别筛选；
- 城市筛选；
- 学历经验初筛；
- 技能标准化；
- 技能提取边界；
- 课程证据；
- 岗位课程覆盖；
- Workflow 条件校验；
- 工具结果识别；
- 岗位数据去重和来源追踪。

Agent 对话验收场景位于：

```text
evals/agent_dialogue_cases.md
```

验收重点包括：

- 是否在条件不足时补问；
- 是否选择正确工具；
- 是否正确传递专业、年级、城市和岗位条件；
- 是否保留历史数据和课程覆盖限制；
- 是否不把课程覆盖解释为个人能力；
- 是否正确处理未支持的年级。

## 检索评测

检索评测代码位于：

```text
evals/evaluate_retrieval.py
```

此前 32 道论文检索开发题记录：

- 纯向量检索 Hit@3：71.9%；
- 向量候选加入 BM25 和 RRF 后 Hit@3：87.5%；
- Hit@10：93.8%。

这些指标衡量来源位置命中，不等于回答正确率。独立测试集仍需补充。

## 岗位数据处理

岗位数据处理代码位于：

```text
job_data_pipeline/
```

处理内容包括：

- 原始 Excel 读取；
- 岗位身份去重；
- 快照合并；
- 技能提取；
- 岗位类别规则初分；
- 学历经验字段初筛；
- 课程技能覆盖；
- CSV、JSON 和 Excel 输出；
- 来源和 SHA256 审计。

运行 Python 处理：

```powershell
.\.venv\Scripts\python.exe -B -X utf8 job_data_pipeline/process_jobs.py --output-dir data/private/jobs/processed/my_run
```

Excel 导出需要 Node.js 和 `@oai/artifact-tool`。

岗位分类是规则初分，不是人工全量标注结果。技能词典匹配不等于语义理解，也不判断技能强度和招聘优先级。

## 当前限制

- 岗位数据是历史样本，不是实时招聘数据。
- 岗位分类仍需要人工抽样核验。
- 技能提取字段可能遗漏词典之外的技能。
- 课程名称映射不能替代完整教学大纲核验。
- 历史教学大纲对当前年级的适用性仍需确认。
- 网页会话检查点支持PostgreSQL持久化；网页刷新后可恢复历史对话并继续提问。
- 论文索引已支持私有Storage备份与恢复，本地缓存仍可能随Render重新部署而丢失。
- 用户可删除单条历史对话及对应检查点；账号级批量导出和删除尚未实现。
- 004号迁移已暂停旧的30天定时清理；目前保留历史直到用户主动删除，备份及外部服务商日志需另行管理。
- 当前 API 仍是单体服务，尚未完成多实例高并发架构。
- IP 限流默认是进程内限流，多实例共享限流仍需 Redis。
- 当前没有简历评估、个人能力画像、实时岗位搜索或录用概率预测。

## 后续建设方向

1. 在现有连接池基础上，完善数据库断线恢复验证与多实例互斥。
2. 将 RAG 索引迁移到持久化向量存储或 pgvector。
3. 使用 Redis 实现跨实例限流和请求队列。
4. 增加 API、认证、额度、Storage 下载和网页自动化测试。
5. 为网页已接入的 3.0 提示词建立持续的业务质量评测。
6. 增加岗位分类、技能证据和课程映射的人工抽样标注。
7. 增加独立的多轮对话评测集。
8. 增加管理员运行监控，并明确账号级数据导出和删除流程。
9. 在完成数据和会话持久化后配置 Render 多实例扩容。
10. 根据实际需求增加更多苏州大学专业和培养方案。

实时招聘搜索、简历评估、个人能力画像、录用概率预测和代码沙箱不属于当前已交付能力。

## 私有配置和数据保护

以下内容不应提交 GitHub：

```text
.env
data/private/
runtime/
```

私有岗位、课程、招聘原文、研究文档、模型密钥、Supabase Secret key 和 Storage 授权令牌都应只保存在本机或 Render 的受保护环境变量中。

共享项目代码时，应确认数据授权，不要上传真实岗位原文、招聘人员信息、会话日志或 API 密钥。
