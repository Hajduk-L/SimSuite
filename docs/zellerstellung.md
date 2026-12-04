# Baustein 1: Zellerstellung

Anforderungsanalyse, Werkzeuganalyse und Architekturentwurf.
Status: **Entwurf. D2 und D4 beschlossen, D1 überarbeitet, D3, D5, D6 und D7 in Diskussion. Es ist noch nichts implementiert.**

## 1 Einordnung in die Suite

Die Suite besteht aus drei Blöcken: Zellerstellung, Simulation und Auswertung.
Die Zellerstellung ist nicht unabhängig von den anderen beiden Blöcken.
Grow and Compress und Pack and Rewire brauchen MD-Läufe (Block 2), und das Speichern einer Zelle setzt die Prüfung von Materialeigenschaften voraus (Block 3).
Diese Abhängigkeiten laufen ausschließlich über abstrakte Schnittstellen ("Ports"). Der Zellbau ruft also nie direkt LAMMPS oder ein konkretes Analyseprogramm auf.

```mermaid
flowchart LR
    subgraph B1["Block 1: Zellerstellung"]
        P[PolymerSpec + Rezept] --> PL[CellBuildPipeline]
        PL --> DB[(CellRepository)]
    end
    subgraph B2["Block 2: Simulation"]
        EN[Engine]
        PR[Protocol]
    end
    subgraph B3["Block 3: Auswertung"]
        AN[Analyzer]
    end
    PL -- "Port: Engine.run()" --> EN
    PL -- "Port: Analyzer.compute()" --> AN
    DB -- "LAMMPS Data File" --> EN
```

## 2 Anforderungen

### 2.1 Funktional

| ID | Anforderung |
|----|-------------|
| F1 | Ein Polymer wird deklarativ beschrieben: Monomer, Polymerisationsgrad, Kettenzahl, Taktizität, Endgruppen, Zieldichte, Temperatur, Seed. |
| F2 | Es gibt mehrere Bauweisen (aktuell Grow and Compress, Pack and Rewire), und der Nutzer wählt pro Polymer die passende aus. |
| F3 | Eine Bauweise setzt sich aus austauschbaren Werkzeugen zusammen. Neue Bauweisen entstehen durch neue Kombinationen bestehender Bausteine oder durch neuen Code (neue Spezialisierungen). |
| F4 | Das Ergebnis jeder Zellerstellung ist eine LAMMPS-kompatible Struktur (Data File). |
| F5 | Jede Zelle wird gegen polymerspezifische Kriterien geprüft (Dichte, charakteristisches Verhältnis, Verschlaufungsmasse, Taktizität, Estergruppen usw.). |
| F6 | Nur Zellen, die die Kriterien erfüllen, werden mit vollständiger Herkunft in einer Zelldatenbank gespeichert und sind dort als Input für Simulationen abfragbar. |
| F7 | Bedienung über das Terminal (CLI und Konfigurationsdateien). |

### 2.2 Nicht funktional

| ID | Anforderung |
|----|-------------|
| N1 | Austauschbarkeit: Jede Rolle (Packer, Kraftfeld, Engine, ...) ist eine abstrakte Klasse. Werkzeuge sind Spezialisierungen. |
| N2 | Erweiterbarkeit: Neue Spezialisierungen werden über eine Registry bekannt gemacht und sind dann per Name aus YAML und CLI wählbar, ohne bestehenden Code zu ändern. |
| N3 | Lose Kopplung: Formatumwandlungen zwischen Zelle und Werkzeug liegen in Verbindungsfunktionen, nicht in den Klassen selbst. |
| N4 | Fixe Formate: Eingabe, Zwischenstände und Datenbankeinträge haben festgelegte Formate. |
| N5 | Reproduzierbarkeit: Seed, Rezept, Polymerdefinition und Werkzeugversionen werden mit jeder Zelle gespeichert. |
| N6 | Wiederaufnahme: Das 21-Schritt-Protokoll ist lang. Nach jeder Stufe wird ein Zwischenstand geschrieben, ein abgebrochener Lauf kann fortgesetzt werden. |
| N7 | HPC-Fähigkeit: Externe Programme laufen über einen austauschbaren Runner (lokal, MPI, später Slurm). |

## 3 Anwendungsfokus

