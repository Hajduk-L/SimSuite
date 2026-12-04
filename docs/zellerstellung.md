# Baustein 1: Zellerstellung

Anforderungsanalyse, Werkzeuganalyse und Architekturentwurf.
Status: **Entwurf zur Diskussion. Es ist noch nichts implementiert.**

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
| D5 | in Diskussion | **Kriterien nutzen die Analyzer aus Block 3.** Grundidee: Analyzer berechnet, Kriterium bewertet. Die genaue Umsetzung ist offen. | Kein doppelter Analysecode zwischen Zellprüfung und Auswertung. |
| D6 | in Diskussion | **Verbindungsfunktionen statt Methoden.** Registrierte Translatoren übersetzen zwischen der Standardform der Zelle und den Programmformaten. Offen: Definition der Standardform, sodass sie die maximale Information trägt und nirgends nachträglich Informationen erzeugt werden müssen. | Werkzeugklassen kennen nur die Standardform. Ein neues Format ist ein neuer Translator. |
| D7 | in Diskussion | **Registry je abstrakter Klasse**, optional mit Python Entry Points für externe Plugins. | Auswahl per Name in YAML und CLI, Erweiterung ohne Eingriff in den Kern. |

## 6 UML-Klassendiagramm

Legende (Farben): blau = abstrakte Klasse, grün = Spezialisierung, gelb = Datenklasse mit fixer Schnittstelle, grau = Port zu Block 2 oder 3, rot = externes Werkzeug, ohne Farbe = Orchestrierung (Pipeline, Registry, convert).
Implementierungsstand: **Keine Klasse ist implementiert.** Implementierte Klassen werden künftig mit `✔` im Namen markiert.

