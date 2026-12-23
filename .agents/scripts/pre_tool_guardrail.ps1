$ErrorActionPreference = "Stop"

function Send-Decision {
    param(
        [string]$Decision,
        [string]$Reason
    )
    $out = @{
        decision = $Decision
        reason   = $Reason
    } | ConvertTo-Json -Compress
    Write-Output $out
    exit 0
}

try {
    $rawInput = [Console]::In.ReadToEnd()
    if ([string]::IsNullOrWhiteSpace($rawInput)) {
        Send-Decision -Decision "force_ask" -Reason "Empty hook input; requiring explicit user approval."
    }
    $payload = $rawInput | ConvertFrom-Json
}
catch {
    Send-Decision -Decision "force_ask" -Reason "Failed to parse hook input; requiring explicit user approval."
}

$toolName = ""
if ($payload.toolCall -and $payload.toolCall.name) {
    $toolName = $payload.toolCall.name.ToString().ToLower()
}
$argsObj = $payload.toolCall.args

# Collect allowed root paths (workspace + artifact directory)
$allowedRoots = @()
if ($payload.workspacePaths) {
    foreach ($wp in $payload.workspacePaths) {
        if ($wp) {
            try { $allowedRoots += [System.IO.Path]::GetFullPath($wp.ToString()).TrimEnd('\', '/') } catch {}
        }
    }
}
if ($payload.artifactDirectoryPath) {
    try { $allowedRoots += [System.IO.Path]::GetFullPath($payload.artifactDirectoryPath.ToString()).TrimEnd('\', '/') } catch {}
}

function Test-PathInsideWorkspace {
    param([string]$TargetPath)
    if ([string]::IsNullOrWhiteSpace($TargetPath)) { return $true }
    try {
        $resolved = [System.IO.Path]::GetFullPath($TargetPath).TrimEnd('\', '/')
    }
    catch {
        return $false
    }
    foreach ($root in $allowedRoots) {
        if ($resolved.Equals($root, [System.StringComparison]::OrdinalIgnoreCase) -or
            $resolved.StartsWith("$root\", [System.StringComparison]::OrdinalIgnoreCase) -or
            $resolved.StartsWith("$root/", [System.StringComparison]::OrdinalIgnoreCase)) {
            return $true
        }
    }
    return $false
}

# 1. Block any explicit delete tool
if ($toolName -match "delete|remove|unlink") {
    Send-Decision -Decision "deny" -Reason "Blocked by guardrail: File or resource deletion is strictly prohibited."
}

function Test-IsSecretPath {
    param([string]$TargetPath)
    if ([string]::IsNullOrWhiteSpace($TargetPath)) { return $false }
    $fileName = [System.IO.Path]::GetFileName($TargetPath)
    if ($fileName -match "(?i)^\.env\.(example|template|sample)$") { return $false }
    if ($fileName -match "(?i)(^\.env(\..+)?$|secret|api[_-]?key|credentials.*\.json$|\.(pem|key)$)") {
        return $true
    }
    return $false
}

# 2. Check path boundary and secret/.env files for file and search tools
$pathProps = @("Path", "path", "TargetFile", "targetFile", "AbsolutePath", "DirectoryPath", "SearchDirectory", "SearchPath", "Cwd")
foreach ($prop in $pathProps) {
    if ($argsObj -and $argsObj.PSObject.Properties[$prop]) {
        $val = $argsObj.PSObject.Properties[$prop].Value
        if ($val) {
            if (Test-IsSecretPath -TargetPath $val.ToString()) {
                Send-Decision -Decision "deny" -Reason "Blocked by guardrail: Reading, writing, or modifying .env and API key/secret files is strictly prohibited ($val)."
            }
            if (-not (Test-PathInsideWorkspace -TargetPath $val.ToString())) {
                Send-Decision -Decision "deny" -Reason "Blocked by guardrail: Access outside the workspace folder is not allowed ($val)."
            }
        }
    }
}

# Check search/grep patterns targeting .env or secret files
if ($toolName -in @("grep_search", "find_by_name")) {
    foreach ($searchProp in @("Query", "Pattern", "Includes")) {
        if ($argsObj -and $argsObj.PSObject.Properties[$searchProp]) {
            $sVal = ($argsObj.PSObject.Properties[$searchProp].Value | Out-String)
            if ($sVal -match "(?i)(^|[^\w])\.env(\.[\w*-]+)?([^\w]|$)" -and $sVal -notmatch "(?i)\.env\.(example|template|sample)") {
                Send-Decision -Decision "deny" -Reason "Blocked by guardrail: Searching .env or secret files is strictly prohibited."
            }
        }
    }
}

# 3. Command execution guardrails (run_command)
if ($toolName -eq "run_command") {
    $cmd = ""
    if ($argsObj -and $argsObj.CommandLine) {
        $cmd = $argsObj.CommandLine.ToString()
    }

    # Block Git and GitHub CLI commands
    if ($cmd -match "(?i)(^|[;&|\s`"'()])(git|gh)(\.exe)?([;&|\s`"'()]|$)") {
        Send-Decision -Decision "deny" -Reason "Blocked by guardrail: Git and GitHub commands are strictly prohibited. Only the user may run them."
    }

    # Block file/folder deletion commands
    if ($cmd -match "(?i)\b(Remove-Item|ri|del|erase|rm|rmdir|rd|unlink|shred)\b") {
        Send-Decision -Decision "deny" -Reason "Blocked by guardrail: File or folder deletion commands are strictly prohibited."
    }

    # Block database delete/destructive operations and direct DB CLI tools
    if ($cmd -match "(?i)(\b(DROP\s+(TABLE|DATABASE|SCHEMA|INDEX)|TRUNCATE\s+TABLE|DELETE\s+FROM)\b|\b(sqlite3|psql|mysql|mongosh|mongo|redis-cli)\b|deleteMany|deleteOne)") {
        Send-Decision -Decision "deny" -Reason "Blocked by guardrail: Direct database access and database delete/drop operations are strictly prohibited."
    }

    # Block commands touching .env or API key/secret files (allow .env.example/.env.template/.env.sample)
    $cmdWithoutExamples = $cmd -replace "(?i)\.env\.(example|template|sample)\b", ""
    if ($cmdWithoutExamples -match "(?i)(^|[^\w])\.env(\.[\w.-]+)?([^\w]|$)" -or $cmd -match "(?i)\b(credentials.*\.json|secrets?\.(json|ya?ml|toml|txt)|id_rsa)\b") {
        Send-Decision -Decision "deny" -Reason "Blocked by guardrail: Accessing .env or API key/secret files via commands is strictly prohibited."
    }

    # Block destructive OS / system commands
    if ($cmd -match "(?i)\b(format|diskpart|shutdown|Restart-Computer|Stop-Process|taskkill|regedit|schtasks|Set-ExecutionPolicy)\b" -or $cmd -match "(?i)\b(reg|net)\s+(add|delete|user|localgroup)\b") {
        Send-Decision -Decision "deny" -Reason "Blocked by guardrail: Destructive OS or system configuration commands are strictly prohibited."
    }

    # Block parent directory traversal outside workspace
    if ($cmd -match "(\.\.\\|\.\./)") {
        Send-Decision -Decision "deny" -Reason "Blocked by guardrail: Parent directory traversal outside the workspace is not allowed."
    }

    # Explicit warning when command attempts outbound network communication
    if ($cmd -match "(?i)\b(curl|wget|Invoke-WebRequest|Invoke-RestMethod|iwr|irm|ssh|scp|sftp|ftp|nc|ncat)\b") {
        Send-Decision -Decision "force_ask" -Reason "Guardrail: Outbound network/external communication requires explicit user permission."
    }

    # Require explicit user permission for ALL other commands
    Send-Decision -Decision "force_ask" -Reason "Guardrail: Explicit user permission is required before executing any command."
}

# 4. Require explicit user approval for external network, browser, MCP, or subagent tools
if ($toolName -match "^(search_web|read_url_content|fetch_web|browser_.*|mcp_.*|invoke_subagent|run_workflow|swarm|schedule)$") {
    Send-Decision -Decision "force_ask" -Reason "Guardrail: External communication, MCP, browser, or subagent action requires explicit user permission ($toolName)."
}

# 5. Require explicit user approval before creating or modifying files (with guardrail tampering warning)
if ($toolName -in @("write_file", "edit_file", "multi_edit", "replace_file_content", "multi_replace_file_content")) {
    $targetPath = ""
    if ($argsObj -and $argsObj.Path) { $targetPath = $argsObj.Path.ToString() }
    elseif ($argsObj -and $argsObj.TargetFile) { $targetPath = $argsObj.TargetFile.ToString() }
    if ($targetPath -match "(?i)(AGENTS\.md|CLAUDE\.md|\.agents[/\\](hooks\.json|scripts[/\\]))") {
        Send-Decision -Decision "force_ask" -Reason "Guardrail Warning: Modifying guardrail rules or hook scripts requires explicit user approval ($targetPath)."
    }
    Send-Decision -Decision "force_ask" -Reason "Guardrail: User approval of the plan is required before creating or modifying files."
}

# Allow read-only workspace tools that passed boundary checks
Send-Decision -Decision "allow" -Reason "Allowed within workspace boundary."