| | PC (Bisphenol-A-Polycarbonat) | PMMA |
|---|---|---|
| Vermutete Schlüsselgröße | Verschlaufungsmasse M_e (Literatur: Größenordnung 1 bis 2 kg/mol, sehr klein) | Anordnung und Verbindung der Estergruppen, Taktizität (Literatur M_e: Größenordnung 10 kg/mol) |
| Konsequenz für den Zellbau | Ketten müssen ein Vielfaches von M_e lang sein, damit ein Verschlaufungsnetzwerk entsteht. Die großskalige Kettenkonformation muss stimmen. | Die lokale Struktur und die Stereochemie entlang der Kette müssen kontrolliert werden. |
| Passende Bauweise | Grow and Compress | Pack and Rewire |
| Prüfkriterien (Vorschlag) | Dichte, charakteristisches Verhältnis C∞, M_e über Primitive Path Analysis (Z1+) | Dichte, Taktizitätstriaden (mm/mr/rr), Paarverteilung und Orientierung der Estergruppen |

Die Literaturwerte sind Größenordnungen und müssen vor der Festlegung der Kriterien geprüft werden.

Zwei fachliche Punkte, die das Design beeinflussen:

- **Grow and Compress relaxiert die Dichte, aber nicht zwingend die großskalige Kettenstatistik.** Für PC ist deshalb eine Prüfung von C∞ bzw. der inneren Abstände entlang der Kette wichtig. Eine spätere dritte Bauweise (z. B. Coarse Graining mit Backmapping) muss sich ohne Umbau ergänzen lassen. Das Design sieht das vor.
- **MLP und Topologie.** MLPs sind topologiefrei, der Zellbau braucht aber Bindungsinformation (Rewiring, Kettenidentität, C∞, M_e). Die Zelle trägt deshalb die Topologie immer, getrennt von den Kraftfeldparametern. Wird eine Zelle mit Bindungen später mit einem MLP simuliert, muss Block 2 `special_bonds lj/coul 1 1 1` setzen. Sonst fehlen gebundene Nachbarn in der Nachbarliste des MLP.

## 4 Werkzeuganalyse

| Werkzeug | Zweck | Ein- / Ausgabe | Verfügbarkeit | Rolle im Design |
|---|---|---|---|---|
| RDKit | SMILES zu 3D-Fragment, Stereochemie (Taktizität), Bindungsgraph | SMILES zu Mol | pip | `RDKitFragmentBuilder`, Konverter `Cell <-> Mol` |
| Packmol | Packen von Molekülen in eine Box mit Abstandsbedingungen. Erzeugt keine Bindungen zwischen Molekülen. | `.inp` + XYZ/PDB zu XYZ/PDB | pip (`packmol`) | `PackmolPacker` |
| LAMMPS | Minimierung, NVT/NPT, 21-Schritt-Protokoll. `fix bond/react` (Paket REACTION) für templatbasiertes Rewiring, `fix bond/create`, `fix bond/swap` (Paket MC) | Data File + Input-Skript | pip-Wheel `lammps` getestet, enthält REACTION, MC, ML-SNAP, ML-PACE, ML-POD, ML-UF3. Für MACE/Allegro ist ein eigener Build nötig. | Block 2: `LammpsEngine` |
| Polymatic | Simulierte Polymerisation (Abstandskriterium, Bindung, Minimierung, Schleife) und Referenz des 21-Schritt-Protokolls | Perl-Skripte + LAMMPS | frei | Algorithmische Vorlage für `ProximityRewirer` und die Protokolltabelle, keine Abhängigkeit |
| AmberTools | GAFF2-Typisierung und Partialladungen (antechamber, parmchk2) | Mol2 zu Parameter | conda | `GAFF2ForceField` |
| EMC | Polymerbau und Typisierung (PCFF, OPLS u. a.) mit LAMMPS-Ausgabe | eigenes Skriptformat | eigenes Binary, Lizenz prüfen | optional: `EMCGenerator` / `PCFFForceField` |
| RadonPy, PSP, pysimm | Komplette Pipelines (Bau, Kraftfeld, Äquilibrierung) | Python-API | pip (radonpy) | Monolithisch. Höchstens als optionale `Generator`-Spezialisierung, keine Kernabhängigkeit |
| moltemplate | Templating von LAMMPS-Eingaben | eigenes Format | pip | nicht benötigt, Data Files schreibt die Suite selbst |
| Z1+ | Primitive Path Analysis, Verschlaufungen | LAMMPS Data / eigenes Format | Binary | Block 3: `PPAAnalyzer` |

