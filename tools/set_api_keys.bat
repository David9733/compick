@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0.."

echo ========================================================
echo   COMPICK API 키 설정 도우미 (Windows)
echo ========================================================
echo - 키를 복사한 뒤 마우스 우클릭 또는 Ctrl+V로 붙여넣고 Enter를 누르세요.
echo - 빈칸으로 두고 Enter만 누르면 기존에 저장된 값을 그대로 유지합니다.
echo.

set "COMPICK_IN_GEMINI="
set /p "COMPICK_IN_GEMINI=1) GEMINI_API_KEY (콕이 AI 챗봇, 무료 권장): "

echo.
set "COMPICK_IN_KAKAO="
set /p "COMPICK_IN_KAKAO=2) KAKAO_REST_API_KEY (출퇴근 소요시간용, 선택): "

echo.
set "COMPICK_IN_ANTHROPIC="
set /p "COMPICK_IN_ANTHROPIC=3) ANTHROPIC_API_KEY (챗봇 예비, 선택): "

echo.
set "COMPICK_IN_OPINET="
set /p "COMPICK_IN_OPINET=4) OPINET_API_KEY (실시간 기름값, 선택): "

echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$envPath = Join-Path (Get-Location) '.env';" ^
  "function Clean-Key([string]$name, [string]$val) {" ^
  "  if ($null -eq $val) { return '' }" ^
  "  $v = $val.Trim();" ^
  "  if ($v.StartsWith($name + '=')) { $v = $v.Substring($name.Length + 1).Trim() }" ^
  "  if (($v.StartsWith('\"') -and $v.EndsWith('\"')) -or ($v.StartsWith(\"'\") -and $v.EndsWith(\"'\"))) {" ^
  "    if ($v.Length -ge 2) { $v = $v.Substring(1, $v.Length - 2).Trim() }" ^
  "  }" ^
  "  return $v;" ^
  "}" ^
  "$anth = Clean-Key 'ANTHROPIC_API_KEY' $env:COMPICK_IN_ANTHROPIC;" ^
  "$kakao = Clean-Key 'KAKAO_REST_API_KEY' $env:COMPICK_IN_KAKAO;" ^
  "$gem = Clean-Key 'GEMINI_API_KEY' $env:COMPICK_IN_GEMINI;" ^
  "$opi = Clean-Key 'OPINET_API_KEY' $env:COMPICK_IN_OPINET;" ^
  "if ([string]::IsNullOrEmpty($anth) -and [string]::IsNullOrEmpty($kakao) -and [string]::IsNullOrEmpty($gem) -and [string]::IsNullOrEmpty($opi)) {" ^
  "  Write-Host '새로 입력된 키가 없어 기존 설정을 그대로 유지했습니다.';" ^
  "  exit 0;" ^
  "}" ^
  "$utf8NoBom = New-Object System.Text.UTF8Encoding($false);" ^
  "$lines = @();" ^
  "if (Test-Path $envPath) { $lines = [System.IO.File]::ReadAllLines($envPath, $utf8NoBom) }" ^
  "function Upsert-Line([string[]]$arr, [string]$k, [string]$v) {" ^
  "  $out = New-Object System.Collections.Generic.List[string];" ^
  "  $found = $false;" ^
  "  foreach ($ln in $arr) {" ^
  "    if ($ln.TrimStart().StartsWith($k + '=')) {" ^
  "      if (-not $found) { $out.Add($k + '=' + $v); $found = $true }" ^
  "    } else { $out.Add($ln) }" ^
  "  }" ^
  "  if (-not $found) { $out.Add($k + '=' + $v) }" ^
  "  return ,$out.ToArray();" ^
  "}" ^
  "if (-not [string]::IsNullOrEmpty($anth)) { $lines = Upsert-Line $lines 'ANTHROPIC_API_KEY' $anth }" ^
  "if (-not [string]::IsNullOrEmpty($kakao)) { $lines = Upsert-Line $lines 'KAKAO_REST_API_KEY' $kakao }" ^
  "if (-not [string]::IsNullOrEmpty($gem)) { $lines = Upsert-Line $lines 'GEMINI_API_KEY' $gem }" ^
  "if (-not [string]::IsNullOrEmpty($opi)) { $lines = Upsert-Line $lines 'OPINET_API_KEY' $opi }" ^
  "[System.IO.File]::WriteAllLines($envPath, $lines, $utf8NoBom);" ^
  "Write-Host '저장 완료! .env 파일이 안전하게 업데이트되었습니다.';" ^
  "Write-Host '이미 COMPICK이 실행 중이라면 실행 창을 닫고 다시 실행해 주세요.';"

set "COMPICK_IN_ANTHROPIC="
set "COMPICK_IN_KAKAO="
set "COMPICK_IN_GEMINI="
set "COMPICK_IN_OPINET="
echo.
pause
