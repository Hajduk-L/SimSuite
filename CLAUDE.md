# SimSuite: Anweisungen für alle Agenten

## Projektziel

Umfassendes Projekt für Molekulardynamik-Simulationen mit LAMMPS als Calculator und Machine Learning Potentials (MLP).
Das Projekt besteht aus mehreren Bausteinen und ist objektorientiert aufgebaut.

## Arbeitsweise

- Es wird nur implementiert und geändert, was ausdrücklich angesprochen wird. Keine ungefragten Features, Refactorings oder Änderungen an anderen Stellen.
- Bei Unklarheiten wird nachgefragt. Alternativ werden Vorschläge zur Diskussion gestellt, bevor implementiert wird.
- Keine Ad-hoc-Lösungen und Ad-hoc-Implementierungen. Vor der Umsetzung werden Struktur, Anwendungsfokus und Erweiterbarkeit analysiert.

## Code-Richtlinien

- Wiederverwendbare objektorientierte Schreibweise.
- Motto "N-1 Lines of Code": geschriebenen Code auf das Minimum reduzieren. Function over Form.
- Abstrakte Klassen definieren die Anforderungen der einzelnen Bausteine. Instanziert werden Spezialisierungen dieser Klassen.
- Die Tools und Programme, die einen abstrakten Baustein instanzieren, sind austauschbar und erweiterbar.
- Keine festen Verschlingungen zweier Funktionen. Klassen werden über Verbindungsfunktionen miteinander verbunden.
- Fixe Schnittstellen, Dateiformate und Verbindungen.
- Allgemein: moderne, gute Softwareentwicklung.

## Dokumentation

Funktionen werden über ihren Header dokumentiert: jede Variable mit Typ und die Funktion mit Return Type.

```python
def beispiel_function(i: int, s: str) -> str:
    return str
```

## Git

- Nach jedem Feature wird ein eigener Commit gemacht (z. B. jede neue Funktion, jede Änderung einzelner Funktionen). Ziel ist eine saubere Git-Historie, in der jede Änderung nachvollziehbar ist.
- Die Commit Message ist immer eine kurze Beschreibung der Funktion bzw. Änderung, ein bis zwei Zeilen.
- Keine Zusätze in Commit Messages: kein `Co-Authored-By` und kein Session-Link.

## Nutzerfokus

Zielgruppe sind Power User. Aufrufe über das Terminal sind gewollt.
