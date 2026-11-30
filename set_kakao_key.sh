#!/bin/bash
# 카카오 REST API 키를 이 폴더의 .env에 안전하게 저장한다 (기존 ANTHROPIC_API_KEY 등 다른 키 보존).
# 입력은 화면과 셸 기록에 남지 않으며, 공유용 ZIP에는 .env를 절대 넣지 말 것.
set -euo pipefail
cd "$(dirname "$0")"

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

read -rsp '카카오 REST API 키 (보안상 화면에 표시되지 않음): ' raw_key
echo
key="$(clean_key "KAKAO_REST_API_KEY" "$raw_key")"
unset raw_key

if [ -z "$key" ]; then
  echo '키가 비어 있어 저장하지 않았어요. (기존 .env 파일은 그대로 유지됩니다)' >&2
  exit 1
fi

upsert_env "KAKAO_REST_API_KEY" "$key"
unset key
echo '저장했어요: .env 내 KAKAO_REST_API_KEY 갱신 완료 (다른 키 보존, 권한 600)'