**21-Schritt-Protokoll** (Larsen et al., Polymatic, Abbott, Hart, Colina 2013): sieben Zyklen aus NVT bei T_max, NVT bei T_final und NPT bei steigendem und danach fallendem Druck bis P_max (typisch 600 K und etwa 50.000 bar), Abschluss mit NPT bei 1 atm. Das Protokoll ist damit reine Daten (eine Schritttabelle mit vier Parametern). Es wird als Konfiguration eines generischen `StepProtocol` in Block 2 abgebildet, nicht als eigene Klasse.

## 5 Architekturentscheidungen

| ID | Status | Entscheidung | Begründung |
|----|---|---|---|
| D1 | überarbeitet | **Ein Tool ist eine Klasse, Varianten innerhalb eines Tools sind Rezepte.** Unterschiedliche Tools (z. B. Packmol, RDKit) sind getrennte Spezialisierungen von `Generator`, weil ihre Features für einen Zellaufbau nicht gemischt werden. Unterschiedliche Zellaufbauten mit demselben Tool sind Rezepte dieser Klasse. Rezepte einer Klasse können aufeinander zugreifen. Die Vorbereitung der Fragmente (Monomer oder Oligomer als 3D-Struktur) bleibt eine eigene Rolle, weil auch Packmol fertige Molekülkoordinaten als Eingabe braucht. | Klare Trennung der Tools, Wiederverwendung innerhalb eines Tools. |
| D2 | beschlossen | **Alles nach der Erzeugung ist ein `Transformer`** (`Cell -> Cell`). Kraftfeldzuweisung, Rewiring und MD-Stufen haben dieselbe Schnittstelle. Für jedes Programm übersetzen Translator-Funktionen die Zelle in die Eingabe des Programms und die Ausgabe zurück. | Erleichtert den Austausch der Tools und die Kommunikation zwischen den Blöcken. |
| D3 | in Diskussion | **Topologie und Kraftfeld getrennt, aber in einem gemeinsamen Datenblock.** Fehlende Teile werden als `None` übergeben, sodass ein Informationsblock alle Daten trägt. Offen: Wie bei potentiell großen Daten nur einzelne Teile abgefragt werden können. | Ein Übergabeobjekt für alle Blöcke, klassisch und MLP über dieselbe Zelle nutzbar. |
| D4 | beschlossen | **Getrennte Klassen, getrennte Features. MD nur über den Port `Engine`.** Ablauf: Zelle wird gebaut, an die Engine übergeben (z. B. Äquilibrierung), danach Eigenschaftscheck. Ergebnis: verworfen, weiter bearbeitet oder gespeichert. | LAMMPS bleibt austauschbar. Protokolle sind in Block 2 wiederverwendbar. |
| D5 | teilweise beschlossen | **Kriterien nutzen die Analyzer aus Block 3.** Analyzer berechnet, Kriterium bewertet. Details in Abschnitt 5.2. | Kein doppelter Analysecode zwischen Zellprüfung und Auswertung. |
| D6 | in Diskussion | **Verbindungsfunktionen statt Methoden.** Registrierte Translatoren übersetzen zwischen der Standardform der Zelle und den Programmformaten. Offen: Definition der Standardform, sodass sie die maximale Information trägt und nirgends nachträglich Informationen erzeugt werden müssen. | Werkzeugklassen kennen nur die Standardform. Ein neues Format ist ein neuer Translator. |
| D7 | beschlossen | **Registry je abstrakter Klasse** über `__init_subclass__`: Spezialisierungen tragen sich mit Namen selbst ein und werden per `create(config)` aus YAML und CLI instanziert. Python Entry Points für externe Plugins erst, wenn ein externes Paket gebraucht wird. | Auswahl per Name in YAML und CLI, Erweiterung ohne Eingriff in den Kern. |

### 5.2 Kriterien (D5)

Beschlossen:

- Bewertet wird eine einzelne Zelle. Die Werte sind Zeitmittel über ein Fenster eines Laufs. Die Fensterlänge hängt von der Eigenschaft ab und ist je Kriterium einstellbar.
- Jedes Kriterium hat einen Zielwert und eine erlaubte prozentuale Abweichung.
- Alle Kriterien müssen erfüllt sein. Ist ein Kriterium nicht erfüllt, wird nachgearbeitet, auch wenn andere erfüllt sind (z. B. M_e erreicht, Dichte nicht).
- Verworfene Zellen werden mit Eigenschaften, Rezept und Grund protokolliert, um zu erkennen, was zu schlechten Zellen führt.

