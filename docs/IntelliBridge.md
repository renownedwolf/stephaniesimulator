# Stephanie IntelliBridge: documentatie en moduskeuze

Bron: [aanvullende gebruiksaanwijzing](Stephanie_IntelliBridge_V1.0.de.pdf),
Fritz Stephan GmbH, ZGA-070-1025V1.0.0-HAO-de, oktober 2025,
vanaf Stephanie-software V2.8.0. De bestandsnaam bevat 2020; de documentkop vermeldt oktober 2025.

## Bediening vanaf simulatorversie 1.7

De gebruiker kiest rechtstreeks de beademingsmodus (sVMode). De simulator kiest
intern de bijbehorende oorspronkelijke .bin/.rpt-tabel. De keuzelijst sVent
bevat de overdraagbare opties van die tabel. Dit is geen klinische
compatibiliteitsmatrix: niet iedere combinatie hoeft op een echte Stephanie
beschikbaar te zijn.

| Interne tabel | sVMode | sVent-opties uit de profielbestanden, naast Geen/leeg |
| --- | --- | --- |
| 1 | SIMV, SIMV+ | PC, VC, nPC, TC, PRVC, PAV, PSV, VS |
| 2 | CMV, ACV, ACV+, STBY | PC, VC, nPC, TC, PRVC, HFO |
| 3 | CPAP, PAV | n, TC, PSV, VS, BC, MVG, HFO, PAV |
| 4 | HFO, HiFlow, SPO2 | n, HFO |

De interface toont SIMV+ als DUOPAP / SIMV+, STBY als Standby en SPO2 als
SpO₂ (protocoloptie). De oorspronkelijke bytes en indices blijven behouden.
Bij een wissel binnen dezelfde tabel blijft de verbinding actief. Vanaf versie 1.8 blijft ook bij een wissel
naar een andere tabel de seriële poort open en de leeslus actief. De gewijzigde
identificatie kan wel tot herherkenning door EC10 leiden. Dat gedrag moet op de
testopstelling worden vastgesteld; de oorspronkelijke tabellen garanderen geen
ononderbroken monitorweergave.

Meetwaarden blijven behouden. Bij een tabelwissel worden sVent, sVSupp en de
alarm-/INOP-keuzen teruggezet naar Geen/leeg, omdat hun indices tabelgebonden
zijn. De gekozen sVMode wordt expliciet opgeslagen en na verversen teruggelezen.

## Verschillen tussen handleiding en huidige profielbestanden

Tabel 3 op pagina 8 noemt CMV, SIMV, ACV, ACV+, CPAP, DUOPAP/SIMV+, PAV,
HFO en HiFlow. Voor sVent noemt zij PC, VC, nPC en n. Pagina 9 verklaart
nPC als niet-invasieve PC-beademing en n als niet-invasieve DUOPAP of CPAP.
De handleiding geeft geen volledige matrix van toegestane combinaties.

De huidige profielbestanden bevatten extra legacy-/protocolopties zoals STBY,
SPO2 en verschillende aanvullende vormen. Deze blijven beschikbaar voor
protocoltests. De handleiding noemt bovendien aparte ACTIVE/INACTIVE-velden
sPRVCo, sPSVo, sTCo en sBUo. Het huidige datatelegram heeft deze vier velden
niet; deze mogen niet zonder nieuwe overeenkomende specificatiebestanden
worden toegevoegd. sVSupp blijft daarom een aparte bestaande protocolkeuze.

Ook enkele meet-/instelvelden verschillen, bijvoorbeeld FICO2 en sTV.
De nieuwe handleiding wordt niet gebruikt om de bestaande 44-waarden-layout
stilzwijgend te wijzigen.

## Verbinding en alarmen

Pagina 6 beschrijft RS-232, 8 databits, 1 stopbit en geen pariteit.
Pagina 17 vermeldt automatisch 19200 baud bij keuze van IntelliBridge;
9600 baud is eveneens mogelijk. Pagina 15 noemt EC5 #104 en Open Interface
ED/BD101. Controleer bij de testopstelling welke adapter daadwerkelijk wordt gebruikt.

Pagina 9 vermeldt overdracht iedere 2048 ms, waarna de monitor extra tijd
voor verwerking kan nodig hebben. Centrale-monitoralarmen worden niet
teruggezonden naar de ventilator. Hardwarealarmen worden op prioriteit
gebundeld als Ventilator HP of Ventilator MP. Dit document verklaart niet
waarom de EC10-instelling Opgenomen/Genegeerd na een herstart zou veranderen.
