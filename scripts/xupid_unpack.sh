#!/usr/bin/env bash
# bundle.enc -> app/ (the simulator app) and backend/ (Xupid's server and web files)
set -euo pipefail
mkdir -p bundle app backend
openssl enc -d -aes-256-cbc -pbkdf2 -in bundle.enc -pass env:BUNDLE_PASS | tar xf - -C bundle
tar xzf bundle/app-ios.tgz -C app && tar xzf bundle/backend.tgz -C backend
rm -rf bundle bundle.enc; echo "Unpacked"
