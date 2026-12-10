1. Executive Summary
"Akhir El-Yom" ( آخراليوم ) is an AI-powered hyper-local marketplace platform designed to tackle two
major socio-economic issues simultaneously: declining consumer purchasing power driven by persistent
retail inflation, and severe commercial waste across the food, retail, and pharmaceutical sectors. Every
day, large quantities of wholesome products—including bakery items, prepared meals, produce,
confectioneries, dairy, beverages, and non-prescription wellness items—reach near-expiration and are
written off because they lack rapid liquidation channels.
The platform acts as a smart aggregator linking local commercial merchants directly with value-seeking
consumers. Utilizing continuous algorithmic discount adjustments (dynamic time-decay pricing), Akhir
El-Yom progressively reduces item prices as expiration approaches, enabling rapid liquidation while
preserving merchant cost recovery.
Core Value Proposition (Win-Win-Win Model)
Strategic Vision: Transform daily inventory write-offs into residual revenue streams for merchants,
provide high-value affordable goods to consumers, and advance municipal sustainability.


2. Preliminary Market Survey & Benchmark Analysis
Global market statistics highlight food waste as a major economic inefficiency. According to the UNEP
Food Waste Index Report (2024), over 1.05 billion tonnes of food are wasted annually, with retail and
food service accounts representing over 28% of total volume. In emerging markets, inflationary pressure
has reduced household real income by 15%–35% over recent operating cycles, inflating demand for
discounted essentials.

2.1 Global Benchmark Matrix
Platform Core Model Pricing Mechanism Market Regional Focus
Too Good To Go Mystery Bag surprise surplus sales
Fixed ~67% flat discount Europe & North America
Karma Itemized surplus listing from cafes/bakeries
Fixed 50% discount Nordics & UK
Flashfood Grocery store near-expiration items
Fixed 50% discount North America(US/Canada)

2.2 Strategic Market Gap & Key Differentiator
Existing solutions rely on static, blanket discount rates or mystery bags. Akhir El-Yom introduces
continuous AI dynamic time-decay pricing, itemized listing transparency, integrated hyper-local 3PL
delivery, and expansion into non-food perishables (pharmaceutical care products and cosmetics).


3. State-of-the-Art Analysis & AI Mechanics

1. Algorithmic Yield Management: Dynamic Time-Decay Pricing Model:
The platform calculates real-time pricing using a continuous decay function: P(t) = P_base * [ (1 - D_min)
- (D_max - D_min) * ( (T_total - t) / T_total )^gamma ], where P_base is the original price, t is remaining
hours to expiration, D_min and D_max represent minimum/maximum discount bounds, and gamma
controls the acceleration curve based on real-time item demand.

2. Automated Stock Entry: Computer Vision Merchant Listing Tool:
Utilizing lightweight Vision Transformers (ViT), merchants capture photos of surplus stock. The vision
engine automatically classifies items, suggests baseline quantities, verifies freshness parameters, and
pre-populates product titles.

3. Merchant Analytics: Predictive Inventory Waste Engine:
Time-series forecasting models analyze historic sales, day-of-week trends, weather inputs, and local foot
traffic to predict end-of-day surplus stock levels, allowing merchants to adjust prep volumes in advance.
