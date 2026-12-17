\# Solarpotenzial auf Gewerbedächern im Landkreis Diepholz



\## Worum geht es in diesem Projekt?



Viele Klimaziele scheitern in der Praxis nicht an der Technik, sondern an einer einfachen Frage: \*\*Auf welchen großen Hallen- und Gewerbedächern liegt noch keine Photovoltaik, und wie viel Strom ließe sich dort erzeugen?\*\*



Dieses Projekt beantwortet diese Frage für den gesamten \*\*Landkreis Diepholz\*\* auf Basis offener Behördendaten. Statt nur eine bunte Karte zu erstellen, dokumentiert das Projekt den gesamten analytischen Weg: von der ersten Datenbereinigung über Fehler in amtlichen Registern bis hin zu einem KI-Test auf Luftbildern.



\---



\## Zentrale Ergebnisse auf einen Blick



Aus über \*\*430.000 amtlichen Gebäude- und Grundstücksdaten\*\* wurden alle großen Gewerbe-, Industrie- und Wirtschaftsgebäude ab \*\*500 m2 Grundfläche\*\* herausgefiltert und mit dem offiziellen Marktstammdatenregister (MaStR) abgeglichen.



| Kategorie | Anzahl Großdächer | Anteil | Dachfläche | Brutto-Potenzial | Verbleibendes Netto-Potenzial | Geschätzter Jahresertrag |

| :--- | ---: | ---: | ---: | ---: | ---: | ---: |

| \*\*Freies Nettopotenzial\*\* | 4.450 | 73,6 % | 521,51 ha | 677,96 MWp | 677,96 MWp | 610,16 GWh/a |

| \*\*Bereits belegt (Direkt <= 15 m)\*\* | 770 | 12,7 % | 151,48 ha | 196,93 MWp | 0,00 MWp | 0,00 GWh/a |

| \*\*Bereits belegt (gleiches Flurstück)\*\* | 826 | 13,7 % | 107,18 ha | 139,33 MWp | 0,00 MWp | 0,00 GWh/a |

| \*\*Gesamt\*\* | \*\*6.046\*\* | \*\*100,0 %\*\* | \*\*780,17 ha\*\* | \*\*1.014,22 MWp\*\* | \*\*677,96 MWp\*\* | \*\*610,16 GWh/a\*\* |



\*\*Wichtigste Erkenntnis:\*\* Rund ein Viertel der großen Hallen (26,4 %) trägt bereits PV-Anlagen. Diese bereits genutzten Dächer machen aber ein Drittel (33,2 %) des gesamten Potenzials aus. Sehr große Hallen sind also überdurchschnittlich oft schon erschlossen, während bei mittelgroßen Gewerbedächern noch viel Fläche frei ist.



\### Top-10-Gemeinden mit dem größten freien Potenzial



| Gemeinde | Großdächer gesamt | Direkt erkannt | Über Flurstück erkannt | Frei | Brutto (MWp) | Netto (MWp) | Netto-Ertrag (GWh/a) |

| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |

| Stuhr | 661 | 90 | 61 | 510 | 152,06 | 112,92 | 101,63 |

| Diepholz, Stadt | 466 | 53 | 66 | 347 | 79,41 | 55,36 | 49,82 |

| Syke, Stadt | 408 | 32 | 27 | 349 | 63,90 | 52,46 | 47,22 |

| Bassum, Stadt | 470 | 48 | 45 | 377 | 76,45 | 51,46 | 46,32 |

| Weyhe | 303 | 38 | 12 | 253 | 71,60 | 47,77 | 42,99 |

| Bruchhausen-Vilsen, Flecken | 318 | 33 | 27 | 258 | 56,06 | 45,40 | 40,86 |

| Sulingen, Stadt | 346 | 41 | 42 | 263 | 56,42 | 40,57 | 36,51 |

| Twistringen, Stadt | 443 | 72 | 93 | 278 | 71,41 | 38,31 | 34,48 |

| Wagenfeld | 306 | 51 | 46 | 209 | 50,47 | 27,11 | 24,40 |

| Asendorf | 164 | 16 | 28 | 120 | 24,27 | 15,98 | 14,38 |



\---



\## Mein Denkprozess: Schritt für Schritt



Ein häufiges Problem bei Datenprojekten ist blindes Vertrauen in automatische Auswertungen. Deshalb habe ich die Ergebnisse nach jedem Schritt kritisch auf der Karte und am Luftbild geprüft und die Methodik angepasst.



