#!/bin/sh
# 가상 물류센터의 Vitest는 Node 20을 지원하지 않아 OMNI_WAREHOUSE=true이면 22.12 이상만 고른다.
usable_node() {
    command -v npm >/dev/null && node -e 'const [m,n]=process.versions.node.split(".").map(Number); process.exit((m===20&&n>=19&&process.env.OMNI_WAREHOUSE!=="true")||(m===22&&n>=12)||m>=24?0:1)'
}
for bin in "$HOME"/tools/*NodeJS*/*/bin "$HOME"/.nvm/versions/node/*/bin /opt/node*/bin; do
    if usable_node; then break; fi
    if [ -x "$bin/npm" ] && [ -x "$bin/node" ]; then export PATH="$bin:$PATH"; fi
done
if ! usable_node; then
    test "$(uname -sm)" = "Linux x86_64"
    runtime=$(mktemp -d "$WORKSPACE/.node.XXXXXXXX")
    trap 'rm -rf -- "$runtime"' EXIT
    archive="$runtime/node.tar.xz"
    curl -fsSL --retry 2 --max-time 120 https://nodejs.org/dist/v22.24.0/node-v22.24.0-linux-x64.tar.xz -o "$archive"
    echo "d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2  $archive" | sha256sum -c -
    tar -xJf "$archive" -C "$runtime" --strip-components=1
    export PATH="$runtime/bin:$PATH"
fi
node -v
npm -v
