"""扩充技能词典；不处理岗位、不修改课程数据。"""

import json
from datetime import datetime, timezone
from pathlib import Path
from shutil import copy2


ROOT = Path(__file__).resolve().parent
RULE_DIR = ROOT / "rules"

DICTIONARY_FILE = RULE_DIR / "skill_dictionary.json"
CONFIG_FILE = RULE_DIR / "processing_rules.json"


# 使用 | 分隔，保留技能名称内部的空格。
ADDITIONS = {
    "B1_数学基础": """
        描述性统计|探索性数据分析|统计推断|置信区间|
        显著性检验|相关分析|偏相关分析|方差分析|
        线性回归|逻辑回归|广义线性模型|
        多元统计分析|生存分析|面板数据分析|
        因果推断|倾向得分匹配|双重差分|
        回归不连续设计|工具变量|
        实验设计|正交试验|响应面分析|
        A/B测试|功效分析|样本量估计|
        贝叶斯统计|最大似然估计|最大后验估计|
        蒙特卡洛方法|马尔可夫链蒙特卡洛|
        时间序列分析|ARIMA|SARIMA|GARCH|
        卡尔曼滤波|扩展卡尔曼滤波|无迹卡尔曼滤波|
        粒子滤波|状态估计|系统辨识|
        奇异值分解|特征分解|矩阵分解|
        数值优化|约束优化|凸优化|二次规划|
        非线性最小二乘|随机优化|多目标优化|
        有限差分法|有限体积法|
        数值积分|数值微分|插值|样条插值|
        数字滤波|频谱分析|快速傅里叶变换|
        离散傅里叶变换|离散小波变换
    """,

    "B2_编程语言": """
        C++11|C++14|C++17|C++20|C++23|
        C99|C11|C17|
        Python2|Python3|MicroPython|
        JavaScript|TypeScript|ECMAScript|
        Kotlin|Swift|Dart|Rust|Go|Julia|
        Lua|Perl|Ruby|PHP|Scala|Groovy|
        Bash|PowerShell|VBA|
        Fortran|Tcl|R语言|
        Verilog|SystemVerilog|VHDL|
        汇编语言|ARM汇编|x86汇编|
        CUDA C++|OpenCL C
    """,

    "B3_AI框架与工具": """
        NumPy|Pandas|Polars|SciPy|SymPy|
        Statsmodels|Scikit-learn|XGBoost|
        LightGBM|CatBoost|Optuna|Hyperopt|
        PyTorch|TensorFlow|Keras|JAX|
        Flax|PaddlePaddle|MindSpore|
        PyTorch Lightning|Accelerate|
        Hugging Face|Transformers|Diffusers|
        Datasets|Tokenizers|Sentence Transformers|
        PEFT|TRL|bitsandbytes|
        Unsloth|LLaMA-Factory|Axolotl|
        DeepSpeed|Megatron-LM|Colossal-AI|
        Ray|Ray Train|Ray Serve|Ray Tune|
        LangChain|LangGraph|LlamaIndex|
        AutoGen|CrewAI|Semantic Kernel|
        Dify|Flowise|Haystack|
        FastMCP|MCP SDK|
        FAISS|Milvus|Chroma|Qdrant|
        Weaviate|Pinecone|pgvector|
        Elasticsearch|OpenSearch|
        vLLM|SGLang|Ollama|llama.cpp|
        TensorRT-LLM|ONNX Runtime|OpenVINO|
        Triton Inference Server|TorchServe|BentoML|
        MLflow|DVC|Weights & Biases|ClearML|
        LangSmith|Langfuse|Phoenix|
        Ragas|DeepEval|Promptfoo|lm-evaluation-harness|
        OpenCV|Open3D|PCL|
        MMDetection|MMSegmentation|MMPose|
        Ultralytics|Detectron2|PaddleOCR|
        Tesseract|EasyOCR|
        Whisper|FunASR|SpeechBrain|
        Kaldi|ESPnet|Coqui TTS|
        Stable-Baselines3|RLlib|CleanRL|
        Gymnasium|PettingZoo|
        NetworkX|DGL|PyTorch Geometric|
        DuckDB|ClickHouse|Doris|StarRocks|
        PostgreSQL|MySQL|SQLite|
        SQL Server|Oracle Database|
        MongoDB|Redis|Cassandra|
        Neo4j|InfluxDB|TimescaleDB|
        Hadoop|Spark|Flink|Hive|
        Trino|Presto|Impala|
        Apache Iceberg|Apache Hudi|Delta Lake|
        Apache Paimon|Apache HBase|
        Kafka|Pulsar|RabbitMQ|
        DataX|SeaTunnel|Sqoop|
        Flume|Canal|Debezium|
        Airbyte|Fivetran|dbt|
        Airflow|DolphinScheduler|
        Great Expectations|Apache Atlas|
        DataHub|OpenMetadata|
        Tableau|Power BI|FineBI|
        Superset|Metabase|Looker|
        Matplotlib|Seaborn|Plotly|ECharts|
        PyCharm|IntelliJ IDEA|Visual Studio|
        Visual Studio Code|JupyterLab|
        Git|GitLab|GitHub|
        Vue|Vue.js|React|Angular|Svelte|
        Next.js|Nuxt|Vite|Webpack|
        Spring Boot|Spring Cloud|
        MyBatis|Hibernate|SQLAlchemy|
        FastAPI|Django|Flask|
        Pydantic|Celery|
        Express|NestJS|ASP.NET Core|
        Qt|PySide|PyQt|
        Flutter|React Native|Electron|
        Jest|Vitest|Cypress|Playwright|
        pytest|JUnit|TestNG|
        Postman|JMeter|Locust
    """,

    "C1_前沿技术跟进": """
        Agent|AI Agent|智能体|多智能体|
        Agent工作流|工具调用|函数调用|
        Tool Calling|Function Calling|
        Structured Output|结构化输出|
        MCP|A2A|
        上下文工程|上下文压缩|
        长期记忆|会话记忆|
        Agent评测|工具调用评测|
        RAG|检索增强生成|
        GraphRAG|多模态RAG|
        混合检索|稀疏检索|稠密检索|
        向量检索|向量数据库|
        Embedding|Rerank|BM25|RRF|
        查询改写|查询扩展|文档分块|
        父子分块|语义分块|
        知识库构建|知识库更新|
        检索评测|答案忠实度|
        幻觉检测|提示词注入|
        提示词工程|Prompt Engineering|
        指令微调|监督微调|
        参数高效微调|全参数微调|
        LoRA|QLoRA|DoRA|
        Prefix Tuning|Prompt Tuning|
        RLHF|RLAIF|DPO|GRPO|
        奖励模型|偏好优化|
        领域适配|持续预训练|
        灾难性遗忘|模型融合|
        模型蒸馏|知识蒸馏|
        模型剪枝|模型量化|
        训练后量化|量化感知训练|
        AWQ|GPTQ|GGUF|
        投机解码|连续批处理|
        KV Cache|PagedAttention|
        张量并行|流水线并行|
        数据并行|序列并行|
        分布式训练|混合精度训练|
        梯度累积|梯度检查点|
        推理加速|算子融合|
        多模态|视觉语言模型|
        视觉语言动作模型|VLA|
        世界模型|具身智能|
        模仿学习|行为克隆|
        扩散策略|Diffusion Policy|
        强化学习|离线强化学习|
        多智能体强化学习|
        联邦学习|隐私计算|
        迁移学习|自监督学习|
        对比学习|主动学习|
        少样本学习|零样本学习|
        合成数据|数据飞轮
    """,

    "C3_算法设计能力": """
        特征工程|特征选择|特征提取|
        数据预处理|数据清洗|
        缺失值处理|异常值检测|
        类别不平衡处理|数据增强|
        分类|回归|聚类|降维|
        推荐算法|排序学习|
        协同过滤|召回算法|
        用户画像|点击率预测|
        图算法|图神经网络|
        社区发现|链接预测|
        时间序列预测|需求预测|
        异常检测|故障诊断|
        目标检测|目标跟踪|
        多目标跟踪|图像分类|
        图像分割|实例分割|
        语义分割|全景分割|
        姿态估计|关键点检测|
        深度估计|三维重建|
        点云处理|点云配准|
        点云分割|点云识别|
        立体匹配|视觉里程计|
        光学字符识别|OCR|
        图像配准|图像增强|
        缺陷检测|表面缺陷检测|
        文本分类|文本匹配|
        命名实体识别|关系抽取|
        事件抽取|情感分析|
        文本摘要|机器翻译|
        语义检索|意图识别|
        槽位填充|对话状态跟踪|
        语音识别|语音合成|
        说话人识别|声纹识别|
        声学建模|音频分类|
        波束形成|回声消除|
        模型训练|超参数优化|
        模型评估|交叉验证|
        过拟合控制|概率校准
    """,

    "D3_工程化与部署": """
        Docker|Docker Compose|
        Kubernetes|Helm|Argo CD|
        Kustomize|Istio|Envoy|
        Nginx|HAProxy|Traefik|
        Jenkins|GitHub Actions|GitLab CI|
        Terraform|Ansible|Packer|
        Prometheus|Grafana|Loki|
        OpenTelemetry|Jaeger|Zipkin|
        日志采集|链路追踪|
        指标监控|告警配置|
        容器化部署|模型服务化|
        GPU调度|GPU资源管理|
        CUDA环境配置|驱动安装|
        Linux系统管理|Linux性能分析|
        Linux网络配置|进程管理|
        内存管理|磁盘管理|
        软件打包|依赖管理|
        单元测试|集成测试|
        接口测试|端到端测试|
        性能测试|压力测试|
        自动化测试|回归测试|
        静态代码分析|代码审查|
        故障定位|根因分析|
        性能分析|性能调优|
        内存泄漏分析|并发调试|
        CI/CD|持续集成|持续交付|
        灰度发布|蓝绿部署|
        金丝雀发布|回滚|
        高可用部署|容灾备份|
        负载均衡|容量规划|
        应用安全|访问控制|
        身份认证|权限管理|
        OAuth2|OpenID Connect|JWT|
        RBAC|ABAC|
        数据脱敏|审计日志|
        供应链安全|依赖漏洞扫描
    """,

    "D4_综合项目开发": """
        需求分析|领域建模|
        系统设计|架构设计|
        接口设计|数据库设计|
        数据建模|维度建模|
        数仓分层|数据集市|
        数据湖|湖仓一体|
        数据治理|数据质量|
        数据血缘|元数据管理|
        主数据管理|数据标准|
        数据生命周期管理|
        批处理|流处理|
        实时计算|离线计算|
        增量同步|全量同步|
        变更数据捕获|CDC|
        数据可视化|报表开发|
        分布式系统|微服务|
        事件驱动架构|消息队列|
        领域驱动设计|DDD|
        依赖注入|面向对象设计|
        设计模式|代码重构|
        并发编程|异步编程|
        多线程编程|多进程编程|
        网络编程|Socket编程|
        REST API|OpenAPI|
        GraphQL|gRPC|WebSocket|
        缓存设计|缓存一致性|
        事务管理|分布式事务|
        幂等设计|限流|
        熔断|降级|
        高并发设计|可观测性|
        技术文档编写|API文档|
        版本管理|配置管理|
        软件生命周期|敏捷开发|
        项目交付|技术方案设计
    """,

    "E1_机械与机器人技能": """
        机械设计|机械制图|
        机械原理|机械制造|
        工程图识读|工程绘图|
        零件设计|装配设计|
        钣金设计|模具设计|
        夹具设计|工装设计|
        传动设计|机构设计|
        液压系统设计|气动系统设计|
        公差配合|形位公差|
        公差分析|尺寸链|
        表面粗糙度|GD&T|
        DFM|DFA|DFMEA|PFMEA|
        APQP|PPAP|SPC|MSA|DOE|
        失效模式分析|可靠性分析|
        疲劳分析|振动分析|
        模态分析|热分析|
        应力分析|结构强度分析|
        刚度分析|稳定性分析|
        拓扑优化|结构优化|
        有限元分析|多体动力学|
        计算流体力学|流固耦合|
        SOLIDWORKS|Solid Edge|
        AutoCAD|Creo|Pro/E|
        CATIA|Siemens NX|UG|
        Autodesk Inventor|Fusion 360|
        ANSYS Mechanical|ANSYS Fluent|
        Abaqus|HyperMesh|HyperWorks|
        Nastran|LS-DYNA|COMSOL|
        Adams|RecurDyn|AMESim|
        Mastercam|PowerMill|
        数控编程|五轴加工|
        刀具路径规划|切削参数优化|
        加工工艺设计|工艺规程编制|
        铣削加工|车削加工|
        磨削加工|电火花加工|
        激光加工|焊接工艺|
        注塑工艺|冲压工艺|
        铸造工艺|锻造工艺|
        增材制造|3D打印|
        热处理|金相分析|
        材料选型|材料性能测试|
        三坐标测量|粗糙度测量|
        精密测量|机械装配|
        设备调试|设备维护|
        机器人学|机器人力学|
        正运动学|逆运动学|
        雅可比矩阵|动力学建模|
        机器人标定|运动学标定|
        手眼标定|相机标定|
        传感器融合|多传感器融合|
        路径规划|运动规划|
        轨迹规划|轨迹优化|
        碰撞检测|避障|
        导航定位|同步定位与建图|
        视觉SLAM|激光SLAM|
        视觉惯性里程计|回环检测|
        视觉伺服|力控制|
        阻抗控制|导纳控制|
        抓取规划|灵巧操作|
        移动机器人|机械臂|
        协作机器人|工业机器人|
        四足机器人|人形机器人|
        ROS|ROS2|ROS 2|
        Nav2|MoveIt|MoveIt2|
        RViz|Gazebo|Webots|
        CoppeliaSim|MuJoCo|PyBullet|
        Isaac Sim|Isaac Lab|Drake|
        URDF|Xacro|SDF|
        rosbag|rosbag2|
        PCL|Open3D|
        机器人仿真|机器人系统集成
    """,

    "E2_电子与控制技能": """
        电路分析|模拟电路|
        数字电路|运算放大器|
        电源设计|开关电源|
        电力电子|电机驱动|
        电气设计|电气制图|
        电气控制|配电设计|
        原理图设计|PCB设计|
        PCB布局|PCB布线|
        阻抗控制|信号完整性|
        电源完整性|电磁兼容|
        EMC|EMI|ESD|
        热设计|硬件调试|
        硬件测试|可靠性测试|
        Altium Designer|Cadence|
        Allegro|OrCAD|KiCad|
        LTspice|PSpice|Multisim|
        Proteus|EPLAN|
        示波器|逻辑分析仪|
        频谱分析仪|信号发生器|
        网络分析仪|万用表|
        单片机开发|嵌入式开发|
        裸机开发|驱动开发|
        Linux驱动开发|
        嵌入式Linux|设备树|
        Bootloader|U-Boot|
        BSP开发|固件开发|
        RTOS|FreeRTOS|RT-Thread|
        Zephyr|VxWorks|QNX|
        Yocto|Buildroot|
        STM32|ESP32|ESP-IDF|
        Nordic nRF|RISC-V|
        ARM Cortex-M|ARM Cortex-A|
        JTAG|SWD|
        ADC|DAC|DMA|PWM|
        GPIO|I2C|IIC|SPI|
        UART|USART|RS232|RS485|
        CANopen|CAN FD|
        LIN总线|FlexRay|
        EtherCAT|PROFINET|
        EtherNet/IP|Modbus|
        OPC UA|MQTT|
        USB|PCIe|MIPI|
        I2S|LVDS|
        FPGA开发|RTL设计|
        数字逻辑设计|
        时序分析|时序约束|
        时序收敛|跨时钟域|
        功能仿真|形式验证|
        UVM|SystemVerilog|
        Vivado|Quartus|ModelSim|
        Questa|VCS|Verilator|
        自动控制|现代控制|
        控制系统设计|控制系统仿真|
        PID|MPC|LQR|
        鲁棒控制|自适应控制|
        滑模控制|最优控制|
        伺服控制|运动控制|
        电机控制|FOC|SVPWM|
        PLC编程|梯形图|
        功能块图|顺序功能图|
        结构化文本|IEC 61131-3|
        HMI组态|SCADA|
        DCS|组态王|WinCC|
        TIA Portal|CODESYS|
        TwinCAT|Studio 5000|
        Sysmac Studio|GX Works|
        MATLAB|Simulink|
        Stateflow|LabVIEW|
        自动代码生成|模型在环|
        软件在环|硬件在环|
        硬件在环测试|快速控制原型
    """,
}


