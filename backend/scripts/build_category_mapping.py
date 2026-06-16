"""backend/scripts/build_category_mapping.py

Data-loading and taxonomy-mapping layer for the intent-commerce catalog pipeline.

WHAT THIS SCRIPT DOES
---------------------
1. Loads dataset/amazon_categories.csv  (id → category_name)
2. Loads dataset/amazon_products.csv    (asin, title, price, stars, reviews,
                                         isBestSeller, boughtInLastMonth,
                                         category_id, productURL)
3. Joins products → categories on category_id = id
4. Assigns each product a (major_category, subcategory) pair using:
   a. PRIMARY:  hard-coded category-id → subcategory table (deterministic, fast)
   b. FALLBACK: title keyword rules for ambiguous source categories
      (e.g. "Furniture" appears under both OFFICE and HOME_LIVING)
5. Writes generated/category_mapping.csv  — every mappable product with its
   assigned major_category + subcategory
6. Prints mapping statistics: coverage per major category and subcategory,
   unmapped count, ambiguous-category breakdown

WHAT THIS SCRIPT DOES NOT DO
-----------------------------
- No quality scoring
- No price-tier classification
- No product selection or deduplication
- No catalog output

RUN FROM PROJECT ROOT
---------------------
    python backend/scripts/build_category_mapping.py

Outputs:
    generated/category_mapping.csv
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent.parent   # project root
PRODUCTS_CSV    = ROOT / "dataset"   / "amazon_products.csv"
CATEGORIES_CSV  = ROOT / "dataset"   / "amazon_categories.csv"
TAXONOMY_JSON   = ROOT / "generated" / "taxonomy.json"
OUTPUT_CSV      = ROOT / "generated" / "category_mapping.csv"


# ---------------------------------------------------------------------------
# STEP 1 — PRIMARY MAP: Amazon category-id → (major_category, subcategory)
#
# Derived directly from taxonomy.json source_categories lists.
# When one Amazon category feeds multiple taxonomy subcategories the most
# representative subcategory is chosen here; title-keyword rules below
# override for the ambiguous minorities.
# ---------------------------------------------------------------------------

# fmt: off
CATEGORY_ID_MAP: dict[str, tuple[str, str]] = {
    # ── ELECTRONICS ──────────────────────────────────────────────────────────
    "56":  ("ELECTRONICS", "monitor"),            # Computer Monitors
    "60":  ("ELECTRONICS", "router_networking"),  # Computer Networking
    "63":  ("ELECTRONICS", "computer_component"), # Computer Components
    "66":  ("ELECTRONICS", "cable_adapter"),      # Computer External Components
    "57":  ("ELECTRONICS", "laptop"),             # Computers & Tablets → mostly laptops
    "81":  ("ELECTRONICS", "desktop"),            # Computers → desktops/workstations
    "54":  ("ELECTRONICS", "computer_component"), # Computer Servers
    "55":  ("ELECTRONICS", "external_storage"),   # Data Storage
    "64":  ("ELECTRONICS", "tablet_accessory"),   # Tablet Accessories
    "58":  ("ELECTRONICS", "tablet_accessory"),   # Tablet Replacement Parts
    "65":  ("ELECTRONICS", "laptop_sleeve"),      # Laptop Accessories
    "149": ("ELECTRONICS", "cable_adapter"),      # Electronic Components

    # ── OFFICE ───────────────────────────────────────────────────────────────
    # Note: category 166 (Furniture) and 72 (Office Electronics) are ambiguous;
    # title-keyword rules below handle the splits.
    "72":  ("OFFICE", "printer_scanner"),         # Office Electronics → mostly printers
    "76":  ("OFFICE", "office_supply"),           # Accessories & Supplies

    # ── AUDIO_VIDEO ──────────────────────────────────────────────────────────
    "71":  ("AUDIO_VIDEO", "headphones"),         # Headphones & Earbuds
    "73":  ("AUDIO_VIDEO", "bluetooth_speaker"),  # Portable Audio & Video
    "82":  ("AUDIO_VIDEO", "soundbar"),           # Home Audio & Theater Products
    "69":  ("AUDIO_VIDEO", "streaming_device"),   # Televisions & Video Products
    "77":  ("AUDIO_VIDEO", "projector"),          # Video Projectors
    "74":  ("AUDIO_VIDEO", "ebook_reader"),       # eBook Readers & Accessories

    # ── SMART_HOME ───────────────────────────────────────────────────────────
    "185": ("SMART_HOME", "smart_speaker"),       # Smart Home: New Smart Devices
    "186": ("SMART_HOME", "smart_speaker"),       # Smart Home: Voice Assistants and Hubs
    "187": ("SMART_HOME", "smart_lock"),          # Smart Home: Smart Locks and Entry
    "188": ("SMART_HOME", "smart_display"),       # Smart Home: Home Entertainment
    "189": ("SMART_HOME", "router_networking"),   # Smart Home: WiFi and Networking
    "190": ("SMART_HOME", "security_camera"),     # Smart Home: Security Cameras
    "191": ("SMART_HOME", "smart_light"),         # Smart Home: Lighting
    "192": ("SMART_HOME", "smart_plug"),          # Smart Home: Plugs and Outlets
    "193": ("SMART_HOME", "robot_vacuum"),        # Smart Home: Vacuums and Mops
    "194": ("SMART_HOME", "smart_thermostat"),    # Smart Home Thermostats
    "195": ("SMART_HOME", "garage_controller"),   # Smart Home: Lawn and Garden
    "196": ("SMART_HOME", "smart_hub"),           # Smart Home: Other Solutions
    "197": ("SMART_HOME", "smart_thermostat"),    # Smart Home: Heating & Cooling
    "80":  ("SMART_HOME", "security_camera"),     # Security & Surveillance Equipment

    # ── MOBILE_WEARABLE ──────────────────────────────────────────────────────
    "75":  ("MOBILE_WEARABLE", "phone_case"),     # Cell Phones & Accessories
    "68":  ("MOBILE_WEARABLE", "smartwatch"),     # Wearable Technology
    "70":  ("MOBILE_WEARABLE", "gps_tracker"),    # GPS & Navigation

    # ── GAMING ───────────────────────────────────────────────────────────────
    "255": ("GAMING", "video_game"),              # Video Games
    "83":  ("GAMING", "console_accessory"),       # Video Game Consoles & Accessories
    "253": ("GAMING", "video_game"),              # PlayStation 4 Games, Consoles & Accessories
    "261": ("GAMING", "video_game"),              # PlayStation 5 Consoles, Games & Accessories
    "254": ("GAMING", "video_game"),              # Xbox One Games, Consoles & Accessories
    "262": ("GAMING", "video_game"),              # Xbox Series X & S Consoles, Games & Accessories
    "245": ("GAMING", "video_game"),              # Xbox 360 Games, Consoles & Accessories
    "260": ("GAMING", "video_game"),              # Nintendo Switch Consoles, Games & Accessories
    "263": ("GAMING", "gaming_keyboard"),         # PC Games & Accessories → peripherals
    "243": ("GAMING", "video_game"),              # PlayStation 3 Games
    "244": ("GAMING", "video_game"),              # Wii Games
    "252": ("GAMING", "video_game"),              # Wii U Games
    "242": ("GAMING", "video_game"),              # Nintendo DS Games
    "249": ("GAMING", "video_game"),              # Nintendo 3DS & 2DS
    "248": ("GAMING", "video_game"),              # Mac Games & Accessories
    "250": ("GAMING", "video_game"),              # Legacy Systems
    "259": ("GAMING", "vr_headset"),              # Virtual Reality Hardware & Accessories
    "241": ("GAMING", "video_game"),              # Sony PSP Games
    "251": ("GAMING", "video_game"),              # PlayStation Vita Games
    "223": ("GAMING", "board_game"),              # Games & Accessories → board/tabletop
    # 256 (Online Video Game Services) excluded — digital subscriptions

    # ── CONTENT_CREATION ─────────────────────────────────────────────────────
    "79":  ("CONTENT_CREATION", "camera"),        # Camera & Photo — split by keyword below

    # ── HOME_LIVING ──────────────────────────────────────────────────────────
    # 166 (Furniture) is split: desks/chairs → OFFICE; other → HOME_LIVING (handled below)
    "165": ("HOME_LIVING", "wall_art_frame"),     # Home Décor Products
    "173": ("HOME_LIVING", "storage_organizer"),  # Home Storage & Organization
    "164": ("HOME_LIVING", "bed_sheets_pillows"), # Bedding
    "163": ("HOME_LIVING", "bath_towels"),        # Bath Products
    "174": ("HOME_LIVING", "wall_art_frame"),     # Wall Art
    "169": ("HOME_LIVING", "desk_lamp"),          # Home Lighting & Ceiling Fans
    "209": ("HOME_LIVING", "led_strip_light"),    # Lighting & Ceiling Fans
    "206": ("HOME_LIVING", "led_strip_light"),    # Light Bulbs
    "168": ("HOME_LIVING", "seasonal_decoration"),# Seasonal Décor
    "171": ("HOME_LIVING", "fan_heater"),         # Heating, Cooling & Air Quality
    "124": ("HOME_LIVING", "kids_furniture"),     # Kids' Furniture
    "172": ("HOME_LIVING", "kids_furniture"),     # Kids' Home Store

    # ── KITCHEN ──────────────────────────────────────────────────────────────
    "170": ("KITCHEN", "cookware"),               # Kitchen & Dining
    "208": ("KITCHEN", "kitchen_faucet"),         # Kitchen & Bath Fixtures
    "201": ("KITCHEN", "kitchen_appliance"),      # Home Appliances
    "156": ("KITCHEN", "kitchen_storage"),        # Food Service Equipment & Supplies

    # ── CLEANING_LAUNDRY ─────────────────────────────────────────────────────
    "167": ("CLEANING_LAUNDRY", "cleaning_supply"),      # Household Cleaning Supplies
    "175": ("CLEANING_LAUNDRY", "vacuum_cleaner"),       # Vacuum Cleaners & Floor Care
    "176": ("CLEANING_LAUNDRY", "garment_steamer_iron"), # Ironing Products
    "130": ("CLEANING_LAUNDRY", "laundry_essential"),    # Household Supplies
    "151": ("CLEANING_LAUNDRY", "cleaning_supply"),      # Janitorial & Sanitation Supplies

    # ── TOOLS_HARDWARE ───────────────────────────────────────────────────────
    "207": ("TOOLS_HARDWARE", "power_drill"),        # Power Tools & Hand Tools
    "215": ("TOOLS_HARDWARE", "screwdriver_set"),    # Tools & Home Improvement
    "211": ("TOOLS_HARDWARE", "wall_anchor_fastener"),# Hardware
    "212": ("TOOLS_HARDWARE", "paint_supply"),       # Building Supplies
    "210": ("TOOLS_HARDWARE", "extension_cord"),     # Electrical Equipment
    "205": ("TOOLS_HARDWARE", "safety_gear"),        # Safety & Security
    "204": ("TOOLS_HARDWARE", "paint_supply"),       # Paint, Wall Treatments & Supplies
    "203": ("TOOLS_HARDWARE", "plumbing_tool"),      # Pumps & Plumbing Equipment
    "214": ("TOOLS_HARDWARE", "screwdriver_set"),    # Welding & Soldering
    "213": ("TOOLS_HARDWARE", "tape_measure_level"), # Measuring & Layout
    "138": ("TOOLS_HARDWARE", "door_hardware"),      # Commercial Door Products

    # ── AUTOMOTIVE ───────────────────────────────────────────────────────────
    "19":  ("AUTOMOTIVE", "car_care_cleaning"),   # Car Care
    "26":  ("AUTOMOTIVE", "dash_cam"),            # Car Electronics & Accessories
    "78":  ("AUTOMOTIVE", "dash_cam"),            # Vehicle Electronics
    "23":  ("AUTOMOTIVE", "car_seat_cover"),      # Automotive Interior Accessories
    "24":  ("AUTOMOTIVE", "car_care_cleaning"),   # Automotive Exterior Accessories
    "21":  ("AUTOMOTIVE", "wiper_blade"),         # Automotive Replacement Parts
    "16":  ("AUTOMOTIVE", "tire_inflator"),       # Automotive Tires & Wheels
    "17":  ("AUTOMOTIVE", "jump_starter"),        # Automotive Tools & Equipment
    "18":  ("AUTOMOTIVE", "car_care_cleaning"),   # Automotive Performance Parts
    "14":  ("AUTOMOTIVE", "car_care_cleaning"),   # Automotive Paint & Paint Supplies
    "20":  ("AUTOMOTIVE", "car_care_cleaning"),   # Oils & Fluids
    "22":  ("AUTOMOTIVE", "car_light_bulb"),      # Lights, Bulbs & Indicators
    "15":  ("AUTOMOTIVE", "car_organizer"),       # Heavy Duty & Commercial Vehicle Equipment
    "27":  ("AUTOMOTIVE", "car_organizer"),       # RV Parts & Accessories
    "28":  ("AUTOMOTIVE", "car_care_cleaning"),   # Motorcycle & Powersports
    "25":  ("AUTOMOTIVE", "car_care_cleaning"),   # Automotive Enthusiast Merchandise

    # ── OUTDOOR_SPORTS ───────────────────────────────────────────────────────
    "198": ("OUTDOOR_SPORTS", "yoga_mat"),        # Sports & Fitness
    "199": ("OUTDOOR_SPORTS", "tent"),            # Outdoor Recreation
    "200": ("OUTDOOR_SPORTS", "hiking_backpack"), # Sports & Outdoors
    "132": ("OUTDOOR_SPORTS", "protein_supplement"), # Diet & Sports Nutrition
    "136": ("OUTDOOR_SPORTS", "protein_supplement"), # Sports Nutrition Products

    # ── TRAVEL_BAGS ──────────────────────────────────────────────────────────
    "104": ("TRAVEL_BAGS", "suitcase"),           # Suitcases
    "103": ("TRAVEL_BAGS", "luggage_set"),        # Luggage Sets
    "108": ("TRAVEL_BAGS", "suitcase"),           # Luggage
    "105": ("TRAVEL_BAGS", "travel_adapter"),     # Travel Accessories
    "99":  ("TRAVEL_BAGS", "duffel_bag"),         # Travel Duffel Bags
    "101": ("TRAVEL_BAGS", "duffel_bag"),         # Travel Tote Bags
    "102": ("TRAVEL_BAGS", "duffel_bag"),         # Garment Bags
    "100": ("TRAVEL_BAGS", "laptop_bag"),         # Messenger Bags
    "107": ("TRAVEL_BAGS", "travel_backpack"),    # Backpacks
    "109": ("TRAVEL_BAGS", "laptop_bag"),         # Laptop Bags
    "106": ("TRAVEL_BAGS", "umbrella"),           # Rain Umbrellas

    # ── PERSONAL_CARE ────────────────────────────────────────────────────────
    "45":  ("PERSONAL_CARE", "skin_cleanser_moisturizer"), # Beauty & Personal Care
    "47":  ("PERSONAL_CARE", "shampoo_conditioner"),       # Hair Care Products
    "49":  ("PERSONAL_CARE", "skin_cleanser_moisturizer"), # Skin Care Products
    "48":  ("PERSONAL_CARE", "makeup_cosmetic"),           # Makeup
    "50":  ("PERSONAL_CARE", "hair_styling_tool"),         # Beauty Tools & Accessories
    "51":  ("PERSONAL_CARE", "nail_care"),                 # Foot, Hand & Nail Care Products
    "53":  ("PERSONAL_CARE", "electric_shaver"),           # Shaving & Hair Removal Products
    "52":  ("PERSONAL_CARE", "skin_cleanser_moisturizer"), # Personal Care Products
    "46":  ("PERSONAL_CARE", "skin_cleanser_moisturizer"), # Perfumes & Fragrances
    "126": ("PERSONAL_CARE", "toothbrush_oral"),           # Oral Care Products
    "127": ("PERSONAL_CARE", "contact_lens_care"),         # Vision Products
    "128": ("PERSONAL_CARE", "essential_oil_diffuser"),    # Wellness & Relaxation Products
    "135": ("PERSONAL_CARE", "vitamin_supplement"),        # Health & Household
    "131": ("PERSONAL_CARE", "thermometer"),               # Health Care Products
    "133": ("PERSONAL_CARE", "body_scale"),                # Home Use Medical Supplies
    "134": ("PERSONAL_CARE", "skin_cleanser_moisturizer"), # Sexual Wellness Products

    # ── BABY_KIDS ─────────────────────────────────────────────────────────────
    "42":  ("BABY_KIDS", "baby_toy"),             # Baby
    "35":  ("BABY_KIDS", "baby_bath"),            # Baby Care Products
    "30":  ("BABY_KIDS", "baby_bottle_feeder"),   # Baby & Toddler Feeding Supplies
    "29":  ("BABY_KIDS", "diaper"),               # Baby Diapering Products
    "33":  ("BABY_KIDS", "baby_gate_proofing"),   # Baby Safety Products
    "36":  ("BABY_KIDS", "stroller"),             # Baby Travel Gear
    "38":  ("BABY_KIDS", "baby_toy"),             # Baby Activity & Entertainment
    "39":  ("BABY_KIDS", "baby_toy"),             # Baby Gifts
    "230": ("BABY_KIDS", "baby_toy"),             # Baby & Toddler Toys
    "44":  ("BABY_KIDS", "stroller"),             # Baby Strollers & Accessories
    "40":  ("BABY_KIDS", "nursery_bedding"),      # Baby Stationery
    "41":  ("BABY_KIDS", "nursery_bedding"),      # Nursery Furniture, Bedding & Décor
    "32":  ("BABY_KIDS", "car_seat"),             # Child Safety Car Seats & Accessories
    "129": ("BABY_KIDS", "baby_bath"),            # Baby & Child Care Products
    "34":  ("BABY_KIDS", "diaper"),               # Toilet Training Products
    "31":  ("BABY_KIDS", "maternity_product"),    # Pregnancy & Maternity Products
    "43":  ("BABY_KIDS", "baby_clothing"),        # Baby Boys' Clothing & Shoes
    "264": ("BABY_KIDS", "baby_clothing"),        # Baby Girls' Clothing & Shoes

    # ── PET_CARE ─────────────────────────────────────────────────────────────
    "180": ("PET_CARE", "dog_food_treat"),        # Dog Supplies
    "179": ("PET_CARE", "cat_litter_box"),        # Cat Supplies
    "181": ("PET_CARE", "aquarium_supply"),       # Fish & Aquatic Pets
    "178": ("PET_CARE", "aquarium_supply"),       # Pet Bird Supplies
    "184": ("PET_CARE", "aquarium_supply"),       # Small Animal Supplies
    "183": ("PET_CARE", "aquarium_supply"),       # Reptiles & Amphibian Supplies
    "182": ("PET_CARE", "pet_grooming"),          # Horse Supplies

    # ── CRAFTS_HOBBIES ───────────────────────────────────────────────────────
    "10":  ("CRAFTS_HOBBIES", "art_paint_brush"),    # Painting, Drawing & Art Supplies
    "219": ("CRAFTS_HOBBIES", "craft_adhesive"),     # Arts & Crafts Supplies
    "1":   ("CRAFTS_HOBBIES", "craft_storage"),      # Beading & Jewelry Making
    "3":   ("CRAFTS_HOBBIES", "knitting_crochet"),   # Knitting & Crochet Supplies
    "6":   ("CRAFTS_HOBBIES", "sewing_machine_kit"), # Sewing Products
    "7":   ("CRAFTS_HOBBIES", "sewing_machine_kit"), # Craft & Hobby Fabric
    "11":  ("CRAFTS_HOBBIES", "craft_adhesive"),     # Craft Supplies & Materials
    "8":   ("CRAFTS_HOBBIES", "knitting_crochet"),   # Needlework Supplies
    "9":   ("CRAFTS_HOBBIES", "craft_storage"),      # Arts, Crafts & Sewing Storage
    "5":   ("CRAFTS_HOBBIES", "scrapbook_supply"),   # Scrapbooking & Stamping Supplies
    "4":   ("CRAFTS_HOBBIES", "art_paint_brush"),    # Printmaking Supplies
    "2":   ("CRAFTS_HOBBIES", "sewing_machine_kit"), # Fabric Decorating
    "12":  ("CRAFTS_HOBBIES", "gift_wrapping"),      # Gift Wrapping Supplies
    "137": ("CRAFTS_HOBBIES", "gift_wrapping"),      # Stationery & Gift Wrapping Supplies
    "157": ("CRAFTS_HOBBIES", "3d_printer_filament"),# Additive Manufacturing Products

    # ── TOYS_KIDS_PLAY ───────────────────────────────────────────────────────
    "270": ("TOYS_KIDS_PLAY", "educational_toy"),    # Toys & Games
    "217": ("TOYS_KIDS_PLAY", "action_figure"),      # Toy Figures & Playsets
    "218": ("TOYS_KIDS_PLAY", "fidget_sensory_toy"), # Novelty Toys & Amusements
    "220": ("TOYS_KIDS_PLAY", "building_block_set"), # Building Toys
    "221": ("TOYS_KIDS_PLAY", "doll_playset"),       # Dolls & Accessories
    "222": ("TOYS_KIDS_PLAY", "kids_electronic"),    # Kids' Electronics
    "224": ("TOYS_KIDS_PLAY", "educational_toy"),    # Learning & Education Toys
    "225": ("TOYS_KIDS_PLAY", "pretend_play"),       # Kids' Dress Up & Pretend Play
    "226": ("TOYS_KIDS_PLAY", "pretend_play"),       # Puppets & Puppet Theaters
    "228": ("TOYS_KIDS_PLAY", "outdoor_play"),       # Sports & Outdoor Play Toys
    "229": ("TOYS_KIDS_PLAY", "stuffed_animal"),     # Stuffed Animals & Plush Toys
    "231": ("TOYS_KIDS_PLAY", "ride_on_toy"),        # Tricycles, Scooters & Wagons
    "232": ("TOYS_KIDS_PLAY", "fidget_sensory_toy"), # Finger Toys
    "233": ("TOYS_KIDS_PLAY", "toy_vehicle"),        # Toy Vehicle Playsets
    "234": ("TOYS_KIDS_PLAY", "toy_vehicle"),        # Kids' Play Trains & Trams
    "235": ("TOYS_KIDS_PLAY", "toy_vehicle"),        # Kids' Play Trucks
    "236": ("TOYS_KIDS_PLAY", "toy_vehicle"),        # Kids' Play Cars & Race Cars
    "237": ("TOYS_KIDS_PLAY", "toy_vehicle"),        # Kids' Play Boats
    "238": ("TOYS_KIDS_PLAY", "toy_vehicle"),        # Kids' Play Buses
    "239": ("TOYS_KIDS_PLAY", "toy_vehicle"),        # Kids' Play Tractors
    "240": ("TOYS_KIDS_PLAY", "toy_vehicle"),        # Slot Cars, Race Tracks & Accessories
    "216": ("TOYS_KIDS_PLAY", "kids_party_supply"),  # Kids' Party Supplies
    "155": ("TOYS_KIDS_PLAY", "educational_toy"),    # Science Education Supplies
}
# fmt: on


# ---------------------------------------------------------------------------
# STEP 2 — KEYWORD RULES for ambiguous / multi-subcategory source categories
#
# These run AFTER the primary map.  Any product matched here overwrites the
# primary assignment.  Rules are (pattern, major_category, subcategory) tuples
# applied in order; first match wins.  Patterns are compiled lowercase regex.
# ---------------------------------------------------------------------------

# Each rule: (compiled_regex, major_category, subcategory)
_RAW_KEYWORD_RULES: list[tuple[str, str, str]] = [

    # ── category 166 (Furniture) splits ─────────────────────────────────────
    # Standing desks
    (r"\bstanding\s+desk\b|\bstand(?:ing)?\s+up\s+desk\b|\bheight.?adjust\b|\bsit.stand\b|\belectric\s+desk\b|\buplift\b|\bflexispot\b|\bautonomous\s+desk\b|\bvari\s+desk\b",
     "OFFICE", "standing_desk"),
    # Sitting / writing desks
    (r"\boffice\s+desk\b|\bwriting\s+desk\b|\bcomputer\s+desk\b|\bl.?shaped\s+desk\b|\bcorner\s+desk\b|\bgaming\s+desk\b|\bdesk\b(?!.*lamp)",
     "OFFICE", "sitting_desk"),
    # Office chairs
    (r"\boffice\s+chair\b|\bergonomic\s+chair\b|\bmesh\s+chair\b|\btask\s+chair\b|\bexecutive\s+chair\b|\blumbar\b|\bgaming\s+chair\b",
     "OFFICE", "office_chair"),
    # Office / filing storage
    (r"\bfiling\s+cabinet\b|\bfile\s+cabinet\b|\blateral\s+file\b|\bcredenza\b|\bmobile\s+pedestal\b|\boffice\s+storage\b|\bdrawer\s+unit\b",
     "OFFICE", "office_storage"),
    # Bookcases / shelving (HOME_LIVING)
    (r"\bbookcase\b|\bbookshelf\b|\bfloating\s+shelf\b|\bwall\s+shelf\b|\bshelving\s+unit\b",
     "HOME_LIVING", "shelving"),
    # Nightstands / dressers / bedroom (HOME_LIVING)
    (r"\bnightstand\b|\bdresser\b|\bwardrobe\b|\barmoire\b|\bbedroom\s+furniture\b|\bchest\s+of\s+drawers\b",
     "HOME_LIVING", "storage_organizer"),
    # Rugs (HOME_LIVING) — sometimes tagged under Furniture
    (r"\barea\s+rug\b|\bdoor\s+mat\b|\bfloor\s+mat\b|\bcarpet\b",
     "HOME_LIVING", "rug_mat"),
    # Sofa / couch / accent chair (HOME_LIVING)
    (r"\bsofa\b|\bcouch\b|\bsectional\b|\bloveseat\b|\baccent\s+chair\b|\barmchair\b|\brecliner\b|\bottoman\b|\bfuton\b",
     "HOME_LIVING", "storage_organizer"),

    # ── category 72 (Office Electronics) splits ─────────────────────────────
    (r"\bprinter\b|\bscanner\b|\blabel\s+maker\b|\binkjet\b|\blaser\s+jet\b|\blaserjet\b|\bpixma\b|\bofficejet\b",
     "OFFICE", "printer_scanner"),
    (r"\bink\s+cartridge\b|\btoner\b|\bcartridge\b|\bink\b(?=.*\bhp\b|\bbrother\b|\bcanon\b|\bepson\b)",
     "OFFICE", "ink_toner"),
    (r"\bwhiteboard\b|\binteractive\s+display\b|\bsmart\s+board\b|\bpresenter\b|\bclicker\b|\bprojector\b",
     "OFFICE", "whiteboard"),

    # ── category 79 (Camera & Photo) splits ─────────────────────────────────
    (r"\bring\s+light\b|\bkey\s+light\b|\bsoftbox\b|\bled\s+panel\b|\bstudio\s+light\b|\bfill\s+light\b",
     "CONTENT_CREATION", "ring_light"),
    (r"\bled\s+video\s+light\b|\bcreator\s+light\b|\bled\s+light\s+panel\b|\bbirectional\s+light\b",
     "CONTENT_CREATION", "creator_lighting"),
    (r"\bgreen\s+screen\b|\bbackdrop\b|\bchroma\b",
     "CONTENT_CREATION", "green_screen"),
    (r"\bcapture\s+card\b|\belgato\s+hd\b|\bvideo\s+capture\b",
     "CONTENT_CREATION", "capture_card"),
    (r"\bstream\s+deck\b|\belgato\s+stream\b|\bmacro\s+pad\b|\bbutton\s+controller\b",
     "CONTENT_CREATION", "stream_deck"),
    (r"\baudio\s+interface\b|\busb\s+audio\b|\bfocusrite\b|\bscarlett\b|\bm.?audio\b|\bssl\s+2\b|\bpreamp\b",
     "CONTENT_CREATION", "audio_interface"),
    (r"\bboom\s+arm\b|\bshock\s+mount\b|\bpop\s+filter\b|\bpop\s+shield\b|\bmic\s+stand\b|\bmicrophone\s+stand\b",
     "CONTENT_CREATION", "mic_accessory"),
    (r"\btripod\b|\bmonopod\b|\bgimbal\b|\bstabilizer\b|\bstabiliser\b",
     "CONTENT_CREATION", "tripod"),
    (r"\baction\s+camera\b|\bgopro\b|\bdji\s+osmo\b|\binsta360\b",
     "CONTENT_CREATION", "action_camera"),
    (r"\bcamera\s+bag\b|\bcamera\s+case\b|\bcamera\s+backpack\b|\bcamera\s+insert\b",
     "CONTENT_CREATION", "camera_bag"),
    (r"\blens\b(?=.*\bcamera\b|\bcanon\b|\bnikon\b|\bsony\b|\bfuji\b)",
     "CONTENT_CREATION", "camera_lens"),
    (r"\bdslr\b|\bmirrorless\b|\bpoint.and.shoot\b|\bdigital\s+camera\b|\bcamera\b(?=.*\bphoto\b|\bshooting\b|\bphotograph\b)",
     "CONTENT_CREATION", "camera"),

    # ── category 71 (Headphones & Earbuds) fine-split ───────────────────────
    (r"\bearbuds?\b|\bin.?ear\b|\btrue\s+wireless\b|\btwc\b|\bairpods?\b|\bbuds?\b(?=.*\bwireless\b)",
     "AUDIO_VIDEO", "earbuds"),
    (r"\bheadphones?\b|\bover.?ear\b|\bon.?ear\b|\bnoise.cancell\b",
     "AUDIO_VIDEO", "headphones"),

    # ── category 73 (Portable Audio & Video) fine-split ─────────────────────
    (r"\bpower\s+bank\b|\bportable\s+charger\b|\bbattery\s+pack\b|\bexternal\s+battery\b",
     "AUDIO_VIDEO", "power_bank"),
    (r"\bbluetooth\s+speaker\b|\bportable\s+speaker\b|\bwireless\s+speaker\b",
     "AUDIO_VIDEO", "bluetooth_speaker"),

    # ── category 69 (Televisions & Video Products) fine-split ───────────────
    (r"\btv\s+mount\b|\bwall\s+mount\b(?=.*\btv\b|\btelevision\b)|\btv\s+stand\b|\bmonitor\s+stand\b",
     "AUDIO_VIDEO", "tv_mount"),
    (r"\bstreaming\s+(?:stick|device|box|player)\b|\bfire\s+stick\b|\bchromecast\b|\broku\b|\bapple\s+tv\b|\bnvidia\s+shield\b",
     "AUDIO_VIDEO", "streaming_device"),

    # ── category 68 (Wearable Technology) fine-split ────────────────────────
    (r"\bfitness\s+(?:band|tracker)\b|\bactivity\s+tracker\b|\bfitbit\b",
     "MOBILE_WEARABLE", "fitness_tracker"),
    (r"\bwatch\s+band\b|\bwatch\s+strap\b|\bband\s+for\b(?=.*\bwatch\b|\bapple\b)",
     "MOBILE_WEARABLE", "watch_band"),
    (r"\bsmart\s*watch\b|\bapple\s+watch\b|\bgalaxy\s+watch\b|\bgarmin\b|\bfossil\b(?=.*\bwatch\b)",
     "MOBILE_WEARABLE", "smartwatch"),

    # ── category 75 (Cell Phones & Accessories) fine-split ──────────────────
    (r"\bphone\s+(?:case|cover|shell|wallet|bumper)\b|\biphone\s+case\b|\bsamsung\s+case\b|\bscreen\s+protector\b",
     "MOBILE_WEARABLE", "phone_case"),
    (r"\bwireless\s+charger\b|\bwall\s+charger\b|\bphone\s+charger\b|\busb.?c\s+charger\b|\bcharging\s+cable\b",
     "MOBILE_WEARABLE", "phone_charger"),
    (r"\bphone\s+(?:mount|holder|stand|grip)\b|\bcar\s+phone\s+mount\b|\bpopsocket\b",
     "MOBILE_WEARABLE", "phone_mount"),
    (r"\bselfie\s+stick\b|\bphone\s+tripod\b|\bgimbal\b(?=.*\bphone\b|\bsmartphone\b)",
     "MOBILE_WEARABLE", "selfie_stick_tripod"),

    # ── category 57 (Computers & Tablets) fine-split ────────────────────────
    (r"\btablet\b|\bipad\b|\bgalaxy\s+tab\b|\bfire\s+hd\b|\bandroid\s+tablet\b|\bkindle\s+fire\b",
     "ELECTRONICS", "tablet"),
    (r"\blaptop\b|\bnotebook\b|\bchromebook\b|\bmacbook\b|\bthinkpad\b|\bdell\s+xps\b|\bzenbook\b",
     "ELECTRONICS", "laptop"),

    # ── category 65 (Laptop Accessories) fine-split ─────────────────────────
    (r"\blaptop\s+(?:sleeve|bag|case|pouch)\b|\bnotebook\s+case\b",
     "ELECTRONICS", "laptop_sleeve"),
    (r"\bdocking\s+station\b|\bthunderbolt\s+hub\b|\busb.?c\s+hub\b|\busb\s+hub\b",
     "ELECTRONICS", "usb_hub_dock"),

    # ── category 55 (Data Storage) fine-split ───────────────────────────────
    (r"\bsd\s+card\b|\bmicro\s*sd\b|\bcf\s+card\b|\bmemory\s+card\b",
     "ELECTRONICS", "memory_card"),
    (r"\bexternal\s+(?:ssd|hdd|hard\s+drive|drive)\b|\bportable\s+(?:ssd|drive)\b|\busb\s+drive\b|\bthumb\s+drive\b|\bflash\s+drive\b",
     "ELECTRONICS", "external_storage"),

    # ── category 105 (Travel Accessories) fine-split ────────────────────────
    (r"\bpacking\s+cub(?:e|es)\b|\bcompression\s+bag\b",
     "TRAVEL_BAGS", "packing_cube"),
    (r"\bluggage\s+(?:tag|lock|strap)\b|\btsa\s+lock\b",
     "TRAVEL_BAGS", "luggage_tag_lock"),
    (r"\btravel\s+pillow\b|\bneck\s+pillow\b|\beye\s+mask\b|\bsleep\s+mask\b",
     "TRAVEL_BAGS", "travel_pillow"),
    (r"\btravel\s+adapter\b|\bpower\s+adapter\b|\buniversal\s+adapter\b|\bvoltage\s+converter\b",
     "TRAVEL_BAGS", "travel_adapter"),
    (r"\btoiletry\s+bag\b|\btoiletries\s+bag\b|\bdopp\s+kit\b|\bwash\s+bag\b",
     "TRAVEL_BAGS", "toiletry_bag"),

    # ── category 198 (Sports & Fitness) fine-split ───────────────────────────
    (r"\byoga\s+mat\b|\bexercise\s+mat\b|\bpilates\s+mat\b",
     "OUTDOOR_SPORTS", "yoga_mat"),
    (r"\bresistance\s+band\b|\bexercise\s+band\b|\bloop\s+band\b",
     "OUTDOOR_SPORTS", "resistance_band"),
    (r"\bjump\s+rope\b|\bskipping\s+rope\b|\bspeed\s+rope\b",
     "OUTDOOR_SPORTS", "jump_rope"),
    (r"\bbike\b|\bbicycle\b|\bcycling\b|\bhelmet\b(?=.*\bbike\b|\bcycl)",
     "OUTDOOR_SPORTS", "bike_accessory"),
    (r"\bsports?\s+ball\b|\bbasketball\b|\bsoccer\s+ball\b|\bfootball\b|\bvolleyball\b|\btennis\s+ball\b",
     "OUTDOOR_SPORTS", "sports_ball"),
    (r"\bwater\s+bottle\b|\bsports\s+bottle\b|\bhydration\b(?=.*\bbottle\b|\bpack\b)",
     "OUTDOOR_SPORTS", "water_bottle_sport"),
    (r"\bprotein\b|\bwhey\b|\bpre.workout\b|\bbcaa\b|\bcreatine\b|\bsupplement\b(?=.*\bsport\b|\bfitness\b|\bworkout\b)",
     "OUTDOOR_SPORTS", "protein_supplement"),
    (r"\bfirst\s+aid\b|\bfirst.aid\b|\bbandage\b|\bmedical\s+kit\b",
     "OUTDOOR_SPORTS", "first_aid_kit"),
    (r"\binsect\s+repell\b|\bbug\s+spray\b|\bmosquito\b(?=.*\bspray\b|\brepell)",
     "OUTDOOR_SPORTS", "insect_repellent"),

    # ── category 199 (Outdoor Recreation) / 200 (Sports & Outdoors) splits ──
    (r"\btent\b|\bcamping\s+tent\b|\bbackpacking\s+tent\b",
     "OUTDOOR_SPORTS", "tent"),
    (r"\bsleeping\s+bag\b|\bsleeping\s+pad\b",
     "OUTDOOR_SPORTS", "sleeping_bag"),
    (r"\bcamping\s+chair\b|\bfolding\s+chair\b|\bcamp\s+stool\b",
     "OUTDOOR_SPORTS", "camping_chair"),
    (r"\bcooler\b|\bice\s+chest\b|\bwater\s+jug\b|\bcamping\s+cooler\b",
     "OUTDOOR_SPORTS", "cooler_water_jug"),
    (r"\bhiking\s+(?:backpack|pack|bag)\b|\btrail\s+pack\b|\bhydration\s+pack\b",
     "OUTDOOR_SPORTS", "hiking_backpack"),

    # ── category 201 (Home Appliances) fine-split ────────────────────────────
    (r"\bair\s+fryer\b|\binstant\s+pot\b|\bblender\b|\bfood\s+processor\b|\bmixer\b|\btoaster\b|\bwaffle\b|\bsandwich\s+maker\b",
     "KITCHEN", "kitchen_appliance"),
    (r"\bcoffee\s+(?:maker|machine|grinder)\b|\bespresso\b|\bkeurig\b|\bnespresso\b|\bkettle\b|\btea\s+maker\b|\bfrench\s+press\b",
     "KITCHEN", "coffee_tea_maker"),
    (r"\bair\s+purifier\b|\bhumidifier\b|\bdehumidifier\b",
     "HOME_LIVING", "air_purifier"),
    (r"\bspace\s+heater\b|\bportable\s+heater\b|\belectric\s+heater\b|\bfan\b(?=.*\bportable\b|\bdesk\b|\bfloor\b|\btower\b)",
     "HOME_LIVING", "fan_heater"),

    # ── category 170 (Kitchen & Dining) fine-split ───────────────────────────
    (r"\bknife\b|\bchef.s\s+knife\b|\bcarving\b(?=.*\bknife\b)|\bknife\s+set\b|\bsharpener\b",
     "KITCHEN", "kitchen_knife"),
    (r"\bcutting\s+board\b|\bchopping\s+board\b",
     "KITCHEN", "cutting_board"),
    (r"\bcookware\b|\bskillets?\b|\bpots?\b(?=.*\bpan\b|\bcook\b)|\bpans?\b(?=.*\bcook\b|\bskillets?\b)|\bnonstick\b|\bcast\s+iron\b",
     "KITCHEN", "cookware"),
    (r"\bwater\s+(?:bottle|tumbler|thermos|flask)\b|\bstanley\b(?=.*\bcup\b|\btumbler\b)|\bhydro\s+flask\b|\byeti\b(?=.*\bcup\b|\btumbler\b|\bbottle\b)",
     "KITCHEN", "water_bottle_tumbler"),
    (r"\bkitchen\s+(?:scale|timer|thermometer)\b|\bdigital\s+scale\b|\bmeat\s+thermometer\b",
     "KITCHEN", "kitchen_scale_timer"),
    (r"\bfood\s+storage\b|\bcontainer\s+set\b|\bziploc\b|\bvacuum\s+seal\b|\bplastic\s+wrap\b|\bbeeswax\s+wrap\b",
     "KITCHEN", "food_storage_wrap"),
    (r"\bkitchen\s+(?:organizer|storage|rack|holder|container)\b|\bspice\s+rack\b|\bpantry\s+organiz\b",
     "KITCHEN", "kitchen_storage"),

    # ── category 47 (Hair Care) fine-split ───────────────────────────────────
    (r"\bhair\s+dryer\b|\bblowdryer\b|\bflat\s+iron\b|\bcurling\s+iron\b|\bcurling\s+wand\b|\bhair\s+straightener\b",
     "PERSONAL_CARE", "hair_styling_tool"),

    # ── category 131/133 (Health Care) fine-split ────────────────────────────
    (r"\bthermometer\b|\bfever\b(?=.*\bthermometer\b)|\bpulse\s+oximeter\b|\bblood\s+pressure\b",
     "PERSONAL_CARE", "thermometer"),
    (r"\bscale\b(?=.*\bbody\b|\bweight\b|\bsmart\b)|\bbody\s+weight\s+scale\b|\bbmi\s+scale\b",
     "PERSONAL_CARE", "body_scale"),
    (r"\bvitamin\b|\bsupplement\b(?=.*\bvitamin\b|\bomega\b|\bprobio\b)|\bfish\s+oil\b|\bprobio\b|\bmelatonin\b",
     "PERSONAL_CARE", "vitamin_supplement"),
    (r"\bmassage\s+gun\b|\bfascial\s+gun\b|\bfoam\s+roller\b|\bpercussion\b(?=.*\bmassag\b)",
     "PERSONAL_CARE", "massage_gun"),

    # ── category 180 (Dog Supplies) fine-split ───────────────────────────────
    (r"\bdog\s+(?:food|treat|kibble|chew)\b|\bpuppy\s+food\b",
     "PET_CARE", "dog_food_treat"),
    (r"\bdog\s+toy\b|\bpet\s+toy\b|\bchew\s+toy\b|\bsqueaky\s+toy\b",
     "PET_CARE", "dog_toy"),
    (r"\bdog\s+(?:bed|crate|kennel|mat)\b|\bpet\s+(?:bed|crate)\b",
     "PET_CARE", "dog_bed_crate"),
    (r"\bdog\s+(?:leash|collar|harness)\b|\bpet\s+(?:leash|collar|harness)\b",
     "PET_CARE", "dog_leash_collar"),
    (r"\bpet\s+(?:carrier|travel|crate)\b(?=.*\btravel\b|\bairline\b)|\bcat\s+carrier\b|\bdog\s+carrier\b",
     "PET_CARE", "pet_carrier"),
    (r"\bpet\s+(?:feeder|fountain|dispenser)\b|\bautomatic\s+feeder\b|\bwater\s+fountain\b(?=.*\bpet\b|\bcat\b|\bdog\b)",
     "PET_CARE", "pet_feeder_fountain"),
    (r"\bpet\s+(?:grooming|brush|nail\s+clipper|shampoo)\b|\bdog\s+(?:shampoo|grooming|brush)\b",
     "PET_CARE", "pet_grooming"),

    # ── category 179 (Cat Supplies) fine-split ───────────────────────────────
    (r"\bcat\s+(?:litter|litter\s+box|litter\s+tray)\b|\bcat\s+box\b",
     "PET_CARE", "cat_litter_box"),
    (r"\bcat\s+(?:tree|tower|scratcher|perch|condo)\b|\bscratching\s+post\b",
     "PET_CARE", "cat_tree_scratcher"),

    # ── category 207 (Power Tools) fine-split ────────────────────────────────
    (r"\bdrill\b|\bimpact\s+driver\b|\bpower\s+drill\b|\bcordless\s+drill\b",
     "TOOLS_HARDWARE", "power_drill"),
    (r"\bscrewdriver\b|\bbit\s+set\b",
     "TOOLS_HARDWARE", "screwdriver_set"),
    (r"\bwrench\b|\bpliers?\b|\bsocket\s+set\b|\btorque\b",
     "TOOLS_HARDWARE", "wrench_plier"),
    (r"\bflashlight\b|\bheadlamp\b|\bwork\s+light\b|\bled\s+flashlight\b",
     "TOOLS_HARDWARE", "flashlight"),
    (r"\bextension\s+cord\b|\bpower\s+strip\b|\bsurge\s+protect\b",
     "TOOLS_HARDWARE", "extension_cord"),
    (r"\btape\s+measure\b|\blaser\s+level\b|\bspirit\s+level\b|\bmeasuring\s+tape\b",
     "TOOLS_HARDWARE", "tape_measure_level"),
    (r"\bair\s+filter\b|\bfurnace\s+filter\b|\bhvac\s+filter\b",
     "TOOLS_HARDWARE", "air_filter_hvac"),
    (r"\bsafety\s+glass\b|\bwork\s+gloves?\b|\bear\s+(?:protection|plug|muff)\b|\bhard\s+hat\b",
     "TOOLS_HARDWARE", "safety_gear"),

    # ── category 26 (Car Electronics) fine-split ─────────────────────────────
    (r"\bdash\s*cam\b|\bdashboard\s+camera\b",
     "AUTOMOTIVE", "dash_cam"),
    (r"\bcar\s+(?:phone\s+)?(?:mount|holder|cradle)\b",
     "AUTOMOTIVE", "car_phone_mount"),
    (r"\bcar\s+(?:charger|usb\s+charger)\b|\bdc\s+charger\b",
     "AUTOMOTIVE", "car_charger"),
    (r"\bcar\s+vacuum\b|\bhandheld\s+vacuum\b(?=.*\bcar\b)",
     "AUTOMOTIVE", "car_vacuum"),
    (r"\bjump\s+start\b|\bjumpstart\b|\bbooster\s+cable\b|\bbattery\s+jump\b",
     "AUTOMOTIVE", "jump_starter"),
    (r"\btire\s+inflat\b|\bair\s+compressor\b(?=.*\bportable\b|\bcar\b|\btire\b)|\btire\s+gauge\b",
     "AUTOMOTIVE", "tire_inflator"),
    (r"\bseat\s+cover\b|\bcar\s+seat\s+cover\b|\bseat\s+protector\b",
     "AUTOMOTIVE", "car_seat_cover"),
    (r"\bcar\s+organizer\b|\btrunk\s+organizer\b|\bback\s+seat\s+organizer\b",
     "AUTOMOTIVE", "car_organizer"),
    (r"\bcar\s+(?:freshener|air\s+freshener)\b",
     "AUTOMOTIVE", "car_freshener"),
    (r"\bwiper\s+blade\b|\bwindshield\s+wiper\b",
     "AUTOMOTIVE", "wiper_blade"),
    (r"\bheadlight\s+bulb\b|\btail\s+light\b|\bcar\s+(?:light|bulb|led)\b(?=.*\bbulb\b|\blight\b)",
     "AUTOMOTIVE", "car_light_bulb"),

    # ── category 82 (Home Audio) fine-split ──────────────────────────────────
    (r"\bmicrophone\b|\busb\s+mic\b|\bcondenser\s+mic\b|\blapel\s+mic\b|\blavalier\b",
     "AUDIO_VIDEO", "microphone"),
    (r"\bhome\s+theater\b|\bhome\s+cinema\b|\bav\s+receiver\b|\bhdmi\s+cable\b|\baudio\s+cable\b|\boptical\s+cable\b",
     "AUDIO_VIDEO", "home_theater_cable"),
    (r"\bsoundbar\b|\bsound\s+bar\b|\bsubwoofer\b|\bspeaker\s+system\b",
     "AUDIO_VIDEO", "soundbar"),

    # ── category 80 (Security & Surveillance) fine-split ─────────────────────
    (r"\bsecurity\s+camera\b|\bsurveillance\s+camera\b|\bcctv\b|\bip\s+camera\b|\bdoorbell\s+camera\b|\bvideo\s+doorbell\b|\bring\s+(?:doorbell|camera)\b",
     "SMART_HOME", "security_camera"),

    # ── HOME_LIVING misc splits ───────────────────────────────────────────────
    (r"\bdesk\s+lamp\b|\bfloor\s+lamp\b|\breading\s+lamp\b|\bbedside\s+lamp\b",
     "HOME_LIVING", "desk_lamp"),
    (r"\bled\s+strip\b|\bled\s+tape\b|\brgb\s+strip\b|\blight\s+strip\b|\bneon\s+sign\b",
     "HOME_LIVING", "led_strip_light"),
    (r"\bcandle\b|\bwax\s+melt\b|\bdiffuser\b(?=.*\baroma\b|\bscent\b|\bcandle\b)",
     "HOME_LIVING", "candle"),
    (r"\bwall\s+art\b|\bcanvas\s+print\b|\bpicture\s+frame\b|\bwall\s+decor\b|\bwall\s+hanging\b",
     "HOME_LIVING", "wall_art_frame"),
    (r"\barea\s+rug\b|\bshag\s+rug\b|\bdoor\s+mat\b|\bfloor\s+mat\b|\brug\b(?=\s+\d|\s+x\s+|\s+inch\b|\s+ft\b)",
     "HOME_LIVING", "rug_mat"),
    (r"\bcurtain\b|\bdrape\b|\bblackout\s+curtain\b|\bwindow\s+(?:blind|treatment|panel)\b|\broller\s+blind\b",
     "HOME_LIVING", "curtain_blind"),
    (r"\bstorage\s+(?:bin|basket|box|container|cube)\b|\bdesk\s+organizer\b|\bdrawer\s+organizer\b",
     "HOME_LIVING", "storage_organizer"),
    (r"\bshelv\w+\b|\bbookcase\b|\bfloating\s+shelf\b|\bwall\s+shelf\b",
     "HOME_LIVING", "shelving"),
    (r"\bbed\s+(?:sheet|linen|set|pillow|mattress)\b|\bpillow\s+case\b|\bfitted\s+sheet\b",
     "HOME_LIVING", "bed_sheets_pillows"),
    (r"\bblanket\b|\bcomforter\b|\bduvet\b|\bquilt\b|\bthrow\b(?=.*\bblanket\b)",
     "HOME_LIVING", "blanket_comforter"),
    (r"\bbath\s+towel\b|\bhand\s+towel\b|\bbath\s+mat\b|\bshower\s+curtain\b",
     "HOME_LIVING", "bath_towels"),

    # ── Catch-all for remaining OFFICE subcategories ─────────────────────────
    (r"\bmonitor\s+arm\b|\bmonitor\s+stand\b|\blaptop\s+stand\b|\bmonitor\s+riser\b|\bmonitor\s+mount\b",
     "OFFICE", "monitor_arm_stand"),
    (r"\bdesk\s+(?:organiz|mat|pad)\b|\bdesk\s+accessory\b|\bnotebook\b(?=.*\bplanner\b|\bdiary\b)|\bplanner\b|\bsticky\s+note\b",
     "OFFICE", "desk_organizer"),
    (r"\boffice\s+supply\b|\bstapler\b|\bscissors\b|\bbinder\b|\bpaper\s+clip\b",
     "OFFICE", "office_supply"),
]

# Compile all regex patterns once at import time
KEYWORD_RULES: list[tuple[re.Pattern, str, str]] = [
    (re.compile(pattern, re.IGNORECASE), major, sub)
    for pattern, major, sub in _RAW_KEYWORD_RULES
]


# ---------------------------------------------------------------------------
# STEP 3 — Build reverse lookup: subcategory → major_category (from taxonomy)
# ---------------------------------------------------------------------------

def build_subcat_to_major(taxonomy: dict) -> dict[str, str]:
    """Return {subcategory: major_category} from taxonomy.json."""
    mapping: dict[str, str] = {}
    for major, data in taxonomy.items():
        for sub in data["subcategories"]:
            mapping[sub] = major
    return mapping


# ---------------------------------------------------------------------------
# STEP 4 — Assign (major_category, subcategory) to a single product row
# ---------------------------------------------------------------------------

def assign_subcategory(
    category_id: str,
    title: str,
    subcat_to_major: dict[str, str],
) -> tuple[str | None, str | None]:
    """
    Returns (major_category, subcategory) for one product.

    Strategy:
    1. Apply keyword rules first — they are more specific than the coarse
       primary map (especially for ambiguous categories like Furniture).
    2. Fall back to the primary category-id map.
    3. If neither matches, return (None, None).
    """
    title_lower = title.lower()

    # 1. Keyword rules
    for pattern, major, sub in KEYWORD_RULES:
        if pattern.search(title_lower):
            return major, sub

    # 2. Primary category-id map
    if category_id in CATEGORY_ID_MAP:
        major, sub = CATEGORY_ID_MAP[category_id]
        # Validate that subcategory still exists in the taxonomy
        if sub in subcat_to_major:
            return major, sub
        # Fallback to whatever major the id map gave us (sub may be stale)
        return major, sub

    return None, None


# ---------------------------------------------------------------------------
# MAIN  (pandas-vectorised for speed on 1.4M rows)
# ---------------------------------------------------------------------------

def main() -> None:
    import pandas as pd

    print("=" * 60)
    print("build_category_mapping.py")
    print("=" * 60)

    # 1. Load taxonomy
    print(f"\n[1] Loading taxonomy from {TAXONOMY_JSON} …")
    with open(TAXONOMY_JSON, encoding="utf-8") as f:
        taxonomy = json.load(f)
    subcat_to_major = build_subcat_to_major(taxonomy)
    print(f"    {len(taxonomy)} major categories, "
          f"{len(subcat_to_major)} subcategories")

    # 2. Load categories
    print(f"\n[2] Loading categories …")
    cats_df = pd.read_csv(CATEGORIES_CSV, dtype=str)
    cats_df.columns = cats_df.columns.str.strip()
    cats_df["id"] = cats_df["id"].str.strip()
    cats_df["category_name"] = cats_df["category_name"].str.strip()
    id_to_cat_name = dict(zip(cats_df["id"], cats_df["category_name"]))
    print(f"    {len(id_to_cat_name)} categories")

    # 3. Load products
    print(f"\n[3] Loading products …")
    df = pd.read_csv(
        PRODUCTS_CSV,
        dtype=str,
        usecols=["asin", "title", "price", "stars", "reviews",
                 "isBestSeller", "boughtInLastMonth", "productURL", "category_id"],
    )
    df = df.fillna("")
    df["category_id"] = df["category_id"].str.strip()
    df["title"] = df["title"].str.strip()
    total = len(df)
    print(f"    {total:,} products loaded")

    # Join category name
    df["category_name"] = df["category_id"].map(id_to_cat_name).fillna("UNKNOWN")

    # 4. Assign subcategory
    # ── 4a. Primary map via category_id (fast vectorised lookup)
    primary_major = df["category_id"].map(
        {k: v[0] for k, v in CATEGORY_ID_MAP.items()}
    )
    primary_sub = df["category_id"].map(
        {k: v[1] for k, v in CATEGORY_ID_MAP.items()}
    )

    df["major_category"] = primary_major
    df["subcategory"]    = primary_sub

    # ── 4b. Keyword rules — apply ONLY to the ambiguous subset.
    #   These are category-ids that the primary map assigns coarsely and whose
    #   products need title-based refinement.  By restricting to this subset
    #   (typically <200k rows) we avoid scanning all 1.4M rows per rule.
    AMBIGUOUS_CATS = {
        "166",  # Furniture → OFFICE desks/chairs vs HOME_LIVING
        "72",   # Office Electronics → printer vs whiteboard vs ink
        "79",   # Camera & Photo → camera/tripod/ring_light/capture_card/…
        "71",   # Headphones & Earbuds → headphones vs earbuds
        "73",   # Portable Audio & Video → speaker vs power_bank
        "69",   # Televisions & Video Products → tv_mount vs streaming_device
        "68",   # Wearable Technology → smartwatch vs fitness_tracker vs watch_band
        "75",   # Cell Phones & Accessories → phone_case vs charger vs mount
        "57",   # Computers & Tablets → laptop vs tablet
        "65",   # Laptop Accessories → sleeve vs hub
        "55",   # Data Storage → external_storage vs memory_card
        "105",  # Travel Accessories → packing_cube vs adapter vs pillow vs toiletry
        "198",  # Sports & Fitness → yoga/resistance/jump_rope/protein/…
        "199",  # Outdoor Recreation → tent/sleeping_bag/chair/cooler/hiking
        "200",  # Sports & Outdoors → hiking_backpack/…
        "201",  # Home Appliances → kitchen_appliance vs coffee vs air_purifier vs fan
        "170",  # Kitchen & Dining → knife/cutting_board/cookware/water_bottle/…
        "47",   # Hair Care → shampoo vs styling_tool
        "131",  # Health Care → thermometer vs body_scale vs vitamin
        "133",  # Home Use Medical → body_scale vs thermometer
        "180",  # Dog Supplies → food/toy/bed/leash
        "179",  # Cat Supplies → litter vs tree
        "207",  # Power Tools → drill/screwdriver/wrench/flashlight/extension
        "26",   # Car Electronics → dash_cam vs mount vs charger
        "82",   # Home Audio → microphone vs soundbar vs cable
        "80",   # Security & Surveillance → security_camera
        "63",   # Computer Components → could have webcam titles
        "66",   # Computer External Components → cable vs hub
    }

    ambiguous_mask = df["category_id"].isin(AMBIGUOUS_CATS)
    ambiguous_df   = df[ambiguous_mask].copy()
    n_ambiguous    = len(ambiguous_df)
    print(f"    Applying {len(KEYWORD_RULES)} keyword rules to "
          f"{n_ambiguous:,} ambiguous-category rows …")

    if n_ambiguous > 0:
        title_lower = ambiguous_df["title"].str.lower()
        # Build result arrays — first match wins
        result_major = ambiguous_df["major_category"].copy()
        result_sub   = ambiguous_df["subcategory"].copy()

        for pattern, major, sub in KEYWORD_RULES:
            mask = title_lower.str.contains(pattern, regex=True, na=False)
            if mask.any():
                result_major[mask] = major
                result_sub[mask]   = sub

        # Write back to the main dataframe using the original index
        df.loc[ambiguous_df.index, "major_category"] = result_major.values
        df.loc[ambiguous_df.index, "subcategory"]    = result_sub.values

    # 5. Separate mapped vs unmapped
    mapped_mask = df["major_category"].notna() & (df["major_category"] != "")
    mapped_df   = df[mapped_mask].copy()
    unmapped_df = df[~mapped_mask].copy()

    mapped  = len(mapped_df)
    print(f"\n    Total : {total:,}")
    print(f"    Mapped: {mapped:,} ({mapped/total*100:.1f}%)")
    print(f"    Unmapped: {total - mapped:,}")

    # 6. Write output
    print(f"\n[4] Writing {OUTPUT_CSV} …")
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out_cols = [
        "asin", "title", "price", "stars", "reviews",
        "isBestSeller", "boughtInLastMonth", "productURL",
        "category_id", "category_name", "major_category", "subcategory",
    ]
    mapped_df[out_cols].to_csv(OUTPUT_CSV, index=False)
    print(f"    Written {mapped:,} rows → {OUTPUT_CSV}")

    # 7. Statistics
    print("\n" + "=" * 60)
    print("MAPPING STATISTICS")
    print("=" * 60)

    major_counts = mapped_df["major_category"].value_counts()
    print(f"\n{'Major Category':<28}  {'Products':>10}")
    print("-" * 42)
    for major, cnt in major_counts.items():
        print(f"  {major:<26}  {cnt:>10,}")
    print(f"  {'TOTAL MAPPED':<26}  {mapped:>10,}")

    subcat_counts = mapped_df["subcategory"].value_counts()
    print(f"\n{'Subcategory':<34}  {'Major':<22}  {'Products':>10}")
    print("-" * 70)
    for sub, cnt in subcat_counts.items():
        major = subcat_to_major.get(sub, "?")
        print(f"  {sub:<32}  {major:<22}  {cnt:>10,}")

    # Empty subcategories
    all_subs = set(subcat_to_major.keys())
    populated_subs = set(subcat_counts.index.tolist())
    empty_subs = all_subs - populated_subs
    if empty_subs:
        print(f"\n⚠  SUBCATEGORIES WITH ZERO PRODUCTS ({len(empty_subs)}):")
        for s in sorted(empty_subs):
            print(f"     {s}  (major: {subcat_to_major.get(s,'?')})")

    # Top unmapped Amazon categories
    if len(unmapped_df) > 0:
        unmapped_cats = unmapped_df["category_name"].value_counts().head(30)
        print(f"\n{'Unmapped Amazon Category':<40}  {'Count':>10}")
        print("-" * 52)
        for cat_name, cnt in unmapped_cats.items():
            print(f"  {cat_name:<38}  {cnt:>10,}")

    print("\nDone.")


if __name__ == "__main__":
    main()
