#!/bin/bash
# COMPICK API 키 대화형 설정 스크립트 (macOS / Linux)
# GEMINI_API_KEY(챗봇), KAKAO_REST_API_KEY(출퇴근), ANTHROPIC_API_KEY(챗봇 예비), OPINET_API_KEY(기름값)를 입력받아 .env 파일에 안전하게 저장합니다.
# 빈칸으로 두고 Enter를 누르면 기존 값을 그대로 유지하거나 건너뜁니다.
set -euo pipefail
cd "$(dirname "$0")/.."

clean_key() {
  local kname="$1"
  local v="$2"
  v="${v%$'\r'}"
  v="${v#"${v%%[![:space:]]*}"}"
  v="${v%"${v##*[![:space:]]}"}"
  if [[ "$v" == "${kname}="* ]]; then
    v="${v#"${kname}="}"
    v="${v#"${v%%[![:space:]]*}"}"
  fi
  if [[ "$v" == \"*\" && ${#v} -ge 2 ]]; then v="${v:1:${#v}-2}"; fi
  if [[ "$v" == \'*\' && ${#v} -ge 2 ]]; then v="${v:1:${#v}-2}"; fi
  printf '%s' "$v"
}

has_env_key() {
  local target_key="$1"
  [ -f .env ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    local trimmed="${line#"${line%%[![:space:]]*}"}"
    if [[ "$trimmed" == "${target_key}="* ]]; then
      local val="${trimmed#"${target_key}="}"
      val="$(clean_key "$target_key" "$val")"
      [ -n "$val" ] && return 0
    fi
  done < .env
  return 1
}

upsert_env() {
  local target_key="$1"
  local new_val="$2"
  local env_file=".env"
  local tmp_file=".env.tmp.$$"
  local found=0
  umask 077
  : > "$tmp_file"
  if [ -f "$env_file" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      line="${line%$'\r'}"
      local trimmed="${line#"${line%%[![:space:]]*}"}"
      if [[ "$trimmed" == "${target_key}="* ]]; then
        if [ "$found" -eq 0 ]; then
          printf '%s=%s\n' "$target_key" "$new_val" >> "$tmp_file"
          found=1
        fi
      else
        printf '%s\n' "$line" >> "$tmp_file"
      fi
    done < "$env_file"
  fi
  if [ "$found" -eq 0 ]; then
    printf '%s=%s\n' "$target_key" "$new_val" >> "$tmp_file"
  fi
  mv -f "$tmp_file" "$env_file"
  chmod 600 "$env_file"
}

echo "========================================================"
echo "  COMPICK API 키 설정 도우미 (macOS / Linux)"
echo "========================================================"
echo "- 보안을 위해 붙여넣은 키 글자는 화면에 표시되지 않습니다."
echo "- 입력하지 않고 Enter만 누르면 기존에 저장된 값을 그대로 유지합니다."
echo

ask_key() {
  local name="$1" label="$2" status raw val
  if has_env_key "$name"; then status="현재 설정됨 — 유지하려면 Enter"; else status="현재 비어 있음 — 건너뛰려면 Enter"; fi
  read -rsp "${label} ${name} [${status}]: " raw
  echo
  val="$(clean_key "$name" "$raw")"
  unset raw
  if [ -n "$val" ]; then
    upsert_env "$name" "$val"
    updated=$((updated + 1))
  fi
  unset val
}

updated=0
ask_key "GEMINI_API_KEY" "1) 콕이 AI 챗봇(무료 Gemini, 권장)"
ask_key "KAKAO_REST_API_KEY" "2) 출퇴근 소요시간(카카오 REST)"
ask_key "ANTHROPIC_API_KEY" "3) 챗봇 예비(Claude, 선택)"
ask_key "OPINET_API_KEY" "4) 실시간 기름값(오피넷, 선택)"

if [ -f .env ]; then
  chmod 600 .env
fi

echo
if [ "$updated" -gt 0 ]; then
  echo "저장 완료! .env 파일이 안전하게 업데이트되었습니다 (권한 600)."
  echo "이미 COMPICK이 실행 중이라면 종료(Ctrl+C) 후 다시 실행해 주세요."
else
  echo "새로 입력된 키가 없어 기존 설정을 그대로 유지했습니다."
fi
