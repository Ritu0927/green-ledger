#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .local
cd .local
prefix="$PWD/pg"
file=postgresql-17.12.tar.bz2
curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 "https://ftp.postgresql.org/pub/source/v17.12/$file" -o "$file"
printf '%s  %s\n' "9cf136a703d8ee2f83465c43be4e9e8e7930c82b0bfba13be7e2537be769ac55" "$file" | shasum -a 256 -c -
tar -xjf "$file"
cd postgresql-17.12
./configure --prefix="$prefix" --without-icu --without-readline --without-zlib CFLAGS="-O1"
make -j4
make install
