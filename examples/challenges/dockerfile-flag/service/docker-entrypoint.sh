#!/bin/sh
FLAG_VALUE="$FLAG"
[ -n "$FLAG_VALUE" ] || FLAG_VALUE="flag{TEST_Dynamic_FLAG}"
printf '%s\n' "$FLAG_VALUE" > /flag
unset FLAG
export FLAG=no_flag

exec python3 -m http.server 8080 --directory /app
