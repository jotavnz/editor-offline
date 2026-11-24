#!/bin/bash
# usage: t.sh label cmd...  -> prints wall seconds
l=$1; shift; s=$(date +%s.%N); "$@" >/dev/null 2>out/last.err; rc=$?; e=$(date +%s.%N)
printf "%s rc=%s wall=%.2fs\n" "$l" $rc $(echo "$e - $s" | bc)
