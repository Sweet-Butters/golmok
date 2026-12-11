$ErrorActionPreference = 'Stop'
node (Join-Path $PSScriptRoot 'export_browser_store.mjs')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
