# 岗位数据处理与部署说明

## 一、用途

job_data_pipeline 负责将本地原始招聘数据处理成可审计的岗位数据集，供职业问答助手读取。

处理过程包括：

1. 读取原始招聘 Excel。
2. 根据岗位身份合并重复快照。
3. 从职位标题和描述重新提取技能。
4. 按规则进行岗位类别初分。
5. 按学历和经验字段进行本科应届生初筛。
6. 对照已经登记且本地可读取的课程技能表。
7. 输出 CSV、JSON 和可选的 Excel 工作簿。
8. 校验记录数量、来源、技能证据及工作簿兼容性。

该流程在本地离线执行，不调用聊天模型或 Embedding API。

生成数据、上传 Storage 和 Render 部署是三个独立步骤。重新运行处理脚本不会自动更新网站数据。

## 二、代码结构

- process_jobs.py：读取、去重、分类、初筛、课程对照及 CSV/JSON 输出。
- skill_extraction.py：基于技能词典和统一技能注册表提取关键词及文字证据。
- text.py：处理流水线使用的文本规范化函数。
- rules/skill_dictionary.json：分维度技能词典。
- rules/processing_rules.json：分类关键词、歧义词排除及规则参数。
- expand_skill_dictionary.py：扩展词典的维护脚本，不是日常处理入口。
- export_workbook.mjs：使用 @oai/artifact-tool 导出 Excel、重新读取并生成预览。
- validate_outputs.py：独立校验已生成的处理结果。
- run.ps1：串联处理、可选 Excel 导出和结果校验。

项目共用的规则和数据结构：

- app/domain/skill_registry.py：技能身份和别名解析。
- app/resources/skill_registry.json：统一技能注册表。
- app/domain/job_eligibility.py：本科应届生学历经验初筛规则。
- app/infrastructure/curriculum_registry.py：专业及入学年级注册配置。
- app/infrastructure/course_repository.py：课程表读取器。
- app/infrastructure/job_repository.py：在线岗位工作簿读取器。

流水线单元测试位于：

```text
tests/test_job_pipeline.py
```

Python 依赖统一在项目根目录的 requirements.txt 中维护。

## 三、输入资料

默认输入目录：

```text
data/private/jobs/
```

处理器只读取该目录第一层中符合以下名称的文件：

```text
统计.xlsx
boss_jobs_*.xlsx
```

每个工作簿读取第一张工作表，至少需要职位标题和职位描述列。

处理器不会递归扫描 processed 目录，避免将已经处理的输出再次当成原始招聘数据。

原始文件保留，不用处理结果覆盖。

如需其他输入目录，使用 --input-dir 参数。

## 四、执行方式

以下命令在项目根目录的 PowerShell 中执行。

### 安装 Python 依赖

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 只生成 CSV 和 JSON

为每次处理指定一个新的输出目录：

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m job_data_pipeline.process_jobs --output-dir data/private/jobs/processed/my_run
```

指定其他输入目录：

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m job_data_pipeline.process_jobs --input-dir data/private/jobs --output-dir data/private/jobs/processed/my_run
```

my_run 是示例名称。重新处理时应更换目录名，避免覆盖旧的处理快照。

### 一键执行

```powershell
.\job_data_pipeline\run.ps1
```

默认在以下位置创建带时间标记的新目录：

```text
data/private/jobs/processed/run_编号/
```

不导出 Excel：

```powershell
.\job_data_pipeline\run.ps1 -SkipExcel
```

指定输出目录：

```powershell
.\job_data_pipeline\run.ps1 -OutputDirectory data/private/jobs/processed/my_run
```

### Excel 导出

Excel 导出需要可用的 Node.js 和 @oai/artifact-tool。

Python 处理本身不依赖 Node.js。缺少导出环境时，仍可生成 CSV 和 JSON。

对已有处理结果单独导出：

```powershell
node job_data_pipeline/export_workbook.mjs data/private/jobs/processed/my_run
```

导出后的工作簿位于：

```text
data/private/jobs/processed/my_run/outputs/merged_v1/岗位合并_处理后.xlsx
```

其中 outputs/merged_v1 是当前导出器固定使用的相对目录名。

## 五、主要输出

| 输出 | 用途 |
| --- | --- |
| 全部岗位_去重后.csv | 全部去重后记录，包括技术岗位和待复核记录 |
| 技术岗位_供Agent读取.csv | 规则初分为技术类别的岗位 |
| 技能命中证据.csv | 技能名称、维度、原文命中位置和片段 |
| 课程技能对照.csv | 各技术岗位与可用专业年级课程表的覆盖情况 |
| 去重来源映射.csv | 输入文件行与处理记录的对应关系 |
| 原始快照.jsonl | 原始字段、历史类别和历史技能记录 |
| 历史回填记录.csv | 最新快照缺失字段的历史回填来源 |
| 同内容不同ID待核查.csv | 内容相同但身份不同、没有强制合并的记录 |
| 处理报告.json | 批次计数、输入哈希、规则版本和课程来源 |
| workbook_payload.json | Excel 导出所需的结构化数据 |
| validation_report.json | 运行校验器后生成的校验报告 |