Offen:

- Welche Nacharbeit bei welchem Kriterium folgt und wann eine Zelle endgültig verworfen wird. Das ist je Kriterium und Prozess individuell (Protokoll- oder Seed-Abhängigkeit) und wird nach ersten Simulationsversuchen geklärt. Die Regel muss deshalb konfigurierbar sein, nicht fest im Code.
- Konsequenz für die Schnittstelle: Zeitmittel brauchen die Ausgabe eines Laufs (Thermo-Log, Trajektorie), nicht nur die Endzelle. Der Analyzer braucht also Zugriff auf Laufdaten. Das hängt mit der Frage zusammen, wie Trajektorien übergeben werden (Abschnitt 5.1).

## 6 UML-Diagramme

Vor der Implementierung bekommt jeder Punkt ein eigenes UML-Diagramm, in dem Anforderungen und Features festgehalten werden.
Die Diagramme liegen unter `docs/uml/<punkt>.md`. Am Ende werden alle zu einem großen UML-Diagramm aggregiert.

Legende (Farben) für alle Diagramme: blau = abstrakte Klasse, grün = Spezialisierung, gelb = Datenklasse mit fixer Schnittstelle, grau = Port zu Block 2 oder 3, rot = externes Werkzeug, ohne Farbe = Orchestrierung.
Implementierte Klassen werden mit `✔` im Namen markiert.

## 7 Ablauf einer Zellerstellung (D1, D2, D4)

Jedes Tool ist eine eigene `Generator`-Klasse mit eigenen Rezepten (D1). Alles nach der Erzeugung ist ein `Transformer` (D2), MD läuft über die `Engine` aus Block 2 (D4).

```mermaid
flowchart TB
    S[PolymerSpec] --> F[FragmentBuilder<br/>Monomer / Oligomer als 3D-Struktur]
    F --> G
    subgraph G["Generator: eine Klasse je Tool"]
        G1["RDKit-basierter Generator<br/>Rezepte: grow, ..."]
        G2["PackmolGenerator<br/>Rezepte: pack, ..."]
    end
    G --> T["Transformer-Kette<br/>Kraftfeld, Rewiring, ..."]
    T --> E["SimulationStage über Engine (Block 2)<br/>z. B. 21-Schritt-Äquilibrierung"]
    E --> K{Eigenschaftscheck}
    K -- erfüllt --> DB[(Zelldatenbank)]
    K -- weiter bearbeiten --> T
    K -- nicht erfüllt --> X[verworfen]
```

Ablaufkonfiguration (vorläufig, Format hängt von D5 und D7 ab):

```yaml
fragments: {type: rdkit}
generator: {type: rdkit, recipe: grow, initial_density: 0.3}
stages:
  - {type: gaff2}
  - {type: simulation, engine: {type: lammps}, protocol: minimize.yaml}
  - {type: simulation, engine: {type: lammps}, protocol: 21step.yaml, t_max: 600, p_max: 50000}
criteria:
  - {analyzer: density, key: rho, low: 1.17, high: 1.22}
repository: {type: file, root: ~/simsuite/cells}
```

Die Zahlenwerte im Beispiel sind Platzhalter.

## 8 Schnittstellen (vorläufig, hängt von D3, D5 und D6 ab)

```python
class FragmentBuilder(ABC):
    def build(self, spec: PolymerSpec) -> list[Fragment]: ...

class Generator(ABC):
    def generate(self, spec: PolymerSpec, fragments: list[Fragment]) -> Cell: ...

class Transformer(ABC):
    def apply(self, cell: Cell, workdir: Path) -> Cell: ...

class Criterion(ABC):
    def check(self, cell: Cell) -> tuple[bool, dict[str, float]]: ...

class CellRepository(ABC):
    def add(self, record: CellRecord) -> str: ...
    def get(self, cell_id: str) -> CellRecord: ...
    def query(self, filters: dict[str, object]) -> list[CellRecord]: ...

class CellIO(ABC):
    def read(self, path: Path) -> Cell: ...
    def write(self, cell: Cell, path: Path) -> Path: ...

class ToolRunner(ABC):
    def run(self, cmd: list[str], cwd: Path) -> int: ...

def convert(obj: object, target: type[T]) -> T: ...   # Verbindungsfunktion

# Ports, definiert in Block 2 und 3
class Engine(ABC):
    def run(self, cell: Cell, protocol: Protocol, workdir: Path) -> Cell: ...

class Analyzer(ABC):
    def compute(self, cell: Cell) -> dict[str, float]: ...
```

