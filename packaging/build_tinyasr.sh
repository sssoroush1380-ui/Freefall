#!/bin/sh
# Rebuilds freefall/tiny from the source of tinyasr. On Linux with Rust and mingw-w64 (Debian: gcc-mingw-w64-x86-64).
set -e
here=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
git clone https://github.com/dkaraush/tinyasr "$work/tinyasr"
cd "$work/tinyasr"
git checkout 39021c5372df3d311c9968583c60331e03ab097b
sed -i 's/crate-type = \["rlib", "staticlib"\]/crate-type = ["cdylib"]/' Cargo.toml
rustup target add x86_64-pc-windows-gnu
cargo build --release --features c-api --target x86_64-pc-windows-gnu
cp target/x86_64-pc-windows-gnu/release/tinyasr.dll "$here/freefall/tiny/"
for f in en-ru-uk.tzf fa.tzf silero_vad.onnx; do gunzip -c "models/$f.gz" > "$here/freefall/tiny/$f"; done
# For the tests on Linux: cargo build --release --features c-api, then set FREEFALL_TINYASR to target/release/libtinyasr.so
