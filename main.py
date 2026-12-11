#导入创建后端应用所需的类
from fastapi import FastAPI
#创建应用，设置接口文档的标题为“高校AI职业问答助手”
app = FastAPI(title='高校AI职业问答助手')
#规定浏览器访问/health时，由下面的函数处理
@app.get("/health")
#定义处理请求的函数
def health():
    #返回一个字典，FastAPI会将它转换为JSON数据
    return {"status":"ok","message":"后端运行正常"}
