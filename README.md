<div align="center">

# VayuNetra — वायुनेत्र · వాయునేత్ర

### _The air, made visible._

**"The eye on the air": an AI platform that watches Hyderabad's air ward by ward, finds the probable source of a pollution spike, forecasts what comes next, plans what to do about it, and checks whether it worked**

**AI NEXTGEN Hackathon 2026 · AI-powered smart air-pollution monitoring, root-cause identification and mitigation**

[**▶ Demo video (5 min)**](docs/VayuNetra_final.mp4) ([Drive](https://drive.google.com/file/d/1kL_nHCt3sykEpZi9-H30Z5EcvzaIEuXE/view?usp=sharing)) · [**How the AI works**](#4-how-the-ai-works) · [**Measured results**](#5-our-models-and-results) · [**Screenshots**](#8-screenshots) · [**Run it**](#9-run-it-locally) · [**5-minute demo**](#10-demo-walkthrough) · [**Presentation (PDF, 15 slides)**](docs/vayunetra-presentation.pdf) ([Drive](https://drive.google.com/file/d/1-lGQ947y4EAbPNPMPFHA4SEVxoZRxAZg/view?usp=sharing)) · [**Full feature list (PDF, 345 features)**](docs/vayunetra-feature-list.pdf) · [**Master spec**](docs/specs/00-MASTER-SPEC.md)

![Python](https://img.shields.io/badge/Backend-Python%203.11%20·%20FastAPI-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/Agents-LangGraph-1C3C3C)
![LightGBM](https://img.shields.io/badge/Forecast-LightGBM%20quantile-9ACD32)
![XGBoost](https://img.shields.io/badge/Attribution-XGBoost-EB5E28)
![React](https://img.shields.io/badge/UI-React%2019-61DAFB?logo=react&logoColor=black)
![Supabase](https://img.shields.io/badge/Database-Supabase%20Postgres%20%2B%20PostGIS-3ECF8E?logo=supabase&logoColor=white)
![Languages](https://img.shields.io/badge/Languages-English%20·%20Hindi%20·%20Telugu-2F6B4F)
![Cost](<https://img.shields.io/badge/Cost-%E2%82%B90%20(free%20tiers%20only)-brightgreen>)

![VayuNetra landing page: "The air, made visible." A 3D air sensor stands over the Hyderabad skyline; the card shows the live worst ward, Moghalpura, NAQI 153, Moderate](docs/screenshots/landing-hero.jpg)

_The landing page with live data: the worst ward right now, its pollutants, and when its air will peak._

</div>

---

## Deliverables

> [!IMPORTANT]
> **AI NextGen Hackathon 2026 deliverables.** Start with the video and the slides. If a file does not open on GitHub, use the Google Drive copy (same file, public).
>
> | | Deliverable | What it is | Open it | Backup copy |
> |---|---|---|---|---|
> | 🎬 | **Demo video** | VayuNetra in 5 minutes | [**▶ Watch the video (MP4, 5:00)**](docs/VayuNetra_final.mp4) | [Google Drive](https://drive.google.com/file/d/1kL_nHCt3sykEpZi9-H30Z5EcvzaIEuXE/view?usp=sharing) |
> | 📊 | **Presentation (PPT)** | The problem, our approach, the models, the measured results, the impact | [**Open the slides (PDF, 15 slides)**](docs/vayunetra-presentation.pdf) | [Google Drive](https://drive.google.com/file/d/1-lGQ947y4EAbPNPMPFHA4SEVxoZRxAZg/view?usp=sharing) |
> | 💻 | **Source code** | This repository: both apps, the backend, the models, the tests | [**github.com/Vidur-2007/VayuNetra**](https://github.com/Vidur-2007/VayuNetra) | – |

---

## The challenge: objectives, requirements and real-world uses

**Problem statement (AI NextGen Hackathon 2026):** *AI-Powered Smart Air Pollution Monitoring, Root Cause Identification and Mitigation System.*

Today's monitoring systems mostly measure pollution and report the AQI. Finding the **cause** of pollution, and knowing **which action will actually help**, are still hard. The challenge asks for an AI system that:
- monitors air pollution;
- identifies its probable root causes;
- analyses the contributing factors;
- predicts future pollution;
- recommends effective mitigation.

The expected outcome: a solution that goes beyond conventional monitoring by identifying probable sources, forecasting risks and supporting mitigation.

### The seven key objectives, and how VayuNetra meets each

| # | Objective (from the problem statement) | How VayuNetra meets it | See it in |
|---|---|---|---|
| 1 | **Monitor and analyse air quality parameters and pollution patterns** | Every hour: readings from OpenAQ ground stations, CAMS air quality, weather and NASA FIRMS fires. 7 pollutants, scored on the Indian NAQI (CPCB rules) for all 144 GHMC wards. Station health checks, provenance on every value, and weather-normalised trends. | City Map, My Air, Trust Centre |
| 2 | **Identify the major sources of pollution** | Evidence fusion (pollutant ratios, rush-hour timing, wind, upwind roads, industry, construction, fires, citizen reports) plus an XGBoost classifier, ranking 10 source types. Each gets a leading hypothesis, alternatives, and evidence for and against. A verifier rejects weak claims. | Command Center · [results](#source-attribution-xgboost) |
| 3 | **Estimate the relative contribution of different sources** | An evidence-weighted contribution per source, shown as a **range** (% of the event's PM2.5) that widens when evidence is weaker. It is never presented as measured source apportionment. | Command Center, Mitigation Studio |
| 4 | **Detect hotspots and abnormal emission patterns** | A 1 km interpolated grid with DBSCAN hotspots tracked over time. Anomaly detection (robust z-score + Isolation Forest) opens an incident on its own and separates sensor faults from real events: 96.7 % recall. | City Map, Incident Command · [results](#anomaly-detection) |
| 5 | **Predict future pollution levels from historical and environmental data** | A LightGBM quantile forecast, 1–72 h, trained on CPCB station history 2019–2023 with weather, CAMS and festival flags. It beats CAMS at every horizon and simple persistence from 6 h, and gives the chance of a pollution episode. | Forecast, My Air, "Your street" · [results](#forecast-lightgbm-quantile-regression) |
| 6 | **Evaluate the potential effectiveness of pollution control measures** | Before acting: scenarios with effect ranges, and a budget optimiser (PuLP) that picks the best action set and compares portfolios. After acting: difference-in-differences against a matched control ward, with weather effects removed. | Mitigation Studio, Incident Command |
| 7 | **Generate intelligent alerts and actionable recommendations for citizens and authorities** | **Authorities:** an action plan citing regulations, assignments to departments with deadlines, and a daily brief, after human approval. **Citizens:** alerts in English, Hindi and Telugu by web push, the best time to go out, precautions, and WhatsApp sharing. | Command Center, Incident Command, Alerts, My Air |

### Technologies the brief encourages, and where we use them

| Technology | In VayuNetra |
|---|---|
| **Artificial intelligence** | A LangGraph multi-agent investigation with a verifier and human approval. Gemini and Groq only plan, explain and translate, never produce numbers. |
| **Machine learning** | LightGBM (forecast), XGBoost (attribution), Isolation Forest (anomalies), DBSCAN (hotspots), random forest (deweathering) |
| **Computer vision** | Citizen photos of burning, dust and smoke are labelled with Gemini vision; the photo becomes evidence for the incident. |
| **IoT** | A network of 12 low-cost PM sensors, **simulated** and always labelled, with health checks for offline, stale, flatline and drift. |
| **Satellite data** | NASA FIRMS satellite fire detections, and CAMS (the Copernicus atmospheric model, which assimilates satellite observations) |
| **Geospatial analytics** | Ward polygons in PostGIS, OpenStreetMap roads, industry, construction, schools and hospitals, inverse-distance interpolation, upwind search and back-trajectories, and a wind layer |

### Submission requirements

| Requirement | Status |
|---|---|
| **PowerPoint presentation**: solution, methodology, architecture, technology stack, implementation, impact | ✅ [Slides (PDF, 15 slides)](docs/vayunetra-presentation.pdf) |
| **5-minute video** explaining the solution and demonstrating the working prototype | ✅ [Demo video (5:00)](docs/VayuNetra_final.mp4) |
| **Source code with relevant documentation**, pushed to the designated GitHub repository | ✅ Pushed to [qubitsemi/Maximus-Decimus-Meridius](https://github.com/qubitsemi/Maximus-Decimus-Meridius) and [Vidur-2007/VayuNetra](https://github.com/Vidur-2007/VayuNetra). The documentation is this README plus the specifications, contract notes and progress logs in [`docs/`](docs). |
| **Scientific relevance** | Indian NAQI by CPCB rules; a chronological train/test split with persistence and CAMS baselines; difference-in-differences verification; honest wording ("probable source", ranges, labelled simulated data) |
| **Practical feasibility** | ₹0 to run (free data and free tiers), runs on a laptop, replay mode for demos, 591 automated tests |
| **Meaningful environmental impact** | Faster, evidence-based responses to pollution spikes, costed actions, and checked results. See [Real-world uses](#real-world-uses) below. |
| **No patented, patent-pending, confidential or IP-protected material** | Built only from free public data (each licence is shown in the Trust Centre) and open-source packages. No confidential data is included. |

### Real-world uses

| Who | How they would use VayuNetra |
|---|---|
| **Telangana Pollution Control Board** and the **GHMC environment cell** | See every ward on one map, every hour. Get an incident with its probable source as soon as a spike starts, read the daily cited brief, and check in the Trust Centre how far to trust each number. |
| **City departments**: GHMC Engineering, Sanitation, Health, Town Planning and Enforcement, Hyderabad Traffic Police, the Transport Department (RTA) | Receive approved actions with deadlines. Examples: water sprinkling and mechanised sweeping, construction dust control, no-idling zones and traffic diversion, night patrols against waste burning, roadside PUC checks. |
| **Budget holders** | Compare two action portfolios for a given budget and lead time before spending, then see the measured effect against a control ward afterwards. |
| **Festival and seasonal planning** (Diwali, Bhogi, crop-burning season) | Festival-aware forecasts and episode warnings give a lead time for firecracker time-window notices, open-burning bans and health advisories. |
| **Schools and hospitals** | Sites inside a hotspot are flagged. The optimiser can favour protecting sensitive sites, and the catalogue includes a school advisory to move outdoor activities indoors. |
| **Citizens**: walkers, runners, commuters, parents on the school run, people with breathing problems | See their ward's air now and over the next 24 hours, with the best time to go out. Get alerts in English, Hindi or Telugu before the air turns, and report burning or dust with a photo, which joins the investigation. |
| **Researchers and journalists** | Every value carries its source, age and uncertainty, and every model is evaluated against baselines, so the numbers can be checked and reproduced. |
| **Other Indian cities** | The same pipeline works with another city's wards and stations, using the same free national and global data feeds. |

---

## Team

**Team name:** Maximus Decimus Meridius

**Members:**

- Vidur Bandaru
- Anugnya.S
- Murari Geddam

We split the work into four parts on three laptops, each built on its own branch from one shared specification ([`docs/specs/00-MASTER-SPEC.md`](docs/specs/00-MASTER-SPEC.md)):

| Part | Branch | What |
|---|---|---|
| **A · Data and ML** | `feat/data-ai` | Ingestion with provenance, Indian NAQI, forecasts, episodes, anomalies, hotspots, replay |
| **B · AI intelligence** | `feat/intel` | Multi-agent investigation, source attribution, mitigation optimiser, verification, alerts |
| **C · Authority platform** | `feat/authority` | The city's operations console at `/authority/` |
| **D · Citizen app and integration** | `feat/citizen` | Landing page and citizen app at `/`, plus joining all four parts |

Each part ran on its own with mocks until the parts were merged and integrated (`integrate/v1`), so nobody waited on anybody.

---

## Table of contents

**Start here:** [The challenge: objectives, requirements and real-world uses](#the-challenge-objectives-requirements-and-real-world-uses)

1. [The problem](#1-the-problem)
2. [Our approach](#2-our-approach)
3. [Features](#3-features)
4. [How the AI works](#4-how-the-ai-works)
5. [Our models and results](#5-our-models-and-results)
6. [Architecture](#6-architecture)
7. [Tech stack](#7-tech-stack)
8. [Screenshots](#8-screenshots)
9. [Run it locally](#9-run-it-locally)
10. [Demo walkthrough](#10-demo-walkthrough)
11. [Privacy, safety and responsible AI](#11-privacy-safety-and-responsible-ai)
12. [AI tools used](#12-ai-tools-used)
13. [Limitations and future work](#13-limitations-and-future-work)
14. [Repository structure](#14-repository-structure)
15. [Future scope](#15-future-scope)

---

## 1. The problem

A city's air quality is usually reported as one number for the whole city, a few hours late, with no explanation. That leaves the people who could act without what they need:

- **Officials see a spike but not its cause.** Is it traffic, construction dust, a factory, waste or crop burning, or smoke blown in from elsewhere? Without the "why", the response is a guess.
- **Sensors lie sometimes.** A stuck, drifting or faulty sensor looks exactly like a pollution event. Acting on a broken sensor wastes a response team.
- **Forecasts come from far away.** Global models such as CAMS cover the region in coarse grid cells. They say little about one ward tomorrow morning.
- **Action plans are not costed.** "Sprinkle water, stop construction, divert trucks", but with which budget, how fast, and how much will each one actually help?
- **Nobody checks afterwards.** Whether an action worked is rarely measured against a fair comparison.
- **Citizens hear about it last, and in English.** A warning in Telugu or Hindi, before the air turns, with a better time to go out, is more useful than a red number after the fact.

A useful system has to watch every ward continuously, tell a real event from a broken sensor, explain the probable source with evidence, put a price and an effect range on each action, ask a human before anything goes out, and then measure the result. It also has to be honest about what it does not know.

---

## 2. Our approach

VayuNetra runs **one loop, end to end: Monitor → Investigate → Predict → Mitigate → Verify.**

| Step | What happens | Where you see it |
|---|---|---|
| **Monitor** | Every hour, readings from ground stations, the CAMS air-quality model, weather and fire feeds are checked, mapped to all 144 GHMC wards and scored on the Indian NAQI | City Map, My Air |
| **Investigate** | An anomaly opens an incident **on its own**. AI agents check the sensors, weather and nearby sources, then rank the probable sources with evidence for and against | Command Center |
| **Predict** | A trained quantile model forecasts the next 72 hours with a likely range, and the chance of a pollution episode | Forecast, "Your street" |
| **Mitigate** | An optimiser picks the best set of actions for a budget and lead time, with the expected reduction as a range | Mitigation Studio |
| **Verify** | After approval, alerts go out in English, Hindi and Telugu; later, readings are compared against a matched control ward | Incident Command, Alerts |

Nine principles from our specification drove every decision:

1. **Engines compute, agents explain.** No language model ever produces a number, forecast or percentage shown to anyone. Every number comes from a deterministic engine or a trained model.
2. **Provenance on every value.** Each reading says where it came from, when, at what resolution and how good it is. Simulated and replay data are flagged when they enter the system and labelled in the UI.
3. **Uncertainty everywhere.** Forecasts have p10–p90 ranges, source contributions are ranges, action effects are ranges.
4. **Honest wording.** "Leading hypothesis", "probable source", "evidence-weighted contribution". Never "caused by", never "source apportionment", never a named facility.
5. **Event-driven.** An anomaly opens an incident and starts an investigation without anyone clicking.
6. **Human approval** before anything reaches departments or citizens.
7. **Free only.** No paid API, hosting or expiring trial.
8. **Demo-proof.** Replay mode and cached snapshots mean the demo never depends on live APIs or live LLMs.
9. **Chrome and Edge, mobile responsive.**

---

## 3. Features

<details open>
<summary><b>Monitoring (Part A)</b></summary>

- **Live ingestion every hour** from OpenAQ ground stations, Open-Meteo weather and CAMS air quality, and NASA FIRMS fires. Every value carries provenance: origin, provider, observed time, resolution, quality score, uncertainty and lineage.
- **Indian NAQI, CPCB rules** for stations and all **144 GHMC wards**:
  - a sub-index per pollutant, with 24 h and 8 h averaging;
  - `sufficient=false` when fewer than three pollutants are known;
  - never US or EU "AQI".
- **Ward values** come from healthy reference stations within 10 km (inverse-distance weighted). Where none is available, they fall back to the nearest CAMS cell, labelled "Modelled".
- **Simulated low-cost sensors** (12, placed by farthest-point sampling), always marked simulated, with built-in faults so the fault checks can be shown.
- **Station health checks:** offline, stale, flatline and drift.
- **Anomaly detection** that opens incidents by itself:
  - a robust z-score against the last 72 hours, plus an Isolation Forest second opinion;
  - sensor faults kept separate from real events;
  - confirmation by a reference station or two nearby sources;
  - one event per episode.
- **Hotspots:** a 1 km interpolated grid with leave-one-out error, clustered with DBSCAN into hotspots that are tracked over time.
- **Wind field** from the weather grid, for an animated wind layer.
- **Forecasts** for 1, 6, 12, 24, 48 and 72 hours, with a p10–p90 range and the drivers behind each forecast.
- **Episode risk:** the chance that NAQI goes above 200 in the next 24 hours, with start, peak, duration and a graded stage.
- **Replay mode:** real past episodes played hour by hour on a virtual clock; every replay row is labelled `origin='replay'`. The episodes are:
  - the Diwali 2025 night spike;
  - the Bhogi 2025 morning bonfires;
  - a synthetic construction episode.
- **Sensor placement:** where to add the next sensors to cover the most people.

</details>

<details open>
<summary><b>AI investigation and action (Part B)</b></summary>

- **A LangGraph investigation** that starts automatically for each incident:
  - supervisor → data → sensor validation;
  - then weather and transport, source attribution and forecast, in parallel;
  - then mitigation → verifier → **human approval** → reporter.
- **Sensor validation first:** a fault dismisses the incident with the reason, and the run stops.
- **Evidence fusion** from deterministic signals, each one "supporting" or "contradicting" a source:
  - the PM2.5/PM10 ratio;
  - NO₂ and CO rising together at rush hour;
  - SO₂ near industrial zones;
  - fires upwind and construction nearby;
  - calm winds and inversions;
  - citizen reports.
- **Source attribution:** an XGBoost classifier plus evidence scores rank hypotheses across 10 source types. Each comes with a contribution **range**, a strength, evidence for and against, and what is missing.
- **Verifier:**
  - a hypothesis needs at least two independent kinds of evidence;
  - every number in an explanation must appear in the evidence;
  - certainty words are rejected;
  - a failed check sends the run back (up to 2 loops).
- **Mitigation scenarios** for the next 24 hours: interval arithmetic over contribution ranges × action effect ranges.
- **Budget optimiser:**
  - a mixed-integer program (PuLP) over a 14-action catalogue (water sprinkling, construction halts, truck diversion and more), always compared with a greedy choice;
  - two objectives: the largest PM2.5 reduction, or the most protected exposure near schools and hospitals.
- **Reporter:** an action plan citing regulations (GRAP, NAAQS 2009, NAQI, NCAP, WHO 2021 guidelines), with alerts in English, Hindi and Telugu.
- **Verification:** difference-in-differences against the best-matched control ward, with a confidence interval. When no good control exists, a plain before/after with a warning.
- **Web push** with VAPID: the approved alert reaches subscribed phones in each person's language.
- **Citizen reports:**
  - consent is required, and the text is PII-masked;
  - photos are re-encoded with no EXIF or GPS, and get an AI label;
  - duplicates are clustered;
  - each report is linked to an open incident within 2 km.
- **Assistant:** answers residents' and officials' questions in three languages using the same tools; numbers come only from tool results.
- **Daily brief:** one cited page for the city's environment cell.

</details>

<details open>
<summary><b>Authority platform (Part C, <code>/authority/</code>)</b></summary>

- **City Map:**
  - KPI tiles: city NAQI, the worst ward, active incidents, data freshness.
  - 14 layers: ward NAQI, PM2.5 heatmap, hotspots, industry, construction, schools, hospitals, fires, stations, incidents, wind, plume and scenario, population, and school and hospital buffers.
  - A ward drawer and a "hotspots over time" slider.
- **Command Center:**
  - the agent graph lights up as the investigation runs;
  - a live feed shows every step and tool call, with inputs and outputs;
  - hypotheses with evidence for and against;
  - the approve button.
- **Forecast & Early Warning:**
  - ward or station, and PM2.5, PM10 or NAQI;
  - the 24-hour curve with its likely range and the NAQI 200 line;
  - CAMS and persistence baselines, episode risk and the wards at risk;
  - "What drives this forecast", and issuing an advisory.
- **Mitigation Studio:**
  - budget, lead time and objective, then run the optimiser;
  - a slider for each probable source within its contribution range;
  - an editable action table, where every effect and cost is a marked assumption;
  - a scenario chart, and Portfolio A vs B;
  - three honest stages: estimated, forecast under assumptions, and observed after action.
- **Incident Command:**
  - every incident on a board: Detected → Awaiting approval → Acting → Closed → Dismissed;
  - the timeline, assignments and verification for each incident;
  - today's brief, and an Excel export.
- **Trust & Model Centre:** data sources with freshness and licence, model metrics against baselines, the evaluation, and the stated limitations.
- **Also:** replay controls, a command palette (Ctrl K), notifications, English / हिन्दी / తెలుగు, and a demo sign-in.

</details>

<details open>
<summary><b>Citizen app and landing (Part D, <code>/</code>)</b></summary>

- **Landing page, "The air, made visible."** A scroll story with a 3D sensor over the Hyderabad skyline:
  - the live worst ward, with its peak and best hour;
  - the five pollutants, and the source each one points to;
  - a phone showing the same alert in English, Telugu and Hindi;
  - a night scene.
- **"One reading, start to finish":** the five-step story, Monitor → Trace → Forecast → Act → Verify.
- **"Your street, right now":** pick a ward, an activity (walk, run, commute, school run) and an hour. The advice and the best two-hour window come from the real NAQI forecast, shown on a map of the ward boundaries.
- **Report smoke** straight from the landing page into the report form.
- **Onboarding** in three short steps: location, language and alerts.
- **My Air:**
  - your ward's NAQI and dominant pollutant, with provenance;
  - the next 24 hours, and the best time to be outside;
  - precautions, including a cigarette equivalent marked approximate, and the official advisory;
  - hotspots nearby, and turning on push alerts.
- **Alerts:** incident, episode and festival alerts, each shareable on WhatsApp.
- **Report & Ask:** report burning, dust or smoke with a photo and voice input; ask questions by text or voice.
- **Installable app (PWA)** with an offline app shell and push notifications.
- **Three languages everywhere:** English, हिन्दी, తెలుగు.

</details>

### The full feature catalogue

Before building, we planned every feature in one catalogue: [**the complete feature document (PDF, 36 pages)**](docs/vayunetra-feature-list.pdf). It was written under the project's working name, AERIS AI.

The catalogue lists **345 candidate features across 22 modules**: the original 315, plus 30 added after review (module 22). Each feature has:
- a **tier**:
  - **MVP**: must work in the demo.
  - **Core**: makes it an advanced prototype.
  - **Stretch**: only if ahead of schedule.
  - **Roadmap**: future scope, presented but not built.
- an **owner** (Part A, B, C or D);
- an **approach**: how it is built with free data and open-source tools.

The document also covers:
- the architecture and the agent graph;
- the nine AI and ML models, with their inputs, outputs, methods and validation;
- the technology stack and the screens;
- the build roadmap and the demo flow;
- the credibility safeguards and the trust architecture.

| # | Module | Features | MVP | Core | Stretch | Roadmap |
|---|---|---:|---:|---:|---:|---:|
| 1 | Real-time air quality monitoring | 1–15 | 12 | 3 | – | – |
| 2 | Pollution source identification | 16–30 | 5 | 5 | 3 | 2 |
| 3 | Source contribution analysis | 31–45 | 5 | 5 | 4 | 1 |
| 4 | Hotspot detection | 46–60 | 7 | 6 | 2 | – |
| 5 | Pollution prediction | 61–75 | 6 | 5 | 3 | 1 |
| 6 | Weather and environmental intelligence | 76–90 | 4 | 7 | 3 | 1 |
| 7 | Traffic and vehicular emissions | 91–105 | – | 5 | 7 | 3 |
| 8 | Industrial pollution intelligence | 106–120 | – | 9 | 6 | – |
| 9 | Construction and waste burning | 121–135 | 3 | 5 | 6 | 1 |
| 10 | Satellite and remote sensing | 136–150 | 2 | 5 | 5 | 3 |
| 11 | IoT and smart sensor network | 151–165 | 3 | 6 | 4 | 2 |
| 12 | Anomaly and abnormal emission detection | 166–180 | 5 | 7 | 3 | – |
| 13 | Alerts and notifications | 181–195 | 7 | 7 | – | 1 |
| 14 | Citizen application | 196–210 | 7 | 6 | 2 | – |
| 15 | Mitigation recommendation engine | 211–225 | 5 | 6 | 4 | – |
| 16 | Mitigation simulation and impact | 226–240 | 9 | 4 | 1 | 1 |
| 17 | Authority dashboard | 241–255 | 3 | 8 | 4 | – |
| 18 | Geospatial intelligence and digital twin | 256–270 | 5 | 5 | 5 | – |
| 19 | AI assistant and explainability | 271–285 | 7 | 6 | 1 | 1 |
| 20 | Analytics and reporting | 286–300 | 4 | 7 | 2 | 2 |
| 21 | Advanced AI and scalability | 301–315 | 2 | 2 | 3 | 8 |
| 22 | v2 additions (investigation agent, replay, provenance, optimiser, DiD verification, RAG…) | 316–345 | 15 | 14 | 1 | – |
| | **Total** | **345** | **116** | **133** | **69** | **27** |

**Read this table as the plan, not as a list of finished work.** Following the document's own rule ("only Working features are claimed"), what is actually built and running is what this section describes above and what the [screenshots](#8-screenshots) show.

- **Roadmap features are future scope and were not built.** Examples are federated learning, graph neural networks, SMS gateways and satellite imagery models.
- **Some Stretch and Core features are partial or simulated.** Examples are traffic volumes and factory stacks, which are always labelled as simulated.

---

## 4. How the AI works

### The investigation, step by step

When an anomaly is confirmed, Part A emits a `pollution_event`. Part B opens an incident and runs this graph. Every number in it comes from a tool or an engine; the language models only plan, explain and translate.

```mermaid
flowchart TD
    E["pollution_event<br/>(anomaly engine, no click needed)"] --> S["1. supervisor<br/>plans the run"]
    S --> D["2. data_agent<br/>readings, weather, fires<br/>for that place and time"]
    D --> V{"3. sensor_validation<br/>real event or sensor fault?"}
    V -- "fault" --> X["incident dismissed<br/>with the reason"]
    V -- "real" --> W["4a. weather_transport<br/>calm, inversion,<br/>back-trajectory"]
    V -- "real" --> A["4b. source_attribution<br/>evidence fusion + XGBoost<br/>traffic, industry, construction,<br/>fires, citizen reports"]
    V -- "real" --> F["4c. forecast_agent<br/>72 h forecast + episode risk"]
    W --> M["5. mitigation_agent<br/>scenarios + budget optimiser"]
    A --> M
    F --> M
    M --> Q{"6. verifier<br/>2 kinds of evidence per hypothesis,<br/>every number in the evidence"}
    Q -- "not enough (max 2 loops)" --> A
    Q -- "ok" --> H["7. human_approval<br/>LangGraph interrupt"]
    H -- "approve" --> R["8. reporter<br/>action plan with regulation citations,<br/>alerts in en / hi / te, web push"]
```

### Ranking the probable sources

```
p(source)        = 0.5 × p_classifier(source) + 0.5 × p_evidence(source)      over sources that cite evidence
contribution     = a RANGE (% of the event's PM2.5), wider when the evidence is weaker
strength         = strong / medium / weak, from how many independent kinds of evidence agree
```

The verifier rejects a hypothesis with fewer than two independent kinds of evidence. It also rejects any explanation that writes a number not found in the evidence, or that uses certainty words such as "caused by".

### Planning and checking actions

```
immediate reduction = Σ over sources [contribution_low, contribution_high] × [effect_low, effect_high] × baseline PM2.5
optimiser           = max Σ PM2.5 removed   (or protected exposure near schools and hospitals)
                      subject to Σ cost ≤ budget, lead time ≤ limit, each action chosen once     (PuLP, + greedy comparison)
verification        = (post − pre in the incident ward) − (post − pre in the best-matched control ward)
```

### Which AI does what

| Task | Primary | Fallback |
|---|---|---|
| Every number, forecast, range and score | **Our engines and trained models** (NAQI, LightGBM, XGBoost, random forest, Isolation Forest, DBSCAN, PuLP) | Always available, no LLM |
| Planning, explanations, report text | Google Gemini (`gemini-flash-latest`) | Groq (`openai/gpt-oss-120b`), then a deterministic text |
| Short tasks, translation to Hindi and Telugu | Gemini Flash-Lite, Groq (`openai/gpt-oss-20b`) | Deterministic text |
| Citizen photo label | Gemini (vision) | Unlabelled |
| Assistant tool choice | LLM choice, validated against the allowed tools | Keyword routing |

The LLM gateway uses:
- a 12 s timeout, one jittered retry, then the next provider;
- Pydantic validation with one repair attempt;
- a 24-hour response cache;
- a call log that records the provider, latency and fallback, never prompts or keys.

`DEMO_MODE=true` replays cached answers, so a demo never depends on a live LLM.

---

## 5. Our models and results

Every number below is from our own evaluation, on data the models were not trained or tuned on. Where the data is synthetic or scripted, we say so. The same numbers appear in the app's **Trust & Model Centre**.

### Forecast: LightGBM quantile regression

| | |
|---|---|
| **Task** | PM2.5 and PM10 at 14 Hyderabad stations, 1–72 h ahead, quantiles p10 / p50 / p90 |
| **Features** | 48 h of the station's own readings, weather now and at the valid time, CAMS at the valid time, IST hour, weekday, month, and festival flags (Diwali, Bhogi, Holi, Dussehra, New Year) |
| **Split** | Chronological: train 2019–2023 (2020 lockdown excluded), validate 2024 H1, **test 2024-07 → 2025-12** |
| **Baselines** | Persistence (the value stays as it is now) and CAMS (the global model) |

**Mean absolute error on the test period (µg/m³, lower is better):**

| Horizon | PM2.5 ours | PM2.5 persistence | PM2.5 CAMS | PM10 ours | PM10 persistence | PM10 CAMS |
|---|---:|---:|---:|---:|---:|---:|
| 1 h | 4.35 | **4.14** | 16.87 | **7.28** | 7.59 | 47.33 |
| 6 h | **7.00** | 8.49 | 16.87 | **12.91** | 16.72 | 47.00 |
| 12 h | **7.83** | 10.07 | 16.86 | **13.35** | 18.62 | 47.06 |
| 24 h | **7.65** | 9.46 | 16.79 | **13.56** | 16.11 | 47.25 |
| 48 h | **8.31** | 10.69 | 16.81 | **15.58** | 18.51 | 47.40 |
| 72 h | **9.01** | 11.58 | 16.78 | **15.85** | 19.95 | 47.52 |

- **Against CAMS:** our forecast beats it at every horizon, cutting its error by about half for PM2.5 and two thirds for PM10.
- **Against persistence:** our forecast beats it from 6 h on. At 1 h ahead for PM2.5, "the same as now" is still slightly better.
- **Range coverage:** the p10–p90 range contained the real value 79–85 % of the time, against a target of 80 %.

### Episode risk (NAQI above 200 within 24 h)

On 1,402 station forecasts in the test period (base rate 0.7 %):

| Metric | Value |
|---|---|
| Precision | **1.00** (4 of 4 warnings were real) |
| Recall | 0.40 (4 of 10 episodes warned) |
| Brier score | 0.007 |

No false alarms, but 6 of the 10 episodes were missed. Episodes are rare, and the model is cautious about raising them.

### Anomaly detection

On 30 windows of real 2025 CPCB history with injected spikes and injected sensor faults:

| Metric | Value |
|---|---|
| Recall | **96.7 %** (29 of 30 injected events found) |
| Precision | 76.3 % |
| Real events per station per day | 0.09 |

All 9 false alarms came from the injected sensor faults: 5 CO glitches, 2 flatlines, and 2 readings with PM2.5 above PM10. That is the hardest case: telling a broken sensor from a real event.

### Source attribution: XGBoost

| | Ours | Baseline |
|---|---:|---:|
| Top-1 accuracy | **83.8 %** | 17.6 % (majority class) |
| Top-3 accuracy | **93.3 %** | 40.4 % (class prior) |
| Log loss | 0.670 | |

This is multi-class over 10 source types and temperature-calibrated. It was trained on 2,100 events, validated on 450, and tested on 450 held-out events. **These events are synthetic and labelled by us; the model is not field-validated.**

### Weather normalisation (deweathering)

A random forest separates weather effects from emissions, so a verification can tell whether an action worked or the weather simply changed. Out-of-bag R²: **PM10 0.631, PM2.5 0.411**.

### The agents

On 20 scripted scenarios: synthetic situations written by the team, covering traffic, construction, industry, burning, transport and sensor faults.

| Metric | Value |
|---|---|
| Leading source correct (top-1 / top-3) | 100 % / 100 % |
| Sensor-fault dismissals correct | 100 % |
| Right tools called | 100 % |
| Unnecessary tool calls per run | 0 |
| Evidence citations valid | 100 % |
| Latency (p50 / p95) | 0.65 s / 0.82 s |

The scenarios were written by the same team that built the agents. They show that the pipeline behaves as designed, not that it is accurate on real incidents.

### Tests

| Suite | Count | Covers |
|---|---:|---|
| Part A (pytest) | 256 | NAQI, ingestion, anomalies, hotspots, forecast, replay, contract, endpoints |
| Part B (pytest) | 268 | Agents, attribution, optimiser, verification, push, reports, RAG, LLM gateway, contract |
| Citizen app (Playwright) | 33 | Landing, onboarding, My Air, alerts, report, languages |
| Authority app (Playwright) | 32 | Every screen, map layers, approval flow, languages |
| Cross-app (Playwright) | 2 | The demo path through both apps on one backend |

The Playwright tests run on Chrome, Edge and mobile Chrome (Pixel 7).

> **Why our own models plus engines, and the LLM only to explain?**
> - **CAMS** is free and global, but coarse; our forecast halves its error for Hyderabad stations.
> - **Source attribution** needs evidence a person can check, not a confident paragraph.
> - **LLMs** are good at planning and plain language, but they can invent numbers.
>
> So in VayuNetra the LLM never produces a number, and the verifier checks that every number it writes is in the evidence.

---

## 6. Architecture

```mermaid
flowchart LR
    subgraph SRC["Free data sources"]
        OAQ["OpenAQ v3<br/>ground stations"]
        OM["Open-Meteo<br/>weather + CAMS"]
        FIRMS["NASA FIRMS<br/>fires"]
        OSM["OpenStreetMap<br/>roads, industry, schools"]
        CPCB["CPCB history<br/>2019–2025"]
    end
    subgraph API["One FastAPI backend :8000"]
        A["Part A · Data API<br/>ingest · NAQI · forecast · episodes ·<br/>anomalies · hotspots · replay · SSE"]
        B["Part B · Intelligence<br/>LangGraph agents · attribution ·<br/>optimiser · verification · push · assistant"]
        A -- "pollution_event (in-process bus)" --> B
        B -- "ports (in-process)" --> A
    end
    DB[("Supabase<br/>Postgres + PostGIS + pgvector<br/>+ Storage")]
    LLM["Gemini · Groq<br/>(free tiers, with fallbacks)"]
    subgraph WEB["One origin"]
        D["/ · Citizen app + landing<br/>React 19 PWA"]
        C["/authority/ · Authority platform<br/>React 19"]
    end
    SRC --> A
    A --> DB
    B --> DB
    B --> LLM
    D -- "/api REST + SSE" --> API
    C -- "/api REST + SSE" --> API
```

**Key decisions**

- **Four parts, built in parallel:**
  - B talks to A only through **ports**, with `stub`, `http` and `inproc` adapters, so B could run on its own fixtures from the first minute.
  - Each frontend has its own mocks and an API mode switch: `mock`, `hybrid` or `live`.
  - After integration, A mounts B's router in the same process, and one origin serves `/`, `/authority/` and `/api`.
- **Contract first.** One shared contract (§7 of the master spec) exists as Pydantic models in A and B and as TypeScript types in C and D. Responses are validated on the way out, so any drift fails loudly.
- **Event-driven, over server-sent events:**
  - A emits `pollution_event`, `naqi_updated` and `replay_tick`.
  - B emits `incident_opened`, `incident_updated` and `alert_created`.
  - Each investigation streams its agent steps live.
- **Durable investigations.** Agent steps, evidence, hypotheses, portfolios and reports are written to Postgres. The LangGraph checkpointer is Postgres too, so a run paused for approval survives a restart.
- **Separate migrations.** A owns migrations `00xx` and B owns `10xx`. There are no foreign keys across parts, so each set applies on its own.

---

## 7. Tech stack

Everything below is free and open source, or used on a free tier.

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.11, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2, psycopg 3, APScheduler, slowapi, httpx |
| **Agents** | LangGraph (with the Postgres checkpointer), our own LLM gateway, the investigation tools also exposed as an MCP server |
| **ML** | LightGBM (quantile forecast), XGBoost (attribution), scikit-learn (random forest, Isolation Forest, DBSCAN), NumPy, pandas, pyarrow |
| **Optimisation** | PuLP (CBC mixed-integer solver) |
| **LLM providers** | Google Gemini and Groq free tiers, with deterministic fallbacks |
| **Database** | Supabase Postgres with PostGIS and pgvector; Supabase Storage for report photos |
| **Push** | Web Push with VAPID (pywebpush) |
| **Frontend** | React 19, React Router, Vite, Tailwind CSS v4, Radix UI, TanStack Query, zustand, i18next, lucide-react |
| **Maps and charts** | Leaflet with leaflet-velocity (wind), leaflet.heat and marker clusters; Recharts |
| **Motion and 3D** | three.js (the 3D sensor and particle morph), Motion, Lenis smooth scroll |
| **Exports** | jsPDF, SheetJS (Excel) |
| **Offline** | vite-plugin-pwa (Workbox), with a custom service worker for push |
| **Fonts** | Fraunces, Manrope, Geist Mono, Noto Sans Devanagari, Noto Sans Telugu (Fontsource) |
| **Testing** | pytest, Playwright (Chrome, Edge, mobile Chrome), ESLint, TypeScript strict |

---

## 8. Screenshots

All screenshots are of the running app with live data. Incidents labelled **Replay** come from the replay episodes.

### Landing page

|  |  |
|---|---|
| ![Five things in the air, read every hour](docs/screenshots/landing-pollutants.jpg) **Five pollutants, and the source each one points to** | ![The same alert in three languages](docs/screenshots/landing-alerts.jpg) **"It tells people, in their language": the alert in English, Telugu and Hindi** |
| ![Every street watched, every source named](docs/screenshots/landing-night.jpg) **"Every street, watched. Every source, named."** | ![One reading, start to finish](docs/screenshots/landing-story.jpg) **One reading, start to finish: Monitor, Trace, Forecast, Act, Verify** |
| ![Your street right now](docs/screenshots/landing-street.jpg) **"Your street, right now": the best time for a walk, from the real forecast, on the ward map** | ![Two ways in](docs/screenshots/landing-portals.jpg) **Two ways in: for citizens and for the city** |

![Report smoke from the landing page](docs/screenshots/landing-sheet.jpg)

**"You can't clear what you can't see."** Report smoke straight from the landing page.

### Authority platform

|  |  |
|---|---|
| ![City Map](docs/screenshots/authority-city-map.jpg) **City Map: 144 wards on the Indian NAQI, 14 layers, live KPIs** | ![Command Center](docs/screenshots/authority-command-center.jpg) **Command Center: the agents and every tool call, live** |
| ![Forecast](docs/screenshots/authority-forecast.jpg) **Forecast & Early Warning: likely range, NAQI 200 line, episode risk** | ![Mitigation Studio](docs/screenshots/authority-mitigation.jpg) **Mitigation Studio: budget, source ranges, scenario** |
| ![Incident Command](docs/screenshots/authority-incidents.jpg) **Incident Command: from detection to verified improvement** | ![Trust Centre](docs/screenshots/authority-trust.jpg) **Trust & Model Centre: sources, freshness, metrics, limits** |

![Authority sign-in](docs/screenshots/authority-sign-in.jpg)

### Citizen app

|  |  |
|---|---|
| ![My Air](docs/screenshots/app-my-air.jpg) **My Air: your ward, the next 24 hours, the best time to go out** | ![Alerts](docs/screenshots/app-alerts.jpg) **Alerts, shareable on WhatsApp** |
| ![Report and Ask](docs/screenshots/app-report.jpg) **Report burning, dust or smoke; ask about your air** | ![Onboarding](docs/screenshots/app-welcome.jpg) **Onboarding, one question per step** |

### On a phone

<table>
  <tr>
    <td align="center" width="50%"><img src="docs/screenshots/mobile-landing.jpg" alt="Landing page on a phone" width="260" /><br /><b>Landing: the worst ward, live</b></td>
    <td align="center" width="50%"><img src="docs/screenshots/mobile-authority-map.jpg" alt="Authority City Map on a phone" width="260" /><br /><b>Authority City Map</b></td>
  </tr>
</table>

---

## 9. Run it locally

> **Fastest way to look around:** without the backend, both apps fall back to their built-in mock data (a "Mock data" badge shows). `npm install`, then `npm run dev -w apps/web` (citizen) or `npm run dev -w apps/authority` (authority).

### 9.1 Prerequisites

- Node.js 20 or later, and npm
- Python 3.11 (Windows or macOS)
- Optional free accounts: [Supabase](https://supabase.com), [OpenAQ](https://explore.openaq.org/register), [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/api/map_key/), [Google AI Studio](https://aistudio.google.com), [Groq](https://console.groq.com)

```bash
git clone https://github.com/Vidur-2007/VayuNetra.git
cd VayuNetra
npm install            # both apps (npm workspaces)
npm run setup:api      # once: .venv with Python 3.11 + requirements.txt (both backend parts)
npm run dev            # backend :8000, citizen :5173, authority :5174
```

Open **http://localhost:5173** (citizen) and **http://localhost:5173/authority/** (authority). Everything is on one origin; `/api` goes to the combined backend.

### 9.2 Environment variables (optional)

Copy `services/api/.env.example` to `services/api/.env`, and `services/intel/.env.example` to `services/intel/.env`. Never commit the `.env` files.

| Variable | Needed for | Notes |
|---|---|---|
| `DATABASE_URL` | Persistence (Supabase) | Supabase pooler URI. Without it, Part A serves from memory and Part B uses local SQLite |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Report photos in Supabase Storage | Without them, photos are stored locally |
| `OPENAQ_API_KEY` | Ground stations | Without it: CAMS and the simulated sensors only |
| `FIRMS_MAP_KEY` | Fires | Without it: no fire layer |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | Agent text, translation, photo labels | Without them, deterministic text is used; numbers are unaffected |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Web push | `VAPID_SUBJECT` must start with `mailto:` or `https://` |
| `DEMO_MODE` | Demos | `true` replays cached LLM answers |
| `LANGFUSE_*` | Tracing (optional) | Metadata only, unless `LANGFUSE_CAPTURE_IO=true` |
| `DATA_MODE`, `ENABLE_SCHEDULER`, `AGENT_STEP_DELAY_S` | Development | `fixtures` or `live` data; hourly ingestion on or off; pacing between agent steps |

Apply the database schema once with `.venv/Scripts/python services/api/scripts/apply_migrations.py` (macOS: `.venv/bin/python`). Part B's tables are in `supabase/migrations/1001_intel.sql`.

### 9.3 Commands

```bash
npm run dev                           # backend + both apps
npm run test:api                      # Part A + Part B (pytest)
npm run test:e2e                      # cross-app demo path (Playwright: chromium, msedge, mobile-chrome)
npm run build                         # production build of both apps
npm run e2e -w apps/web               # citizen app end to end (mock mode)
npm run test:e2e -w apps/authority    # authority app end to end (mock mode)
```

### 9.4 Retraining and rebuilding data (optional)

```bash
.venv/Scripts/python ml/fetch_cpcb.py           # CPCB station history
.venv/Scripts/python ml/build_dataset.py        # training panel
.venv/Scripts/python ml/train_forecast.py       # LightGBM quantile forecast -> ml/models/forecast
.venv/Scripts/python ml/train_deweather.py      # deweathering random forest -> ml/models/deweather
.venv/Scripts/python ml/evaluate_detectors.py   # anomaly + episode evaluation -> ml/models/evaluation.json
.venv/Scripts/python services/api/scripts/build_replay.py   # replay episodes -> data/replay
.venv/Scripts/python services/api/scripts/build_geo.py      # wards and OSM features -> data/geo
```

### 9.5 Troubleshooting

| Problem | What to do |
|---|---|
| `npm run dev` says there is no Python venv | Run `npm run setup:api` once. |
| The API is slow on Windows | Use `127.0.0.1` instead of `localhost`; Windows tries IPv6 first. |
| pytest crashes at session start | Keep `pytest<9` (it is pinned); pytest 9.2 crashes on start-up. |
| Push alerts fail with `VapidException` | `VAPID_SUBJECT` must start with `mailto:` or `https://`. |
| A "Mock data" badge appears | The app could not reach the API and fell back to mock data. Check that the backend is running on :8000. |
| No AI text, or the text looks templated | Expected without Gemini or Groq keys: the deterministic text is used. The numbers are the same either way. |
| Playwright cannot launch a browser | Run `npx playwright install chromium`. The Edge project runs only when Microsoft Edge is installed. |
| Port 8000, 5173 or 5174 is in use | Another dev server is running; stop it first. |

---

## 10. Demo walkthrough

**Watch first:** the [**5-minute demo video**](docs/VayuNetra_final.mp4) walks through VayuNetra (also on [Google Drive](https://drive.google.com/file/d/1kL_nHCt3sykEpZi9-H30Z5EcvzaIEuXE/view?usp=sharing)).

The demo runs in **replay mode**, so it never depends on live APIs or live LLMs. To reset to a cold start:

```bash
.venv/Scripts/python services/api/scripts/demo_reset.py      # macOS: .venv/bin/python
```

This resets Parts A and B and starts the `diwali_2025` replay (real CPCB station data). Step it with the authority app's replay controls, or with `POST /api/replay/step {"hours": 1}`.

### The 5-minute story

| Time | Screen | What you see |
|---|---|---|
| 0:00–0:30 | City Map | A spike appears; the provenance chip shows its source and age |
| 0:30–1:20 | Command Center | The agents run live: sensor check, wind and back-trajectory, upwind roads and construction, FIRMS shows no fire |
| 1:20–2:00 | Command Center | The leading hypothesis, alternatives, evidence for and against, and strength |
| 2:00–2:40 | Forecast | The 24 h curve with its range, the episode probability, and metrics vs CAMS |
| 2:40–3:40 | Mitigation Studio | Budget → optimiser portfolio; compare with a second budget |
| 3:40–4:30 | Approve → phone | The Telugu alert arrives on a phone; a citizen's photo report joins the incident |
| 4:30–5:00 | Incident Command | Post-action readings against a comparison ward (labelled replay) |

### Try these yourself

1. **Your street:** on the landing page, scroll to "Your street", pick Kukatpally, then slide the hour. The advice changes with the forecast.
2. **Languages:** switch to **తెలుగు** or **हिन्दी** in the header. The page, the alerts and the authority app all follow.
3. **An investigation:** in the authority app, open **Command Center** and choose an incident. Open any step in the live feed to see the tool's input and output.
4. **A sensor fault:** open the Sanathnagar incident in **Incident Command**. It was dismissed because a low-cost sensor flatlined, not because of pollution.
5. **A budget trade-off:** in **Mitigation Studio**, run the optimiser at ₹1,50,000, then at a lower budget, and compare Portfolio A and B.
6. **Trust:** open **Trust Centre → Models** and **Limitations** to see every metric, its baseline, and what the system cannot do.

---

## 11. Privacy, safety and responsible AI

- **Numbers never come from an LLM.** Every value shown is from an engine or a trained model. The verifier rejects any explanation that contains a number not found in the evidence.
- **Honest wording, enforced in code.** "Leading hypothesis", "probable source", and contribution as a range. "Caused by" and named facilities are rejected.
- **Provenance and labels:**
  - every reading shows its origin and age;
  - simulated sensors, modelled (CAMS) values and replay data are labelled wherever they appear;
  - evaluations on synthetic data say "synthetic".
- **A human approves** every action plan before alerts reach citizens or tasks reach departments.
- **Sensor faults are not pollution.** Flatlines, drift, stale data and impossible readings are kept separate, so a broken sensor never triggers a response.
- **Citizen reports:**
  - consent is required;
  - text is PII-masked before it is stored;
  - photos are re-encoded from pixels only (no EXIF, no GPS, at most 1600 px);
  - duplicates are clustered rather than counted twice.
- **Keys and logs:**
  - API keys live only in local `.env` files, never in the repository;
  - the LLM call log records the provider, latency and fallback, never prompts or keys;
  - HTTP client logs are kept quiet, because they would show keys in URLs.
- **Rate limits** on every API route, and validated request and response models.
- **Free sources only**, each shown with its licence in the Trust Centre: CC BY 4.0 for OpenAQ and Open-Meteo (CAMS), NASA open data for FIRMS, and ODbL for OpenStreetMap.

### What works without the internet or without keys

| Works | Needs a key or the internet |
|---|---|
| NAQI, forecasts, anomalies, hotspots and episodes on CAMS and the simulated sensors | Ground stations (OpenAQ key) |
| The full investigation, ranking, optimiser and verification, with deterministic text | Gemini or Groq, for richer text and translation |
| Replay demos (bundled episode data) | Live ingestion (Open-Meteo, OpenAQ, FIRMS) |
| The citizen app shell offline, after one visit (PWA) | Web push delivery |
| Both apps on their own mock data | Supabase persistence (local SQLite otherwise) |

---

## 12. AI tools used

**To build the project**

| Tool | How we used it |
|---|---|
| **Claude** (Anthropic): Claude Code | Our AI development tool. We wrote one master specification and one spec per laptop with Claude ([`docs/specs/`](docs/specs)). We then used Claude Code on three laptops, each part on its own branch, following phase-by-phase prompts ([`docs/prompts/`](docs/prompts)). Progress logs for every part are in [`docs/progress/`](docs/progress), and the contract notes in [`docs/contract-notes/`](docs/contract-notes). |

Hindi and Telugu text was drafted with AI help. All AI-generated code was reviewed, run and tested by the team.

**Inside the product (runtime)**

| Tool | How the product uses it |
|---|---|
| **Our LightGBM forecast** | 1–72 h PM2.5 and PM10 quantiles, episode risk |
| **Our XGBoost classifier** | Probable-source probabilities for attribution |
| **scikit-learn** | Deweathering random forest, Isolation Forest (anomalies), DBSCAN (hotspots) |
| **PuLP (CBC)** | The budget optimiser |
| **Google Gemini** | Agent planning and explanations, translation, citizen photo labels |
| **Groq** (open-weight models) | Fallback for every LLM task, and fast short tasks |

---

## 13. Limitations and future work

**Honest limitations**

- **Attribution is trained on synthetic events.** The classifier and the agent evaluation use events and scenarios we wrote. They show the method works as designed, not its accuracy in the field.
- **Few ground stations.** Hyderabad has a limited number of reference stations, so many ward values are interpolated or come from CAMS, and are labelled "Modelled".
- **Simulated inputs.** Low-cost sensors, traffic volume and factory stacks are simulated, and always labelled as such.
- **Episode warnings miss some episodes.** Recall is 0.40 at 24 h: no false alarms, but 6 of the 10 episodes in the test period were not warned.
- **Contributions are evidence-weighted ranges, not source apportionment.** They come from signals, not from chemical receptor modelling.
- **Action effects and costs are assumptions** from the action catalogue, marked as such and editable in the Mitigation Studio.
- **Demo sign-in only.** The authority app has no real accounts yet.
- **Translations.** Hindi and Telugu were drafted with AI help and still need a full native-speaker review.

**What comes next** is in [section 15, Future scope](#15-future-scope).

---

## 14. Repository structure

```
VayuNetra/
├─ apps/web/                     Citizen app + landing (React PWA), served at /
│  ├─ src/pages/                 Landing (scroll story, Your street), Welcome, My Air, Alerts, Report, Ward card
│  ├─ src/lib/                   API client (mock / hybrid / live), i18n (en, hi, te), prefs, NAQI bands
│  └─ e2e/                       Playwright: landing, smoke, flows
├─ apps/authority/               Authority platform (React), served at /authority/
│  ├─ src/pages/                 City Map, Command Center, Forecast, Mitigation, Incidents, Trust, Sign-in
│  ├─ src/components/            map layers, agent graph, forecast chart, optimiser, verification, UI kit
│  └─ e2e/                       Playwright: every screen, map, approval flow, languages
├─ services/api/                 Part A · Data API (FastAPI): vayunetra_api
│  ├─ vayunetra_api/engines/     NAQI, air quality, anomaly, health, hotspots, forecast, deweather, wind, placement
│  ├─ vayunetra_api/ingest/      OpenAQ, Open-Meteo (weather + CAMS), NASA FIRMS, hourly runner
│  ├─ vayunetra_api/routers/     air, analysis, meta, replay, stream (SSE), ports
│  ├─ scripts/                   apply migrations, build fixtures / geo / replay, demo reset
│  └─ tests/                     256 tests
├─ services/intel/               Part B · Intelligence (mounted in A's app): vayunetra_intel
│  ├─ vayunetra_intel/agents/    LangGraph graph, runs, verifier, mitigation, report, assistant, brief
│  ├─ vayunetra_intel/engines/   evidence, attribution, mitigation, optimiser, verification, actions
│  ├─ vayunetra_intel/ai/        LLM gateway (Gemini / Groq, cache, fallbacks)
│  ├─ vayunetra_intel/rag/       regulations search (GRAP, NAAQS, NAQI, NCAP, WHO)
│  ├─ vayunetra_intel/mcp_server/  the investigation tools as an MCP server
│  ├─ models/                    trained XGBoost attribution model
│  └─ tests/                     268 tests
├─ ml/                           training: CPCB fetch, dataset, forecast, deweather, detector evaluation
│  └─ models/                    forecast (LightGBM quantiles), deweather (random forest), evaluation.json
├─ data/                         geo (wards, OSM), history (CPCB, ERA5, CAMS), replay episodes, fixtures,
│                                synthetic events, actions catalogue, regulations, agent evaluation
├─ supabase/migrations/          0001_core.sql (Part A), 1001_intel.sql (Part B)
├─ e2e/                          cross-app Playwright demo path
├─ scripts/                      dev API launcher, Python venv setup
├─ starter/                      starter kits the parts were scaffolded from
└─ docs/                         master spec, laptop specs, prompts, progress logs, contract notes,
                                 presentation and feature list (PDFs), demo video, screenshots
```

**Contributing.** Issues and pull requests are welcome. Please keep to the project rules:

- no LLM-generated numbers;
- provenance on every value;
- simulated and replay data labelled;
- honest wording ("probable source", never "caused by");
- tests for new logic;
- `npm run test:api` and both apps' builds passing before a pull request.

**Credits.**

- **Air quality:** OpenAQ (CC BY 4.0; data from CPCB and TSPCB station owners) and Open-Meteo (CC BY 4.0; CAMS, the Copernicus Atmosphere Monitoring Service).
- **Fires:** NASA FIRMS (LANCE).
- **Map data:** OpenStreetMap contributors (ODbL).
- **Station history:** CPCB.
- **Regulations:** GRAP, NAAQS 2009, the Indian NAQI, NCAP and the WHO Air Quality Guidelines 2021.

The full list of open-source packages is in the `package.json` files and `requirements.txt`.

---

## 15. Future scope

**None of the features in this section is built yet.** They are the next steps, and the items marked **Roadmap** in our [feature catalogue](docs/vayunetra-feature-list.pdf).

### Next steps

| What | Why it matters |
|---|---|
| **Field-validate source attribution** with the Telangana Pollution Control Board, using real labelled events | Today the classifier is trained and tested on synthetic events. Real labels would show its field accuracy and let it be retrained. |
| **Real sensors** to replace the simulated low-cost network, placed with the coverage planner that is already built (`/api/air/placement`) | More measured wards and fewer "Modelled" values. |
| **Real logins and roles** for each department | Replaces the demo sign-in, so each department sees and acts on its own assignments. |
| **More Indian languages**, with native-speaker review | Alerts reach more people in the language they read. |
| **SMS and WhatsApp Business alerts** | Reach phones without the app. These need paid gateways, so today alerts are web push and WhatsApp share links. |
| **Continuous hosting** of the backend | A public site that ingests and investigates around the clock. |

### Better models

- **Longer and wider forecasts:**
  - 7-day and seasonal forecasts, once more history is collected;
  - NO₂ and ozone forecasts alongside PM2.5 and PM10.
- **Spatio-temporal deep learning:** graph neural networks across stations and wards, and the Temporal Fusion Transformer.
- **Physics-aware models:** physics-informed ML, and hybrids with dispersion models such as HYSPLIT and WRF-Chem, to trace plumes more precisely.
- **Adaptive control planning:** reinforcement learning to suggest when to start, scale up or stop actions as conditions change.

### More data and sensing

- **Satellite imagery:**
  - Sentinel-5P NO₂ and SO₂ columns, processed with Google Earth Engine;
  - vegetation cover (NDVI), urban expansion and construction-change detection.
- **Computer vision on traffic cameras:** vehicle counting and classification with YOLO and SAM2, and idling detection, where camera access is granted.
- **New signals:**
  - power-cut data, to spot diesel-generator emissions;
  - mobile sensors on buses, for street-level maps;
  - quarry and mining sites.

### Scale

- **More cities:** the ward model and the free data feeds work for any Indian city. Cross-city learning and transfer learning would help new cities that have little history.
- **Streaming at city scale:** an event stream such as Kafka for thousands of sensors.
- **Federated learning:** cities could improve shared models without sharing raw data.
- **Open data:** a public, read-only API for ward NAQI and forecasts.

---

<div align="center">

Built for **AI NEXTGEN Hackathon 2026** by **Maximus Decimus Meridius**.

_VayuNetra: the eye on the air._

</div>
