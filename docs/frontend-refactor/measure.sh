#!/usr/bin/env bash
# Re-measures the numbers in baseline.md. Run from the repo root: bash docs/frontend-refactor/measure.sh
set -u
cd "$(dirname "$0")/../../frontend" || exit 1

SRC=(app components common lib hooks contexts auth adapters api features core config)
existing=()
for d in "${SRC[@]}"; do [ -d "$d" ] && existing+=("$d"); done

count() { grep -rlE "$1" --include='*.ts' --include='*.tsx' "${existing[@]}" 2>/dev/null | grep -v '^app/api/' | wc -l; }

echo "tsx files:                     $(find "${existing[@]}" -name '*.tsx' | wc -l)"
echo "lines (ts+tsx, excl app/api):  $(find "${existing[@]}" \( -name '*.ts' -o -name '*.tsx' \) -not -path 'app/api/*' | xargs cat | wc -l)"
echo "files over 500 lines:          $(find "${existing[@]}" \( -name '*.ts' -o -name '*.tsx' \) -not -path 'app/api/*' -print0 | xargs -0 wc -l | awk '$1>500 && $2!="total"' | wc -l)"
echo "files over 1400 lines:         $(find "${existing[@]}" \( -name '*.ts' -o -name '*.tsx' \) -not -path 'app/api/*' -print0 | xargs -0 wc -l | awk '$1>1400 && $2!="total"' | wc -l)"
echo "'use client' files:            $(grep -rlE "^['\"]use client['\"]" --include='*.ts' --include='*.tsx' "${existing[@]}" | wc -l)"
echo "axios importers:               $(count "from ['\"]axios['\"]")"
echo "raw fetch( files (client side): $(count "\bfetch\(")"
echo "react-query files:             $(count "@tanstack/react-query")"
echo "requests wrapper importers:    $(count "@/api/requests")"
echo "headers: in components:        $(grep -rE "headers\s*:" --include='*.tsx' components common features 2>/dev/null | wc -l)"
echo "inline svg files:              $(grep -rl "<svg" --include='*.tsx' "${existing[@]}" | wc -l)"
echo "inline style={{ count:         $(grep -rE "style=\{\{" --include='*.tsx' "${existing[@]}" | wc -l)"
echo "hex colours in tsx:            $(grep -rE "#[0-9a-fA-F]{6}\b" --include='*.tsx' "${existing[@]}" | wc -l)"
echo "raw <img> tags:                $(grep -rE "<img\b" --include='*.tsx' "${existing[@]}" | wc -l)"
echo "next/image files:              $(count "next/image")"
echo "module.css files:              $(find . -name '*.module.css' -not -path './node_modules/*' -not -path './.next/*' | wc -l)"
echo "globals.css lines:             $(wc -l < app/globals.css)"
echo "test files:                    $(find . \( -name '*.test.ts' -o -name '*.test.tsx' \) -not -path './node_modules/*' | wc -l)"
echo "page.tsx routes:               $(find app -name page.tsx | wc -l)"
echo "app/api route handlers:        $(find app/api -name 'route.ts' | wc -l)"
echo "dependencies:                  $(node -p "Object.keys(require('./package.json').dependencies).length")"
echo "devDependencies:               $(node -p "Object.keys(require('./package.json').devDependencies).length")"
