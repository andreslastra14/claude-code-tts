# Prueba rápida: pide al servidor que diga una frase.
# Uso:  .\test-speak.ps1 "Hola, esto es una prueba"

param(
    [string]$Text = "Hola Andrés, el servidor de voz funciona correctamente."
)

$body = @{ text = $Text } | ConvertTo-Json
try {
    $resp = Invoke-RestMethod -Uri "http://127.0.0.1:7777/speak" `
        -Method Post `
        -Body $body `
        -ContentType "application/json" `
        -TimeoutSec 5
    Write-Host "[test] Respuesta: $($resp | ConvertTo-Json -Compress)"
} catch {
    Write-Host "[test] Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "[test] ¿Está el servidor corriendo? Ejecuta .\start.ps1"
}