\### Schritt 1: Die Grunddaten sauber aufsetzen

\* \*\*Frage:\*\* Welche Gebäude sind überhaupt relevant, und wie verarbeitet man hunderttausende Objekte schnell?

\* \*\*Vorgehen:\*\* Alle Daten wurden automatisiert per Python in eine räumliche Datenbank (PostgreSQL/PostGIS) geladen. Durch räumliche Indizes (GIST) ließen sich Abfragen etwa \*\*22-mal schneller\*\* ausführen als ohne Index.

\* \*\*Berechnungsannahmen:\*\* Pro Großdach (>= 500 m2) werden konservativ 65 % als nutzbare Fläche angesetzt (Abzug für Ränder, Lichtkuppeln und Wartungswege), 0,20 kWp Leistung pro Quadratmeter und 900 kWh Jahresertrag pro kWp.



\### Schritt 2: Das erste Problem (unsichtbare Bestandsanlagen)

\* \*\*Beobachtung:\*\* Im ersten Durchlauf habe ich geprüft, ob eine bekannte PV-Anlage aus dem Marktstammdatenregister (ab 30 kWp) innerhalb von 15 Metern um ein Gebäude liegt. Bei der Kontrolle auf dem Luftbild fiel sofort auf: Manche Hallen waren klar mit Solarmodulen belegt, wurden aber als "frei" angezeigt.

\* \*\*Ursachenforschung am konkreten Beispiel (`geb\_id = 180523`, Twistringen):\*\* Eine Distanzprüfung zeigte, dass die passende 99,63-kWp-Anlage (`SEE942597660208`) durchaus im Register steht. Ihre Koordinate lag jedoch \*\*48,3 Meter entfernt\*\* (oft wird im Register die Adresse des Hauptgebäudes oder der Hofzufahrt hinterlegt, nicht die einzelne Lagerhalle).

\* \*\*Lösung:\*\* Statt den Suchradius blind auf 50 Meter zu vergrößern (was fremde Nachbarhallen falsch markieren würde), habe ich einen \*\*2-stufigen Abgleich\*\* gebaut:

&#x20; 1. \*\*Direkt-Treffer (<= 15 m):\*\* Anlage liegt direkt auf oder an der Halle.

&#x20; 2. \*\*Flurstücks-Treffer:\*\* Anlage liegt auf demselben Grundstück (Flurstück) wie die Halle.

\* \*\*Ergebnis \& bewusste Abwägung:\*\* Die Zahl der erkannten Bestandsdächer hat sich dadurch mehr als verdoppelt (von 770 auf 1.596). Da auf sehr großen Grundstücken mehrere Hallen stehen können, markiert der Flurstücks-Abgleich im Zweifel eher konservativ. Beide Stufen werden deshalb getrennt ausgewiesen.



\### Schritt 3: Grenzen der 2D-Daten und Prüfung des Solarkatasters

\* \*\*Frage:\*\* Kann ich Dachneigung und Himmelsrichtung (Süd vs. Nord) automatisch aus dem offiziellen Solarkataster des Landkreises ergänzen?

\* \*\*Prüfung:\*\* Ich habe die offene Schnittstelle (ArcGIS REST API) des Landkreises direkt abgefragt. Ergebnis: Die Schnittstelle liefert zwar die Dachneigung (`Slope`), aber \*\*keine Himmelsrichtung (Azimut)\*\* und keine Einstrahlungswerte. Eine Neigung von 25 Grad ohne Himmelsrichtung sagt nichts darüber aus, ob es ein sehr gutes Süddach oder ein ungeeignetes Norddach ist.

\* \*\*Entscheidung:\*\* Statt hunderttausende unvollständige Datensätze herunterzuladen, wird das offizielle Solarkataster direkt als Hintergrundkarte (WMS) in QGIS zur Sichtprüfung eingebunden. Das Projekt bleibt ehrlich ein 2D-Flächen-Screening und täuscht keine 3D-Genauigkeit vor.



\### Schritt 4: KI-Test auf Luftbildern (Pilotgemeinde Twistringen)

\* \*\*Frage:\*\* Wenn selbst der Flurstücks-Abgleich noch einzelne Anlagen übersieht (wie Testfall `180523`, bei dem die Register-Koordinate auf einem Nachbarflurstück lag), kann eine Bilderkennungs-KI direkt auf 20-cm-Luftbildern (DOP20) helfen?

