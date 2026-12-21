$raiz = Split-Path -Parent $PSScriptRoot
$lineas = Get-Content (Join-Path $raiz ".env")
$valores = @{}
foreach ($linea in $lineas) {
    if ($linea -match "^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$") {
        $valores[$matches[1]] = $matches[2].Trim()
    }
}

if (-not $valores["AWS_ACCESS_KEY_ID"] -or -not $valores["AWS_SECRET_ACCESS_KEY"]) {
    throw "Credenciales AWS no definidas en .env (AWS_ACCESS_KEY_ID y AWS_SECRET_ACCESS_KEY estan vacias). Llenalas antes de ejecutar Terraform."
}

$env:AWS_ACCESS_KEY_ID = $valores["AWS_ACCESS_KEY_ID"]
$env:AWS_SECRET_ACCESS_KEY = $valores["AWS_SECRET_ACCESS_KEY"]
if ($valores["AWS_SESSION_TOKEN"]) {
    $env:AWS_SESSION_TOKEN = $valores["AWS_SESSION_TOKEN"]
} else {
    Remove-Item Env:AWS_SESSION_TOKEN -ErrorAction SilentlyContinue
}

Write-Output "Credenciales de .env cargadas en la sesion (valores no mostrados por seguridad)."
Write-Output "Uso: . .\scripts\cargar_env.ps1; terraform -chdir=infra plan"