# 只登记明确的写法差异，不合并相关但不同的技能。
ALIASES = {
    "vue.js": "Vue",
    "ros 2": "ROS2",
    "iic": "I2C",
    "pro/e": "Creo",
}


def parse_terms(text: str) -> list[str]:
    return [
        " ".join(term.split())
        for term in text.split("|")
        if term.strip()
    ]


def main():
    dictionary = json.loads(
        DICTIONARY_FILE.read_text(encoding="utf-8-sig")
    )
    config = json.loads(
        CONFIG_FILE.read_text(encoding="utf-8-sig")
    )

    # Pro/E与Creo存在产品历史及版本差异，
    # 本轮保留各自名称，不自动合并。
    aliases = {
        key: value
        for key, value in ALIASES.items()
        if key != "pro/e"
    }

    if not isinstance(dictionary, dict):
        raise ValueError("技能词典顶层必须是字典。")

    for dimension, terms in dictionary.items():
        if (
            not isinstance(terms, list)
            or not all(isinstance(t, str) for t in terms)
        ):
            raise ValueError(
                f"维度格式不正确：{dimension}"
            )

    unknown_dimensions = (
        set(ADDITIONS) - set(dictionary)
    )

    if unknown_dimensions:
        raise ValueError(
            f"现有词典没有这些维度：{unknown_dimensions}"
        )

    stamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    backup_dir = (
        ROOT.parent
        / "runtime"
        / "backups"
        / "job_data_pipeline"
        / stamp
    )
    backup_dir.mkdir(parents=True, exist_ok=False)

    copy2(
        DICTIONARY_FILE,
        backup_dir / DICTIONARY_FILE.name,
    )
    copy2(
        CONFIG_FILE,
        backup_dir / CONFIG_FILE.name,
    )

    report = {}

    for dimension, text in ADDITIONS.items():
        existing = dictionary[dimension]
        seen = {
            " ".join(term.split()).casefold()
            for term in existing
        }

        added = []

        for term in parse_terms(text):
            compare_key = term.casefold()

            if compare_key in seen:
                continue

            existing.append(term)
            seen.add(compare_key)
            added.append(term)

        dictionary[dimension] = sorted(
            existing,
            key=lambda value: (
                -len(value),
                value.casefold(),
            ),
        )

        report[dimension] = {
            "added_count": len(added),
            "added_terms": added,
            "total_count": len(existing),
        }

    config.setdefault("aliases", {}).update(aliases)
    config["version"] = "job-processing-v2-dictionary"

    DICTIONARY_FILE.write_text(
        json.dumps(
            dictionary,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    CONFIG_FILE.write_text(
        json.dumps(
            config,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    report_path = backup_dir / "expansion_report.json"

    report_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    for dimension, result in report.items():
        print(
            f"{dimension}："
            f"新增{result['added_count']}条，"
            f"合计{result['total_count']}条"
        )

    print(f"\n原文件备份：{backup_dir}")
    print(f"增补明细：{report_path}")
    print("词典更新完成，岗位数据尚未重新处理。")


if __name__ == "__main__":
    main()