## 9 Dateiformate und Datenbank (vorläufig, hängt von D3 und D6 ab)

| Zweck | Format |
|---|---|
| Polymerdefinition | `polymer.yaml` (Felder von `PolymerSpec`) |
| Bauweise | `recipe.yaml` (Abschnitt 7) |
| MD-Protokoll | `protocol.yaml` (Schritttabelle, Block 2) |
| Zelle | LAMMPS Data File, `atom_style full`, mit Type Labels, plus `meta.json` für Informationen, die das Data File nicht trägt (Elemente, Monomer-IDs, Stereochemie, Herkunft) |
| Zwischenstände | `workdir/NN_<stufe>/cell.data` + `meta.json` je Stufe, ermöglicht Wiederaufnahme |
| Zelldatenbank | `cells/<id>/cell.data`, `cells/<id>/meta.json`, `cells/<id>/recipe.yaml`, Index in `cells/index.sqlite` (Polymer, Eigenschaften, Datum, Hash) |

Die Zell-ID ist ein Hash aus Polymerdefinition, Rezept und Seed. Doppelte Zellen werden so erkannt.

CLI (Vorschlag):

```bash
simsuite cell tools                          # registrierte Spezialisierungen je Rolle
simsuite cell build polymer.yaml recipe.yaml --workdir run/ --seed 42
simsuite cell resume run/
simsuite cell check cell.data --criteria criteria.yaml
simsuite cell db list --polymer PC --where "rho>1.18"
simsuite cell db export <id> out.data
```

## 10 Offene Fragen

1. **Kraftfeld beim Zellbau:** Klassisch (GAFF2, OPLS-AA, PCFF) oder direkt MLP? `fix bond/react` und das Rewiring brauchen ein klassisches, topologiebasiertes Kraftfeld. Vorschlag: Zellbau klassisch, MLP erst in Block 2.
2. **PMMA "Verbindung der Estergruppen":** Ist die Taktizität gemeint, die räumliche Anordnung bzw. Paarung der Estergruppen benachbarter Ketten, oder etwas anderes? Davon hängen Rewiring-Regel und Analyzer ab.
3. **Pack smart:** Was wird gepackt, Monomere, Oligomere oder vorgebaute Kettensegmente? Und nach welcher Regel wird verbunden (nächster Kopf zu Schwanz, Template, Stereochemie)?
4. **Systemgrößen:** Ziel-Kettenlänge, Kettenzahl, Atomzahl. Für PC folgt daraus, wie viele M_e pro Kette realistisch sind.
5. **Kriterien und Grenzwerte** je Polymer: Welche Eigenschaften, welche Bereiche, welche Literaturquellen?
6. **Rewiring-Methode:** Polymatic-artig in Python (Abstand, Bindung, Minimierung) oder `fix bond/react`? Vorschlag: beide als Spezialisierung von `Rewirer`, Start mit der Polymatic-Variante, weil sie keine Reaktionstemplates braucht.
7. **Datenbank:** Dateisystem mit SQLite-Index (Vorschlag) oder ASE-DB bzw. eine Serverdatenbank? Gemeinsam genutzt auf einem HPC-Dateisystem?
8. **Ausführung:** Lokal, MPI, Slurm? Welcher LAMMPS-Build (CPU, GPU/Kokkos, MACE/Allegro)?
9. **Abhängigkeiten:** Sind conda (AmberTools) und EMC (Lizenz) akzeptabel, oder nur pip?
10. **Weitere Systeme:** Copolymere, Blends, Additive, vernetzte Systeme? Das bestimmt den Umfang von `PolymerSpec`.

## Quellen

- Abbott, Hart, Colina: Polymatic, a generalized simulated polymerization algorithm for amorphous polymers, Theor. Chem. Acc. 132 (2013) 1334
- RadonPy: https://arxiv.org/abs/2203.14090
- LAMMPS fix bond/react: https://docs.lammps.org/fix_bond_react.html
- Vergleich von Polymerbau-Paketen: https://pmc.ncbi.nlm.nih.gov/articles/PMC10302471/
- PSP (Polymer Structure Predictor): https://ramprasad.mse.gatech.edu/wp-content/uploads/2022/03/Hari_psp-paper_22-03.pdf
- 21-Schritt-Protokoll als Implementierung: https://docs.quantumatk.com/manual/Types/PolymerEquilibration/PolymerEquilibration.html