\* \*\*Vorgehen:\*\* Statt blind über den gesamten Landkreis zu rechnen, habe ich erst eine Pilotgemeinde (\*\*Twistringen\*\*: 278 als frei eingestufte Dächer + 72 bekannte PV-Dächer als Kontrollgruppe) getestet.

\* \*\*Versuch 1 (Ganzes Dach auf einmal):\*\* Ein vortrainiertes Vision-Modell (CLIP) bewertete das gesamte freigestellte Dachbild. \*\*Ergebnis: Gescheitert.\*\* Selbst in der Kontrollgruppe mit sicherer PV wurden nur \*\*13,89 %\*\* erkannt (Median-Score 0,16; Testfall `180523` lag bei 0,19). Ursache: Wenn nur ein Teil einer großen Halle mit Modulen belegt ist, dominiert die leere graue Dachfläche das Gesamtbild.

\* \*\*Versuch 2 (Zerlegung in Bildkacheln / Patches):\*\* Jedes Dach wurde in kleinere überlappende Ausschnitte (128x128 Pixel) zerlegt und einzeln bewertet. \*\*Ergebnis: Deutlicher Sprung.\*\*



| KI-Ansatz (Twistringen) | Kontrollgruppe (72 bekannte PV-Dächer) | Freie Dächer laut Register (278) | Testfall `180523` |

| :--- | :--- | :--- | :--- |

| \*\*Versuch 1: Gesamtdach\*\* | Median 0,16 (13,89 % >= 0,75) | Median 0,07 (1,44 % >= 0,75) | 0,19 |

| \*\*Versuch 2: Kacheln (bester Ausschnitt)\*\* | Median \*\*0,93\*\* (\*\*73,61 %\*\* >= 0,85) | Median 0,65 (23,02 % >= 0,85) | \*\*0,76\*\* |

| \*\*Versuch 2: Kacheln (Schnitt Top-3)\*\* | Median \*\*0,90\*\* (\*\*68,06 %\*\* >= 0,85) | Median 0,59 (16,19 % >= 0,85) | \*\*0,69\*\* |



\* \*\*Ehrliches Fazit zum KI-Test:\*\* Der Kachel-Ansatz löst das Problem der Teilbelegung deutlich besser. Gleichzeitig steigt die Zahl der Fehlalarme (z. B. dunkle Trapezblechdächer oder Oberlichtbänder, die ähnlich wie Solarmodule aussehen). Die KI eignet sich daher gut als \*\*Vorfilter\*\* für eine schnelle menschliche Prüfung, ersetzt aber kein speziell auf Luftbilder trainiertes Modell.



\---



\## Projektstruktur \& verwendete Werkzeuge



\* \*\*Datenbank \& Analyse:\*\* PostgreSQL + PostGIS (Spatial SQL), QGIS zur Visualisierung

\* \*\*Automatisierung \& KI:\*\* Python (`geopandas`, `sqlalchemy`, `requests`, `pillow`, `torch`, `transformers`)

\* \*\*Datenquellen (Open Data):\*\* ALKIS Niedersachsen (LGLN), Marktstammdatenregister (Bundesnetzagentur), DOP20-Luftbilder (LGLN WMS), Solarkataster Landkreis Diepholz (WMS)



```text

Projekt2/

├── scripts/

│   ├── 01\_etl\_alkis.py               # Lädt ALKIS-Flurstücke und Gebäude in PostGIS

│   ├── 02\_etl\_mastr\_pv.py            # Lädt aktive PV-Anlagen (>= 30 kWp) aus dem MaStR

│   ├── 03\_geoai\_dop20\_pv\_check.py    # KI-Versuch 1: Gesamtdach-Bewertung (Twistringen)

│   └── 04\_geoai\_patch\_check.py       # KI-Versuch 2: Kachel-Bewertung (Twistringen)

├── sql/

│   ├── 01\_init\_schemas.sql           # Datenbank-Schemas (alkis, analysis, geoai)

│   ├── 03\_spatial\_analysis.sql       # Gebäudefilter, Brutto-Potenzial \& Flurstücks-Überbauung

│   ├── 04\_benchmark.sql              # Performance-Test mit und ohne GIST-Index

│   └── 05\_mastr\_nettopotenzial.sql   # 2-stufiger Bestandsabgleich \& KPI-Views

├── requirements.txt

└── README.md

