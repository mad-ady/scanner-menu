#!/bin/sh
echo "Line 1
Line 2, longer" |awk -v size=16 '{ len=length($0); pad=int((size-len)/2); printf "%*s%s%*s\n", pad, "", $0, size-len-pad, "" }' | ./lcd
