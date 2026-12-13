#!/usr/bin/env bash
set -euo pipefail
T="${RUNNER_TEMP:-/tmp}"; P="$T/proj"; OUT="$T/out"; WK="$T/work"; CFG=".c2a/config.json"
case "${1:-}" in
parse)
  rm -rf "$P" "$OUT" "$WK"; mkdir -p "$P" "$OUT"
  tar cf - --exclude=./.git --exclude=./.github --exclude=./.c2a --exclude=./node_modules --exclude=./.gradle . | tar xf - -C "$P"
  if [ -n "$(find "$P" -maxdepth 2 \( -name 'settings.gradle' -o -name 'settings.gradle.kts' \) | head -1)" ]; then t=native
  elif [ -f "$P/package.json" ]; then t=node
  else t=web; fi
  echo "$t" > "$OUT/type"; echo "Project type: $t"
  ;;
resources)
  t=$(cat "$OUT/type")
  if [ "$t" = native ]; then echo "Native Android project"; exit 0; fi
  ROOT=""
  if [ "$t" = node ]; then
    ( cd "$P"
      if [ -f package-lock.json ]; then npm ci; else npm install; fi
      npm run build --if-present )
    for d in dist build out public www; do
      if [ -f "$P/$d/index.html" ]; then ROOT="$P/$d"; break; fi
    done
    if [ -z "$ROOT" ] && [ -f "$P/index.html" ]; then ROOT="$P"; fi
  else
    if [ -f "$P/index.html" ]; then ROOT="$P"; else
      f=$(find "$P" -maxdepth 3 -name index.html | head -1 || true)
      if [ -n "$f" ]; then ROOT=$(dirname "$f"); fi
    fi
  fi
  if [ -z "$ROOT" ]; then echo "ERROR: index.html not found"; exit 1; fi
  echo "Web root: $ROOT"
  mkdir -p "$WK"; cp -r .c2a/template/. "$WK/"
  A="$WK/app/src/main/assets"; mkdir -p "$A/www"
  (cd "$ROOT" && tar cf - --exclude=./node_modules --exclude=./.git .) | tar xf - -C "$A/www"
  cp "$CFG" "$A/config.json"
  if [ "$(jq -r '.icon // false' "$CFG")" = true ] && [ -f .c2a/icon.img ]; then
    IM=$(command -v magick || command -v convert || true)
    if [ -z "$IM" ]; then sudo apt-get install -y imagemagick >/dev/null; IM=$(command -v convert); fi
    rm -f "$WK/app/src/main/res/drawable/ic_launcher.xml"; mkdir -p "$WK/app/src/main/res/drawable-nodpi"
    "$IM" ".c2a/icon.img[0]" -auto-orient -resize 192x192 -background none -gravity center -extent 192x192 "png:$WK/app/src/main/res/drawable-nodpi/ic_launcher.png"
  fi
  ;;
compile)
  APPID=$(jq -r '.package' "$CFG"); VER=$(jq -r '.version' "$CFG")
  NAME=$(jq -r '.name' "$CFG" | tr -d "<>&\"'\\\\")
  if ! [[ "$APPID" =~ ^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$ ]]; then echo "Invalid package: $APPID"; exit 1; fi
  CODE=$(( $(date +%s) / 60 ))
  if [ "$(cat "$OUT/type")" = native ]; then
    S=$(find "$P" -maxdepth 2 \( -name 'settings.gradle' -o -name 'settings.gradle.kts' \) | head -1)
    cd "$(dirname "$S")"
    if [ -f gradlew ]; then chmod +x gradlew; ./gradlew assembleDebug --no-daemon; else gradle assembleDebug --no-daemon; fi
    APK=$(find . -name '*.apk' -path '*debug*' | head -1)
    cp "$APK" "$OUT/app.apk"
  else
    gradle -p "$WK" assembleDebug --no-daemon -PappId="$APPID" -PappName="$NAME" -PverName="$VER" -PverCode="$CODE"
    cp "$WK/app/build/outputs/apk/debug/app-debug.apk" "$OUT/app.apk"
  fi
  ;;
publish)
  gh release create "apk-$GITHUB_RUN_NUMBER" "$OUT/app.apk" --target "$GITHUB_SHA" --title "APK #$GITHUB_RUN_NUMBER" --notes "Built by Code2APK"
  ;;
*) echo "usage: build.sh parse|resources|compile|publish"; exit 1 ;;
esac
