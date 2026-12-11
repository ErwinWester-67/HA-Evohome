# Handleiding Evohome Planner

*[English version](manual.md)*

Evohome Planner is een app voor Home Assistant waarmee je de weekschema's van je
Honeywell evohome-verwarming bekijkt en aanpast, en die voorkomt dat de
verwarming onnodig lang hoger blijft staan na een handmatige wijziging.

> **Onofficieel.** Deze app is niet gemaakt of ondersteund door Honeywell of
> Resideo. Hij gebruikt dezelfde online dienst als de evohome-app
> (Total Connect Comfort).

## Inhoud

1. [Wat doet de app?](#1-wat-doet-de-app)
2. [Wat heb je nodig?](#2-wat-heb-je-nodig)
3. [Installeren](#3-installeren)
4. [Eerste keer instellen](#4-eerste-keer-instellen)
5. [Overzicht](#5-overzicht)
6. [Schema's bekijken en aanpassen](#6-schemas-bekijken-en-aanpassen)
7. [Back-ups](#7-back-ups)
8. [De bewaker](#8-de-bewaker)
9. [Instellingen](#9-instellingen)
10. [Scripts en automatiseringen (voor gevorderden)](#10-scripts-en-automatiseringen-voor-gevorderden)
11. [Veelgestelde vragen](#11-veelgestelde-vragen)
12. [Problemen oplossen](#12-problemen-oplossen)

## 1. Wat doet de app?

**Schema's.** Je ziet het weekschema van elke kamer (zone) als gekleurde balken:
blauw is koel, geel 18°, oranje 20° en rood 22° of warmer. Je past een schema aan
door bolletjes te verslepen of tijden in te tikken, en je kunt een dag of een
hele zone kopiëren. Pas als jij het controleert en op **Toepassen** klikt, gaat
de wijziging naar evohome.

**Back-ups.** Voor elke wijziging bewaart de app eerst een kopie van alle
schema's. Ging er iets mis, dan zet je met één klik het oude schema terug.

**De bewaker.** Draait iemand aan een radiatorknop of thermostaat, dan blijft
die temperatuur normaal staan tot het volgende moment in het schema, soms pas
's avonds. Bij een *permanente* wijziging zelfs voor altijd. De bewaker maakt
daar een tijdelijke wijziging van, bijvoorbeeld voor 2 uur. Daarna volgt de
kamer vanzelf weer het schema.

De ingebouwde evohome-koppeling van Home Assistant blijft gewoon werken. De app
werkt ernaast.

## 2. Wat heb je nodig?

- **Home Assistant OS** (bijvoorbeeld op een Home Assistant Green of Yellow, of
  een Raspberry Pi). Apps (vroeger "add-ons") werken niet bij een installatie
  als Container of Core.
- De ingebouwde **evohome**-koppeling in Home Assistant, al ingesteld.
- Het e-mailadres en wachtwoord van je **Total Connect Comfort**-account
  (dezelfde gegevens als voor de evohome-app). Zonder account werkt alleen de
  bewaker.

## 3. Installeren

1. Ga in Home Assistant naar **Settings → Apps** en klik rechtsonder op
   **Install app**. De app-winkel opent.
2. Klik rechtsboven op **⋮ → Repositories**.
3. Plak dit adres en klik **Add**:
   `https://github.com/ErwinWester-67/HA-Evohome`
4. Sluit het venster. Onderaan de winkel staat nu **Evohome Planner**. Open het
   en klik **Install**. De eerste keer duurt dat een paar minuten.
5. Klik **Start** en zet **Show in sidebar** aan.
6. In de zijbalk staat nu **Evohome Planner**.

**Bijwerken:** verschijnt er een nieuwe versie, dan zie je dat bij
**Settings → Updates** of op de pagina van de app. Klik **Update**.

## 4. Eerste keer instellen

### Account invullen

Om schema's te lezen en te wijzigen heeft de app je Total Connect
Comfort-account nodig.

1. Ga naar **Settings → Apps → Evohome Planner → Configuration**.
2. De velden zijn verborgen zolang ze leeg zijn. Zet onderaan
   **Show unused optional configuration options** aan.
3. Vul **Email address** en **Password** in en klik **Save**.
4. Ga naar het tabblad **Info** en klik **Restart**.

Je wachtwoord wordt alleen in Home Assistant bewaard en alleen naar Honeywell
gestuurd. Is het wachtwoord onjuist, dan zie je dat in de app onder
**Instellingen → Verbindingen**. De app wacht dan 30 minuten voor een nieuwe
poging, zodat Honeywell je account niet blokkeert.

### Proefstand van de bewaker

Na de installatie staat de bewaker in de **proefstand**: hij laat alleen zien wat
hij zou doen, maar verandert nog niets. Zo kun je eerst rustig kijken. Bekijk na
een paar handmatige wijzigingen bij **Overzicht → Activiteit** wat de bewaker
zou hebben gedaan. Klopt dat, zet de proefstand dan uit bij
**Instellingen → Proefstand**.

## 5. Overzicht

![Overzicht met zones en activiteit van de bewaker](images/nl/overview.png)

Het tabblad **Overzicht** toont:

- **Zones**: per kamer de temperatuur, wat er nu ingesteld is en of de kamer het
  schema volgt. Staat er een tijdelijke wijziging, dan zie je tot wanneer.
- **Activiteit**: wat de bewaker heeft gedaan of (in de proefstand) zou doen,
  met tijd. Bijvoorbeeld: *"Slaapkamer: handmatige wijziging naar 21 °C; override
  van 2 uur gezet"* en later *"Slaapkamer: volgt het schema weer"*. Ook elke
  toegepaste schemawijziging staat erbij, met de dagen en de back-up die vlak
  ervoor is gemaakt. De laatste 100 regels blijven bewaard, ook na een herstart
  of update van de app.

Rechtsboven staat **live** als de pagina verbonden is. Met **Verversen** haal je
alles direct opnieuw op.

## 6. Schema's bekijken en aanpassen

### Het schema lezen

Kies bovenaan een zone. Elke regel is een dag, van 0 tot 24 uur. Een bolletje is
een **schakelmoment**: vanaf dat tijdstip geldt de temperatuur rechts ervan, tot
het volgende bolletje. Vóór het eerste bolletje van een dag geldt nog de laatste
temperatuur van de vorige dag.

### Aanpassen

![Weekschema met het dagpaneel open](images/nl/schedule.png)

- **Bolletje verslepen**: verschuift een schakelmoment (in stappen van
  10 minuten).
- **Op een dag tikken**: opent een paneel waarin je tijden en temperaturen
  precies intikt, een schakelmoment toevoegt (**+ schakelmoment**) of
  verwijdert (✕). Per dag zijn maximaal 6 schakelmomenten mogelijk.
- **Kopiëren naar** (in hetzelfde paneel): vink dagen aan, of kies **ma–vr** of
  **alle**, en klik **Kopieer**. De dag wordt dan overgenomen op die dagen.
- **Sluiten**: met **Sluiten**, het ✕ rechtsboven of de Esc-toets.
- **Zone … kopiëren naar…** (met de naam van de gekozen zone): neemt het hele
  weekschema van deze zone over in andere zones.
- **Wijzigingen van deze zone annuleren**: zet deze zone terug zoals hij in
  evohome staat. Deze knop is er alleen als de zone gewijzigd is.

Een gewijzigde dag of zone krijgt een puntje (•). Onderaan verschijnt een balk:
*"Nog niet naar evohome gestuurd"*. Je wijzigingen staan dan alleen nog in je
browser.

### Toepassen

![Wijzigingen controleren voor het toepassen](images/nl/review.png)

1. Klik onderaan op **Controleren en toepassen…**.
2. Je ziet per zone en per dag het oude schema (doorgestreept) en het nieuwe.
3. Klik **Toepassen**. De app maakt eerst een back-up, schrijft dan het nieuwe
   schema naar evohome en leest het terug ter controle. Dat duurt per zone
   enkele seconden.

Met **Annuleren** in de balk vervallen al je wijzigingen.

> **Let op:** wijzigingen die je nog niet hebt toegepast, raak je kwijt als je
> de pagina sluit of als de app wordt bijgewerkt.

### Voorbeeld: in het weekend langer warm

De woonkamer staat elke dag van 06:30 tot 22:00 op 20°. In het weekend wil je
van 08:00 tot 23:00 21°.

1. Kies **Woonkamer** en tik op **za**.
2. Zet de tijd 06:30 op **08:00** en de temperatuur op **21**.
3. Zet de tijd 22:00 op **23:00**.
4. Vink bij *Kopiëren naar* **zo** aan en klik **Kopieer**.
5. Klik **Controleren en toepassen…**, controleer zaterdag en zondag en klik
   **Toepassen**.

### Voorbeeld: hetzelfde schema voor alle slaapkamers

1. Maak het schema van één slaapkamer zoals je het wilt.
2. Klik **Deze zone kopiëren naar…**, vink de andere slaapkamers aan en klik
   **Kopiëren**.
3. Klik **Controleren en toepassen…** en daarna **Toepassen**. Alle zones gaan
   in één keer.

### Wanneer haalt de app schema's op?

Bij het starten, na elke wijziging en daarna elk uur. Heb je net iets veranderd
in de evohome-app, klik dan **Opnieuw ophalen** (kan hoogstens eens per
2 minuten, om de Honeywell-dienst niet te overbelasten).

## 7. Back-ups

Voor elke wijziging maakt de app een back-up van **alle** zones. De nieuwste 50
blijven bewaard.

- **Bekijken**: toont het schema uit de back-up.
- **Terugzetten…**: toont wat er verandert ten opzichte van nu. Na
  **Toepassen** gaan de schema's uit de back-up terug naar evohome (en daarvoor
  wordt eerst wéér een back-up gemaakt, zodat ook terugzetten ongedaan kan
  worden).

**Voorbeeld:** je hebt per ongeluk een verkeerd schema toegepast. Ga naar
**Back-ups**, kies de back-up van vlak vóór die wijziging, klik
**Terugzetten…** en **Toepassen**.

## 8. De bewaker

### Waarom?

In evohome blijft een handmatige wijziging staan tot het volgende schakelmoment
in het schema. Draai je om 14:00 de keuken hoger en is het volgende
schakelmoment om 22:00, dan stookt de keuken acht uur lang op die hogere
temperatuur. Een *permanente* wijziging blijft zelfs staan tot iemand hem
terugzet.

### Wat doet hij?

De bewaker ziet een handmatige wijziging en maakt er een tijdelijke wijziging
van: **dezelfde temperatuur, maar met een eindtijd**. Daarna volgt de kamer
vanzelf weer het schema.

**Voorbeeld:** de keuken staat volgens het schema op 15°. Om 14:00 draait
iemand de radiatorknop naar 21°. Met een duur van 2 uur zet de bewaker er
"tot 16:00" bij. Om 16:00 gaat de keuken terug naar 15°.

### Goed om te weten

- **Het duurt een paar minuten (tot ongeveer 6).** Een draai aan de knop gaat
  via de evohome-regelaar naar de Honeywell-dienst, en Home Assistant haalt de
  stand daar eens per 5 minuten op. De duur telt vanaf het moment dat de
  bewaker de wijziging ziet.
- **Ook permanente wijzigingen** krijgen een eindtijd.
- **Wijzig je het schema zelf**, dan grijpt de bewaker niet in. Na de eindtijd
  volgt de kamer het schema zoals het op dat moment is.
- **Zet je de kamer zelf terug op het schema**, dan vervalt de eindtijd van de
  bewaker vanzelf.
- **Kies je de temperatuur die het schema op dat moment wil**, dan zet de
  bewaker de kamer direct terug op het schema in plaats van een eindtijd te
  zetten. Dat geldt ook als je de temperatuur wijzigt terwijl de eindtijd van
  de bewaker nog loopt.
- **Blijft een tijdelijke wijziging na de eindtijd hangen** (Honeywell meldt hem
  soms nog terwijl de regelaar het schema al volgt), dan zet de bewaker de
  kamer 10 minuten na de eindtijd terug op het schema.
- **Veiligheid:** moet de bewaker in een zone 4 keer snel na elkaar ingrijpen
  (telkens binnen 15 minuten na de vorige keer), dan laat hij die zone een uur
  met rust. Zo raakt hij nooit in gevecht met iets anders dat steeds een
  temperatuur zet. Wie af en toe aan de knop draait, merkt hier niets van.
- **Warm water** wordt niet bewaakt.

### Een kamer niet bewaken

Wil je dat een kamer met rust gelaten wordt (bijvoorbeeld een kamer waar je
vaak bewust de temperatuur aanpast), kies dan bij **Instellingen → Per zone**
voor **uit**.

## 9. Instellingen

![Instellingen van de bewaker (donker thema)](images/nl/settings.png)

- **Standaardduur**: hoe lang een handmatige wijziging mag blijven (30 minuten
  tot 4 uur). Geldt voor alle zones die op *standaard* staan.
- **Per zone**: een eigen duur per kamer, of **uit**.
- **Proefstand**: aan = de bewaker meldt alleen wat hij zou doen; uit = hij zet
  zelf de eindtijden. De proefstand geldt alleen voor de bewaker: schema's
  wijzigen en back-ups terugzetten werken altijd.
- **Taal**: **Automatisch** volgt de taal van je Home Assistant-profiel; je kunt
  ook vast Nederlands of Engels kiezen. De keuze geldt per browser.
- **Verbindingen**: of de app verbinding heeft met Home Assistant en met
  Honeywell.

Een nieuwe duur geldt voor nieuwe wijzigingen; lopende eindtijden blijven
staan. De pagina volgt automatisch het lichte of donkere thema van Home
Assistant.

## 10. Scripts en automatiseringen (voor gevorderden)

Je kunt de app ook vanuit Home Assistant-scripts en -automatiseringen gebruiken.
Daarvoor is er een kant-en-klaar **package**: één bestand met alles erin.

### Installeren

De stappen staan ook in de app, bij **Instellingen → Scripts**.

1. Klik in de app bij **Instellingen → Scripts** op **Package downloaden**. Het
   adres van de app staat er al in.
2. Zet het in de map `packages` naast `configuration.yaml` (maak die map aan als
   hij nog niet bestaat), bijvoorbeeld met de app **Studio Code Server**.
3. Voeg eenmalig toe aan `configuration.yaml` (staat er al een regel
   `homeassistant:`, zet de tweede regel er dan onder):

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

4. Ga naar **Tools → YAML**, klik **Check configuration** en daarna
   **Restart**.

> **Package ergens anders vandaan?** Het bestand staat ook op
> [GitHub](../evohome_planner/planner/package/evohome_planner.yaml), met het
> adres `http://local-evohome-planner:8099`. Vervang dat dan door het adres dat
> de app toont bij **Instellingen → Scripts** en herstart Home Assistant.

> **Dashboardcards.** De kaarten voor weekschema en logboek uit
> [evohome-cards](https://github.com/ErwinWester-67/evohome-cards) gebruiken
> dit package. Voor evohome-cards 0.5.0 (met de dag-editor) download je het
> package opnieuw vanaf app 0.8.0 en herstart je Home Assistant; voor
> evohome-cards 0.6.0 (een zone kopiëren) vanaf app 0.9.0; voor evohome-cards
> 0.7.0 (concepten, zoals op de webpagina) vanaf app 0.10.0. Verschijnen de
> kaarten niet na een update? Zie "Kaarten verschijnen niet" in de README van
> evohome-cards; meestal is het de cache van de browser of de app.

### De scripts

Ze staan bij **Tools → Actions** en bij **Settings → Automations &
scenes → Scripts**. Net als in de app gaat een schemawijziging in twee stappen:
eerst een voorstel, daarna pas toepassen.

| Script | Wat het doet |
|---|---|
| **Evohome Planner: propose schedule change** | Maakt een voorstel: op bepaalde dagen, van–tot, een temperatuur. Er wordt nog niets veranderd. Je krijgt een melding met wat er zou veranderen en een code. |
| **Evohome Planner: apply proposed schedule change** | Voert een voorstel uit met die code (binnen 30 minuten). |
| **Evohome Planner: set fallback time** | Stelt de duur van de bewaker in, voor één zone of als standaard. |

De velden zijn in het Engels. Voor de dagen gebruik je bijvoorbeeld `mon-fri`,
`sat,sun`, `weekend` of `all`. Tijden in stappen van 10 minuten; als eindtijd
mag `24:00` (middernacht).

### Voorbeeld: voorstel vanuit een automatisering

Elke vrijdag om 16:00 een voorstel maken voor een warme woonkamer in het
weekend. Je krijgt een melding en beslist zelf of je het toepast.

```yaml
automation:
  - alias: "Weekend: woonkamer 's avonds warmer (voorstel)"
    triggers:
      - trigger: time
        at: "16:00:00"
    conditions:
      - condition: time
        weekday: [fri]
    actions:
      - action: script.evohome_planner_propose_schedule
        data:
          zone: "Woonkamer"
          days: "sat,sun"
          start_time: "19:00"
          end_time: "23:00"
          temperature: 21
```

### Voorbeeld: badkamer niet bewaken als er gasten zijn

```yaml
actions:
  - action: script.evohome_planner_set_duration
    data:
      zone: "Badkamer"
      duration: "off"
```

Met `duration: "default"` gaat de zone weer terug naar de standaardduur.

### Sensoren voor je dashboard

De app zet per zone vanzelf een sensor in Home Assistant, bijvoorbeeld
`sensor.evohome_planner_keuken` bij `climate.keuken`. Hiervoor hoef je niets
te installeren. Je vindt ze onder **Tools → States**.

- De waarde is `on` als de bewaker de zone bewaakt, en `off` als dat niet zo is.
- Bij de extra gegevens staat onder meer:
  - of er een handmatige temperatuur loopt die de bewaker terugzet (`reverting`);
  - tot wanneer (`own_until`);
  - het schema van vandaag (`today`).

Dashboardkaarten kunnen deze gegevens tonen. Stopt de app, dan worden de
sensoren `unavailable`.

## 11. Veelgestelde vragen

**Is er al iets veranderd als ik een bolletje versleep?**
Nee. Pas na **Controleren en toepassen… → Toepassen** gaat er iets naar
evohome.

**Mijn wijziging staat niet meteen in de evohome-app.**
Schrijven duurt per zone enkele seconden; de evohome-app ververst zelf soms
later. Sluit de evohome-app en open hem opnieuw.

**Ik heb aan de knop gedraaid maar de bewaker doet niets.**
Wacht tot ongeveer 6 minuten. Kijk ook of de proefstand uit staat en of de
zone niet op **uit** staat.

**Kan de bewaker in een lus raken?**
Nee. Hij herkent zijn eigen wijzigingen. En moet hij 4 keer snel na elkaar
ingrijpen (telkens binnen 15 minuten), dan laat hij de zone een uur met rust.

**Werkt de app zonder internet?**
Nee. evohome wordt bediend via de online dienst van Honeywell, net als de
evohome-app.

**Kunnen mijn huisgenoten de app in een andere taal zien?**
Ja, de taalkeuze geldt per browser.

## 12. Problemen oplossen

| Melding of probleem | Wat te doen |
|---|---|
| **Schema's** of **Verbindingen** meldt dat er geen account is ingevuld | Vul je account in (zie [hoofdstuk 4](#4-eerste-keer-instellen)) en herstart de app. |
| "E-mailadres of wachtwoord klopt niet" | Controleer e-mailadres en wachtwoord in de evohome-app, pas ze aan in Configuration en herstart. De app probeert het na 30 minuten opnieuw. |
| "Te veel verzoeken bij Honeywell" | Honeywell beperkt het aantal verzoeken. De app wacht vanzelf; probeer het later opnieuw. |
| De pagina toont een oude versie | Herlaad de pagina. |
| Iets anders | Kijk in het logboek: **Settings → Apps → Evohome Planner → Log**. |

Een fout gevonden of een idee? Meld het op
[GitHub](https://github.com/ErwinWester-67/HA-Evohome/issues).
