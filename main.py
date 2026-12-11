#导入创建后端应用所需的类
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
#创建应用，设置接口文档的标题为“高校AI职业问答助手”
app = FastAPI(title='高校AI职业问答助手')
#规定浏览器访问/health时，由下面的函数处理
@app.get("/health")
#定义处理请求的函数
def health():
    #返回一个字典，FastAPI会将它转换为JSON数据
    return {"status":"ok","message":"后端运行正常"}


@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>高校 AI 职业问答助手</title>
    </head>
    <body>
        <h1>高校 AI 职业问答助手</h1>
        <p>帮助你了解高校课程与企业岗位的供需匹配。</p>
        <p>服务已上线，问答功能正在建设中。</p>
        <a href="/docs">查看接口文档</a>
    </body>
    </html>
    """
