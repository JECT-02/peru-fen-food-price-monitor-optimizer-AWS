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

foreach ($nombre in $valores.Keys) {
    if ($valores[$nombre]) {
        Set-Item -Path "Env:$nombre" -Value $valores[$nombre]
    }
}

Write-Output "Variables de .env cargadas en la sesion (valores no mostrados por seguridad)."
Write-Output "Uso: . .\scripts\cargar_env.ps1; terraform -chdir=infra plan"
