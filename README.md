# Stephanie 5 simulator voor macOS

Deze tool laat een laptop de seriële Open Interface van Stephanie 5 nabootsen. Het is een eerste implementatie voor een testopstelling zonder patiënt. De tool is getest met software en een virtuele seriële poort; herkenning op een echte EC10/IntelliVue is nog niet gevalideerd. De monitor kan deze data als echte Stephanie-data behandelen.

## Aansluiting

Mac → USB-RS232-adapter → apparaatconnector van EC5 Open Interface → Philips-verbindingskabel → EC10 in testmonitor.

De Mac vervangt Stephanie. De EC5 is een ID-module, geen USB-adapter. De CAT5-aansluiting van EC5/EC10 is in deze opstelling geen Ethernet-netwerkpoort. De RS232-pinbezetting moet overeenkomen met die van Stephanie en de betreffende EC5-optie. Gebruik geen TTL-seriële adapter. Of een nullmodemkabel of genderchanger nodig is, kan zonder de exacte EC5-optie/pinbezetting niet worden vastgesteld; sluit niet willekeurig extra kabels tussen.

## Starten

1. Pak de ZIP uit. Installeer Python 3 voor macOS van https://www.python.org/downloads/macos/ als Python 3 ontbreekt.
2. Open Terminal in deze map en voer uit:

```bash
bash Start.command
```

De eerste start maakt een lokale Python-omgeving en installeert pyserial; internet is hiervoor nodig. Daarna opent de bediening op http://127.0.0.1:8765. Als de browser niet opent, open dit adres zelf.

3. Kies de seriële poort uit de dropdown met alle aanwezige `/dev/cu*`-poorten. `/dev/cu.usbserial-FTF8UHHF` wordt vooraf geselecteerd als deze beschikbaar is; anders de eerste beschikbare poort. Klik na het aansluiten van een andere adapter op **Poorten verversen**, bijvoorbeeld om `/dev/cu.PL2303G-USBtoUART10` te kiezen. Stop de simulator vóór een poortwissel. Kies de baudrate die ook voor de EC10 is ingesteld; 19200 is vooraf ingevuld, maar dit is geen automatische detectie.
4. Laat eerst profiel 1 actief. Controleer de testwaarden en klik Start simulator.
5. De simulator wacht op de aanvragen van de EC10. Herkenning levert de bijbehorende specificatietabel; meetaanvragen leveren actuele ingestelde testwaarden.
6. Wijzig waarden of alarmen en klik Waarden toepassen. Profielwissels worden zonder sluiten van de seriële poort toegepast; de monitor kan door de gewijzigde profielidentificatie opnieuw herkenning nodig hebben.
7. Stop sluit de seriële verbinding. Ctrl+C in Terminal stopt ook de lokale server.

## Wat is geïmplementeerd

- Herkenning via HP-VueLink-1a en de SIMULATOR-signatuur uit de Stephanie-library.
- Ongewijzigde Engelse spectabl-specificatietabellen van vier profielen, inclusief hun CRC.
- Aanvraag 02 00 66 62 en antwoord 82 63 met vier statusbytes, vier identificatiebytes, 44 big-endian numerics en drie mode/enumbytes; CRC-16 met poly 0x1021, init 0.
- Resolutie en toegestane ranges per signaal uit de Philips-specificatierapporten.
- Niet-beschikbare signalen als 0x7FFF. De oorspronkelijke Stephanie-code gebruikt dit sentinel ook voor ontbrekende numerics.
- Profielspecifieke modekeuzes, één apparaatalarm, één INOP en één general INOP tegelijk.
- RX/TX-log en session.log. Het aantal TX-antwoorden toont alleen lokaal verzonden antwoorden; het bewijst geen acceptatie door de monitor.

Geen realtime analoge curves, geen fysiologisch ademmodel, geen besturing van een ventilator en geen wijzigingen aan EC10-configuratiebestanden. Waarden blijven constant tot je ze aanpast. De beginwaarden zijn voorbeelden en geen behandelinstellingen. Niet alle relaties tussen voorbeeldwaarden zijn fysiologisch doorgerekend.

## Technische bijzonderheid

