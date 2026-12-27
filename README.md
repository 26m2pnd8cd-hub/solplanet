# Solplanet Pro Cloud — Home Assistant integration

Custom integration (HACS-ready) that reads the **Solplanet / Aiswei Pro Business Cloud API**
(`https://eu-api-genergal.aisweicloud.com/pro/*`) and exposes the plant, each inverter and the
battery as Home Assistant devices with sensors. Cloud polling, read-only, no extra Python
requirements (uses Home Assistant's built-in `aiohttp`).

Repository: [https://github.com/26m2pnd8cd-hub/solplanet](https://github.com/26m2pnd8cd-hub/solplanet)  
Documentation: [https://github.com/26m2pnd8cd-hub/solplanet](https://github.com/26m2pnd8cd-hub/solplanet)  
Issue tracker: [https://github.com/26m2pnd8cd-hub/solplanet/issues](https://github.com/26m2pnd8cd-hub/solplanet/issues)

---

## Română

### Ce ai nevoie (4 valori)

| Câmp în Home Assistant | De unde îl iei |
|---|---|
| **AppKey** | Portalul [pro-cloud.solplanet.net](https://pro-cloud.solplanet.net) → profil → **Account → Safety settings → API authorization code** (cod numeric din 9 cifre) |
| **AppSecret** | Aceeași pagină, câmpul AppSecret (ascuns; apasă iconița de vizualizare) |
| **User token** | Token-ul de utilizator pentru API-ul Business, primit de la suportul Solplanet |
| **Plant API key** | Portal → centrala ta → **Power plant information → Basic information** → API key |

Opțional: **Plant name** (numele afișat, ex. `habib`) și **Scan interval** (30–300 s, implicit 60 s).

### Instalare manuală

1. Copiază folderul `custom_components/solplanet_pro/` din arhiva `solplanet_pro_ha.zip` în
   `/config/custom_components/solplanet_pro/` (folderul `config` este cel care conține `configuration.yaml`).
2. Repornește Home Assistant.
3. Mergi la **Setări → Dispozitive și servicii → Adaugă integrare → Solplanet Pro Cloud** și completează cele 4 valori.

### Instalare prin HACS

1. Repository-ul GitHub este [https://github.com/26m2pnd8cd-hub/solplanet](https://github.com/26m2pnd8cd-hub/solplanet) (rădăcina conține `hacs.json` și `custom_components/`).
2. În HACS: **⋮ → Custom repositories** → `https://github.com/26m2pnd8cd-hub/solplanet`, categoria **Integration** → **Add**.
3. Deschide **Solplanet Pro Cloud** în HACS → **Download**, apoi repornește Home Assistant.
4. **Setări → Dispozitive și servicii → Adaugă integrare → Solplanet Pro Cloud**.

Documentație: [https://github.com/26m2pnd8cd-hub/solplanet](https://github.com/26m2pnd8cd-hub/solplanet)  
Probleme: [https://github.com/26m2pnd8cd-hub/solplanet/issues](https://github.com/26m2pnd8cd-hub/solplanet/issues)

Intervalul de interogare se poate schimba ulterior din **Configure** pe cardul integrării.

### Contor inteligent (Smart Meter) prin portalul ProCloud — nou în v1.1.0

API-ul oficial Business nu trimite datele contorului legat de Ai-Hub (ex. **CHINT DTSU666**).
Versiunea 1.1.0 poate citi opțional contorul din portalul web **pro-cloud.solplanet.net**
(endpoint-ul `meterListV2` folosit de interfața portalului), cu emailul și parola contului ProCloud.

**Dacă ai deja integrarea configurată:**

1. Actualizează la v1.1.0 (HACS → Solplanet Pro Cloud → Update) și repornește Home Assistant.
2. **Setări → Dispozitive și servicii → Solplanet Pro Cloud → Configure**.
3. Completează **ProCloud portal email**, **ProCloud portal password** și **ProCloud Plant ID** (ex. `5258453`), apoi **Submit**.
   Integrarea verifică login-ul și lista de contoare; dacă login-ul eșuează sau nu există contor, apare un mesaj de eroare clar.
4. După salvare integrarea se reîncarcă și apare dispozitivul **Solplanet Meter CHINT DTSU666 (<serie>)** cu senzorii:
   - **Grid power** (W) — puterea instantanee pe branșament
   - **Grid import today** / **Grid import total** (kWh) — energia cumpărată din rețea
   - **Grid export today** / **Grid export total** (kWh) — energia vândută în rețea
   - **Meter status** (diagnostic: Offline / Normal / Warning / Fault / Inactive)
5. În **Energy Dashboard → Rețea electrică (Grid)**: alege *Grid import total* pentru energia consumată din rețea și *Grid export total* pentru energia livrată în rețea.

La o instalare nouă, aceleași trei câmpuri opționale apar și în formularul de adăugare. Dacă le lași goale, integrarea funcționează exact ca v1.0.0.
Dacă portalul nu răspunde temporar, senzorii invertorului, bateriei și centralei continuă să se actualizeze, iar contorul păstrează ultima valoare citită.
Semnul puterii este cel raportat de portal.

### Dispozitive și senzori

- **Centrala** (Ai-Hub): putere (W), energie azi / luna aceasta / anul acesta / total (kWh), CO2 evitat, venit total, stare centrală, stare Ai-Hub, ultima actualizare.
- **Fiecare invertor**: putere AC, putere reactivă/aparentă, factor de putere, energie azi/total, putere PV și energie PV azi/total, tensiuni și curenți MPPT 1–4, curenți string 1–8, tensiuni și curenți AC L1–L3, frecvență, tensiune bus, temperaturi, sarcină backup (EPS), stare, cod eroare, cod avertizare.
- **Bateria** (dacă `batteryInfos` conține o baterie conectată): nivel de încărcare (%), stare de sănătate (%), tensiune, curent, putere (pozitiv = descărcare, negativ = încărcare, convenția Standard a Energy Dashboard), temperatură, încărcare/descărcare azi, încărcare din rețea, stare.

Senzorii de energie totală folosesc `total_increasing`, deci pot fi aleși în **Energy Dashboard**.
Unii senzori de detaliu sunt dezactivați implicit și pot fi activați din pagina entității.

Valorile lipsă sau sentinele (`-32768`, `32767`, `65535`, `null`, `""`) devin `unknown`.

Notă: câmpurile bateriei nu sunt descrise în documentația oficială Business API; maparea a fost
verificată comparând datele live cu valorile afișate în portalul Solplanet Pro Cloud.

În **Energy Dashboard → Home battery storage**, alege *Battery charge today* / *Battery discharge today*
pentru energie și *Battery power* pentru vederea live **Now**. Lasă **Type of power measurement** pe
**Standard** (pozitiv = descărcare, negativ = încărcare).

---

## English

### Required values (4)

| Home Assistant field | Where to find it |
|---|---|
| **AppKey** | [pro-cloud.solplanet.net](https://pro-cloud.solplanet.net) → profile → **Account → Safety settings → API authorization code** (9-digit code) |
| **AppSecret** | Same page, AppSecret field (masked; click the eye icon) |
| **User token** | Business API user token provided by Solplanet support |
| **Plant API key** | Portal → your plant → **Power plant information → Basic information** → API key |

Optional: **Plant name** (display name) and **Scan interval** (30–300 s, default 60 s).

### Manual installation

1. Copy `custom_components/solplanet_pro/` from `solplanet_pro_ha.zip` into
   `/config/custom_components/solplanet_pro/`.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Solplanet Pro Cloud** and enter the 4 values.

### HACS installation

1. The GitHub repository is [https://github.com/26m2pnd8cd-hub/solplanet](https://github.com/26m2pnd8cd-hub/solplanet) (repository root contains `hacs.json` and `custom_components/`).
2. In HACS: **⋮ → Custom repositories** → `https://github.com/26m2pnd8cd-hub/solplanet`, category **Integration** → **Add**.
3. Open **Solplanet Pro Cloud** in HACS → **Download**, then restart Home Assistant.
4. **Settings → Devices & services → Add integration → Solplanet Pro Cloud**.

Documentation: [https://github.com/26m2pnd8cd-hub/solplanet](https://github.com/26m2pnd8cd-hub/solplanet)  
Issue tracker: [https://github.com/26m2pnd8cd-hub/solplanet/issues](https://github.com/26m2pnd8cd-hub/solplanet/issues)

The polling interval can be changed later via **Configure** on the integration card.

### Smart meter via the ProCloud portal — new in v1.1.0

The official Business API does not return the smart meter connected to the Ai-Hub (e.g. **CHINT DTSU666**).
Version 1.1.0 can optionally read the meter from the **pro-cloud.solplanet.net** web portal
(the `meterListV2` endpoint used by the portal UI), using your ProCloud account email and password.

**If the integration is already configured:**

1. Update to v1.1.0 (HACS → Solplanet Pro Cloud → Update) and restart Home Assistant.
2. **Settings → Devices & services → Solplanet Pro Cloud → Configure**.
3. Enter **ProCloud portal email**, **ProCloud portal password** and **ProCloud Plant ID** (e.g. `5258453`), then **Submit**.
   The integration checks the login and the meter list; a clear error is shown if the login fails or no meter is found.
4. After saving, the integration reloads and a **Solplanet Meter CHINT DTSU666 (<serial>)** device appears with:
   - **Grid power** (W) — instantaneous grid power
   - **Grid import today** / **Grid import total** (kWh) — energy bought from the grid
   - **Grid export today** / **Grid export total** (kWh) — energy sold to the grid
   - **Meter status** (diagnostic: Offline / Normal / Warning / Fault / Inactive)
5. In the **Energy Dashboard → Electricity grid**, select *Grid import total* for energy consumed from the grid and *Grid export total* for energy returned to the grid.

On a new setup the same three optional fields are shown in the add dialog. If left empty, the integration behaves exactly like v1.0.0.
If the portal is temporarily unavailable, the inverter, battery and plant sensors keep updating and the meter keeps its last reading.
The power sign is the one reported by the portal.

### Devices and sensors

- **Plant** (Ai-Hub): power (W), energy today / this month / this year / total (kWh), CO2 avoided, total income, plant status, Ai-Hub state, last update.
- **Each inverter**: AC power, reactive/apparent power, power factor, energy today/total, PV power and PV energy today/total, MPPT 1–4 voltage/current, string 1–8 current, AC L1–L3 voltage/current, frequency, bus voltage, temperatures, backup (EPS) load, state, error code, warning code.
- **Battery** (when `batteryInfos` contains a connected battery): state of charge (%), state of health (%), voltage, current, power (positive = discharging, negative = charging — Home Assistant Energy Dashboard Standard), temperature, charge/discharge today, grid charge, status.

Total energy sensors use `total_increasing` so they can be selected in the **Energy Dashboard**.
Some detail sensors are disabled by default and can be enabled from the entity page.

Missing or sentinel values (`-32768`, `32767`, `65535`, `null`, `""`) become `unknown`.

Note: battery fields are not described in the official Business API documentation; the mapping was
verified by comparing live data with the values shown in the Solplanet Pro Cloud portal.

In **Energy Dashboard → Home battery storage**, pick *Battery charge today* / *Battery discharge today*
for energy and *Battery power* for the live **Now** view. Leave **Type of power measurement** on
**Standard** (positive = discharging, negative = charging).

## Changelog

### v1.1.1

- Sign battery power and current from charge/discharge status so the Energy Dashboard **Now** view
  can show live battery flow. Cloud `batArr` values are unsigned magnitudes; discharging is reported
  as positive watts and charging as negative watts (HA Standard). Idle is `0`.

### v1.1.0

- Optional ProCloud portal smart meter (grid power, import/export) for the Energy Dashboard.

### v1.0.0

- Initial HACS-ready Solplanet Pro Cloud integration.

## Files

```
hacs.json
README.md
tests/test_parser.py
custom_components/solplanet_pro/
  __init__.py  api.py  config_flow.py  const.py  coordinator.py
  manifest.json  parser.py  procloud.py  sensor.py  strings.json
  translations/en.json  translations/ro.json
```
