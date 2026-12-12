#!/bin/bash
set -e
cd "$(dirname "$0")"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
"$JAVA_HOME/bin/javac" --release 11 -nowarn -cp "$ANDROID_JAR" -d "$T" Probe.java
"$JAVA_HOME/bin/java" -cp "$R8" com.android.tools.r8.D8 --min-api 35 --lib "$ANDROID_JAR" --output "$T" "$T"/*.class
cp "$T/classes.dex" probe.dex; ls -l probe.dex
