🇩🇪 [Deutsche Version](README.de.md)

<img src="icon.png" alt="milon care for Home Assistant logo" width="96" height="96">

# milon care (milonME NEXT) for Home Assistant

> **Forge mirror.** The canonical repository is on [GitHub](https://github.com/HalmSascha/ha-milon-care); an identical mirror is kept on [Codeberg](https://codeberg.org/saschahalm/ha-milon-care).
> Issues and pull requests are handled on GitHub and are disabled on the mirror. HACS installs from GitHub only, so use the GitHub URL when adding this as a custom repository.

Custom integration that brings your training data from milon machines
(Q series, X series, pump by milon) into Home Assistant. It reads the same
data the **milonME NEXT** app shows: your sessions per device with weight,
repetitions, duration and power, plus body age values.

**Unofficial.** This project is not affiliated with, endorsed by or supported
by milon industries GmbH. It uses the undocumented API of the milonME NEXT
app, which can change at any time. Use at your own risk.

## Requirements

- A **milonME NEXT** account (e-mail and password, the same login as in the app)
- Your account must be **paired with your studio**. Until then the API returns
  no training data and the sensors stay `unknown`. The binary sensor
  "Studio paired" tells you whether pairing is done.
- Home Assistant ≥ 2025.8

The older "milon ME" app (milonme.com) uses a different backend and is
**not** supported.

## Installation

### Via HACS (recommended)

The integration is listed in the official HACS default store:

1. Open HACS and search for "milon"
2. Open "milon care (milonME NEXT)" and select Download
3. Restart Home Assistant

### Via HACS as a custom repository (fallback)

If the search does not find the integration, add it as a custom repository:

1. HACS → menu (⋮) → Custom repositories
2. URL: `https://github.com/HalmSascha/ha-milon-care`, type: Integration
3. Download "milon care (milonME NEXT)" and restart Home Assistant

### Manual

Copy `custom_components/milon_care` into your `config/custom_components/`
directory and restart Home Assistant.

## Setup

Settings → Devices & services → Add integration → "milon care". Enter the
e-mail address and password of your milonME NEXT app.

The password is used **once** to obtain a login token from milon's login
server (`login.milongroup.com`) and is **not stored**. Home Assistant keeps
only the token and renews it automatically. If the token ever expires (for
example after 60 days without Home Assistant running), you will be asked for
the password again. Removing the integration ends that login session at milon.

Options: poll interval (default 60 minutes, minimum 10 minutes). Training data
only changes after a workout, there is no need to poll more often.

## Entities

One device "milon" per account with:

| Entity | Description |
|---|---|
| Last training | Time of the last record; attribute `sets` lists every device of that session (device, exercise, weight, reps, duration, power, distance, heart rate, stars, volume) |
| Last training devices | Number of different machines in the last session |
| Last training volume | Sum of weight × repetitions over all strength machines (kg). In eccentric mode the weight is the mean of the lifting and the lowering weight, as in the app |
| Last training energy | Mechanical work of the session in kcal, the value the app shows as "kcal". This is the work done on the machines, not the calories your body burned, which are several times higher |
| Last training heaviest weight | Highest weight of the last session (kg) |
| Last training repetitions | Sum of repetitions of the last session |
| Last training duration | Sum of device durations of the last session |
| Last training distance | Cardio distance of the last session (disabled by default) |
| Trainings last 7 / 30 days, total | Number of training days |
| Body age, muscle age, cardio age, mobility age | Values from milon's body age analysis (attribute `muscle_groups` on muscle age) |
| Weight *device* | One sensor per strength machine and exercise with the most recent weight, created automatically the first time the machine shows up. Useful as a long-term statistic to see whether your strength holds |
| Strength *device* | One sensor per machine with the latest result of milon's strength measurement in kg (attribute `measured` holds its time). Appears as soon as your studio has set up the machine for you, even before the first training on it. Machines tested one side at a time (e.g. Q Rotator) get a sensor per tested side, there `measured` holds only the day. It is not your training weight |
| Studio paired (diagnostic) | On once the account is paired with a studio |

A "session" is all records of one calendar day.

### Known limitations

- The API delivers weights in grams; the integration converts them to kg.
  Weights, repetitions and set durations (seconds) were checked against the
  app on a Q-series circuit. Cardio values (distance, power) have not been
  verified yet. If something looks off, please open an issue and attach the
  diagnostics download (personal data is redacted).
- The studio scale (SECA) and free training are not exposed yet.

## Privacy

Training and body age values are health data. Home Assistant stores them in
its database and backups, and every Home Assistant user can see them.
The integration only talks to `login.milongroup.com` and
`care.milongroup.com`.

## AI-Assisted Development

This integration was developed with the help of AI (Claude / Claude Code by
Anthropic), under the direction and review of Sascha Halm. The API was
identified by recording the traffic of the author's own milonME NEXT app.

## License

MIT, see [LICENSE](LICENSE). "milon", "milonME" and "pump by milon" are
trademarks of their respective owner and are used here only to describe
compatibility.
