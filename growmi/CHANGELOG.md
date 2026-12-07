# Changelog

## Unreleased
- Autoflowers keep their own phase: a box in Blüte no longer asks to move them along (the banner and "Pflanzen auf Blüte setzen" only cover photoperiod plants), since 12/12 does not start their bloom. Several autos can stand in different phases.
- Weekly feeding plan for autoflowers counts the week from the plant's own phase start, not from the box phase change. "Je Pflanze das Rezept ihrer Phase", the quick page, the plant watering page and the watering sheet on the overview use it.
- Own weekly plan for autoflowers (Stammdaten → Düngeplan nach Woche → "Nur Autoflower"): once a phase has one, autoflowers get only that plan, otherwise the plan for all. Each week of the plan lists the plants it feeds right now. Old plans become the plan for all.
- The plan week shows everywhere: "Alle gießen" says "(Wochenplan Blüte W1)", an autoflower's card on the overview shows its own week.
- Autoflower bloom: a second check on day 45 when no bloom is logged yet, and both bloom checks have a button "Auf Blüte setzen" (cockpit, plant page, quick page). They close once the plant is in Blüte.
- Plants without a type show a hint on their page (treated as autoflower or photoperiod, and why) with buttons to set it. New plants take the type of the saved strain.
- Plant page: "Klima, Licht und Kosten je Phase" (temperature, humidity, VPD, light hours, water, fertilizer, power and cost of each of the plant's own phases, so an auto that flowered under 12/12 shows it) and "Düngung gegen Plan" (ml per litre given at each watering next to what the plan sets for that day, more than 20 % off is marked).
- Analysis: "Phasendauer je Sorte", the average days in each phase of harvested plants, autoflowers and photoperiod plants apart.
- Planner: harvest estimates from your own harvests of the same strain when there are some (else the rules of thumb), and a timeline with the phases so far and the forecast up to harvest.
- 12/12 suggestion with autoflowers in the tent: says how many hours of light they lose per day and on which day they should be ready, as the date worth waiting for.
- Cockpit: with plants in different phases, a hint with the VPD band that suits the mix.
- VPD off its band now says why: too warm, too dry, too cold or too humid, with temperature and humidity (cockpit, overview, kiosk, heatmap cells and the heatmap's list of weak hours).

## 0.35.0
- Time-lapse: the plant page has "Zeitraffer abspielen" (from 2 photos). It plays the plant's photos oldest first in the lightbox, captioned with date, day since germination and the phase at that time. Play/pause button and space bar; arrows, arrow keys and swipes stop it and step by hand.

## 0.34.0
- Grow runs (Auswertung → Grow-Durchgänge): plants that stood in the tent at the same time form a run, with duration, power, fertilizer, water, total cost, yield, €/g and climate (also humidity at night). Cost per plant splits each day's power between the plants in the tent that day, so a tent that is never empty still gets a price per plant.
- Watering suggestion per plant from its own history (median amount, usual interval, next date) on the watering and quick pages; the amount fields are prefilled with it. Tent cards say when a plant drinks less or more than usual, and the cockpit warns when an active plant drinks less.
- Fertilizer stock: a fertilizer without a stock count asks for it right in the list. The reorder warning comes a week before the bottle is empty (not only below 2 waterings) and also shows in the cockpit.
- Home screen: web manifest and icons, so Growmi (and the quick pages on the LAN port) can be added to a phone's home screen and start like an app.
- Backups: the nightly copy is made once a day also when the add-on restarts, and the newest copy of each of the last 14 days is kept (before, a few restarts pushed out the older days).
- Fix: a harvest entered with a date before the last phase change no longer shows the plant as growing.
- tools/deploy.ps1: copies the add-on over Samba and, with the SSH add-on, installs the update right away.

## 0.33.0
- Watering: each plant gets the recipe of its own phase. "Alle gießen" offers and preselects "Je Pflanze das Rezept ihrer Phase" (the resolved recipe stands in brackets after each plant), the drop button, quick page and plant watering page preselect the plant's phase. A plant in growth in a flowering box no longer gets bloom feed; drying or harvested plants get water only.
- Harvest data: 10 days after a plant is taken out a task asks for dry weight, rating and drying days; it disappears as soon as the dry weight is in. The analysis names harvested plants without dry weight. Tasks in the cockpit link to their plant.
- Cockpit: tile "Letzte Nacht" with humidity and temperature of the last dark period against the day, and alerts when the night was humid (flowering: 2 h or more above 70 %, other phases 80 %) or cold (below 18 °C).
- docs/ha-helpers.example.yaml: in mode Feuchteschutz the night VPD target is 0.8 in flowering.

## 0.32.2
- Photos open in a lightbox instead of the bare JPEG: arrows, arrow keys or a swipe step through the photos of the page, Escape or a click beside the photo closes it. Ctrl/Cmd-click still opens the file.
- Fix: plant pages and other pages without their own tab were laid out like the tent page on wide screens (headings and their content in different columns) and had no section links.

## 0.32.1
- Stammdaten, recipes per box phase: each field now reads "Dünger <name> · <breeder>, ml pro Liter", with a short explanation above. Before, a fertilizer named like a phase ("Phase 2 Blüte") looked like a phase label under every recipe.

## 0.32.0
- Section links on every longer page (Cockpit, Stammdaten, Auswertung, plant page …): in the desktop sidebar, with the section on screen marked, and as a swipeable jump row under the title on phones and with a collapsed sidebar.
- Cockpit: climate tiles across the top, then two independent columns from 80 rem (alarms, due today, devices | maintenance, last 24 hours, events), so no more gaps next to tall sections. Phones keep one column in the same order. Alarm and "nothing due" boxes use the full width.
- Settings: the tab bar wraps on phones, so no tab hides off screen.

## 0.31.0
- Settings: five tabs (General, Climate and light, Devices, Power and notifications, Backup) instead of one long page. All tabs are one form, so saving keeps every value; after saving the same tab stays open.
- Desktop sidebar: lists the tabs, under the open tab its sections, and marks the section at the top of the screen.
- Desktop sidebar: collapses to an icon bar with the button next to the logo; the browser remembers it. Kiosk and display-mode buttons stay at the bottom edge.
- Wide screens (from 90 rem): Zelt shows the plants next to today and climate, Cockpit uses two columns, Auswertung and Verlauf get more width.

## 0.30.2
- Desktop: the sidebar is back. A missing bracket in the stylesheet of 0.30.1 made every rule after the jar labels print-only, so the menu became a wide top bar and the settings sections were spread across it.
- Desktop sidebar: the display-mode and kiosk buttons sit next to the Growmi logo, so a long section list no longer pushes them out of view.

## 0.30.1
- Pot QR labels open in a separate print tab, so Home Assistant itself is not printed.

## 0.30.0
- Tent map: choose what the circle of a plant shows, when planting or under Stammdaten ändern: the colour of the phase (as before), one of eight colours or an own colour, or the latest photo of the plant. Without a photo it falls back to the phase colour.

## 0.29.1
- Jar labels: ticking a plant or switching the format updates the preview at once. Printing shows only the labels, not the form.
- After an update the browser loads the new stylesheet instead of its cached copy.

## 0.29.0
- Jar labels (Master data → Glas-Etiketten, or the button on a harvested plant): strain, breeder and a small QR code per label. A4 sheet (60 × 30 mm) or label printer (62 × 29 mm). The strain name shrinks until it fits, it is never cut.
- The QR code opens a read-only profile of the plant (harvest date, dry yield, rating, latest photo) on the LAN port, without login.

## 0.28.11
- Mobile: analysis filters and view controls no longer overlap the bottom navigation.
- Tent overview: see due tasks and alerts first, then plants and climate details. The summary links directly to the cockpit.

## 0.28.10
- Desktop: the content is centred in the space right of the sidebar instead of sticking to its edge.

## 0.28.9
- Verlauf timeline: tap or click a marker (drop, note, …) to see what happened and on which day. Clustered markers list up to five entries.

## 0.28.8
- Analysis: add photos to any plant, also harvested ones.
- Analysis: filter Alle / Fertig / Im Wachstum, and a Postkarten view (photo, name, dry yield, water) next to the table.

## 0.28.7
- Photo upload: the time the photo was taken (EXIF) is used as the entry time. Without EXIF time the form time (now) is used.

## 0.28.6
- Desktop: the navigation is a sidebar on the left (from 60 rem width). On the settings page the sidebar also lists the sections as links.
- Verlauf: the section "Ereignisse im Zelt" can be collapsed.

## 0.28.5
- Auswertung: the latest photo of each plant is the first column.
- Optional plant nicknames (off by default, switch in Einstellungen → Spitznamen). When on, the nickname replaces the strain name on the overview, plant page, timeline and analysis; the strain stays next to it. The plant form suggests rapper and stoner-meme names.

## 0.28.4
- 24 h charts on the overview show typical target bands per box phase: temperature (Keimling 22–26, Wachstum 22–28, Blüte 20–26 °C), humidity (65–75, 50–70, 40–50 %) and VPD (as before). The humidity chart is shown again next to temperature.

## 0.28.3
- The 24 h VPD chart on the overview shows the target band of the current box phase as a shaded strip, so you see at a glance whether the values stay in the band.

## 0.28.2
- Fix: the phase colors of the timeline were gone (a class name clash with the new climate gauges).

## 0.28.1
- Overview follows the dashboard look: steel-blue to slate background, lighter cards, no bar under the app bar. Climate values sit in one card with an icon badge, status pill and bars; quick actions are pills.

## 0.28.0
- New look for the whole app: deep navy background with soft color glows, rounder glass-like cards, bigger headings, pastel pill buttons and round icon badges on the live tiles of the overview. Light theme follows the same style.

## 0.27.0
- Water a single plant straight from the overview: a drop button on every plant card opens a sheet with liters (the plant's last amount), recipe with the resulting ml, and optional pH/EC. A short "Undo" appears after saving.
- The plant card shows the last amount ("yesterday · 1.5 L") and highlights plants that are overdue by your own watering rhythm.
- The top button is now "Water all": tick the plants, one amount and one recipe for all, an own amount per plant if needed. Plants already watered today start unticked. The recipe's ml are computed on the server.
- The QR quick page waters only its plant.

## 0.26.0
- Editing a watering changes liters and fertilizer per plant (prices recorded then stay).
- One field fills the liters of all plants at once.
- Fertilizer stock shows the use per week and how many days the rest lasts.
- The analysis and planning tables are fully translated; the plant card on the home page rounds the water amount.

## 0.25.0
- Watering: enter liters and fertilizer (ml per product) for each plant instead of one amount split equally. The recipe pre-fills the ml fields (liters x ml/L) and you can overwrite them. The plant page and the analysis use each plant's own amounts, the stock count uses the sum.
- The quick page now takes liters per plant ("all plants" gives each plant that amount).
- Existing waterings keep their equal split as per-plant values.

## 0.24.1
- Heatmap: the first hour after lights-on is judged like the night, so the warm-up hour is no longer marked "too humid".

## 0.24.0
- Cockpit redesign: climate tiles (temperature, humidity, VPD with 24 h range) right under the alarms, devices in one grouped card.

## 0.23.0
- A "Mangel" or "Schädling" entry creates a check-up task five days later.
- Autoflowers get a trichome and drying-spot task on day 78.

## 0.22.1
- Display mode (kiosk) can be opened with an icon in the top right next to the theme switch, and left again from the display page.

## 0.22.0
- When the box is in Blüte but plants are still in an earlier phase, a banner offers to move the plants along (autoflowers included).
- VPD bands per phase are editable in the settings; heatmap, "VPD in target" and the cockpit use them.
- The weekly photo reminder now carries a link to each plant's quick page.

## 0.21.0 – first public release
- Plant journal for up to 8 spots: plants with their own phases, strains and breeders as templates, notes with problem tags, photos and photo comparison.
- Watering with fertilizer recipes per box phase and per week, price snapshots, stock and shopping list.
- Analysis per strain: yield against water, fertilizer, energy and cost. Climate history and heatmap, weekly report.
- Cockpit with alarms, devices, fan and exhaust modes, maintenance mode and wear counters.
- QR quick pages and a kiosk display for an old phone at the tent (opt-in LAN port, secret address).
- Settings page: all Home Assistant entities, devices and spot names are configurable and testable. Features without an entity stay hidden.
- German and English interface, dark and light theme.
- Nightly backup including photos, and a restore page.
