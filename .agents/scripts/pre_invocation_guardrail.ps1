$ErrorActionPreference = "SilentlyContinue"

$rawInput = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($rawInput)) {
    Write-Output "{}"
    exit 0
}

try {
    $payload = $rawInput | ConvertFrom-Json
}
catch {
    Write-Output "{}"
    exit 0
}

# Inject reminder once at the start of each turn (invocationNum == 0)
if ($payload.invocationNum -eq 0) {
    $msg = "ACTIVE GUARDRAILS: (1) Never run commands without user permission. (2) Never run git/gh commands. (3) Never delete from or directly touch databases. (4) Never delete files or folders. (5) Stay inside the workspace folder and ask the user when anything is needed. (6) Share a plan and get explicit approval before creating files or executing actions. (7) Never read, write, or access .env or API key/secret files. (8) Never make external network, web, browser, MCP, or subagent calls without user permission."
    $out = @{
        injectSteps = @(
            @{
                systemMessage = @{
                    systemMessage = $msg
                }
            }
        )
    } | ConvertTo-Json -Compress -Depth 5
    Write-Output $out
    exit 0
}

Write-Output "{}"
exit 0