```mermaid
classDiagram
    direction TB

    %% ---------- Daten (fixe Schnittstellen) ----------
    class PolymerSpec {
        <<dataclass>>
        +name: str
        +monomer: str
        +degree_of_polymerization: int
        +n_chains: int
        +tacticity: str
        +end_groups: tuple[str, str]
        +target_density: float
        +temperature: float
        +seed: int
    }
    class Fragment {
        <<dataclass>>
        +name: str
        +positions: ndarray
        +topology: Topology
        +head: int
        +tail: int
    }
    class Cell {
        <<dataclass>>
        +box: ndarray
        +positions: ndarray
        +topology: Topology
        +forcefield: ForceFieldParams | None
        +meta: dict
    }
    class Topology {
        <<dataclass>>
        +elements: list[str]
        +molecule_ids: ndarray
        +monomer_ids: ndarray
        +bonds: ndarray
    }
    class ForceFieldParams {
        <<dataclass>>
        +atom_types: list[str]
        +charges: ndarray
        +terms: dict[str, ndarray]
        +styles: dict[str, str]
    }
    class CellRecord {
        <<dataclass>>
        +id: str
        +cell: Cell
        +spec: PolymerSpec
        +recipe: dict
        +properties: dict[str, float]
        +provenance: dict
    }
    Cell *-- Topology
    Cell o-- ForceFieldParams
    Fragment *-- Topology
    CellRecord *-- Cell
    CellRecord *-- PolymerSpec

    %% ---------- Orchestrierung ----------
    class CellBuildPipeline {
        +fragments: FragmentBuilder
        +generator: Generator
        +stages: list[Transformer]
        +criteria: list[Criterion]
        +repository: CellRepository
        +from_recipe(recipe: dict) CellBuildPipeline
        +run(spec: PolymerSpec, workdir: Path) CellRecord | None
    }
    class Registry~T~ {
        +register(name: str) Callable
        +create(config: dict) T
        +names() list[str]
    }
    class convert {
        <<function>>
        +convert(obj: object, target: type) object
    }

    %% ---------- Abstrakte Klassen ----------
    class FragmentBuilder {
        <<abstract>>
        +build(spec: PolymerSpec) list[Fragment]
    }
    class Generator {
        <<abstract>>
        +generate(spec: PolymerSpec, fragments: list[Fragment]) Cell
    }
    class Transformer {
        <<abstract>>
        +apply(cell: Cell, workdir: Path) Cell
    }
    class ForceField {
        <<abstract>>
        +apply(cell: Cell, workdir: Path) Cell
    }
    class Rewirer {
        <<abstract>>
        +apply(cell: Cell, workdir: Path) Cell
    }
    class Criterion {
        <<abstract>>
        +check(cell: Cell) tuple[bool, dict]
    }
    class CellRepository {
        <<abstract>>
        +add(record: CellRecord) str
        +get(cell_id: str) CellRecord
        +query(filters: dict) list[CellRecord]
    }
    class CellIO {
        <<abstract>>
        +read(path: Path) Cell
        +write(cell: Cell, path: Path) Path
    }
    class ToolRunner {
        <<abstract>>
        +run(cmd: list[str], cwd: Path) int
    }

    %% ---------- Spezialisierungen ----------
    class RDKitFragmentBuilder
    class RandomWalkGrower
    class PackmolPacker
    class SimulationStage {
        +engine: Engine
        +protocol: Protocol
    }
    class ProximityRewirer
    class BondReactRewirer
    class GAFF2ForceField
    class TopologyOnly
    class RangeCriterion {
        +analyzer: Analyzer
        +key: str
        +low: float
        +high: float
    }
    class FileRepository
    class LammpsDataIO
    class LocalRunner

    FragmentBuilder <|-- RDKitFragmentBuilder
    Generator <|-- RandomWalkGrower
    Generator <|-- PackmolPacker
    Transformer <|-- SimulationStage
    Transformer <|-- ForceField
    Transformer <|-- Rewirer
    Rewirer <|-- ProximityRewirer
    Rewirer <|-- BondReactRewirer
    ForceField <|-- GAFF2ForceField
    ForceField <|-- TopologyOnly
    Criterion <|-- RangeCriterion
    CellRepository <|-- FileRepository
    CellIO <|-- LammpsDataIO
    ToolRunner <|-- LocalRunner

    %% ---------- Ports zu Block 2 und 3 ----------
    class Engine {
        <<port>>
        +run(cell: Cell, protocol: Protocol, workdir: Path) Cell
    }
    class Protocol {
        <<port>>
        +steps: list[dict]
    }
    class Analyzer {
        <<port>>
        +compute(cell: Cell) dict[str, float]
    }

    %% ---------- Externe Werkzeuge ----------
    class RDKit { <<external>> }
    class Packmol { <<external>> }
    class LAMMPS { <<external>> }
    class AmberTools { <<external>> }

    %% ---------- Beziehungen ----------
    CellBuildPipeline o-- FragmentBuilder
    CellBuildPipeline o-- Generator
    CellBuildPipeline o-- "*" Transformer
    CellBuildPipeline o-- "*" Criterion
    CellBuildPipeline o-- CellRepository
    CellBuildPipeline ..> Registry : from_recipe
    CellBuildPipeline ..> PolymerSpec : liest
    CellBuildPipeline ..> CellRecord : erzeugt
    Generator ..> Cell : erzeugt
    SimulationStage --> Engine
    SimulationStage --> Protocol
    BondReactRewirer --> Engine
    ProximityRewirer --> Engine
    RangeCriterion --> Analyzer
    FileRepository --> CellIO
    RDKitFragmentBuilder ..> RDKit : convert
    PackmolPacker ..> Packmol : convert
    PackmolPacker --> ToolRunner
    GAFF2ForceField ..> AmberTools
    GAFF2ForceField --> ToolRunner
    Engine ..> LAMMPS : LammpsEngine (Block 2)

    style FragmentBuilder fill:#cfe2ff,stroke:#084298
    style Generator fill:#cfe2ff,stroke:#084298
    style Transformer fill:#cfe2ff,stroke:#084298
    style ForceField fill:#cfe2ff,stroke:#084298
    style Rewirer fill:#cfe2ff,stroke:#084298
    style Criterion fill:#cfe2ff,stroke:#084298
    style CellRepository fill:#cfe2ff,stroke:#084298
    style CellIO fill:#cfe2ff,stroke:#084298
    style ToolRunner fill:#cfe2ff,stroke:#084298
    style RDKitFragmentBuilder fill:#d1e7dd,stroke:#0f5132
    style RandomWalkGrower fill:#d1e7dd,stroke:#0f5132
    style PackmolPacker fill:#d1e7dd,stroke:#0f5132
    style SimulationStage fill:#d1e7dd,stroke:#0f5132
    style ProximityRewirer fill:#d1e7dd,stroke:#0f5132
    style BondReactRewirer fill:#d1e7dd,stroke:#0f5132
    style GAFF2ForceField fill:#d1e7dd,stroke:#0f5132
    style TopologyOnly fill:#d1e7dd,stroke:#0f5132
    style RangeCriterion fill:#d1e7dd,stroke:#0f5132
    style FileRepository fill:#d1e7dd,stroke:#0f5132
    style LammpsDataIO fill:#d1e7dd,stroke:#0f5132
    style LocalRunner fill:#d1e7dd,stroke:#0f5132
    style PolymerSpec fill:#fff3cd,stroke:#664d03
    style Fragment fill:#fff3cd,stroke:#664d03
    style Cell fill:#fff3cd,stroke:#664d03
    style Topology fill:#fff3cd,stroke:#664d03
    style ForceFieldParams fill:#fff3cd,stroke:#664d03
    style CellRecord fill:#fff3cd,stroke:#664d03
    style Engine fill:#e2e3e5,stroke:#41464b
    style Protocol fill:#e2e3e5,stroke:#41464b
    style Analyzer fill:#e2e3e5,stroke:#41464b
    style RDKit fill:#f8d7da,stroke:#842029
    style Packmol fill:#f8d7da,stroke:#842029
    style LAMMPS fill:#f8d7da,stroke:#842029
    style AmberTools fill:#f8d7da,stroke:#842029
```

