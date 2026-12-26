# Run in a Windows developer shell with Blood, Clang and the Windows SDK.
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    blood pkg fetch
    if ($LASTEXITCODE) { throw 'Could not fetch and verify locked Blood dependencies' }
    New-Item -ItemType Directory -Force build,dist | Out-Null
    blood build --release --opt z -o build\Bloodmail-package.exe
    if ($LASTEXITCODE) { throw 'Blood compilation failed' }
    clang -O2 tools\embed-icon.c -o build\embed-icon.exe
    if ($LASTEXITCODE) { throw 'Could not build the icon utility' }
    & .\build\embed-icon.exe build\Bloodmail-package.exe assets\bloodmail.ico
    if ($LASTEXITCODE) { throw 'Could not embed the Windows app icon' }
    $reply = '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' |
        & .\build\Bloodmail-package.exe --mcp --demo | ConvertFrom-Json
    if ($reply.result.tools.name -notcontains 'mail_search') { throw 'MCP smoke test failed' }
    Move-Item -Force build\Bloodmail-package.exe dist\Bloodmail.exe
    Get-Item dist\Bloodmail.exe | Select-Object FullName,Length
} finally {
    Pop-Location
}
