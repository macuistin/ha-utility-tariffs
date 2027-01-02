# Utility Tariffs

### Wisse, was deine Energierechnung sein wird, bevor sie kommt. In 80 Ländern, mit dem echten Tarif deines Anbieters oder deinem eigenen.

[English](README.md) · **Deutsch** · [Español](README.es.md)

> Diese Übersetzung wurde nicht von einer Muttersprachlerin oder einem Muttersprachler geprüft. Wenn
> etwas falsch oder seltsam klingt, [sag uns Bescheid](https://github.com/macuistin/ha-utility-tariffs/issues/new).
> Bei Abweichungen gilt die [englische Fassung](README.md). Die übrige Dokumentation gibt es nur auf Englisch.

<img src="docs/images/readme-logo.png" alt="Utility-Tariffs-Logo" width="252">

[![Marketplace][hacs-badge]](https://github.com/hacs/integration)
![Installationen][analytics-badge]
[![Version][release-badge]](https://github.com/macuistin/ha-utility-tariffs/releases)
[![Commit-Aktivität][commits-badge]](https://github.com/macuistin/ha-utility-tariffs/commits/main)
[![Lizenz][licence-badge]](LICENSE)

[hacs-badge]: https://img.shields.io/badge/Marketplace-Default-41BDF5.svg
[analytics-badge]: https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.utility_tariffs.total
[release-badge]: https://img.shields.io/github/v/release/macuistin/ha-utility-tariffs
[commits-badge]: https://img.shields.io/github/commit-activity/y/macuistin/ha-utility-tariffs
[licence-badge]: https://img.shields.io/github/license/macuistin/ha-utility-tariffs

- **Deine Rechnung bisher, so wie dein Anbieter sie ausstellt:** Grundpreis, Stufen und Zeitbänder,
  Tag- und Nachtpreise, Abgaben, Steuern, Einspeisevergütung und deine Abrechnungsdaten.
- **Dein echter Tarif in zwei Minuten:** Wähle Land, Anbieter und Tarif aus einem gepflegten
  Tarifspeicher. Die Preise aktualisieren sich jede Nacht von selbst.
- **Bist du im richtigen Tarif?** Deine letzte Rechnung wird unter jedem anderen Tarif neu berechnet,
  und du siehst, was der günstigste gespart hätte.
- **Dein eigener Tarif, falls deiner fehlt:** Gib deine eigenen Preise ein oder füge jedes Gut hinzu,
  das pro kWh, Kubikmeter, Liter oder Kilogramm abgerechnet wird, mit Preisänderungen ab dem Tag,
  den du festlegst.

**Installation:** Suche im Marketplace (HACS) nach **Utility Tariffs**. Die Schritte stehen unter [Schnellinstallation](#schnellinstallation).

[hacs-button]: https://my.home-assistant.io/badges/hacs_repository.svg
[hacs-link]: https://my.home-assistant.io/redirect/hacs_repository/?owner=macuistin&repository=ha-utility-tariffs&category=integration
[add-button]: https://my.home-assistant.io/badges/config_flow_start.svg
[add-link]: https://my.home-assistant.io/redirect/config_flow_start/?domain=utility_tariffs

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/bill-dashboard-light.png">
  <img src="docs/images/bill-dashboard.png" alt="Das Rechnungs-Dashboard: die Rechnung bisher, der aktuelle Preis und eine Kachel für jede Seite" width="640">
</picture>

Das ist das [Rechnungs-Dashboard](#das-rechnungs-dashboard), das zur Integration gehört. Die Bilder
auf dieser Seite zeigen Beispiel-Zählerstände, bewertet mit veröffentlichten Tarifen.

## Warum sie nutzen

- **Sie folgt deinem echten Tarif.** Wähle Land, Anbieter und Tarif aus einem gepflegten
  Tarifspeicher mit Tarifen aus 80 Ländern. Er enthält den Aufbau des Tarifs, nicht einen
  einzigen Preis: Grundpreis, Stufen, Zeitbänder, Abgaben und Steuern.
- **Sie rechnet die ganze Rechnung.** Kein Börsenpreis, sondern der Preis, den du zahlst, mit den
  Abrechnungsdaten deines Anbieters, damit die Rechnung bisher zu der Rechnung passt, die du bekommst.
- **Du kannst eigene Tarife festlegen.** Gib einen Tarif ein, den der Speicher nicht enthält, für
  Strom oder Gas, oder füge ein eigenes Gut hinzu, das pro kWh, Kubikmeter, Liter, Kilogramm oder
  Stück abgerechnet wird. Füge Preisänderungen mit dem Starttag hinzu, frühere Tage behalten ihren
  Preis.
- **Sie bleibt aktuell.** Preisänderungen werden jede Nacht aus dem Speicher gelesen, ein neuer
  Preis oder eine neue Steuer wartet also nicht darauf, dass du eine Zahl änderst.
- **Sie braucht keine bestimmte Hardware.** Die Preise funktionieren allein. Für die Rechnung gib
  ihr einen beliebigen Energiesensor in kWh, der nur steigt.

## Das Rechnungs-Dashboard

Füge ein Dashboard hinzu, wähle unter Community-Dashboards **Utility Tariffs**, und es ist da. Es
wird nichts eingefügt und keine Karte muss installiert werden. Jeder hinzugefügte Tarif, Strom oder
Gas, hat einen eigenen Tab. Ein Tab zeigt die Rechnung bisher und wohin sie läuft, den aktuellen
Preis und eine Kachel für jede Seite dahinter. Die Seiten unten sind die für Strom; der Gas-Tab hat
die, die für Gas gelten.

| Seite | Was sie beantwortet |
| --- | --- |
| Diese Rechnung | Was hat jede Zeile der Rechnung gekostet, wohin läuft sie und wie steht sie im Vergleich zur letzten, Tag für Tag und Rechnung für Rechnung? |
| Geld sparen | Was kann ich tun, um weniger zu zahlen, und was ist jede Änderung im Monat wert? |
| Einsparungen | Was haben Solar und Batterie von der Rechnung abgezogen? |
| Beste Zeit | Wann ist Strom heute am günstigsten, und was kostet jetzt eine Wäsche oder eine Ladung? |
| Tarifverlauf | Wie haben sich meine Preise geändert, und wann ist die nächste Änderung? |
| Effizienz | Was kostet mich eine Einheit wirklich, woher kam die Energie und was läuft ständig? |
| Tarif | Wo steht mein Tarif, und wie hoch wäre meine letzte Rechnung beim nächsten gewesen? |

![Die Seiten Geld sparen, Einsparungen, Beste Zeit, Tarifverlauf und Effizienz](docs/images/bill-dashboard-pages.png)

<p align="center">
  <img src="docs/images/bill-dashboard-this-bill.png" alt="Die Seite Diese Rechnung, Zeile für Zeile, Tag für Tag und Rechnung für Rechnung, und die Seite Tarif" width="640">
</p>

Es folgt einem hellen oder dunklen Design, ordnet sich auf dem Handy in einer Spalte an und zeigt
seine Texte auf Dänisch, Niederländisch, Englisch, Französisch, Deutsch, Irisch, Italienisch,
Portugiesisch oder Spanisch, je nach der in Home Assistant eingestellten Sprache. Braucht eine Seite
einen Zähler, den du nicht eingerichtet hast, oder mehr Verlauf, sagt sie das. Die
[Dashboard-Seite](docs/examples/README.md) hat die Einzelheiten und eine Kopie zum Einfügen und
Ändern.

![Dieselben Seiten in einem hellen Design](docs/images/bill-dashboard-pages-light.png)

## Bist du im richtigen Tarif?

Jede Nacht wird deine letzte vollständige Rechnung unter jedem anderen Tarif in deinem Land und
Gebiet neu bewertet, aus der Energie, die deine eigenen Zähler erfasst haben. **Tarifrang** sagt,
wo dein Tarif steht, und **Ersparnis des günstigsten Tarifs** sagt, was der günstigste gespart
hätte.

<p align="center">
  <img src="docs/images/cheapest-plans.png" alt="Die Karte der günstigsten Tarife: dein Tarif im Vergleich zu den anderen, mit der Rechnung, die jeder ergeben hätte" width="420">
</p>

## Halbstündliche Preise

Ein Tarif mit halbstündlichem Preisfeed, etwa Agile Octopus, wird aus den veröffentlichten Preisen
berechnet. Die Preise für morgen erscheinen, sobald sie veröffentlicht sind, und vorher wird nichts
geschätzt. Die günstigsten und teuersten Zeitfenster, die Preisbewertung und die Warnungen bei
niedrigem und hohem Preis funktionieren mit jedem Tarif.

![Der halbstündliche Bezugspreis von heute bei einem dynamischen Tarif, mit dem aktuellen Preis, seiner Bewertung und dem günstigsten Zeitfenster](docs/images/dynamic-prices.png)

## Echte Kosten im Energie-Dashboard

Die Sensoren für Bezugs- und Einspeisepreis funktionieren als Preisentitäten des
Energie-Dashboards. Ist ein Bezugszähler eingerichtet, schreibt die Integration auch Statistiken für
Kosten und Einspeisevergütung, die den Grundpreis enthalten.

![Das Energie-Dashboard mit den Bezugskosten und der Einspeisevergütung aus dem Tarif](docs/images/energy-dashboard-costs.png)

## Was du bekommst

| | |
| --- | --- |
| **Preise** | Bezugs- und Einspeisepreis jetzt, Preisstufe, nächste Änderung, Bewertung von sehr niedrig bis sehr hoch |
| **Dynamische Tarife** | Tarife mit halbstündlichem Preisfeed werden aus den veröffentlichten Preisen berechnet, mit einem Sensor für Preisspitzen |
| **Zeitfenster** | Das günstigste und teuerste Fenster einer wählbaren Länge, und eine Aktion `find_window` für eine Last mit einer bestimmten Leistung |
| **Prognose** | Bekannte Preise für die nächsten 48 Stunden, kommende Änderungen, Warnungen bei niedrigem und hohem Preis |
| **Rechnung** | Die Rechnung bisher aus deinen eigenen Zählern, an die Abrechnungsdaten deines Anbieters angepasst, Zeile für Zeile, und eine HTML-Rechnungszusammenfassung |
| **Einsparungen** | Was Solar und eine Batterie in diesem Abrechnungszeitraum gespart haben |
| **Günstigere Tarife** | Deine letzte Rechnung, neu bewertet unter jedem anderen Tarif in deinem Land und Gebiet |
| **Gas** | Ein Gastarif neben deinem Stromtarif, mit eigenem Preis, eigener Rechnung und eigenem Gerät |
| **Wofür Wasser, Gas oder Öl verbraucht wurde** | Jedes Wassergerät, Heizung und Warmwasser getrennt, wie lange der Öltank reicht, und wie du weniger verbrauchst |
| **Kosten jedes Geräts** | Jede smarte Steckdose und jeder andere Gerätezähler Stunde für Stunde berechnet, mit der Herkunft des Stroms, für heute, 7 Tage, jede Rechnung oder ein Jahr. Im Dashboard hinzufügen, benennen und ausblenden |
| **Energie-Dashboard** | Preisentitäten sowie Kosten- und Vergütungsstatistiken mit dem Grundpreis darin |
| **Deine eigenen Tarife** | Feste, Tag-/Nacht-, Spitzen- und zeitgesteuerte Preise, von dir eingegeben, für einen Tarif, den der Speicher nicht enthält, und eigene Güter, abgerechnet pro kWh, Kubikmeter, Liter, Kilogramm oder Stück, jeweils mit eigenen Preisänderungen mit Datum, eigener Rechnung und eigenem Dashboard-Tab |
| **Funktioniert offline** | Tarife und Preise liegen auf dem Datenträger, die Sensoren laufen also weiter, wenn der Speicher nicht erreichbar ist |

<p align="center">
  <img src="docs/images/entities.png" alt="Einige der Sensoren für Preis, Preisstufe und Zeitfenster auf der Geräteseite" width="360">
</p>

## Was du damit machen kannst

Eine Last im günstigsten Zeitfenster laufen lassen:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.electricity_tariff_cheapest_window_active
    to: "on"
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.dishwasher
```

Warnen, wenn der Preis hoch ist:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.electricity_tariff_import_price_rating
    to:
      - high
      - very_high
actions:
  - action: notify.notify
    data:
      message: Electricity is dear right now.
```

Weitere Ideen:

- Eine Batterie oder ein Auto zum günstigen Preis laden und für den teuren zurückhalten.
- Die Rechnungszusammenfassung am Ende jedes Abrechnungszeitraums mit der Aktion `utility_tariffs.bill_summary` senden.
- Jeden Monat prüfen, ob ein anderer Tarif weniger gekostet hätte.

Die IDs deiner Entitäten beginnen mit dem Namen des Geräts deines Tarifs. Die
[Funktionsseite](docs/features.md) hat mehr.

## Schnellinstallation

1. Suche im Marketplace nach **Utility Tariffs**, lade es herunter und starte Home Assistant neu.
2. Öffne Einstellungen, Geräte & Dienste, Integration hinzufügen, und wähle **Utility Tariffs**.
3. Wähle Strom oder Gas, dann Land, Anbieter und Tarif, oder gib deine eigenen Preise ein.
4. Optional: Wähle deine Energiezähler, für die Rechnung, die Einsparungen und die Tarifrangliste.

Abkürzungen, wenn du lieber einen Button nutzt:

[![Das Repository im Marketplace öffnen][hacs-button]][hacs-link]
[![Die Integration hinzufügen][add-button]][add-link]

<p align="center">
  <img src="docs/images/setup-4-plan.png" alt="Die Liste von Anbietern und Tarifen bei der Einrichtung, mit einem Suchfeld" width="420">
</p>

Home Assistant braucht Internetzugang, um den Tarifspeicher zu lesen. Die
[Einrichtungsanleitung](docs/setup-guide.md) zeigt jeden Schritt.

## Abdeckung und wie du helfen kannst

Der Speicher enthält Tarife aus 80 Ländern für Strom und etwa einem Dutzend für Gas und
wächst weiter. Die Abdeckung ist ungleich: Manche Länder haben jeden Anbieter, andere einen
einzigen regulierten Tarif. Synchronisierungsjobs halten die Preise aktuell, doch Anbieter ändern
ihre Seiten, und eine Quelle kann ausfallen.

**Strom:** Albanien, Andorra, Argentinien, Armenien, Aserbaidschan, Australien, Bahrain, Belgien, Bermuda, Bosnien und Herzegowina, Brasilien, Bulgarien, Chile, Deutschland, Dominikanische Republik, Dänemark, Ecuador, Estland, Finnland, Frankreich, Georgien, Ghana, Griechenland, Indien, Irland, Island, Israel, Italien, Japan, Kamerun, Kanada, Kenia, Kolumbien, Kosovo, Kroatien, Lettland, Liechtenstein, Luxemburg, Malaysia, Malta, Mauritius, Monaco, Montenegro, Namibia, Nordmazedonien, Norwegen, Oman, Pakistan, Peru, Philippinen, Polen, Portugal, Republik Moldau, Ruanda, Rumänien, Sambia, San Marino, Schweiz, Senegal, Serbien, Singapur, Slowakei, Slowenien, Spanien, Sri Lanka, Südafrika, Südkorea, Tadschikistan, Taiwan, Trinidad und Tobago, Türkei, Uganda, Ungarn, Uruguay, Vereinigte Staaten, Vereinigtes Königreich, Vietnam, Zypern, Äthiopien, Österreich.

**Gas:** Australien, Dänemark, Irland, Kanada, Kroatien, Mexiko, Polen, Portugal, Singapur, Sonderverwaltungsregion Hongkong, Spanien, Vereinigtes Königreich.

<a href="https://powercompare.org"><img src="docs/images/powercompare-logo-card.png" alt="powercompare" height="44"></a>

Um vor der Installation zu sehen, was verfügbar ist, durchstöbere dieselben Daten auf
[powercompare.org](https://powercompare.org), einer eigenen Seite, Land für Land.

**Fehlt dein Anbieter, oder sieht ein Preis falsch aus?** Bitte
[sag uns Bescheid](https://github.com/macuistin/ha-utility-tariffs/issues/new?template=tariff-source.md).
Diese Meldung ist die nützlichste Hilfe für das Projekt. Bis dein Tarif da ist, gib deine eigenen
Preise ein.

> **Hinweis zu den Daten.** Die Tarifdaten stammen aus einem gepflegten Tarifspeicher. Sie werden
> mit den Methoden dieses Speichers gesammelt, und jede Quelle wird auf ihre eigene Weise gelesen.
> Manche Quellen müssen mit der Zeit angepasst werden und können sich stark ändern. Wir versuchen,
> so viele wie möglich aktuell zu halten. Die Liste ist nicht vollständig, weil sich nicht jeder
> Tarif leicht erfassen lässt. Wir versuchen, mit der Zeit mehr hinzuzufügen.
>
> **Keine von Hand eingegebenen Tarife im Speicher.** Ein von Hand eingegebener Tarif veraltet
> unbemerkt, deshalb enthält der Speicher nur Tarife, die eine Quelle aus einer veröffentlichten
> Seite, Datei oder einem Feed liest. Deshalb lässt dich diese Integration deine eigenen Preise für
> den eigenen Gebrauch eingeben. Um einen Anbieter anzufragen oder Feedback zu geben,
> [schlage eine Quelle vor](https://github.com/macuistin/ha-utility-tariffs/issues/new?template=tariff-source.md).

![So funktioniert es: der gepflegte Tarifspeicher und deine optionalen Energiezähler speisen Utility Tariffs, das Preise, die Rechnung und günstigere Tarife liefert](docs/images/how-it-works.png)

## Dokumentation

Die Dokumentation gibt es nur auf Englisch.

| Seite | Inhalt |
| --- | --- |
| [Installation](docs/installation.md) | Installieren, einen Tarif einrichten, entfernen |
| [Setup guide](docs/setup-guide.md) | Einrichtung und Neukonfiguration Schritt für Schritt, mit Bildern |
| [Configuration](docs/configuration.md) | Optionen, Abrechnungsdaten, eigene Preise, Tarif wechseln |
| [Features](docs/features.md) | Rechnung bisher, Einsparungen, günstigere Tarife, Energie-Dashboard, Rechnungszusammenfassung |
| [Entities and actions](docs/entities.md) | Jeder Sensor, die Preisprognose und die Aktionen |
| [Example dashboard](docs/examples/README.md) | Die Rechnung auf einer Seite mit einer Seite hinter jeder Zahl, zum Einfügen, mit Standardkarten |
| [The tariff store](docs/tariff-store.md) | Woher Preise kommen, wie Tarife aktuell gehalten werden, das Dateiformat |
| [Troubleshooting](docs/troubleshooting.md) | Häufige Probleme, bekannte Einschränkungen, einen Fehler melden |

## Wie sie aufgebaut ist

Ich habe einen Speicher mit Tarifen aus aller Welt aufgebaut und aktualisiere ihn jeden Tag. Um sie
zu nutzen, habe ich meine eigene Abrechnungs-Engine gebaut, die eine Rechnung so berechnet, wie es
ein Anbieter tut. Dieses Repository ist der Home-Assistant-Teil, der die Ergebnisse in dein Zuhause
bringt. Als ich die gesammelten Daten sah, habe ich sie auf [powercompare.org](https://powercompare.org)
gestellt, damit du dieselben Daten dort durchstöbern kannst.

## Danke

Danke an [@drake69](https://github.com/drake69). Von dort kam der Wunsch nach Tarifen für jede
Versorgungsart, nicht nur für Strom und Gas
([#153](https://github.com/macuistin/ha-utility-tariffs/issues/153)), und danach auch der Code für die
Preisstufen: ein Preis für die ersten Einheiten einer Rechnung und danach ein anderer. Dieselbe
Änderung behebt, dass eine Preisänderung ihre eigenen Preise verlor, wenn ihr Tag verschoben wurde
([#331](https://github.com/macuistin/ha-utility-tariffs/pull/331)).

Danke an [@lordwizzard](https://github.com/lordwizzard). Von dort kam der Wunsch nach Tarifen in
Michigan und dazu eine echte Rechnung, um sie zu prüfen
([#315](https://github.com/macuistin/ha-utility-tariffs/issues/315)).

Danke an [@BluThunder2k](https://github.com/BluThunder2k). Von dort kam der Wunsch nach Preisstufen
und nach Duke Energy Florida, danach die Prüfung mit echten Rechnungen, die zu einer Korrektur bei
der Wahl der Saison führte ([#237](https://github.com/macuistin/ha-utility-tariffs/issues/237)). Von dort kam auch der Hinweis,
dass bei einem Preiswechsel mitten im Abrechnungszeitraum jede Seite ihre eigene Preisstufe bekam
([#443](https://github.com/macuistin/ha-utility-tariffs/issues/443)).

Danke an [@LKay](https://github.com/LKay). Von dort kamen die Quellen und Rechenwege für Strom, Gas,
Wasser und Solar-Verkaufspreise in Japan, samt dem Vergleich mit echten Rechnungen ([im
Forum](https://community.home-assistant.io/t/1037730/12)).

Danke an BJReplay für den Hinweis auf die Lücken
bei selbst eingegebenen Preisen ([im Forum](https://community.home-assistant.io/t/1037730/13)).

## Lizenz

MIT. Siehe `LICENSE`.
