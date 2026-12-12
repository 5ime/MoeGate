#!/bin/sh
# 入口不落 flag；共享 FLAG 由平台注入 flag service
exec python3 -m http.server 8080 --directory /app