## 7 Die beiden Bauweisen als Rezepte

Beide Bauweisen nutzen dieselbe `CellBuildPipeline`. Sie unterscheiden sich nur in Generator und Stufenfolge.

```mermaid
flowchart TB
    S[PolymerSpec] --> F[RDKitFragmentBuilder<br/>Monomer / Oligomer mit Kopf und Schwanz]
    F --> G1 & G2
    subgraph GC["Rezept: grow_and_compress.yaml"]
        G1[RandomWalkGrower<br/>Ketten bei niedriger Dichte wachsen] --> FF1[GAFF2ForceField] --> M1[SimulationStage: Minimierung] --> C1[SimulationStage: 21-Schritt-Protokoll]
    end
    subgraph PR["Rezept: pack_and_rewire.yaml"]
        G2[PackmolPacker<br/>Fragmente packen] --> FF2[GAFF2ForceField] --> R2[ProximityRewirer oder BondReactRewirer<br/>Bindungen setzen] --> FF3[GAFF2ForceField<br/>Typen nach Bindung aktualisieren] --> C2[SimulationStage: 21-Schritt-Protokoll]
    end
    C1 & C2 --> K{Criterion.check}
    K -- erfüllt --> DB[(FileRepository)]
    K -- nicht erfüllt --> X[verworfen, Zwischenstände bleiben im workdir]
```

Rezeptformat (Vorschlag):

```yaml
# grow_and_compress.yaml
fragments: {type: rdkit}
generator: {type: random_walk, initial_density: 0.3}
stages:
  - {type: gaff2}
  - {type: simulation, engine: {type: lammps}, protocol: minimize.yaml}
  - {type: simulation, engine: {type: lammps}, protocol: 21step.yaml, t_max: 600, p_max: 50000}
criteria:
  - {analyzer: density, key: rho, low: 1.17, high: 1.22}
  - {analyzer: ppa, key: me, low: 1000, high: 2500}
repository: {type: file, root: ~/simsuite/cells}
```

Die Zahlenwerte im Beispiel sind Platzhalter.

## 8 Schnittstellen (fix)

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

## 9 Dateiformate und Datenbank (fix)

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