De opgeslagen herkenningssignatuur in de Stephanie-library eindigt voor HP-VueLink-1a op 89 01, terwijl de gewone CRC over de header en tekst 89 00 oplevert. De simulator accepteert beide exacte aanvragen. Voor SIMULATOR accepteert hij zowel de librarysignatuur als de berekende CRC. Dit is een compatibiliteitskeuze die aan de echte verbinding moet worden getoetst.

## Bij geen beeld op de monitor

- RX blijft nul: controleer of EC10 en testmonitor actief zijn, de juiste EC5 is aangesloten, de baudrate klopt en TX/RX/GND correct zijn bedraad.
- RX loopt op, TX blijft nul: aanvragen worden nog niet herkend; stuur session.log voor analyse. De tool antwoordt uitsluitend op bekende signatures, niet op willekeurige bytes.
- TX-specificatie zichtbaar, maar geen meetaanvragen: herkenning kan niet zijn geaccepteerd; log en monitorstatus zijn nodig.
- Meetaanvragen en TX-data zichtbaar, maar geen numerics: controleer monitorselectie en de gebruikte Open Interface-driver.
- Alarm blijft uit: EC10-instelling Apparaat alarmen kan op Genegeerd staan; de simulator verandert die keuze niet.
- Poort is bezet: sluit andere serial-tools. Na opnieuw aansluiten kan macOS een andere poortnaam geven.

## Bronnen en validatie

Protocol gereconstrueerd uit het Stephanie 1.1.0-pakket: spectabl_*_EN.rpt, spectabl_*_EN.bin en IntellibridgeLibProcessMessage / CalculateCRC in D098_Mainboard_Software. Die binaire applicatie wordt niet meegeleverd. De opgenomen specificatietabellen komen uit het eigen aangeleverde pakket.

Softwaretests: CRC-controle alle vier tabellen; CRC-checkvector; fragmentatie, meerdere aanvragen en rommel vóór een aanvraag; lengte, schaling, identiteit en afwijzing van ongeldige waarden; herkenning en meetantwoord via een virtuele seriële poort. Deze tests vervangen geen controle op echte hardware.

Tests uitvoeren vanuit de map: `python3 -m unittest -v test_protocol.py` (pyserial vereist).

## Versie 1.1 en hardwarelog van 1 oktober 2026

De EC10 in de aangeleverde session.log verstuurt de herkenningssignatuur als 15 bytes eindigend op 61 89, zonder de verwachte laatste CRC-byte. Versie 1.0 wachtte daardoor op een extra byte. Versie 1.1 herkent deze exacte waargenomen variant direct. De standaard 16-bytevarianten blijven ondersteund; de extra laatste byte wordt zo nodig genegeerd als los restbyte. Dit is een specifieke compatibiliteitsuitzondering, geen algemene uitschakeling van CRC-controle.

De seriële leeslus verwerkt nu ontvangen bytes zodra ze beschikbaar zijn, in plaats van tot 100 ms op een blok van 256 bytes te wachten. Deze vertraging was vooral relevant bij korte meetaanvragen.

Het hardwarelog bevat twee succesvolle specificatieoverdrachten met daaropvolgende meetaanvragen. Eén sessie bevat alarmstatus 0, de andere status 1. Het log registreerde niet de drie mode/enumbytes, zodat de exacte mode niet uit de oude TX-logregels valt af te leiden. Er is daarom geen bewijs dat uitsluitend standby werkt.

Extra tests dekken de 15-byte herkenning op iedere fragmentgrens, herhaalde herkenning, de standaard extra 00/01-byte, een ongeldige signatuur en een virtuele seriële uitwisseling met precies de waargenomen aanvraag. Validatie van versie 1.1 op de echte monitor moet nog plaatsvinden.

## Versie 1.2

Waarden toepassen werkt tijdens de actieve verbinding en vervangt de waarden zonder de seriële poort te sluiten. De EC10 ontvangt de gewijzigde waarden bij de volgende meetaanvraag, normaal ongeveer elke twee seconden. Er worden geen ongevraagde telegrammen verstuurd. De bediening bevestigt de wijziging en voorkomt browsercache van de oude interface. Profielwissels zijn tijdens de verbinding geblokkeerd; wijzigingen van meetwaarden, instellingen en alarmen binnen hetzelfde profiel werken direct via Waarden toepassen.

De seriële test controleert dat PIP, PEEP, FiO2 en alarmstatus wijzigen in het volgende antwoord terwijl exact dezelfde verbinding en leeslus actief blijven.

