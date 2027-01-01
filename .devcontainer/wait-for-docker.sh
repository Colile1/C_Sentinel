#!/bin/sh
# wait-for-docker.sh - wait until Docker inside the codespace accepts commands.
#
# It starts in the background, and the first command can run before it is ready.
#
# Author: Colile

tries=60
until docker info > /dev/null 2>&1; do
  tries=$((tries - 1))
  if [ "$tries" -le 0 ]; then
    echo "Error: Docker did not start within a minute."
    tail -n 20 /tmp/dockerd.log
    exit 1
  fi
  sleep 1
done
