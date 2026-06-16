"""scripts/generate_catalog.py — generate a synthetic 500-2000 product catalog.

Run from the project root:
    python scripts/generate_catalog.py [--count N] [--seed S] [--out PATH]

Defaults:
    --count  600   (total synthetic rows; existing rows add ~156 more)
    --seed   42    (reproducible output)
    --out    app/catalog/catalog.json

Behaviour
---------
1. Load the current catalog.json (the existing demo SKUs).
2. Generate synthetic rows across 13 categories with rich descriptions/tags.
3. Merge: existing rows WIN on conflict (same id) — demo SKUs are never overwritten.
4. Write the merged catalog back to --out.

The generator is deterministic (seeded random) so the output is stable across runs
with the same --count and --seed.  New fields added to the Product contract
(description, compatibility_metadata, image_url_placeholder) are populated for
all synthetic rows; existing rows keep their current values and get empty defaults
for the new fields when loaded by Pydantic.

No engine logic is modified.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

_CATALOG_PATH = _ROOT / "app" / "catalog" / "catalog.json"

# ---------------------------------------------------------------------------
# Category / subcategory / product definitions
# ---------------------------------------------------------------------------

# Each entry: (category, subcategory, product_templates, tags, price_range, eta_range)
# product_templates is a list of (title_suffix, description_snippet, attributes_extra, provides, requires, dietary)

_SPECS: list[dict] = [
    # -----------------------------------------------------------------------
    # ELECTRONICS
    # -----------------------------------------------------------------------
    dict(category="electronics", subcategory="monitor",
         titles=["27-inch 4K USB-C Monitor", "24-inch FHD IPS Display", "32-inch Curved Gaming Monitor",
                 "28-inch HDR10 Professional Monitor", "34-inch Ultrawide QHD Monitor"],
         desc="High-resolution display with multiple connectivity ports and eye-care technology.",
         tags=["monitor","display","4k","usb-c","work"],
         price_range=(149,799), eta_range=(60,1440), dietary=[],
         provides_template={"connector":"USB-C"}, requires={}, attrs={"resolution":"4K"}),
    dict(category="electronics", subcategory="webcam",
         titles=["Logitech C920 HD Pro Webcam","Razer Kiyo Ring-Light Webcam","Microsoft Modern Webcam 1080p",
                 "Anker PowerConf C300 Webcam","OBSBOT Tiny AI Webcam"],
         desc="Full HD webcam with autofocus and built-in noise-cancelling microphone for video calls.",
         tags=["webcam","video","streaming","work","zoom"],
         price_range=(39,199), eta_range=(30,60), dietary=[],
         provides_template={}, requires={}, attrs={"resolution":"1080p"}),
    dict(category="electronics", subcategory="headset",
         titles=["Sony WH-1000XM5 Noise Cancelling Headset","Bose QuietComfort 45","Jabra Evolve2 85",
                 "Sennheiser HD 660 S","JBL Quantum 800 Gaming Headset"],
         desc="Premium wireless headset with active noise cancellation and long battery life.",
         tags=["headset","audio","noise-cancelling","wireless","work"],
         price_range=(59,399), eta_range=(30,120), dietary=[],
         provides_template={}, requires={}, attrs={"connectivity":"wireless"}),
    dict(category="electronics", subcategory="ssd",
         titles=["Samsung T7 Portable SSD 1TB","WD My Passport 2TB External SSD",
                 "SanDisk Extreme Pro 2TB","Crucial X9 Pro 2TB","Seagate Ultra Touch 1TB"],
         desc="Fast portable solid-state storage with hardware encryption and USB-C connectivity.",
         tags=["ssd","storage","portable","backup","usb-c"],
         price_range=(79,229), eta_range=(30,60), dietary=[],
         provides_template={}, requires={}, attrs={"capacity_tb":1}),
    # -----------------------------------------------------------------------
    # HOME
    # -----------------------------------------------------------------------
    dict(category="home", subcategory="lighting",
         titles=["Philips Hue Smart Bulb E27","IKEA TRADFRI LED Bulb","TP-Link Tapo Smart Bulb",
                 "Sengled Smart Colour Bulb","Wyze Bulb Color E26"],
         desc="Smart LED bulb with millions of colours, voice control, and energy-saving design.",
         tags=["lighting","smart","led","home","energy-saving"],
         price_range=(9,49), eta_range=(15,60), dietary=[],
         provides_template={}, requires={}, attrs={"wattage_equivalent":60}),
    dict(category="home", subcategory="storage_box",
         titles=["IKEA SAMLA Storage Box","Really Useful 84L Box","Sterilite 66Qt Stackable",
                 "Citylife 105L Storage Container","Amazon Basics Large Storage Bin"],
         desc="Durable stackable storage container ideal for organising garage, office, or bedroom.",
         tags=["storage","organisation","home","box","stackable"],
         price_range=(8,39), eta_range=(30,120), dietary=[],
         provides_template={}, requires={}, attrs={"capacity_l":84}),
    dict(category="home", subcategory="air_purifier",
         titles=["Dyson Pure Cool TP07","Blueair Blue Pure 211+","Levoit Core 300","WINIX 5500-2","Coway AP-1512HH"],
         desc="HEPA air purifier that captures 99.97% of airborne pollutants including pollen and dust.",
         tags=["air-purifier","hepa","home","allergy","clean-air"],
         price_range=(69,499), eta_range=(60,1440), dietary=[],
         provides_template={}, requires={}, attrs={"filter_type":"HEPA"}),
    dict(category="home", subcategory="vacuum",
         titles=["Dyson V15 Detect Cordless","Shark IZ862H Anti-Hair Wrap","iRobot Roomba i7",
                 "Miele Classic C1","Henry HVR200 Red"],
         desc="Powerful cordless vacuum with laser dust detection and up to 60 minutes of runtime.",
         tags=["vacuum","cleaning","cordless","home","dyson"],
         price_range=(99,699), eta_range=(60,1440), dietary=[],
         provides_template={}, requires={}, attrs={"type":"cordless"}),
    dict(category="home", subcategory="smart_plug",
         titles=["TP-Link Tapo P110 Smart Plug","Amazon Smart Plug","TECKIN Smart Plug Mini",
                 "Meross Smart Plug 16A","WeMo Mini Smart Plug F7C063"],
         desc="Wi-Fi smart plug with energy monitoring and voice control via Alexa or Google Home.",
         tags=["smart-plug","energy","home-automation","wifi","alexa"],
         price_range=(9,29), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"max_power_w":2300}),
    # -----------------------------------------------------------------------
    # OFFICE
    # -----------------------------------------------------------------------
    dict(category="office", subcategory="desk",
         titles=["Flexispot E7 Standing Desk","IKEA BEKANT Sit/Stand Desk","Uplift V2 Standing Desk",
                 "Autonomous SmartDesk Pro","Vari Electric Standing Desk"],
         desc="Electrically height-adjustable standing desk to improve posture and reduce sedentary time.",
         tags=["desk","standing","ergonomic","office","wfh"],
         price_range=(299,799), eta_range=(1440,4320), dietary=[],
         provides_template={}, requires={}, attrs={"max_height_cm":125}),
    dict(category="office", subcategory="chair",
         titles=["Herman Miller Aeron Chair","Secretlab Titan Chair","Ergohuman High Back","Branch Ergonomic Chair",
                 "Amazon Basics Mesh Chair"],
         desc="Ergonomic office chair with lumbar support, adjustable armrests, and breathable mesh back.",
         tags=["chair","ergonomic","office","lumbar","wfh"],
         price_range=(79,1599), eta_range=(1440,4320), dietary=[],
         provides_template={}, requires={}, attrs={"adjustable_lumbar":True}),
    dict(category="office", subcategory="desk_organiser",
         titles=["Amazon Basics Bamboo Desk Organiser","Rolodex Mesh Collection","SimpleHouseware Desktop Organizer",
                 "HBCY Creations Bamboo Desk","Halter Acrylic Desktop Organizer"],
         desc="Compact desk organiser with multiple compartments to keep pens, notes, and accessories tidy.",
         tags=["organiser","desk","office","stationery","wfh"],
         price_range=(12,45), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"material":"bamboo"}),
    dict(category="office", subcategory="whiteboard",
         titles=["Quartet Magnetic Whiteboard 4x3ft","VIVO Mobile Whiteboard","Amazon Basics Dry-Erase Board",
                 "Viz-Pro Glass Magnetic Board","U Brands Magnetic Glass Board"],
         desc="Magnetic dry-erase whiteboard with aluminium frame for brainstorming and presentations.",
         tags=["whiteboard","office","presentation","magnetic","notes"],
         price_range=(29,199), eta_range=(30,1440), dietary=[],
         provides_template={}, requires={}, attrs={"width_cm":90}),
    # -----------------------------------------------------------------------
    # GAMING
    # -----------------------------------------------------------------------
    dict(category="gaming", subcategory="controller",
         titles=["Xbox Wireless Controller","DualSense PS5 Controller","Nintendo Switch Pro Controller",
                 "8BitDo Ultimate Controller","Razer Wolverine V2 Chroma"],
         desc="Wireless gaming controller with haptic feedback, adaptive triggers, and 20+ hour battery.",
         tags=["controller","gaming","wireless","xbox","playstation"],
         price_range=(49,129), eta_range=(30,60), dietary=[],
         provides_template={}, requires={}, attrs={"wireless":True}),
    dict(category="gaming", subcategory="gaming_headset",
         titles=["SteelSeries Arctis 7+","Astro A50 Wireless","HyperX Cloud II Wireless",
                 "Razer BlackShark V2 Pro","Turtle Beach Stealth 700 Gen 2"],
         desc="Immersive wireless gaming headset with 3D spatial audio and 24-hour battery life.",
         tags=["gaming-headset","audio","gaming","wireless","surround-sound"],
         price_range=(59,329), eta_range=(30,120), dietary=[],
         provides_template={}, requires={}, attrs={"surround":"7.1"}),
    dict(category="gaming", subcategory="gaming_mouse",
         titles=["Logitech G Pro X Superlight","Razer DeathAdder V3","SteelSeries Rival 650",
                 "Glorious Model O Wireless","Zowie EC2-C"],
         desc="Ultra-lightweight wireless gaming mouse with high-precision optical sensor.",
         tags=["gaming-mouse","peripheral","gaming","wireless","rgb"],
         price_range=(39,159), eta_range=(30,60), dietary=[],
         provides_template={}, requires={}, attrs={"dpi":25600}),
    dict(category="gaming", subcategory="gaming_keyboard",
         titles=["Corsair K100 RGB","Razer BlackWidow V3","SteelSeries Apex Pro TKL",
                 "HyperX Alloy Origins Core","Keychron Q1 Pro"],
         desc="Mechanical gaming keyboard with per-key RGB lighting and programmable macros.",
         tags=["gaming-keyboard","mechanical","rgb","gaming","keyboard"],
         price_range=(49,229), eta_range=(30,60), dietary=[],
         provides_template={}, requires={}, attrs={"switch_type":"mechanical"}),
    # -----------------------------------------------------------------------
    # STUDY
    # -----------------------------------------------------------------------
    dict(category="study", subcategory="notebook",
         titles=["Leuchtturm1917 A5 Hardcover","Moleskine Classic Ruled Large","Rhodia Webnotebook A5",
                 "Paperblanks Flexi Journal","Clairefontaine Clothbound Notebook"],
         desc="Premium hardcover ruled notebook with numbered pages, archive pocket, and bookmark ribbon.",
         tags=["notebook","study","writing","journal","stationery"],
         price_range=(8,29), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"pages":249}),
    dict(category="study", subcategory="pen",
         titles=["Pilot G2 Gel Pen (5-pack)","Uni-ball Signo 307","Staedtler Triplus Fineliners",
                 "Zebra Sarasa Clip 0.4","Pentel EnerGel-X"],
         desc="Smooth-writing gel pen with quick-dry ink and ergonomic non-slip grip.",
         tags=["pen","study","writing","stationery","gel"],
         price_range=(3,19), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"tip_mm":0.5}),
    dict(category="study", subcategory="highlighter",
         titles=["Zebra Mildliner Double-Sided","Staedtler Triplus Textsurfer","Mildliner Cool & Refined Set",
                 "Crayola Take Note Highlighters","Pilot FriXion Light Erasable"],
         desc="Pastel double-sided highlighter with a soft chisel tip and fine bullet tip for precise marking.",
         tags=["highlighter","study","stationery","pastel","notes"],
         price_range=(4,16), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"tip":"double-sided"}),
    dict(category="study", subcategory="flashcard",
         titles=["Anki Flashcard Index Cards 200pk","Cue Cards 5x3 Ruled 100pk","Oxford Index Card Spiral",
                 "Silvine Revision Cards A6","Exacompta Index Cards A6"],
         desc="Ruled index cards for active recall revision and spaced repetition study techniques.",
         tags=["flashcard","study","revision","notes","memory"],
         price_range=(2,9), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"count":200}),
    # -----------------------------------------------------------------------
    # OUTDOOR
    # -----------------------------------------------------------------------
    dict(category="outdoor", subcategory="backpack",
         titles=["Osprey Talon 22L Day Pack","Deuter Speed Lite 21","Gregory Zulu 30",
                 "Patagonia Black Hole Pack 25L","Salomon Trailblazer 20"],
         desc="Lightweight trail backpack with hydration sleeve, ventilated back panel, and hip belt.",
         tags=["backpack","outdoor","hiking","trail","daypack"],
         price_range=(59,199), eta_range=(30,1440), dietary=[],
         provides_template={}, requires={}, attrs={"capacity_l":22}),
    dict(category="outdoor", subcategory="water_filter",
         titles=["Lifestraw Personal Water Filter","Sawyer Squeeze Filter","Katadyn Befree 1L",
                 "MSR TrailShot Micro Filter","Grayl GeoPress 24oz"],
         desc="Ultralight personal water filter removes 99.9999% of bacteria and parasites.",
         tags=["water-filter","outdoor","hiking","survival","camping"],
         price_range=(19,99), eta_range=(30,60), dietary=[],
         provides_template={}, requires={}, attrs={"filter_micron":0.2}),
    dict(category="outdoor", subcategory="trekking_poles",
         titles=["Black Diamond Trail Cork Trekking Poles","Leki Cressida FX Carbon",
                 "Komperdell Contour Carbon","REI Co-op Traverse Carbon","Gossamer Gear LT5"],
         desc="Lightweight carbon-fibre trekking poles with cork grip and anti-shock system.",
         tags=["trekking-poles","outdoor","hiking","carbon","trail"],
         price_range=(49,199), eta_range=(30,1440), dietary=[],
         provides_template={}, requires={}, attrs={"material":"carbon"}),
    dict(category="outdoor", subcategory="headlamp",
         titles=["Black Diamond Spot 400","Petzl Actik Core 450lm","Ledlenser MH10",
                 "BioLite HeadLamp 750","Fenix HM65R"],
         desc="Rechargeable 450-lumen headlamp with red night vision mode and IPX4 waterproofing.",
         tags=["headlamp","outdoor","camping","hiking","rechargeable"],
         price_range=(29,99), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"lumens":450}),
    # -----------------------------------------------------------------------
    # KITCHEN
    # -----------------------------------------------------------------------
    dict(category="kitchen", subcategory="knife",
         titles=["Victorinox Fibrox Pro Chef's Knife 8in","Global G-2 Chef Knife 20cm",
                 "Wusthof Classic 8-Inch Chef Knife","Kai Shun Classic 20cm","Miyabi Birchwood SG2 20cm"],
         desc="Professional chef's knife with high-carbon stainless steel blade and ergonomic handle.",
         tags=["knife","kitchen","cooking","chef","steel"],
         price_range=(29,299), eta_range=(30,60), dietary=[],
         provides_template={}, requires={}, attrs={"blade_cm":20}),
    dict(category="kitchen", subcategory="cutting_board",
         titles=["Joseph Joseph Folio Chopping Board Set","OXO Good Grips Cutting Board",
                 "Boos Block Maple Board","Bamboozle Non-Slip Bamboo Board","KitchenAid Classic Cutting Board"],
         desc="End-grain bamboo cutting board with non-slip feet and juice groove around the perimeter.",
         tags=["cutting-board","kitchen","cooking","bamboo","prep"],
         price_range=(12,89), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"material":"bamboo"}),
    dict(category="kitchen", subcategory="blender",
         titles=["Vitamix E310 Explorian","Nutribullet Pro 900","Ninja BL770 Mega System",
                 "KitchenAid K400 Variable Speed","Breville Super Q"],
         desc="High-powered blender with 900W motor for smoothies, soups, and nut butter.",
         tags=["blender","kitchen","smoothie","appliance","vitamix"],
         price_range=(49,599), eta_range=(30,120), dietary=[],
         provides_template={}, requires={}, attrs={"watts":900}),
    dict(category="kitchen", subcategory="scales",
         titles=["Salter Digital Kitchen Scales 5kg","OXO Stainless Steel Food Scale",
                 "Etekcity Luminary Kitchen Scale","Escali Primo Digital","RENPHO Rechargeable Food Scale"],
         desc="Accurate digital kitchen scales with 1g precision and tare function up to 5kg.",
         tags=["scales","kitchen","baking","cooking","precision"],
         price_range=(9,39), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"max_kg":5}),
    # -----------------------------------------------------------------------
    # PERSONAL CARE
    # -----------------------------------------------------------------------
    dict(category="personal_care", subcategory="electric_toothbrush",
         titles=["Oral-B Pro 3 3000","Philips Sonicare ProtectiveClean 5100",
                 "Colgate hum Smart Toothbrush","Burst Sonic Electric","Quip Electric Toothbrush"],
         desc="Oscillating electric toothbrush with pressure sensor and 2-minute smart timer.",
         tags=["toothbrush","personal-care","oral-hygiene","electric","dental"],
         price_range=(29,149), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"type":"oscillating"}),
    dict(category="personal_care", subcategory="face_wash",
         titles=["CeraVe Hydrating Cleanser 236ml","Neutrogena Ultra Gentle Hydrating",
                 "La Roche-Posay Toleriane Foaming","The Ordinary Squalane Cleanser","Cetaphil Gentle Skin Cleanser"],
         desc="Gentle pH-balanced face wash with ceramides to cleanse without stripping the skin barrier.",
         tags=["face-wash","skincare","personal-care","gentle","ceramides"],
         price_range=(7,25), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"volume_ml":236}),
    dict(category="personal_care", subcategory="moisturiser",
         titles=["CeraVe Moisturising Cream 454g","Neutrogena Hydro Boost Gel",
                 "Simple Kind to Skin Rich Moisturiser","The Ordinary Natural Moisturising Factors",
                 "Aveeno Daily Moisturising Lotion"],
         desc="Non-comedogenic daily moisturiser with hyaluronic acid and niacinamide for all skin types.",
         tags=["moisturiser","skincare","personal-care","hydration","spf"],
         price_range=(6,29), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"spf":None}),
    dict(category="personal_care", subcategory="deodorant",
         titles=["Native Natural Deodorant Coconut & Vanilla","Schmidt's Natural Deodorant",
                 "Dove 0% Aluminium Deodorant","Nuud Smart Natural Deodorant","Wild Refillable Deodorant"],
         desc="Aluminium-free natural deodorant with baking soda and coconut oil for 24-hour freshness.",
         tags=["deodorant","personal-care","natural","aluminium-free","daily"],
         price_range=(4,19), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"aluminium_free":True}),
    # -----------------------------------------------------------------------
    # PRODUCTIVITY
    # -----------------------------------------------------------------------
    dict(category="productivity", subcategory="planner",
         titles=["Panda Planner Pro","Full Focus Planner","Clever Fox Weekly Planner",
                 "Passion Planner Daily","Erin Condren LifePlanner"],
         desc="Undated weekly planner with goal-setting framework, habit tracker, and gratitude section.",
         tags=["planner","productivity","goals","organisation","daily"],
         price_range=(19,49), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"format":"weekly"}),
    dict(category="productivity", subcategory="timer",
         titles=["Time Timer PLUS 60 Minute","Cube Timer 4-side","QIUQIU Visual Timer",
                 "Ostrich Pomodoro Timer","TFA Dostmann Digital Timer"],
         desc="Visual countdown timer with colour-shrinking display ideal for Pomodoro and deep work sessions.",
         tags=["timer","productivity","pomodoro","focus","work"],
         price_range=(9,49), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"max_minutes":60}),
    dict(category="productivity", subcategory="cable_management",
         titles=["Bluelounge CableBox","JOTO Cable Management Sleeve","J Channel Cable Raceway",
                 "Alex Daisy Magnetic Cable Clips","Cable Winder Organiser 10-pack"],
         desc="Flexible neoprene cable management sleeve to bundle and route cables cleanly.",
         tags=["cable-management","productivity","desk","organisation","wfh"],
         price_range=(6,39), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"material":"neoprene"}),
    # -----------------------------------------------------------------------
    # ACCESSORIES
    # -----------------------------------------------------------------------
    dict(category="accessories", subcategory="wallet",
         titles=["Bellroy Slim Sleeve Wallet","Ridge Wallet Titanium","Secrid Slimwallet",
                 "Vaultskin Notting Hill RFID","Herschel Charlie Card Holder"],
         desc="Slim RFID-blocking wallet with quick-access card slot and durable aluminium construction.",
         tags=["wallet","accessories","rfid","slim","card-holder"],
         price_range=(19,149), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"rfid_blocking":True}),
    dict(category="accessories", subcategory="watch",
         titles=["Casio F-91W Classic","Garmin Instinct 2","Fossil Gen 6 Smartwatch",
                 "Seiko 5 Automatic","Withings ScanWatch 2"],
         desc="Lightweight everyday watch with scratch-resistant mineral glass and 10-year battery.",
         tags=["watch","accessories","everyday","lightweight","water-resistant"],
         price_range=(14,499), eta_range=(30,1440), dietary=[],
         provides_template={}, requires={}, attrs={"water_resistance_atm":10}),
    dict(category="accessories", subcategory="bag_organiser",
         titles=["Shacke Pak 4-Set Packing Cubes","Gonex Compression Packing Cubes","BAGAIL 6-Set Packing Cubes",
                 "Monos Compressible Packing Cube","Osprey UltraLight Packing Cube Set"],
         desc="Lightweight packing cube set for efficient luggage organisation on any trip.",
         tags=["packing-cubes","accessories","travel","organisation","luggage"],
         price_range=(12,49), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"count":4}),
    dict(category="accessories", subcategory="keychain",
         titles=["Tile Mate Bluetooth Tracker","Orbitkey Key Organiser","KeySmart Compact Key Holder",
                 "Nomad Leather Key Fob","Airtag Leather Loop"],
         desc="Compact Bluetooth tracker keychain to locate lost keys via smartphone with 120m range.",
         tags=["keychain","accessories","tracker","bluetooth","everyday"],
         price_range=(9,49), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"bluetooth":True}),
    # -----------------------------------------------------------------------
    # FITNESS (extra subcategories beyond the seed)
    # -----------------------------------------------------------------------
    dict(category="fitness", subcategory="yoga_mat",
         titles=["Lululemon The Reversible Mat 5mm","Manduka PRO Yoga Mat 6mm",
                 "Gaiam Essentials Thick Yoga Mat","Jade Yoga Harmony Mat","B Yoga Standard Mat"],
         desc="Non-slip natural rubber yoga mat with alignment lines and antimicrobial treatment.",
         tags=["yoga","mat","fitness","meditation","non-slip"],
         price_range=(19,119), eta_range=(30,120), dietary=[],
         provides_template={}, requires={}, attrs={"thickness_mm":5}),
    dict(category="fitness", subcategory="resistance_band",
         titles=["Fit Simplify Resistance Bands 5-Set","TheraBand Professional Loop Band",
                 "WODfitters Pull Up Assistance Band","Undersun Fitness Resistance Band Set",
                 "SKLZ Pro Knot-Free Resistance Tubing"],
         desc="Set of 5 latex-free resistance bands from light to extra-heavy for strength training.",
         tags=["resistance-band","fitness","strength","home-gym","loop"],
         price_range=(9,49), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"count":5}),
    dict(category="fitness", subcategory="jump_rope",
         titles=["WOD Nation Speed Jump Rope","Buddy Lee Aero Speed Jump Rope",
                 "Crossrope GET LEAN Jump Rope Set","Rogue SR-1S Speed Rope","EliteSRS Boxer"],
         desc="Ball-bearing speed jump rope with adjustable cable length for cardio and CrossFit training.",
         tags=["jump-rope","cardio","fitness","crossfit","speed"],
         price_range=(12,69), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"adjustable":True}),
    # -----------------------------------------------------------------------
    # GROCERY (extra subcategories)
    # -----------------------------------------------------------------------
    dict(category="grocery", subcategory="protein_powder",
         titles=["Optimum Nutrition Gold Standard Whey 908g","Myprotein Impact Whey 1kg",
                 "Vegan Protein Blend by Form 500g","SiS REGO Rapid Recovery","PhD Smart Bar Protein Powder"],
         desc="Whey protein powder with 24g protein per serving, low sugar, and natural flavours.",
         tags=["protein","supplement","fitness","shake","nutrition"],
         price_range=(14,49), eta_range=(15,30), dietary=["vegetarian"],
         provides_template={}, requires={}, attrs={"protein_g_per_serving":24}),
    dict(category="grocery", subcategory="nut_butter",
         titles=["Pip & Nut Smooth Almond Butter 225g","Meridian Peanut Butter Smooth 1kg",
                 "Whole Earth Smooth Peanut Butter 340g","Manilife Deep Roast Peanut Butter",
                 "Sun Pat Crunchy Peanut Butter 400g"],
         desc="100% natural nut butter with no added sugar, palm oil, or preservatives.",
         tags=["nut-butter","grocery","vegan","protein","spread"],
         price_range=(2,12), eta_range=(15,30), dietary=["vegetarian","vegan"],
         provides_template={}, requires={}, attrs={"weight_g":340}),
    dict(category="grocery", subcategory="tinned_fish",
         titles=["John West Sardines in Tomato Sauce 120g","Princes Tuna Chunks in Brine 200g",
                 "Ortiz Anchovy Fillets in Olive Oil","Season Salmon in Water 213g","MOWI Classic Mackerel Fillet"],
         desc="MSC-certified sustainably caught fish, rich in omega-3 fatty acids and protein.",
         tags=["fish","canned","omega-3","protein","lunch"],
         price_range=(1,7), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"weight_g":120}),
    # -----------------------------------------------------------------------
    # TRAVEL (extra)
    # -----------------------------------------------------------------------
    dict(category="travel", subcategory="luggage_tag",
         titles=["TRTL Luggage Tag","Samsonite Leather Luggage Tag","Horizn Studios Smart Luggage Tag",
                 "Personalized Luggage Tag with QR","Cable Luggage Tags 10-pack"],
         desc="Durable PU leather luggage tag with privacy flap and RFID-safe card slot.",
         tags=["luggage-tag","travel","label","rfid","accessories"],
         price_range=(4,29), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"rfid_safe":True}),
    dict(category="travel", subcategory="money_belt",
         titles=["Lewis N. Clark Comfort Money Belt","Eagle Creek Silk Undercover Hidden Belt",
                 "RFID-Safe Stash Slim Money Belt","Pacsafe Coversafe X100","Zero Grid Money Belt"],
         desc="Slim RFID-blocking hidden travel money belt worn under clothing for passport security.",
         tags=["money-belt","travel","security","rfid","passport"],
         price_range=(9,39), eta_range=(15,30), dietary=[],
         provides_template={}, requires={}, attrs={"rfid_blocking":True}),
]

# ---------------------------------------------------------------------------
# Availability weights
# ---------------------------------------------------------------------------
_AVAIL_WEIGHTS = [("in_stock", 0.80), ("limited", 0.12), ("out_of_stock", 0.08)]


def _pick_availability(rng: random.Random) -> str:
    choices, weights = zip(*_AVAIL_WEIGHTS)
    return rng.choices(choices, weights=weights, k=1)[0]


# ---------------------------------------------------------------------------
# Synthetic row builder
# ---------------------------------------------------------------------------

def _make_rows(spec: dict, count_per_title: int, rng: random.Random) -> list[dict]:
    rows = []
    for i, title in enumerate(spec["titles"]):
        price_lo, price_hi = spec["price_range"]
        eta_lo, eta_hi = spec["eta_range"]

        price = round(rng.uniform(price_lo, price_hi), 2)
        rating = round(rng.uniform(3.5, 5.0), 1)
        review_count = rng.randint(50, 15000)
        delivery_eta_min = rng.randint(eta_lo, eta_hi)
        availability = _pick_availability(rng)
        if availability == "out_of_stock":
            delivery_eta_min = 0

        sku_suffix = title.lower()
        for ch in " /().,'\"":
            sku_suffix = sku_suffix.replace(ch, "_")
        sku_suffix = "".join(c for c in sku_suffix if c.isalnum() or c == "_")[:40]
        sku = f"sku_{spec['category']}_{spec['subcategory']}_{i+1:02d}_{sku_suffix}"[:80]

        description = (
            f"{title}. {spec['desc']} "
            f"Category: {spec['category']}. Subcategory: {spec['subcategory']}. "
            f"Tags: {', '.join(spec['tags'])}."
        )

        compatibility_metadata: dict = {}
        if spec.get("provides_template"):
            compatibility_metadata["provides"] = spec["provides_template"].copy()
        if spec.get("requires"):
            compatibility_metadata["requires"] = spec["requires"].copy()

        row = {
            "id": sku,
            "title": title,
            "category": spec["category"],
            "subcategory": spec["subcategory"],
            "price": price,
            "rating": rating,
            "review_count": review_count,
            "availability": availability,
            "delivery_eta_min": delivery_eta_min,
            "attributes": spec.get("attrs", {}),
            "dietary_flags": spec.get("dietary", []),
            "provides": spec.get("provides_template", {}),
            "requires": spec.get("requires", {}),
            "tags": spec["tags"][:],
            "sponsored": rng.random() < 0.05,
            "image_url": None,
            "description": description,
            "compatibility_metadata": compatibility_metadata,
            "image_url_placeholder": f"https://placeholder.invalid/{spec['category']}/{spec['subcategory']}/{i+1}.jpg",
        }
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def generate(count: int, seed: int, out_path: Path) -> None:
    rng = random.Random(seed)

    # Load existing catalog (preserves all demo SKUs verbatim)
    existing_rows: list[dict] = []
    existing_ids: set[str] = set()
    if out_path.exists():
        existing_rows = json.loads(out_path.read_text(encoding="utf-8"))
        existing_ids = {r["id"] for r in existing_rows}
        print(f"  Loaded {len(existing_rows)} existing rows from {out_path}")
    else:
        print(f"  No existing catalog found at {out_path}; starting fresh.")

    # Generate synthetic rows
    synthetic: list[dict] = []
    for spec in _SPECS:
        rows = _make_rows(spec, count_per_title=1, rng=rng)
        for row in rows:
            if row["id"] not in existing_ids:
                synthetic.append(row)

    # If we need more rows to hit the count target, cycle through specs again
    passes = 0
    while len(synthetic) < count - len(existing_rows) and passes < 10:
        passes += 1
        for spec in _SPECS:
            if len(synthetic) >= count - len(existing_rows):
                break
            extra_idx = len(synthetic) + passes * 1000
            rows = _make_rows(spec, count_per_title=1, rng=rng)
            for row in rows:
                # Deduplicate id by appending pass number
                new_row = dict(row)
                new_row["id"] = row["id"] + f"_v{passes}"
                if new_row["id"] not in existing_ids and new_row["id"] not in {r["id"] for r in synthetic}:
                    synthetic.append(new_row)
                    if len(synthetic) >= count - len(existing_rows):
                        break

    # Merge: existing rows first (demo SKUs preserved), then synthetic
    merged = list(existing_rows)  # existing rows WIN
    merged_ids = set(existing_ids)
    for row in synthetic:
        if row["id"] not in merged_ids:
            merged.append(row)
            merged_ids.add(row["id"])

    out_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  Catalog written to {out_path}")
    print(f"  Total rows : {len(merged)}")
    print(f"    Existing : {len(existing_rows)} (unchanged)")
    print(f"    Synthetic: {len(merged) - len(existing_rows)}")

    # Category summary
    from collections import Counter
    cats = Counter(r["category"] for r in merged)
    print("\n  Category breakdown:")
    for cat, n in sorted(cats.items()):
        print(f"    {cat:<20} {n:>4}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic product catalog")
    parser.add_argument("--count", type=int, default=600,
                        help="Target total synthetic rows (default: 600)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed for reproducibility (default: 42)")
    parser.add_argument("--out", type=Path, default=_CATALOG_PATH,
                        help=f"Output path (default: {_CATALOG_PATH})")
    args = parser.parse_args()

    print(f"\n  Generating catalog (count={args.count}, seed={args.seed})")
    generate(count=args.count, seed=args.seed, out_path=args.out)