## Versie 1.8: profielwissel zonder poortherstart

De moduskeuze sluit en heropent de seriële poort niet meer bij een tabelwissel.
De backend accepteert de wissel tijdens de verbinding en vervangt profiel,
waarden en status onder hetzelfde slot. Een meetantwoord bevat daardoor steeds
één volledige configuratie; de bestaande leeslus blijft actief. De oorspronkelijke
specificatie en identificatie van ieder profiel blijven behouden.

Dit verwijdert de onderbreking die de simulator zelf veroorzaakte. Het garandeert
niet dat EC10/IntelliVue zonder onderbreking blijft weergeven: de identificatie
verandert en de monitor kan opnieuw de specificatie opvragen. Controleer in het
hardwarelog de laatste oude TX-data, de eerste nieuwe TX-data, eventuele nieuwe
RX-specificatieaanvragen en de monitorweergave. De simulator stuurt alleen een
specificatie als antwoord op een specificatieaanvraag.

Ook de aangeleverde EVE-profielen hebben verschillende identificaties. Hun
bestanden bewijzen geen onderbreking bij een echt EVE-apparaat. Voor volledig
ononderbroken overdracht over modusgrenzen is, als EC10 werkelijk herinitialiseert,
een door apparaat en ontvanger ondersteunde vaste specificatietabel met alle
benodigde modus-/enumteksten nodig. Alleen een identificatie vastzetten is onjuist:
dezelfde modusindex heeft per tabel een andere betekenis.

## Experimenteel Stephanie-scherm en passieve long (test-branch)

Kies rechtsboven de beademingsmodus. De gemeten waarden links zijn alleen-lezen;
SpO₂ blijft een onafhankelijke, handmatig instelbare testwaarde. Rechts staan de
instellingen. Onder Parameters staan compliantie (ml/mbar), weerstand
(mbar/(l/s)) en lekgeleiding (l/min/mbar).

Het ééncompartimentmodel berekent een stationaire drukgestuurde cyclus uit
Pinsp (absolute inspiratiedruk), PEEP, frequentie en Tinsp. De expiratie duurt
60/frequentie minus Tinsp; sExpTi en sIE sturen het model niet aan. De defaults
zijn die van de EasyLung Neonatal uit de aangeleverde tabel: 1 ml/mbar
compliantie, 200 mbar/(l/s) weerstand en geen lekkage. Bij dit preset wordt een
berekend totaalvolume (inclusief PEEP-vulling) boven 50 ml geweigerd; het
niet-lineaire gedrag bij de mechanische eindstop is niet bekend en wordt niet
nagebootst. Het blijft een lineaire benadering, geen gekalibreerde replica.
Wijzigingen aan C, R of lekkage schakelen naar aangepaste longparameters zonder
deze specifieke presetlimiet. Het model levert
Pmean, inspiratoir/expiratoir teugvolume, minuutvolume en drie curven. Dezelfde
berekende meetwaarden worden via IntelliBridge aangeboden, afgerond op de
protocolresolutie. De curven gebruiken de ongeronde modeldata.

Drukgestuurde CMV, SIMV en ACV-varianten gebruiken uitsluitend verplichte
ademteugen, zonder spontane ademhaling of triggering. CPAP heeft bij deze
passieve long geen ademteugen. VC, PAV, HFO, HiFlow en overige niet ondersteunde
modi tonen geen modelcurven en bieden modelmetingen als niet beschikbaar aan.
Dit is geen gevalideerd apparaatmodel en modelinstellingen worden niet op schijf
bewaard. Een gewijzigde instelling berekent direct een nieuwe stationaire cyclus;
transiënten tussen instellingen zijn nog niet gemodelleerd.

Lekkage is een parallelle uitstroom naar de omgeving bij een ideale drukbron.
De flowcurve is de nettoflow bij de ventilator; de volumecurve toont opgeslagen
longvolume boven het PEEP-evenwicht. Expiratoir volume telt alleen terugkerende
flow; een lek kan die verminderen zonder dat de ideale bron druk verliest.
SpO₂ heeft geen koppeling aan gaswisseling. Alarmen blijven handmatig gekozen.
Freeze pauzeert alleen het beeld, niet de seriële antwoorden. Vaste curveschalen
kunnen hoge modelwaarden afsnijden. Poortbediening en communicatielog blijven
beschikbaar.