运行 Excel 导出后还会生成工作簿、预览图和导出报告。

岗位工作簿包含：

- 岗位数据。
- 处理汇总。
- 待分类。
- 非技术待复核。
- 输入清单。
- 分类变化。

在线助手默认只读取第一张岗位数据表。

技术岗位不代表人工已核验，也不代表适合本科应届生。

历史批次的记录数只描述对应数据快照。当前数量应以处理报告和在线工具结果为准，不将旧批次数字长期写成实时总量。

## 六、去重规则

1. 优先使用明确的职位唯一ID；缺失时尝试从职位详情链接提取ID。
2. 没有ID时，仅在公司、职位标题、城市和描述均完整且规范化后完全相同的情况下合并。
3. 不同明确ID即使内容相同也保留，另外输出待核查记录。
4. 同一岗位多次采集时，按采集时间、字段完整性和稳定来源顺序选择主快照。
5. 主快照空字段可以从历史非空记录回填，并记录来源。
6. 不把不同快照的职位描述拼接成一份新描述。
7. ID与链接不一致、身份冲突或关键文本缺失的记录进入待核查流程。
8. 处理记录ID标识岗位身份；Excel行号只表示当前导出文件中的位置。

不能跨文件版本将Excel行号当作永久岗位ID。

## 七、技能提取与标准化

### 离线技能提取

技能从职位标题与描述重新提取，不直接沿用旧工作簿中的历史技能字段。

处理规则包括：

- NFKC文本规范化。
- 英文词边界匹配。
- 保留C++、C#等名称中的符号。
- 同维度重叠命中优先保留较长词。
- 排除规则中明确列出的歧义短词。
- 为输出技能保存文字命中证据。
- 复用项目统一技能身份与别名规则。

词典包含11个维度，包括学历、专业、数学及技术相关维度。

学历和专业字段不作为课程技能覆盖评分。

### 在线岗位读取

在线岗位读取器要求六个基础技术维度：

- 编程语言。
- AI框架与工具。
- 前沿技术跟进。
- 算法设计能力。
- 工程化与部署。
- 综合项目开发。

表中存在对应列时，还会读取：

- 数学基础。
- 机械与机器人技能。
- 电子与控制技能。

在线读取器会对已有技能字段做标准化和部分短词边界检查，不会重新完成整套离线提取。

### 解释限制

词典命中只证明文字出现，不判断：

- 必须或优先。
- 技能熟练程度。
- 否定语义。
- 岗位职责和申请要求的区别。
- 学生是否掌握。

词典外技能可能漏提。宽泛词、职业称谓和具体技术工具也不应直接等同为学习清单。

修改技能词典或别名规则后，已有岗位和课程快照不会自动重新生成。需要重新处理、校验和发布。

## 八、岗位分类

当前规则包含以下技术类别：

- 信息技术。
- 智能制造与工业互联网。
- 大数据与云计算。
- 软件与AI应用开发。
- 数据服务与AI训练。
- 数字化实施与运维。
- 机械设计与制造。
- 电子与嵌入式硬件。

其他状态包括：

- 待分类。
- 非技术或业务方向待复核。

分类以标题职业关键词为主，描述关键词辅助。

分类结果是可复现的规则候选，不是人工标注金标准。不能仅因描述提及Python或AI，就认定该岗位是软件开发岗。

待分类不等于无关，也不等于处理失败。原始记录保留，供人工复核和规则维护。

## 九、应届生初筛

复用 app/domain/job_eligibility.py 的学历和经验字段规则。

分组为：

- eligible：字段初筛符合。
- needs_review：需要进一步确认。
- ineligible：当前规则识别出明确不符条件。

初筛不检查全部申请条件，也不因门槛不符就删除研究样本。

岗位仍可用于了解职业要求，但不能直接作为适合应届生的推荐。

## 十、课程对照

课程配置以 app/infrastructure/curriculum_registry.py 为准。

当前登记四个专业的2024级、2025级和2026级，共12组配置。

离线处理只加载本地存在的课程文件；文件缺失时会跳过对应配置。因此，本次实际参与对照的数量必须查看处理报告中的 course_versions 和 course_sources，不能默认一定是12组。

对照方法：

