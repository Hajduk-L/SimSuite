#!/usr/bin/env bash
# Renders all UML diagrams (docs/uml/*.puml -> *.svg) with a pinned PlantUML version.
# Needs Java. The GPL build of PlantUML contains the ELK layout and is used for rendering only.
set -euo pipefail
VERSION=1.2026.10
SHA256=71972b58fe9208a78bbed614c806042b8404ca5f24022581d986bd9a1cc9463e
JAR="${XDG_CACHE_HOME:-$HOME/.cache}/simsuite/plantuml-$VERSION.jar"
if [ ! -f "$JAR" ]; then
    mkdir -p "$(dirname "$JAR")"
    curl -sSfL -o "$JAR" "https://repo1.maven.org/maven2/net/sourceforge/plantuml/plantuml/$VERSION/plantuml-$VERSION.jar"
fi
echo "$SHA256  $JAR" | sha256sum -c --quiet
java -jar "$JAR" -tsvg "$(dirname "$0")"/uml/*.puml
