param(
    [string]$OutputDirectory = "",
    [switch]$SkipExcel
)
$ErrorActionPreference = 'Stop'
$pipelineRoot = $PSScriptRoot
$projectRoot = Split-Path -Parent $pipelineRoot
$pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $pythonPath)) { throw '请先建立项目.venv并安装requirements.txt中的依赖。' }
if (!$OutputDirectory) {
    $runName = 'run_' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ')
    $OutputDirectory = Join-Path $projectRoot ('data/private/jobs/processed/' + $runName)
}
& $pythonPath -B -X utf8 (Join-Path $pipelineRoot 'process_jobs.py') --output-dir $OutputDirectory
if ($LASTEXITCODE -ne 0) { throw '岗位处理失败，未执行Excel导出。' }
if (!$SkipExcel) {
    $nodePath = Get-Command node -ErrorAction SilentlyContinue
    if ($nodePath) {
        & $nodePath.Source (Join-Path $pipelineRoot 'export_workbook.mjs') $OutputDirectory
    } else {
        $runtimeNode = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1218-836-0_26.1218.836.0_x64__3k8sg7r9htsxt/dependencies/node/bin/node.exe'
        if (!(Test-Path -LiteralPath $runtimeNode)) { throw 'CSV处理已完成；Excel导出需要Node.js和@oai/artifact-tool。可以使用-SkipExcel。' }
        & $runtimeNode (Join-Path $pipelineRoot 'export_workbook.mjs') $OutputDirectory
    }
    if ($LASTEXITCODE -ne 0) { throw 'CSV处理已完成，但Excel导出失败。' }
}
$validationArgs = @('-B','-X','utf8',(Join-Path $pipelineRoot 'validate_outputs.py'),$OutputDirectory)
if (!$SkipExcel) { $validationArgs += '--require-excel' }
& $pythonPath @validationArgs
if ($LASTEXITCODE -ne 0) { throw '输出校验失败，请检查报告。' }
Write-Output ('处理结果：' + $OutputDirectory)
