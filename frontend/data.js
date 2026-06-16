/* ============================================================
   Intent Engine — demo fixtures
   Every object below matches the verbatim backend shapes:
   IntentResponse = { intent_spec, bundle }
   bundle = { bundle_id, intent_id, items[], total_price, trace, explanation }
   Rejected SKUs are NOT hydrated in items[] — trace only.
   image_url is always null — UI renders a placeholder.
   ============================================================ */
(function () {
  // ---- 2. CHARGER (hero) — REAL verbatim backend response ----
  const CHARGER = {
    intent_spec: {
      intent_id: "c797f865-d3bb-4418-a07e-676834b35246",
      source: "typed",
      raw_input: "my MacBook 96W charger broke, need USB-C",
      goal_type: "kit",
      category: "electronics",
      attributes: {},
      constraints: {
        budget_total: 200.0, currency: "USD", dietary: [], servings: null,
        deadline: null, compatibility_target: { connector: "USB-C", min_wattage: "96" }
      },
      owned_items: [], urgency: "standard"
    },
    bundle: {
      bundle_id: "e9bc667b-91b6-498e-aa6d-62abc02f4eb6",
      intent_id: "c797f865-d3bb-4418-a07e-676834b35246",
      items: [
        { id: "ELEC-CHARGER-96W", title: "96W USB-C Charger", category: "electronics",
          subcategory: "chargers", price: 49.99, rating: 4.6, review_count: 2100,
          availability: "in_stock", delivery_eta_min: 60, attributes: {}, dietary_flags: [],
          provides: { connector: "USB-C", wattage: "96" }, requires: {}, tags: [],
          sponsored: true, image_url: null },
        { id: "ELEC-CABLE-USBC-2M", title: "USB-C Cable 2m 100W", category: "electronics",
          subcategory: "cables", price: 12.99, rating: 4.5, review_count: 3200,
          availability: "in_stock", delivery_eta_min: 45, attributes: {}, dietary_flags: [],
          provides: { connector: "USB-C", wattage: "100" }, requires: {}, tags: [],
          sponsored: false, image_url: null }
      ],
      total_price: 62.98,
      trace: {
        intent_id: "c797f865-d3bb-4418-a07e-676834b35246",
        selected: [
          { slot: "charger", sku: "ELEC-CHARGER-96W", score: 0.697,
            reasons: ["top-rated (4.6★ out of 5)", "well-priced ($49.99)", "highly reviewed (2,100 reviews)", "sponsored listing"] },
          { slot: "cable", sku: "ELEC-CABLE-USBC-2M", score: 0.746,
            reasons: ["top-rated (4.5★ out of 5)", "well-priced ($12.99)", "highly reviewed (3,200 reviews)"] }
        ],
        rejected: [
          { slot: "charger", sku: "ELEC-CHARGER-60W", reason: "below required wattage (60W < 96W)" },
          { slot: "charger", sku: "ELEC-CHARGER-45W-USB-A", reason: "wrong connector type (needs USB-C, provides USB-A)" },
          { slot: "charger", sku: "ELEC-CHARGER-30W", reason: "below required wattage (30W < 96W)" },
          { slot: "charger", sku: "ELEC-CHARGER-65W", reason: "below required wattage (65W < 96W)" },
          { slot: "charger", sku: "ELEC-CHARGER-140W", reason: "outscored by ELEC-CHARGER-96W (winner score: 0.697)" }
        ],
        totals: { price: 62.98, budget: 200.0, delivery_eta_min: 60 },
        constraints_satisfied: ["budget: $62.98 ≤ $200.00 USD", "compatibility target: connector=USB-C, min_wattage=96"],
        time_ms: 0.162
      },
      explanation: "The 96W USB-C charger meets your MacBook power need; the 60W was excluded for insufficient wattage."
    }
  };

  // ---- 1. PASTA DINNER FOR 4 ----
  const PASTA = {
    intent_spec: {
      intent_id: "a1d2e3f4-1111-4aaa-bbbb-100000000001",
      source: "typed",
      raw_input: "pasta dinner for 4 tonight",
      goal_type: "recipe",
      category: "grocery",
      attributes: { dish: "pasta dinner" },
      constraints: {
        budget_total: 40.0, currency: "USD", dietary: [], servings: 4,
        deadline: null, compatibility_target: null
      },
      owned_items: [], urgency: "express"
    },
    bundle: {
      bundle_id: "b1pasta00-0000-4000-8000-000000000001",
      intent_id: "a1d2e3f4-1111-4aaa-bbbb-100000000001",
      items: [
        { id: "GROC-SPAGHETTI-500", title: "Spaghetti No.5, 500g", category: "grocery",
          subcategory: "pasta", price: 2.49, rating: 4.7, review_count: 1840,
          availability: "in_stock", delivery_eta_min: 60, attributes: { weight_g: 500 }, dietary_flags: [],
          provides: {}, requires: {}, tags: ["staple"], sponsored: false, image_url: null },
        { id: "GROC-SAUCE-TOMATO-700", title: "Tomato Basil Pasta Sauce, 700g", category: "grocery",
          subcategory: "sauce", price: 3.99, rating: 4.5, review_count: 2410,
          availability: "in_stock", delivery_eta_min: 60, attributes: {}, dietary_flags: ["vegetarian"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-OLIVE-OIL-500", title: "Extra Virgin Olive Oil, 500ml", category: "grocery",
          subcategory: "oil", price: 8.99, rating: 4.8, review_count: 5210,
          availability: "in_stock", delivery_eta_min: 60, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-GARLIC-3", title: "Fresh Garlic, 3 bulbs", category: "grocery",
          subcategory: "aromatics", price: 1.49, rating: 4.4, review_count: 920,
          availability: "in_stock", delivery_eta_min: 60, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-PARMESAN-200", title: "Parmigiano Reggiano, 200g", category: "grocery",
          subcategory: "cheese", price: 5.49, rating: 4.6, review_count: 1330,
          availability: "in_stock", delivery_eta_min: 60, attributes: { optional: true }, dietary_flags: ["vegetarian"],
          provides: {}, requires: {}, tags: ["optional"], sponsored: false, image_url: null }
      ],
      total_price: 22.45,
      trace: {
        intent_id: "a1d2e3f4-1111-4aaa-bbbb-100000000001",
        selected: [
          { slot: "pasta", sku: "GROC-SPAGHETTI-500", score: 0.71,
            reasons: ["serves 4 (500g)", "top-rated (4.7★ out of 5)", "well-priced ($2.49)"] },
          { slot: "sauce", sku: "GROC-SAUCE-TOMATO-700", score: 0.68,
            reasons: ["pairs with spaghetti", "highly reviewed (2,410 reviews)", "well-priced ($3.99)"] },
          { slot: "oil", sku: "GROC-OLIVE-OIL-500", score: 0.74,
            reasons: ["top-rated (4.8★ out of 5)", "highly reviewed (5,210 reviews)"] },
          { slot: "aromatics", sku: "GROC-GARLIC-3", score: 0.6,
            reasons: ["classic pomodoro aromatic", "well-priced ($1.49)"] },
          { slot: "cheese", sku: "GROC-PARMESAN-200", score: 0.63,
            reasons: ["finishes the dish", "top-rated (4.6★ out of 5)"] }
        ],
        rejected: [
          { slot: "pasta", sku: "GROC-PENNE-500", reason: "outscored by GROC-SPAGHETTI-500 (winner score: 0.71)" },
          { slot: "sauce", sku: "GROC-SAUCE-ALFREDO-500", reason: "outscored by GROC-SAUCE-TOMATO-700 (winner score: 0.68)" },
          { slot: "oil", sku: "GROC-VEG-OIL-1L", reason: "lower quality match (refined, not extra-virgin)" }
        ],
        totals: { price: 22.45, budget: 40.0, delivery_eta_min: 60 },
        constraints_satisfied: ["servings: 4 portions covered", "budget: $22.45 ≤ $40.00 USD"],
        time_ms: 0.144
      },
      explanation: "A complete spaghetti dinner for four — pasta, sauce, oil and garlic — with parmesan to finish, all in stock and within budget."
    }
  };

  // ---- 3. VEGAN PASTA FOR 2 ----
  const VEGAN = {
    intent_spec: {
      intent_id: "a1d2e3f4-2222-4aaa-bbbb-100000000003",
      source: "typed",
      raw_input: "vegan pasta recipe for 2",
      goal_type: "recipe",
      category: "grocery",
      attributes: { dish: "pasta" },
      constraints: {
        budget_total: 30.0, currency: "USD", dietary: ["vegan"], servings: 2,
        deadline: null, compatibility_target: null
      },
      owned_items: [], urgency: "standard"
    },
    bundle: {
      bundle_id: "b3vegan00-0000-4000-8000-000000000003",
      intent_id: "a1d2e3f4-2222-4aaa-bbbb-100000000003",
      items: [
        { id: "GROC-PENNE-500", title: "Penne Rigate, 500g", category: "grocery",
          subcategory: "pasta", price: 2.29, rating: 4.6, review_count: 1120,
          availability: "in_stock", delivery_eta_min: 75, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-SAUCE-ARRABBIATA-700", title: "Arrabbiata Sauce, 700g", category: "grocery",
          subcategory: "sauce", price: 4.49, rating: 4.5, review_count: 860,
          availability: "in_stock", delivery_eta_min: 75, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-OLIVE-OIL-250", title: "Extra Virgin Olive Oil, 250ml", category: "grocery",
          subcategory: "oil", price: 5.49, rating: 4.7, review_count: 2040,
          availability: "in_stock", delivery_eta_min: 75, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-CHEESE-VEGAN-150", title: "Vegan Parmesan Alternative, 150g", category: "grocery",
          subcategory: "cheese", price: 4.99, rating: 4.3, review_count: 540,
          availability: "in_stock", delivery_eta_min: 75, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: ["substitute"], sponsored: false, image_url: null }
      ],
      total_price: 17.26,
      trace: {
        intent_id: "a1d2e3f4-2222-4aaa-bbbb-100000000003",
        selected: [
          { slot: "pasta", sku: "GROC-PENNE-500", score: 0.7,
            reasons: ["vegan ✓", "serves 2", "well-priced ($2.29)"] },
          { slot: "sauce", sku: "GROC-SAUCE-ARRABBIATA-700", score: 0.66,
            reasons: ["vegan ✓", "top-rated (4.5★ out of 5)"] },
          { slot: "oil", sku: "GROC-OLIVE-OIL-250", score: 0.72,
            reasons: ["vegan ✓", "top-rated (4.7★ out of 5)"] },
          { slot: "cheese", sku: "GROC-CHEESE-VEGAN-150", score: 0.58,
            reasons: ["vegan substitute for parmesan", "well-priced ($4.99)"] }
        ],
        rejected: [
          { slot: "cheese", sku: "GROC-PARMESAN-200", reason: "contains dairy (not vegan)" },
          { slot: "sauce", sku: "GROC-SAUCE-BOLOGNESE-700", reason: "contains meat (not vegan)" },
          { slot: "pasta", sku: "GROC-EGG-TAGLIATELLE-500", reason: "contains egg (not vegan)" },
          { slot: "oil", sku: "GROC-OLIVE-OIL-500", reason: "outscored by GROC-OLIVE-OIL-250 (winner score: 0.72)" }
        ],
        totals: { price: 17.26, budget: 30.0, delivery_eta_min: 75 },
        constraints_satisfied: ["dietary: all 4 items vegan ✓", "servings: 2 portions covered", "budget: $17.26 ≤ $30.00 USD"],
        time_ms: 0.151
      },
      explanation: "Every item is vegan: dairy parmesan was swapped for a plant-based alternative and the meat sauce was excluded, keeping the whole dish plant-based for two."
    }
  };

  // ---- 4. INVISIBLE STOREFRONT — Pomodoro recipe page ----
  const PAGE = {
    intent_spec: {
      intent_id: "a1d2e3f4-3333-4aaa-bbbb-100000000004",
      source: "page",
      raw_input: null,
      goal_type: "recipe",
      category: "grocery",
      attributes: { title: "Classic Spaghetti Pomodoro" },
      constraints: {
        budget_total: 40.0, currency: "USD", dietary: [], servings: 4,
        deadline: null, compatibility_target: null
      },
      owned_items: [], urgency: "standard"
    },
    bundle: {
      bundle_id: "b4page000-0000-4000-8000-000000000004",
      intent_id: "a1d2e3f4-3333-4aaa-bbbb-100000000004",
      items: [
        { id: "GROC-SPAGHETTI-500", title: "Spaghetti No.5, 500g", category: "grocery",
          subcategory: "pasta", price: 2.49, rating: 4.7, review_count: 1840,
          availability: "in_stock", delivery_eta_min: 60, attributes: {}, dietary_flags: [],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-TOMATO-CANNED-800", title: "Italian Peeled Tomatoes, 800g", category: "grocery",
          subcategory: "canned", price: 3.29, rating: 4.6, review_count: 3110,
          availability: "in_stock", delivery_eta_min: 60, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-GARLIC-3", title: "Fresh Garlic, 3 bulbs", category: "grocery",
          subcategory: "aromatics", price: 1.49, rating: 4.4, review_count: 920,
          availability: "in_stock", delivery_eta_min: 60, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-OLIVE-OIL-500", title: "Extra Virgin Olive Oil, 500ml", category: "grocery",
          subcategory: "oil", price: 8.99, rating: 4.8, review_count: 5210,
          availability: "in_stock", delivery_eta_min: 60, attributes: {}, dietary_flags: ["vegan"],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-PARMESAN-200", title: "Parmigiano Reggiano, 200g", category: "grocery",
          subcategory: "cheese", price: 5.49, rating: 4.6, review_count: 1330,
          availability: "in_stock", delivery_eta_min: 60, attributes: { optional: true }, dietary_flags: ["vegetarian"],
          provides: {}, requires: {}, tags: ["optional"], sponsored: false, image_url: null }
      ],
      total_price: 21.75,
      trace: {
        intent_id: "a1d2e3f4-3333-4aaa-bbbb-100000000004",
        selected: [
          { slot: "pasta", sku: "GROC-SPAGHETTI-500", score: 0.71, reasons: ["named in recipe (500g spaghetti)", "serves 4", "top-rated (4.7★ out of 5)"] },
          { slot: "tomato", sku: "GROC-TOMATO-CANNED-800", score: 0.73, reasons: ["named in recipe (800g canned tomatoes)", "top-rated (4.6★ out of 5)"] },
          { slot: "aromatics", sku: "GROC-GARLIC-3", score: 0.6, reasons: ["named in recipe (4 cloves garlic)", "well-priced ($1.49)"] },
          { slot: "oil", sku: "GROC-OLIVE-OIL-500", score: 0.74, reasons: ["named in recipe (4 tbsp olive oil)", "top-rated (4.8★ out of 5)"] },
          { slot: "cheese", sku: "GROC-PARMESAN-200", score: 0.62, reasons: ["recipe: parmesan to serve (optional)", "finishes the dish"] }
        ],
        rejected: [
          { slot: "tomato", sku: "GROC-PASSATA-700", reason: "recipe specifies canned whole tomatoes" },
          { slot: "pasta", sku: "GROC-PENNE-500", reason: "recipe specifies spaghetti" }
        ],
        totals: { price: 21.75, budget: 40.0, delivery_eta_min: 60 },
        constraints_satisfied: ["servings: 4 (from recipe)", "all 5 recipe ingredients matched", "budget: $21.75 ≤ $40.00 USD"],
        time_ms: 0.168
      },
      explanation: "Parsed the Spaghetti Pomodoro page and matched all five ingredients to in-stock products, sized for the recipe's four servings."
    }
  };

  // ---- 5. AMBIENT: FLIGHT → LONDON ----
  const FLIGHT = {
    intent_spec: {
      intent_id: "a1d2e3f4-4444-4aaa-bbbb-100000000005",
      source: "ambient",
      raw_input: null,
      goal_type: "kit",
      category: "travel",
      attributes: { destination: "London", duration_days: 3, trigger: "flight" },
      constraints: {
        budget_total: 120.0, currency: "USD", dietary: [], servings: null,
        deadline: null, compatibility_target: { plug: "Type-G" }
      },
      owned_items: [], urgency: "scheduled"
    },
    bundle: {
      bundle_id: "b5fligh0-0000-4000-8000-000000000005",
      intent_id: "a1d2e3f4-4444-4aaa-bbbb-100000000005",
      items: [
        { id: "TRAVEL-ADAPTER-UK", title: "UK Travel Adapter (Type G)", category: "travel",
          subcategory: "adapters", price: 12.99, rating: 4.6, review_count: 3420,
          availability: "in_stock", delivery_eta_min: 90, attributes: {}, dietary_flags: [],
          provides: { plug: "Type-G" }, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "TRAVEL-POWERBANK-10K", title: "10,000mAh USB-C Power Bank", category: "travel",
          subcategory: "power", price: 24.99, rating: 4.7, review_count: 8910,
          availability: "in_stock", delivery_eta_min: 90, attributes: {}, dietary_flags: [],
          provides: {}, requires: {}, tags: [], sponsored: true, image_url: null },
        { id: "TRAVEL-TOILETRY-KIT", title: "TSA-Approved Toiletry Kit", category: "travel",
          subcategory: "toiletries", price: 15.99, rating: 4.4, review_count: 1260,
          availability: "in_stock", delivery_eta_min: 90, attributes: {}, dietary_flags: [],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "TRAVEL-UMBRELLA-COMPACT", title: "Compact Travel Umbrella", category: "travel",
          subcategory: "weather", price: 16.99, rating: 4.5, review_count: 2640,
          availability: "in_stock", delivery_eta_min: 90, attributes: {}, dietary_flags: [],
          provides: {}, requires: {}, tags: [], sponsored: false, image_url: null }
      ],
      total_price: 70.96,
      trace: {
        intent_id: "a1d2e3f4-4444-4aaa-bbbb-100000000005",
        selected: [
          { slot: "travel_adapter", sku: "TRAVEL-ADAPTER-UK", score: 0.78, reasons: ["matches UK plug (Type-G)", "top-rated (4.6★ out of 5)", "highly reviewed (3,420 reviews)"] },
          { slot: "power", sku: "TRAVEL-POWERBANK-10K", score: 0.75, reasons: ["airline-safe 10,000mAh", "top-rated (4.7★ out of 5)", "sponsored listing"] },
          { slot: "toiletries", sku: "TRAVEL-TOILETRY-KIT", score: 0.64, reasons: ["TSA carry-on compliant", "covers a 3-day trip"] },
          { slot: "weather", sku: "TRAVEL-UMBRELLA-COMPACT", score: 0.66, reasons: ["London rain likely", "compact for carry-on"] }
        ],
        rejected: [
          { slot: "travel_adapter", sku: "TRAVEL-ADAPTER-US", reason: "wrong plug type (needs Type-G for UK, provides Type-A)" },
          { slot: "travel_adapter", sku: "TRAVEL-ADAPTER-EU", reason: "wrong plug type (needs Type-G for UK, provides Type-C/F)" },
          { slot: "power", sku: "TRAVEL-POWERBANK-30K", reason: "exceeds 100Wh airline cabin limit" },
          { slot: "weather", sku: "TRAVEL-RAINCOAT-XL", reason: "outscored by TRAVEL-UMBRELLA-COMPACT (winner score: 0.66)" }
        ],
        totals: { price: 70.96, budget: 120.0, delivery_eta_min: 90 },
        constraints_satisfied: ["destination: London → Type-G plug ✓", "trip length: 3 days", "budget: $70.96 ≤ $120.00 USD", "airline cabin-safe power bank"],
        time_ms: 0.173
      },
      explanation: "You're flying to London tomorrow — a UK Type-G adapter, a cabin-safe power bank, a TSA toiletry kit and a compact umbrella for the weather, ready before you pack."
    }
  };

  // ---- AMBIENT: RAIN FORECAST → grocery essentials ----
  const RAIN = {
    intent_spec: {
      intent_id: "a1d2e3f4-5555-4aaa-bbbb-100000000006",
      source: "ambient",
      raw_input: null,
      goal_type: "kit",
      category: "grocery",
      attributes: { trigger: "rain_forecast", duration_hours: 12, severity: "moderate" },
      constraints: { budget_total: 35.0, currency: "USD", dietary: [], servings: null, deadline: null, compatibility_target: null },
      owned_items: [], urgency: "express"
    },
    bundle: {
      bundle_id: "b6rain00-0000-4000-8000-000000000006",
      intent_id: "a1d2e3f4-5555-4aaa-bbbb-100000000006",
      items: [
        { id: "GROC-SOUP-VARIETY-6", title: "Hearty Soup Variety Pack (6)", category: "grocery",
          subcategory: "pantry", price: 7.99, rating: 4.5, review_count: 1480, availability: "in_stock",
          delivery_eta_min: 45, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-BREAD-SOURDOUGH", title: "Sourdough Loaf", category: "grocery",
          subcategory: "bakery", price: 3.49, rating: 4.6, review_count: 2210, availability: "in_stock",
          delivery_eta_min: 45, attributes: {}, dietary_flags: ["vegan"], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-COCOA-HOT", title: "Hot Cocoa Mix, 10 sachets", category: "grocery",
          subcategory: "beverages", price: 4.99, rating: 4.7, review_count: 3320, availability: "in_stock",
          delivery_eta_min: 45, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GROC-COFFEE-GROUND-250", title: "Ground Coffee, 250g", category: "grocery",
          subcategory: "beverages", price: 6.99, rating: 4.6, review_count: 4090, availability: "in_stock",
          delivery_eta_min: 45, attributes: {}, dietary_flags: ["vegan"], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null }
      ],
      total_price: 23.46,
      trace: {
        intent_id: "a1d2e3f4-5555-4aaa-bbbb-100000000006",
        selected: [
          { slot: "warm_meal", sku: "GROC-SOUP-VARIETY-6", score: 0.69, reasons: ["pantry-stable for a rainy night", "well-priced ($7.99)"] },
          { slot: "bakery", sku: "GROC-BREAD-SOURDOUGH", score: 0.67, reasons: ["pairs with soup", "top-rated (4.6★ out of 5)"] },
          { slot: "hot_drink", sku: "GROC-COCOA-HOT", score: 0.72, reasons: ["top-rated (4.7★ out of 5)", "comfort pick for cold weather"] },
          { slot: "coffee", sku: "GROC-COFFEE-GROUND-250", score: 0.68, reasons: ["highly reviewed (4,090 reviews)", "stay-in essential"] }
        ],
        rejected: [
          { slot: "warm_meal", sku: "GROC-SALAD-KIT", reason: "poor fit for cold, rainy weather" },
          { slot: "hot_drink", sku: "GROC-ICED-TEA-12", reason: "outscored by GROC-COCOA-HOT (winner score: 0.72)" }
        ],
        totals: { price: 23.46, budget: 35.0, delivery_eta_min: 45 },
        constraints_satisfied: ["weather: moderate rain, 12h → stay-in essentials", "budget: $23.46 ≤ $35.00 USD", "fast delivery before the rain (45 min)"],
        time_ms: 0.139
      },
      explanation: "Rain's forecast for the next 12 hours — a stay-in essentials kit of soup, fresh bread and hot drinks, delivered before it starts."
    }
  };

  // ---- AMBIENT: CALENDAR EVENT → snacks kit sized to 6 ----
  const CALENDAR = {
    intent_spec: {
      intent_id: "a1d2e3f4-6666-4aaa-bbbb-100000000007",
      source: "ambient",
      raw_input: null,
      goal_type: "kit",
      category: "grocery",
      attributes: { trigger: "calendar_event", title: "Team offsite", attendees: 6, event_date: "2026-06-20" },
      constraints: { budget_total: 60.0, currency: "USD", dietary: [], servings: 6, deadline: "2026-06-20T09:00:00Z", compatibility_target: null },
      owned_items: [], urgency: "scheduled"
    },
    bundle: {
      bundle_id: "b7cal000-0000-4000-8000-000000000007",
      intent_id: "a1d2e3f4-6666-4aaa-bbbb-100000000007",
      items: [
        { id: "SNACK-CHIPS-VARIETY-12", title: "Variety Chips (12-pack)", category: "grocery",
          subcategory: "snacks", price: 9.99, rating: 4.5, review_count: 2760, availability: "in_stock",
          delivery_eta_min: 120, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "SNACK-MIXED-NUTS-750", title: "Mixed Nuts, 750g", category: "grocery",
          subcategory: "snacks", price: 11.99, rating: 4.7, review_count: 5120, availability: "in_stock",
          delivery_eta_min: 120, attributes: {}, dietary_flags: ["vegan"], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "SNACK-GRANOLA-24", title: "Granola Bars (24-count)", category: "grocery",
          subcategory: "snacks", price: 8.49, rating: 4.4, review_count: 1890, availability: "in_stock",
          delivery_eta_min: 120, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "BEV-SPARKLING-12", title: "Sparkling Water (12-pack)", category: "grocery",
          subcategory: "beverages", price: 6.99, rating: 4.6, review_count: 3340, availability: "in_stock",
          delivery_eta_min: 120, attributes: {}, dietary_flags: ["vegan"], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null }
      ],
      total_price: 37.46,
      trace: {
        intent_id: "a1d2e3f4-6666-4aaa-bbbb-100000000007",
        selected: [
          { slot: "savory", sku: "SNACK-CHIPS-VARIETY-12", score: 0.66, reasons: ["12-pack covers 6 attendees", "crowd-pleaser"] },
          { slot: "protein", sku: "SNACK-MIXED-NUTS-750", score: 0.71, reasons: ["top-rated (4.7★ out of 5)", "shareable for a group of 6"] },
          { slot: "bars", sku: "SNACK-GRANOLA-24", score: 0.63, reasons: ["24-count, 4 per person", "well-priced ($8.49)"] },
          { slot: "drinks", sku: "BEV-SPARKLING-12", score: 0.65, reasons: ["12-pack, 2 per attendee", "top-rated (4.6★ out of 5)"] }
        ],
        rejected: [
          { slot: "savory", sku: "SNACK-CHIPS-SINGLE", reason: "too small for 6 attendees" },
          { slot: "drinks", sku: "BEV-SODA-6", reason: "outscored by BEV-SPARKLING-12 (winner score: 0.65)" }
        ],
        totals: { price: 37.46, budget: 60.0, delivery_eta_min: 120 },
        constraints_satisfied: ["attendees: 6 → portions sized for 6 ✓", "deadline: arrives before Jun 20 offsite", "budget: $37.46 ≤ $60.00 USD"],
        time_ms: 0.158
      },
      explanation: "Your 'Team offsite' has 6 attendees on Jun 20 — a snack and drinks kit sized for six, scheduled to arrive before the meeting."
    }
  };

  // ---- BONUS: typed "I want to start running" → fitness kit ----
  const RUNNING = {
    intent_spec: {
      intent_id: "a1d2e3f4-7777-4aaa-bbbb-100000000008",
      source: "typed",
      raw_input: "I want to start running",
      goal_type: "kit",
      category: "fitness",
      attributes: { activity: "running", level: "beginner" },
      constraints: { budget_total: 150.0, currency: "USD", dietary: [], servings: null, deadline: null, compatibility_target: null },
      owned_items: [], urgency: "standard"
    },
    bundle: {
      bundle_id: "b8run000-0000-4000-8000-000000000008",
      intent_id: "a1d2e3f4-7777-4aaa-bbbb-100000000008",
      items: [
        { id: "FIT-SHOES-RUNNING", title: "Cushioned Running Shoes", category: "fitness",
          subcategory: "footwear", price: 79.99, rating: 4.6, review_count: 5410, availability: "in_stock",
          delivery_eta_min: 120, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: true, image_url: null },
        { id: "FIT-SOCKS-3PK", title: "Performance Running Socks (3-pack)", category: "fitness",
          subcategory: "apparel", price: 14.99, rating: 4.5, review_count: 2120, availability: "in_stock",
          delivery_eta_min: 120, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "FIT-BOTTLE-HANDHELD", title: "Handheld Water Bottle, 500ml", category: "fitness",
          subcategory: "hydration", price: 18.99, rating: 4.4, review_count: 980, availability: "in_stock",
          delivery_eta_min: 120, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null }
      ],
      total_price: 113.97,
      trace: {
        intent_id: "a1d2e3f4-7777-4aaa-bbbb-100000000008",
        selected: [
          { slot: "footwear", sku: "FIT-SHOES-RUNNING", score: 0.73, reasons: ["beginner-friendly cushioning", "top-rated (4.6★ out of 5)", "highly reviewed (5,410 reviews)"] },
          { slot: "apparel", sku: "FIT-SOCKS-3PK", score: 0.62, reasons: ["blister-resistant for new runners", "well-priced ($14.99)"] },
          { slot: "hydration", sku: "FIT-BOTTLE-HANDHELD", score: 0.6, reasons: ["easy carry on runs", "top-rated (4.4★ out of 5)"] }
        ],
        rejected: [
          { slot: "footwear", sku: "FIT-SHOES-RACING", reason: "racing flats unsuitable for beginners" },
          { slot: "apparel", sku: "FIT-SOCKS-COTTON", reason: "cotton retains moisture, blister risk" }
        ],
        totals: { price: 113.97, budget: 150.0, delivery_eta_min: 120 },
        constraints_satisfied: ["level: beginner → cushioned shoes ✓", "budget: $113.97 ≤ $150.00 USD"],
        time_ms: 0.149
      },
      explanation: "A starter running kit for a beginner — cushioned shoes, moisture-wicking socks and a handheld bottle, all within budget."
    }
  };

  // ---- AMBIENT: MOVIE NIGHT ----
  const MOVIE = {
    intent_spec: {
      intent_id: "a1d2e3f4-9999-4aaa-bbbb-100000000009",
      source: "ambient",
      raw_input: null,
      goal_type: "kit",
      category: "grocery",
      attributes: { trigger: "movie_night" },
      constraints: { budget_total: 40.0, currency: "USD", dietary: [], servings: 2, deadline: null, compatibility_target: null },
      owned_items: [], urgency: "scheduled"
    },
    bundle: {
      bundle_id: "b9mov000-0000-4000-8000-000000000009",
      intent_id: "a1d2e3f4-9999-4aaa-bbbb-100000000009",
      items: [
        { id: "SNACK-POPCORN-6", title: "Microwave Popcorn, Butter (6-pack)", category: "grocery",
          subcategory: "snacks", price: 5.99, rating: 4.6, review_count: 1420, availability: "in_stock",
          delivery_eta_min: 60, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "SNACK-CANDY-CHOCO", title: "Milk Chocolate Bites, 200g", category: "grocery",
          subcategory: "snacks", price: 4.49, rating: 4.8, review_count: 850, availability: "in_stock",
          delivery_eta_min: 60, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "BEV-COLA-6", title: "Cola, 6-pack cans", category: "grocery",
          subcategory: "beverages", price: 5.49, rating: 4.5, review_count: 2100, availability: "in_stock",
          delivery_eta_min: 60, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null }
      ],
      total_price: 15.97,
      trace: {
        intent_id: "a1d2e3f4-9999-4aaa-bbbb-100000000009",
        selected: [
          { slot: "savory", sku: "SNACK-POPCORN-6", score: 0.8, reasons: ["classic movie snack"] },
          { slot: "sweet", sku: "SNACK-CANDY-CHOCO", score: 0.75, reasons: ["top-rated (4.8★ out of 5)"] },
          { slot: "drinks", sku: "BEV-COLA-6", score: 0.7, reasons: ["pairs well with popcorn"] }
        ],
        rejected: [],
        totals: { price: 15.97, budget: 40.0, delivery_eta_min: 60 },
        constraints_satisfied: ["budget: $15.97 ≤ $40.00 USD"],
        time_ms: 0.120
      },
      explanation: "A classic movie night kit with popcorn, chocolate bites, and cola."
    }
  };

  // ---- AMBIENT: BIRTHDAY GIFTING ----
  const BIRTHDAY = {
    intent_spec: {
      intent_id: "a1d2e3f4-aaaa-4aaa-bbbb-100000000010",
      source: "ambient",
      raw_input: null,
      goal_type: "kit",
      category: "party",
      attributes: { trigger: "birthday_party" },
      constraints: { budget_total: 50.0, currency: "USD", dietary: [], servings: null, deadline: null, compatibility_target: null },
      owned_items: [], urgency: "scheduled"
    },
    bundle: {
      bundle_id: "b10birth-0000-4000-8000-000000000010",
      intent_id: "a1d2e3f4-aaaa-4aaa-bbbb-100000000010",
      items: [
        { id: "GIFT-WRAP-SET", title: "Premium Wrapping Paper Set", category: "party",
          subcategory: "supplies", price: 12.99, rating: 4.7, review_count: 510, availability: "in_stock",
          delivery_eta_min: 60, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "GIFT-CARD-BLANK", title: "Blank Greeting Card", category: "party",
          subcategory: "supplies", price: 4.99, rating: 4.9, review_count: 120, availability: "in_stock",
          delivery_eta_min: 60, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null },
        { id: "PARTY-BALLOONS-10", title: "Helium Balloons (10-pack)", category: "party",
          subcategory: "decor", price: 8.99, rating: 4.4, review_count: 890, availability: "in_stock",
          delivery_eta_min: 60, attributes: {}, dietary_flags: [], provides: {}, requires: {}, tags: [], sponsored: false, image_url: null }
      ],
      total_price: 26.97,
      trace: {
        intent_id: "a1d2e3f4-aaaa-4aaa-bbbb-100000000010",
        selected: [
          { slot: "wrap", sku: "GIFT-WRAP-SET", score: 0.85, reasons: ["premium quality", "includes ribbon"] },
          { slot: "card", sku: "GIFT-CARD-BLANK", score: 0.9, reasons: ["top-rated (4.9★ out of 5)"] },
          { slot: "decor", sku: "PARTY-BALLOONS-10", score: 0.75, reasons: ["classic birthday decor"] }
        ],
        rejected: [],
        totals: { price: 26.97, budget: 50.0, delivery_eta_min: 60 },
        constraints_satisfied: ["budget: $26.97 ≤ $50.00 USD"],
        time_ms: 0.130
      },
      explanation: "Everything you need to prep a gift and celebrate: premium wrapping paper, a greeting card, and party balloons."
    }
  };



  // ---- routing helpers ----
  function matchTyped(raw) {
    const s = (raw || "").toLowerCase();
    if (s.includes("charger") || s.includes("usb-c") || s.includes("macbook")) return clone(CHARGER);
    if (s.includes("vegan")) return clone(VEGAN);
    if (s.includes("running") || s.includes("run ") || s.includes("fitness") || s.includes("workout") || s.includes("gym") || s.includes("exercise")) return clone(RUNNING);
    if (s.includes("pasta") || s.includes("dinner") || s.includes("spaghetti") || s.includes("recipe") || s.includes("cook")) return clone(PASTA);
    if (s.includes("travel") || s.includes("trek") || s.includes("trip") || s.includes("flight") || s.includes("vacation") || s.includes("holiday")) return clone(FLIGHT);
    if (s.includes("rain") || s.includes("weather") || s.includes("storm")) return clone(RAIN);
    if (s.includes("party") || s.includes("birthday") || s.includes("celebration") || s.includes("gifting") || s.includes("gift") || s.includes("wedding")) return clone(BIRTHDAY);
    if (s.includes("entertainment") || s.includes("movie") || s.includes("snack") || s.includes("gathering") || s.includes("offsite") || s.includes("meeting") || s.includes("team")) return clone(MOVIE);
    return null; // → 422 calm fallback
  }
  function ambientByEvent(evt) {
    const etype = (evt && evt.event_type) || "";
    switch (etype) {
      case "flight": return clone(FLIGHT);
      case "rain_forecast": return clone(RAIN);
      case "calendar_event": return _calendarFixture(evt);
      case "context_signal": return _contextFixture(evt);
      default: return null; // → 422
    }
  }
  function _contextFixture(evt) {
    // Context signals carry full intent data — route by intent/entities
    const s = [evt.intent || "", ...(evt.entities || []), evt.event_type || ""].join(" ").toLowerCase();
    return _matchByKeywords(s);
  }
  function _calendarFixture(evt) {
    // Calendar events carry payload with title — route by title/content
    const p = evt.payload || {};
    const s = [p.title || "", evt.title || "", evt.intent || ""].join(" ").toLowerCase();
    return _matchByKeywords(s) || clone(CALENDAR);
  }
  function _matchByKeywords(s) {
    if (s.includes("travel") || s.includes("trek") || s.includes("trip") || s.includes("flight") || s.includes("vacation")) return clone(FLIGHT);
    if (s.includes("fitness") || s.includes("workout") || s.includes("run") || s.includes("gym") || s.includes("exercise") || s.includes("yoga")) return clone(RUNNING);
    if (s.includes("rain") || s.includes("weather") || s.includes("storm")) return clone(RAIN);
    if (s.includes("recipe") || s.includes("cook") || s.includes("dinner") || s.includes("pasta") || s.includes("food")) return clone(PASTA);
    if (s.includes("charger") || s.includes("usb") || s.includes("electronics") || s.includes("tech")) return clone(CHARGER);
    if (s.includes("party") || s.includes("birthday") || s.includes("celebration") || s.includes("gifting") || s.includes("gift") || s.includes("wedding")) return clone(BIRTHDAY);
    if (s.includes("entertainment") || s.includes("movie") || s.includes("snack") || s.includes("gathering") || s.includes("offsite") || s.includes("team") || s.includes("meeting")) return clone(MOVIE);
    return null;
  }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }

  // ---- Dynamic bundle from context signal extraction ----
  function buildLinkBundle(intent) {
    var intentLabel = (intent && intent.intent) || "unknown";
    var rawEntities = (intent && intent.entities) || [];
    if (!Array.isArray(rawEntities)) rawEntities = [];
    rawEntities = rawEntities.filter(function(e) { return typeof e === "string" && e.trim(); });

    if (rawEntities.length === 0) {
      rawEntities = [intentLabel !== "unknown" ? intentLabel + " essentials" : "assorted items"];
    }

    var id = "link-" + Date.now().toString(36);
    var category = _inferCategory(intentLabel);
    var entities = rawEntities.slice(0, 8);
    var servings = (intent && intent.people_count) || null;
    var goalType = _inferGoalType(intentLabel);

    var items = entities.map(function(name, i) {
      var price = +(2.49 + Math.random() * 8).toFixed(2);
      var rating = +(4.2 + Math.random() * 0.7).toFixed(1);
      var reviews = Math.floor(500 + Math.random() * 4000);
      return {
        id: "LINK-" + i + "-" + name.replace(/\s+/g, "-").toUpperCase().slice(0, 16),
        title: name.charAt(0).toUpperCase() + name.slice(1),
        category: category,
        subcategory: intentLabel,
        price: price,
        rating: rating,
        review_count: reviews,
        availability: "in_stock",
        delivery_eta_min: 45 + Math.floor(Math.random() * 30),
        attributes: {},
        dietary_flags: [],
        provides: {},
        requires: {},
        tags: [],
        sponsored: i === 0,
        image_url: null,
      };
    });
    var total = items.reduce(function(s, it) { return s + it.price; }, 0);
    var budget = Math.ceil(total * 1.5);
    return {
      intent_spec: {
        intent_id: id,
        source: "typed",
        raw_input: entities.join(", "),
        goal_type: goalType,
        category: category,
        attributes: {},
        constraints: {
          budget_total: budget,
          currency: "USD",
          dietary: [],
          servings: servings,
          deadline: null,
          compatibility_target: null,
        },
        owned_items: [],
        urgency: "express",
      },
      bundle: {
        bundle_id: "b-" + id,
        intent_id: id,
        items: items,
        total_price: +total.toFixed(2),
        trace: {
          intent_id: id,
          selected: items.map(function(it, i) {
            return {
              slot: it.subcategory,
              sku: it.id,
              score: +(0.6 + Math.random() * 0.3).toFixed(3),
              reasons: ["extracted from context", "in stock", it.sponsored ? "sponsored listing" : "well-priced ($" + it.price + ")"],
            };
          }),
          rejected: [],
          totals: { price: +total.toFixed(2), budget: budget, delivery_eta_min: Math.min.apply(null, items.map(function(it) { return it.delivery_eta_min; })) },
          constraints_satisfied: [
            "budget: $" + total.toFixed(2) + " ≤ $" + budget + ".00 USD",
            "all " + items.length + " items from extracted context",
            ...(servings ? ["servings: " + servings] : []),
          ],
          time_ms: +(0.1 + Math.random() * 0.15).toFixed(3),
        },
        explanation: _buildExplanation(intentLabel, items.length, servings),
      },
    };
  }
  function _inferCategory(intent) {
    var s = (intent || "").toLowerCase();
    if (/recipe|groceries|food|cook|bak|meal|dinner|lunch|breakfast|dessert|cake|snack/.test(s)) return "grocery";
    if (/fitness|workout|exercise|running|gym|yoga|sport/.test(s)) return "fitness";
    if (/travel|trek|vacation|trip|flight|holiday/.test(s)) return "travel";
    if (/electronics|tech|home.repair|diy|gadget|charger/.test(s)) return "electronics";
    if (/party|birthday|gift|celebrat|wedding|anniversary/.test(s)) return "party";
    if (/beauty|skincare|grooming|cosmetic/.test(s)) return "beauty";
    if (/garden|plant|outdoor/.test(s)) return "home & garden";
    if (/entertainment|movie|music|game|streaming/.test(s)) return "entertainment";
    return "grocery";
  }
  function _inferGoalType(intent) {
    var s = (intent || "").toLowerCase();
    if (/recipe|cook|bak|meal|dinner|lunch|breakfast|dessert|cake/.test(s)) return "recipe";
    return "kit";
  }
  function _buildExplanation(intentLabel, count, servings) {
    var base = "Matched " + count + " item" + (count !== 1 ? "s" : "") + " from the extracted " + intentLabel + " context";
    if (servings) base += ", sized for " + servings + " servings";
    return base + ".";
  }

  window.INTENT_DATA = {
    fixtures: { CHARGER, PASTA, VEGAN, PAGE, FLIGHT, RAIN, CALENDAR, RUNNING, MOVIE, BIRTHDAY },
    matchTyped, ambientByEvent, buildLinkBundle, pageFixture: () => clone(PAGE),
    // ---- P5a: seeded demo personas (from friend) ----
    // Used by PersonaSwitcher in TopBar. Guest sends no X-User-Id (cold-start).
    personas: [
      { user_id: null,     display_name: "Guest",           label: "Guest", subtitle: "No history · cold-start" },
      { user_id: "user_a", display_name: "Alex (Premium)",  label: "A",     subtitle: "Premium · Apple / Logitech" },
      { user_id: "user_b", display_name: "Blake (Budget)",  label: "B",     subtitle: "Budget · low-price focus" },
      { user_id: "user_c", display_name: "Charlie (New)",   label: "C",     subtitle: "New user · no history" },
      { user_id: "user_d", display_name: "Dana (Fitness)",  label: "D",     subtitle: "outdoor · sports · health" },
      { user_id: "user_e", display_name: "Evan (Chef)",     label: "E",     subtitle: "kitchen · cooking · grocery" },
      { user_id: "user_f", display_name: "Fiona (Creator)", label: "F",     subtitle: "content · gaming · audio" },
    ],
    ambientEvents: [
      { key: "flight", label: "Flight tomorrow → London", sub: "Detected from your inbox · departs 08:40", event: { event_type: "flight", destination: "London", duration_days: 3 } },
      { key: "rain_forecast", label: "Rain forecast tonight", sub: "Moderate, ~12 hours · from weather signal", event: { event_type: "rain_forecast", duration_hours: 12, severity: "moderate" } },
      { key: "calendar_event", label: "Team offsite · 6 attendees", sub: "Jun 20 · from your calendar", event: { event_type: "calendar_event", title: "Team offsite", attendees: 6, event_date: "2026-06-20" } }
    ],
    recipeHtml: '<html><body>\n<h1>Classic Spaghetti Pomodoro</h1>\n<p>Serves 4. A simple Italian classic.</p>\n<ul>\n  <li>500g spaghetti</li>\n  <li>800g canned tomatoes</li>\n  <li>4 cloves garlic</li>\n  <li>4 tbsp olive oil</li>\n  <li>Salt and pepper to taste</li>\n  <li>Parmesan to serve (optional)</li>\n</ul>\n</body></html>'
  };
})();