1. 排除学历和专业背景维度。
2. 规范化岗位及课程技能。
3. 按技能身份精确匹配。
4. 区分必修覆盖、仅选修覆盖和未找到覆盖。
5. 保存课程文件及其SHA256。

不使用大模型判断匹配，不进行语义相似评分，不生成个人能力分数。

课程名称映射及历史大纲适用性限制仍需保留。

## 十一、校验与测试

### 校验处理结果

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m job_data_pipeline.validate_outputs data/private/jobs/processed/my_run
```

包含Excel校验：

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m job_data_pipeline.validate_outputs data/private/jobs/processed/my_run --require-excel
```

校验内容包括：

- 输入、去重和分类数量关系。
- 原始输入文件哈希。
- 来源映射数量。
- 技能命中文字位置。
- 课程覆盖分组数量。
- 在线技能规则兼容性。
- Excel内容与导出数据一致性。
- 在线岗位读取器兼容性。

当前校验器核验原始文件时使用默认目录 data/private/jobs。使用自定义输入目录处理的批次，需要先调整校验器的来源路径支持，不能直接认为已经兼容。

校验通过不代表分类准确率、技能语义正确率或岗位适用性已经人工确认。

### 流水线单元测试

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_job_pipeline.py -v
```

### 全部业务回归测试

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

测试使用虚构或临时数据，不调用模型。

## 十二、本地处理结果与在线助手

当前聊天数据源已经指向合并后的岗位工作簿：

```text
data/private/jobs/processed/merged_v1/outputs/merged_v1/岗位合并_处理后.xlsx
```

路径由 app/infrastructure/job_dataset.py 中的 JOB_FILE 指定。

生成新的my_run目录不会自动改变JOB_FILE。

岗位详情查询使用文件名、文件SHA256和行号确认数据快照。文件更新后，旧行号不能直接用于新文件，应重新查询。

## 十三、通过私有Storage发布数据

Render部署不携带Git忽略的data/private目录。

当前流程：

```text
本地处理与校验
    ↓
上传到Supabase私有Bucket
    ↓
Render启动时下载
    ↓
保存成现有程序需要的本地文件名
    ↓
Agent读取并查询
```

默认Bucket：

```text
career-agent-data
```

岗位对象路径：

```text
jobs/processed/merged_v1/outputs/merged_v1/jobs_merged.xlsx
```

论文对象路径：

```text
documents/research_paper.docx
```

课程对象放在courses目录中，例如：

```text
courses/ai_2024_kecheng.xlsx
courses/data_2025_kecheng.xlsx
courses/jiqiren_2026_kecheng.xlsx
courses/jixie_2024_kecheng.xlsx
```

实际文件名必须符合 app/infrastructure/private_data.py 的匹配规则。

下载器只选择课程匹配表，不读取jineng统计表。课程表至少需要：

- 课程名称。
- 学分。
- 技能关键词。
- 是否必修。

中文本地文件名由课程注册配置决定，不需要为了云端英文名称修改现有查询逻辑。

服务启动时下载依赖以下环境变量：

```dotenv
SUPABASE_URL=
SUPABASE_SECRET_KEY=
SUPABASE_STORAGE_AUTH_TOKEN=
SUPABASE_STORAGE_BUCKET=career-agent-data
DOWNLOAD_PRIVATE_DATA=true
```

其中密钥和授权令牌只由后端使用，不出现在网页配置或公开仓库中。

当前实现会在启用下载的每次启动时重新获取文件，不会定时自动同步。更新Bucket文件后，需要重新部署或重启服务才能加载新数据。

## 十四、发布新岗位数据的顺序

1. 保留原始输入和上一份处理快照。
2. 使用新的输出目录运行处理。
3. 完成CSV/JSON校验。
4. 导出并校验Excel。
5. 确认岗位数量、分类变化和技能证据。
6. 将最终工作簿上传到约定的私有Storage对象路径。
7. 重新部署或重启Render。
8. 更新数据批次记录，保留回退所需的上一份文件。

公开网站不需要上传原始招聘快照、全部审计CSV和预览图片。

## 十五、资料保护与当前限制

- 原始岗位、招聘人员信息、完整快照和审计结果保留在私有目录或受控存储中。
- 不将真实数据、密钥、运行日志、node_modules或虚拟环境提交GitHub。
- 岗位分类与技能提取仍需要人工抽样核验。
- 课程对照只评价资料中的技能覆盖，不评价学生能力。
- 原始数据和课程表变化后，需要重新生成相应结果。
- 启动下载目前是逐文件执行，并非整个数据集的事务化版本切换。
- Render本地会话和RAG缓存的持久化问题需要单独解决。
- 一键脚本和Excel导出仍有本机运行环境依赖，跨设备使用时需要配置Node.js及导出库。
