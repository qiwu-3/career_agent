"""Prepare editable rules by reading legacy constants with AST, never executing old scripts."""
import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
legacy=Path('C:/Users/13913/Desktop/统计建模大赛本科生组/数据及其他/代码/数据预处理/jiebaweidu.py')
tree=ast.parse(legacy.read_text(encoding='utf-8-sig'))
keywords=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='DIMENSION_KEYWORDS' for t in n.targets))
selected=['A1_学历层次','A2_专业领域','B1_数学基础','B2_编程语言','B3_AI框架与工具','C1_前沿技术跟进','C3_算法设计能力','D3_工程化与部署','D4_综合项目开发']
keywords={k:keywords[k] for k in selected}
keywords['E1_机械与机器人技能']='机械设计 机械制图 机械原理 理论力学 材料力学 工程力学 流体力学 热力学 传热学 尺寸标注 公差配合 形位公差 表面粗糙度 金属切削 数控编程 工艺设计 夹具设计 工艺规程 热处理 金相分析 材料选型 液压传动 气压传动 机电一体化 有限元分析 优化设计 可靠性设计 机器人学 机器人控制 机器人编程 机器人仿真 运动学 动力学 轨迹规划 运动规划 路径规划 SLAM ROS ROS2 MoveIt Gazebo URDF SolidWorks AutoCAD Creo CATIA UG NX ANSYS Abaqus COMSOL Mastercam CAXA CNC CAD CAE CAM GD&T LabVIEW 机械装配 设备调试 3D打印 增材制造 激光加工 电火花加工 PLC 运动控制 伺服控制 步进电机 西门子 三菱 欧姆龙 TIA Portal'.split(' ')
# Multiword technical names stay intact.
keywords['E1_机械与机器人技能']=[s for s in keywords['E1_机械与机器人技能'] if s not in {'TIA','Portal'}]+['TIA Portal']
keywords['E2_电子与控制技能']='电路分析 模拟电路 数字电路 运算放大器 单片机 嵌入式系统 嵌入式开发 自动控制 控制工程 现代控制 PID 电机控制 信号处理 数字信号处理 传感器 测试技术 PCB FPGA Verilog VHDL SystemVerilog STM32 ARM DSP FreeRTOS RTOS I2C SPI UART CAN EtherCAT Modbus TCP/IP 示波器 万用表 逻辑分析仪 Altium Designer KiCad 电气设计 电气制图 电气控制 EPLAN 电力电子'.split(' ')
keywords['E2_电子与控制技能']=[s for s in keywords['E2_电子与控制技能'] if s not in {'Altium','Designer'}]+['Altium Designer']
keywords['B3_AI框架与工具']+=['NumPy','Pandas','SciPy','PyCharm','Dify','vLLM','Ollama','Milvus','FAISS','Chroma','MySQL','PostgreSQL','SQLite','Redis','MongoDB','Hadoop','Hive','Flink','Kafka','Spark','HALCON','VisionPro']
keywords['C1_前沿技术跟进']+=['RAG','Agent','MCP','具身智能','检索增强生成','Function Calling','Tool Calling','LangGraph','SFT','模型评测']
keywords['C3_算法设计能力']+=['机器学习','深度学习','计算机视觉','模式识别','自然语言处理','数据分析','数据清洗','特征工程','回归分析','分类','聚类','目标检测','图像分割','模型训练']
# Keep old dimension names for compatibility but separate new engineering dimensions.
keywords={k:sorted(set(v),key=lambda s:(-len(s),s)) for k,v in keywords.items()}
(root:=ROOT/'rules').mkdir(exist_ok=True)
(root/'skill_dictionary.json').write_text(json.dumps(keywords,ensure_ascii=False,indent=2),encoding='utf8')
classes={
 '1':{'name':'信息技术类','title':['算法','机器学习','深度学习','自然语言处理','NLP','信息安全','网络工程','网络安全','硬件维护','IT技术支持'],'body':['算法设计','机器学习','信息安全','网络架构']},
 '2':{'name':'智能制造与工业互联网类','title':['机器人','机器视觉','工业视觉','工业互联网','PLC','运动控制','自动化工程','电气工程','电气设计','MES','数字孪生','智能制造'],'body':['工业机器人','PLC','运动控制','工业互联网','MES系统']},
 '3':{'name':'大数据与云计算类','title':['大数据','数据仓库','数据开发','数据工程','数据分析','ETL','云计算','云平台','云原生','算力','MLOps','推理加速'],'body':['数据仓库','ETL','Hadoop','Spark','Flink','云计算']},
 '4':{'name':'软件与AI应用开发类','title':['开发','软件','前端','后端','全栈','Java','Python','C++','C#','.NET','大模型应用','AI应用','智能体','Agent','RAG','程序员','移动端','嵌入式软件'],'body':['软件开发','后端开发','前端开发','软件工程','API开发']},
 '5':{'name':'数据服务与AI训练类','title':['数据标注','数据审核','数据采集','数据清洗','AI训练师','人工智能训练师','语料','模型评测','AI评测','提示词','数据治理'],'body':['数据标注','数据审核','语料库建设','人工智能训练师']},
 '6':{'name':'数字化实施与运维类','title':['运维','实施','ERP','CRM','PLM','数字化咨询','数字化转型','部署工程师','系统集成','交付工程师'],'body':['系统实施','ERP','CRM','系统运维','软件交付']},
 '7':{'name':'机械设计与制造类','title':['机械','机电','结构工程','结构设计','工艺工程','制造工程','数控','模具','钳工','装配','加工中心','CNC','设备工程','材料工程','CAE','有限元'],'body':['机械设计','SolidWorks','机械制图','AutoCAD','公差配合','机械制造','数控编程']},
 '8':{'name':'电子与嵌入式硬件类','title':['嵌入式','硬件','电子工程','电子设计','电路设计','FPGA','单片机','PCB','射频','集成电路'],'body':['PCB','FPGA','STM32','模拟电路','数字电路','电路设计']},
}
config={'version':'job-processing-v1','categories':classes,'title_weight':8,'body_weight':1,'min_body_score':3,'min_margin':2,
 'nontechnical_titles':['销售','客服','行政','人事','财务','会计','出纳','运营','主播','直播','采购','前台','文员','产品经理','市场推广','营销','商务拓展','普工','保洁','保安','司机'],
 'ambiguous_skills_excluded':['图','树','栈','迭代','PR','OI','DP','CV','SSM','Yi','Pattern','Requests','Echo','GoogLeNetX'],
 'aliases':{'python2':'Python','python3':'Python','c语言':'C','ansi c':'C','cpp':'C++','golang':'Go','sklearn':'Scikit-learn','scikit-learn':'Scikit-learn','k8s':'Kubernetes','pytorch':'PyTorch','tensorflow':'TensorFlow','huggingface':'Hugging Face','transformers':'Transformers'},
 'rules_source':'Skill vocabulary adapted from legacy jiebaweidu.py using AST; corrected boundaries and added engineering terms. Categories 1-6 retain historic names, 7-8 extend engineering scope. All classifications are deterministic candidates, not manual truth.'}
(root/'processing_rules.json').write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding='utf8')
print('规则已生成',len(keywords),'技能维度',sum(map(len,keywords.values())),'词条')
