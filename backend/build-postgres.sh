#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .local
cd .local
prefix="$PWD/pg"
file=postgresql-17.12.tar.bz2
for f in "$file" "$file.sha256"; do
 curl -fsSL --retry 2 "https://ftp.postgresql.org/pub/source/v17.12/$f" -o "$f"
done
shasum -a 256 -c "$file.sha256"
tar -xjf "$file"
cd postgresql-17.12
./configure --prefix="$prefix" --without-icu --without-readline --without-zlib CFLAGS="-O1"
make -j4
make install
