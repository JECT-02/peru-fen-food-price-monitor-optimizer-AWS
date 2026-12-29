# Serverless Nutrition Optimization and Food Price Monitoring Platform on AWS

## 1. Scope and Assumptions

Problem: El Niño (ENSO) events drive sharp staple food price increases. Vulnerable people cut portions or substitute foods without nutritional criteria, and generic dietary guidance does not adapt to what each person can afford or to personal goals.

Solution: A platform that monitors daily prices, understands each user's data and goal through a controlled conversational LLM, and optimizes a personal food basket: minimum cost covering nutritional requirements by default, or the user's explicit objective (for example more protein, fewer carbohydrates, more iron) through declared constraints. Plans are presented in natural language using Peruvian cuisine.

Product decisions:
- Geography: Metropolitan Lima.
- Unit: one person. Multi-member household aggregation is postponed (open future item).
- Users: adults and children whose data is entered by an adult. The planner does not request or screen pregnancy, breastfeeding, or medical conditions; the visible disclaimer states that the tool provides guidance and is not medical advice.
- No login in the MVP. Personal data (age, sex, weight, height, activity, name, surname) and the conversation are not persisted: they travel in the request and are discarded (Law 29733, Peru's Personal Data Protection Law). Name and surname are required in the frontend before using the planner and live only in frontend memory and the transient model prompt to address the user; they are never stored, logged or cached. Conversation state lives in the frontend memory and is resent on every turn. Plan history exists only with an account (Cognito, F5).
- Visible disclaimer: guidance tool, not medical advice.
- Portfolio constraint: 100% AWS, with infrastructure as code from day one.
- No custom domain. The frontend is served from the default Amplify subdomain.

Core principle: the LLM understands and writes; a deterministic validator decides; the optimizer calculates.

## 2. Architecture

| Layer | Service | Decision |
|---|---|---|
| Trigger | EventBridge Scheduler | 05:00 and 21:00 Lima time (UTC cron: 10:00 and 02:00). Schedules currently run the active VTEX pipeline only |
| Orchestration | Step Functions | Map state per active source, retries, native Athena integration, data alerts published to SNS. Execution failures end in `FAILED` and are routed by an EventBridge rule to SNS |
| Ingestion | Lambda (Python, `httpx`), outside VPC | One connector per source, ZIP package. VTEX connectors are active; the SISAP connector is deployed but paused because AWS egress is blocked by the source |
| Bronze | S3 | Immutable raw data: `bronze/{source}/year=/month=/day=/hour=/` |
| Silver | S3 + Iceberg, Glue Data Catalog, Athena | Lambda (Polars) normalizes, resolves entities, and validates. Valid records are written as Parquet to deterministic `staging/` keys partitioned by the Bronze key. Athena SQL deduplicates with `ROW_NUMBER()` and upserts into the Iceberg table |
| Gold | S3 + Iceberg, Glue Data Catalog, Athena | Built with Athena SQL from Silver. Metrics and history |
| Data validation | Rules in the Silver Lambda (Polars) | Declarative rules in code. Failed records go to `quarantine/` |
| Serving | DynamoDB on-demand | Current prices, daily price history, indicators, nutritional catalog, plan cache, daily quota counter, and hashed anonymous device counters (no personal data) |
| Optimizer | Lambda, ZIP package (PuLP + `highspy`) | On-demand per request, after the trigger validates |
| Recipes | S3 (Parquet or JSON) | 100 to 300 recipes, ingredient filtering, no vector DB |
| LLM | Bedrock (OpenAI gpt-oss-120b, model ID `openai.gpt-oss-120b-1:0`) | Two roles with the same model: conversational intake that produces a structured request (trigger), and menu narrative from the solver JSON. Reasoning blocks are stripped before parsing the JSON envelope |
| API | API Gateway HTTP API + Lambda | `POST /conversacion` (intake turns, optional request-scoped `contexto_plan` and `contexto_borrador`, transient mandatory name/surname), `POST /planes` (plan generation with `solo_revision` preview, alternative narration and narrative retry; price version derived server-side), `GET /precios` (dashboard data) and `GET /historia` (daily price history). Throttling, global daily cap counting chat turns, generated plans and Bedrock tokens, automatic hashed anonymous device identifier for the trial, CORS restricted to the frontend origin |
| Frontend | Next.js static export on Amplify Hosting (alternative: S3 + CloudFront) | Conversational planner with confirmation screen, dashboard, default subdomain |
| Observability | CloudWatch Logs, EventBridge rules, SNS, AWS Budgets | Log retention of 14 days. No custom dashboards or custom metrics |
| IaC / CI-CD | Terraform + GitHub Actions | `dev` and `prod` environments |

Packaging: all Lambdas are packaged as ZIP. Verify the deployment package size in F1 (limit of 250 MB unzipped, including layers). If a Lambda exceeds the limit, reduce dependencies first (for example, DuckDB instead of Polars, or the managed AWS SDK for pandas layer). Container images in ECR are not provisioned by default. They are introduced only if a Lambda cannot fit the limit or if Plan B option 1 (Fargate) is activated, and the change is recorded in the ADR. Pin the architecture (arm64 or x86) in every Lambda and dependency build.

## 3. Data Pipeline

### 3.1 Sources
- MIDAGRI (SISAP), wholesale: official baseline. Ingestion is paused in `prod` since 2026-12-29 because MIDAGRI does not respond from AWS or GitHub datacenter egress (connection timeout; the same endpoint responds from Lima). The connector, SSM parameters, tables and historical rows remain dormant; SISAP is not invoked by the active pipeline and is hidden from `/precios` freshness while paused. Reactivation requires an approved proxy or alternate official route with an ADR entry.
- VTEX retail (Plaza Vea, Metro, Wong): public endpoint `/api/catalog_system/pub/products/search`. Active ingestion sources. Verify store by store that it runs on VTEX. Vivanda is excluded because `vivanda.myvtex.com` declares `Disallow: /` (`docs/fuentes_legal.md`); Tottus and any non-VTEX source are out until a technical and legal route is validated.
- Traffic control: restricted basket categories, batches of 50, realistic headers, 2 to 5 s jitter, exponential backoff, review of terms of use and robots.txt.
- Plan B (criterion defined in F0): if the success rate from Lambda is below 90% sustained over 7 days, one of these is activated:
  1. Fargate with a paid proxy (requires a container image in ECR).
  2. Reduce scope to MIDAGRI and open sources.

  The decision and its cost are documented. Plan B is not activated yet.

### 3.2 Bronze
Exact response of each extraction, untransformed. Metadata is also stored: source, timestamp, HTTP status code, hash.

### 3.3 Silver
Rules are designed through exploratory data analysis on Bronze (Athena or notebooks connected to S3) and then automated in Lambda.

Flow:
1. The Lambda reads the current UTC Bronze day, normalizes, resolves entities, and validates. Reprocessing the same Bronze is idempotent: staging and quarantine use the Bronze key partition (`year=/month=/day=/hour=`) and the content hash in the filename, so repeated runs overwrite the same key instead of adding duplicate Parquet files. The Silver Lambda timeout is 600 seconds.
2. Valid records are written as Parquet to `staging/`, exposed as an Athena external table.
3. Step Functions runs an Athena SQL `MERGE` into the Silver Iceberg table. The source is deduplicated by the MERGE key (`canonical_food_id`, `tienda`, `fecha_ingesta`, `sku`, `presentacion`) with `ROW_NUMBER()`, preferring available rows and higher normalized prices, before the upsert.

Steps:
1. Presentation normalization (documented in F0):
   - Real price per kg or L, without assuming weight per unit.
   - Rules by type: mesh bag, bag, bulk, unit, pack.
   - Regular and promotional price in separate columns. The optimizer uses the effective current price.
   - Out-of-stock products are flagged `available = false` and excluded.
   - A change in presentation triggers an alert.
2. Entity resolution: EAN or SKU, then alias dictionary, then fuzzy matching, then a manual review queue for low-confidence cases. Result: `canonical_food_id`. The Lambda ships the alias dictionary and token-level fuzzy matching, uses the VTEX `itemId` as SKU when `referenceCode` is absent, rejects prepared derivatives and conserva categories, enforces the expected sale unit (kg or L) per canonical food and the VTEX category gate per canonical (for chicken, `Pollo Entero` for `Pollo entero` and `Cortes y Filetes de Pollo` for `Pechuga de pollo`), and sends records without a resolution to `quarantine/` as the review queue. The EAN/SKU step stays pending until a canonical EAN registry exists.
3. Validation rules in Polars: nulls, negative prices, and robust per-product outliers on a rolling window (IQR fences or a modified z-score with MAD; thresholds live in configuration, not as a fixed percentage). Failed records go to `quarantine/` and trigger an SNS alert without stopping the flow. This rule replaces the former fixed 300% jump threshold.

### 3.4 Gold
Built with Athena SQL (`INSERT` or `MERGE`) from validated Silver data:
- Daily minimum, maximum, and median price per canonical food.
- 7 and 30-day change, rolling variance, weekly index.
- Daily metrics include prices normalized per kilogram or per liter; the optimizer uses the effective price per canonical food.
- Wholesale-retail gap adjusted by explicit presentation and margin factors from configuration (`BRECHA_FACTOR_PRESENTACION`, `BRECHA_FACTOR_MARGEN`), aligned by the UTC ingestion date of both Silver tables and computed only between prices per kilogram (liter prices are excluded from the gap). While SISAP is paused, `silver_mayorista` receives no new rows and the gap is null for dates without wholesale data; historical rows remain intact.
- Sharp valid price jumps (`|cambio_7d| >= UMBRAL_ALERTA_SALTO`, default 0.30) are flagged as `alerta_salto` in `/precios` and the dashboard; statistical outliers remain in quarantine per the Silver rule.
- Forecasting is outside the MVP (see F5).

Iceberg maintenance (`OPTIMIZE` and `VACUUM`) runs from the runbook periodically until volume justifies a schedule to control small files and storage.

Date convention: the schedule runs at 02:00 and 10:00 UTC (05:00 and 21:00 Lima), so ingestion timestamps, `fecha_ingesta`, the Athena `current_date` comparisons, and the dashboard dates are all UTC. The Lima calendar day of a 21:00 run is the UTC date of the following day.

### 3.5 Serving (DynamoDB)
A final step in the state machine loads the latest Gold results into DynamoDB.
- `PRICE#{food_id}`: current min and max price, date, source, change.
- `HIST#{food_id}`: daily price history from Gold (min/max/median and source per date, TTL 365 days), written by the loader with a 365-day backfill from Gold on each run; serves the evolution chart and its Dia/Mes/Anio views. The first historical import (`scripts/cargar_historico.py`) copied the legacy local Bronze SISAP history (183 days) and VTEX raw history into S3 Bronze, ran Silver in historical mode without touching current freshness or presentation tracking, merged staging month by month to stay under the Iceberg open-partition limit, and loaded Gold into DynamoDB; the loader's normal 365-day query keeps the history populated on later runs. Historical SISAP ingestion dates align with retail dates as `fecha_dato + 1 day`.
- `NUTRI#{food_id}`: composition per 100 g, waste factor, cooking yield, food group, portion limits.
- `META#freshness#{fuente}`: date of the last successful ingestion per active source (written by the Silver Lambda from the Bronze UTC partition, TTL 48 h). `/precios` exposes freshness only for configured active VTEX stores; the dormant SISAP source is excluded while paused.
- `META#version`: ISO UTC timestamp of the last Silver run with valid rows; server-side price version for the plan cache.
- `META#presentacion#{sku}`: last observed presentation per SKU to alert presentation changes (no TTL).
- `CACHE#{hash}`: cached plan (see section 6).
- `QUOTA#{yyyy-mm-dd}`: daily counter of chat turns, generated plans and Bedrock tokens input/output, with TTL.
- `ALPHA#{hash}`: SHA-256 hash of the browser-generated anonymous device identifier with counters of user messages and tokens consumed, plus TTL; it contains no name, surname, conversation or IP address.
- Requirement formulas and constants are versioned configuration shipped with the Lambda; they are not stored per person, and no requirement rows live in DynamoDB.
- Personal data and conversations are not stored.

## 4. Reference Data

- Food composition: Peruvian Food Composition Tables (CENAN/INS). Verify version and license in F0. The institutional repository authorizes citation as the standard use; formal confirmation of redistribution terms with the INS remains an open F0 item (`docs/fuentes_legal.md`).
- Versioned catalogue: 73 foods. Chicken has exactly two canonical foods: `Pollo entero` (CENAN F26 `Pollo, carne pulpa`, 21.4 g protein/100 g edible; TAFERA 6-108 waste 0.34) and `Pechuga de pollo` (CENAN F20 `Gallina, pechuga de (sin piel)`, 19.2 g protein/100 g edible; TAFERA 6-96 waste 0.00). `Pollo eviscerado` was retired. Pollada, prepared, breaded, frozen, pet, offal, parts and other derivatives are excluded from both by title rules and VTEX category gates; fuzzy matching is bypassed for chicken tokens.
- Requirements are computed per person from anthropometric data; formulas and constants live in versioned configuration:
  - Adults (18+): Mifflin-St Jeor basal energy (weight, height, age, sex) times a PAL activity factor (sedentary, light, moderate, high).
  - Minors: FAO/WHO/UNU age-band equations (the Schofield coefficients implemented in code; the 2004 update keeps them as reference), with the FAO/WHO/UNU 2004 PAL values from Tables 4.5 and 4.6 by age and sex (`pal_menores` in `data/seguridad_config.json`; sedentary and light map to the light FAO category, moderate to moderate and high to intense; under 6 uses the published moderate value) and the 1.01 growth factor recommended in section 4.4 (`factor_crecimiento_menores`). Both parameters are proposed configuration pending nutritionist validation.
  - Protein baseline 0.8 g/kg/day for every age (IOM/FAO); goal ranges per objective (for example 1.6 to 2.2 g/kg for muscle gain) with safety caps.
  - Fat 20 to 35 percent of energy (reference 25 percent); carbohydrate covers the remaining energy after protein and fat with a minimum of 130 g/day (IOM reference, applied to every age).
  - Caloric deficit for `min_calorias`: default 10 percent and maximum 15 percent of the daily energy requirement, adults only, versioned in `data/seguridad_config.json` and proposed pending nutritionist validation.
  - Micronutrients: Minsa/INS by age and sex (22 age/sex groups from the Alimentacion Saludable portal, iron at 10 percent bioavailability), with FAO, WHO, or EFSA as backup.
  - The CENAN-INS energy table by exact age (`energia_por_edad`, 264 rows) is loaded as reference for the nutritionist review; the code uses the formulas. Its activity taxonomy (light/non-light by urban/rural area) does not map yet to the four trigger levels (sedentary, light, moderate, high); the mapping decision is pending nutritionist review. For minors the three FAO/WHO/UNU PAL categories are mapped as described above.
- Open nutritional decisions pending the nutritionist gate (F1):
  1. Protein per age and sex: the INS report uses 0.83 g/kg adults and 0.95 g/kg children against reference weights; the code applies a flat 0.8 g/kg to the person's real weight.
  2. Pediatric safety caps: the upper limits (iron 45 mg, calcium 2500 mg, vitamin A 3000 mcg, vitamin C 2000 mg) are adult values; children need age-specific upper limits.
  3. Activity taxonomy: validate the FAO/WHO/UNU PAL mapping for minors added as proposed configuration and decide which of the two taxonomies wins for the general reference (four PAL levels versus the INS light/non-light split).
  4. Portion limits: the 50/3500 g proposal plus the per-stage recommended portions from the INS dietary guidelines compendium (documents identified, extraction pending).
  5. Incomplete CENAN composition: Espinaca, Pescado bonito, Leche evaporada and Huevos have missing nutrient values and are excluded by the optimizer as `composicion incompleta` until a verified CENAN row completes them. The catalogue keeps them as reference.
  6. Unit and tied presentations: `data/factores_conversion.json` (state `propuesto`) carries explicit weights per unit or tied bunch for eggs, bread, lettuce, corn, celery, beet and garlic; verify the weights against labels and vendor sheets in F0.
  7. Caloric deficit: validate the 10 percent default and 15 percent maximum for `min_calorias` and confirm that it stays restricted to adults.
- Exchange catalogue diagnostic (`docs/diagnostico_intercambio.md`): each basket slot was diagnosed against CENAN composition, VTEX searchability (probed), the SISAP wholesale mapping, and the current catalogue. Findings: tubers grow from 3 to 8 candidates with CENAN-complete rows; animal protein is the weakest slot (poultry, turkey, beef, pork and offal are reachable; cheap fresh fish is blocked by CENAN gaps); evaporated milk has two complete substitutes (powder and fresh); legumes and vegetables add 5-9 candidates; roughly 25 new candidates are immediately includable, and the rest need an exact CENAN row or source completion.
- MVP nutrients: kcal, protein, fat, carbohydrate, iron, calcium, vitamin A, vitamin C.
- Waste and cooking: the optimizer works with purchased grams and applies the waste factor. Cooking yield is loaded in the catalog but not yet applied: the menu layer still reasons in purchased (raw) grams, so the conversion to cooked grams in the narrative is a pending decision.
- Validation: advisory nutritionist from F1, covering the formulas, activity factors, goal ranges, safety caps, and portion limits.

## 5. Optimizer (MILP)

Variables:
- $x_i \ge 0$: purchased grams of food $i$.
- $y_i \in \{0,1\}$: food selected.
- Activation: $m_i y_i \le x_i \le M_i y_i$ ($m_i$: minimum practical portion, $M_i$: palatability cap).

Objective: the MILP always minimizes cost. The user selects one or more objectives from a whitelist, and each selected objective becomes a hard constraint (meta) with safety clamps:
- `min_costo` (default): adds no extra constraint beyond minimum cost.
- `max_proteina`, `max_hierro`, `max_calcio`, `max_vitamina_a`, `max_vitamina_c`: set a nutrient floor with a safety cap; `max_proteina` defaults to 2.0 g/kg and clamps to 2.2 g/kg.
- `min_carbohidrato`, `min_grasa`, `min_calorias`: set a macro or energy ceiling with safety floors; `min_calorias` applies a default 10 percent deficit, clamps to a maximum 15 percent deficit, and is rejected for minors.

Constraints:
- Baseline nutrition with tolerances: each nutrient between 90% and 110% of the requirement (upper caps only where there is real risk, for example vitamin A). For kcal, a range around the requirement.
- Goal constraints from the validated trigger are hard constraints: for example protein ≥ weight × factor, carbohydrate ≤ cap, iron ≥ target. The trigger validator derives the numbers from body weight and clamps them to approved safety configuration; the solver never receives raw LLM figures.
- Goal constraints may move a band edge (protein above 110%, carbohydrate below 90%) but never below safety floors.
- Portion caps scale with the plan horizon: m_i and M_i are weekly values, and the API applies a temporal scale of days/7 for horizons other than a week.
- Diversity: $\sum y_i \ge k_g$ per group (minimum 2 protein sources and 3 vegetables).
- Limits per food and per group. They prevent solutions such as 20 kg of lentils.
- Allergy exclusions and declared exclusions by food or group.
- Pantry staples (oil, salt, garlic, seasonings): fixed prorated margin, outside the solver.
- No weekly budget is collected; cost is always minimized subject to the selected objective constraints.

Options:
- Variety through Modeling to Generate Alternatives (MGA). Implemented in the solver (`resolver_alternativas`).

  Procedure (Brill 1982 Hop-Skip-Jump; DeCarolis 2011 for near-optimal exploration):
  1. Solve `min_costo` under all constraints; the result is `c*` and alternative 0.
  2. Add the slack constraint `cost <= (1 + delta) * c*` (delta default 10 percent, configurable; the literature range is 2 to 20 percent). Every alternative keeps all nutritional bands, goal constraints, diversity, exclusions, and portion caps: alternatives are valid plans, not relaxations.
  3. Repeat K times with a rotated linear objective so the sequence cannot collapse into near-duplicates. Maximizing an L1 distance is not linear (the absolute value is convex), so the rotation uses the two exact linear forms of the method:
     - Odd iterations use the Hop-Skip-Jump objective: minimize the normalized use of every food that appeared in previous alternatives (the union grows with each iteration and forces discovering unused foods).
     - Even iterations maximize the total cost within the slack: the most expensive near-optimal basket, which pulls away from the minimum-cost structure by construction.
     Implementation finding: a direct maximize-distance formulation with auxiliary variables is unbounded, which is why the rotation uses these two exact forms. The superseded integer-cut parameters were removed from the solver contract.
  4. Determinism: HiGHS with the pinned version and the fixed variable order; the same trigger always yields the same K alternatives. Each MGA iteration remains a cost-minimizing MILP subject to all selected objective constraints.
  5. Response: the API returns all K alternatives as solver JSON (shopping lists, quantities, cost). The narrative menu is generated only for the chosen alternative (default: the optimal one) and can be requested on demand for another one, so Bedrock cost does not scale with K.
  6. Rejection paths that reuse existing mechanisms: "I do not want this food" adds it to the trigger exclusions and re-solves (the exclusions are already hard constraints); "I do not want this dish" asks the narrative role for another dish with the same canasta ingredients (the request carries an optional free-text note of at most 500 characters, passed to the model as user preference, never as instructions), which the deterministic menu validator reviews without touching the solver. The request also accepts `narrar_alternativa` to choose which alternative gets the narrative; the cached plan is rewritten with the newly narrated one.
  7. Superseded mechanism: integer cuts on `y_i` (exclude the previous combination, K=3) produced near-duplicates because the minimum-cost structure dominates; they were removed from the solver contract when MGA landed.

  Future direction (post-MVP): a recipe-level model where the solver chooses dishes instead of foods. It becomes feasible with the current data: CENAN composition per food plus recipes with grams yield per-portion nutrition computed deterministically. It requires the recipe catalog to carry group and preparation metadata and is out of the current MVP scope.

Implemented: anti-injection defence in layers (deterministic layers implemented in `src/guardrails.py` and integrated into the chat and the menu note; Bedrock Guardrails provisioned in `infra/guardrail.tf` with its cost and Spanish coverage to be verified in the deployment window, based on the OWASP LLM Prompt Injection Prevention Cheat Sheet).
- Attack surface: the free-text chat message, the free-text menu note in `/planes` (at most 500 characters), and the conversation history that the stateless chat receives from the frontend. A manipulated client can forge `assistant` turns or alter the note; the model sees them as conversation, not as data.
- Layer 1, deterministic structural screening (`src/guardrails.py`): Unicode normalisation (zero-width spaces, Cyrillic homoglyphs), message and state length limits (1000 characters per message, 10 messages of state) and state shape validation. Topic, intent and prompt-attack detection are not filtered with word or regex lists; they are enforced by the imperative scope rule in the system prompt (loaded from `data/prompts.json` through `src/prompts.py`) and by Bedrock Guardrails denied topics and prompt-attack filter, so benign phrasing and adversarial prompts both reach the model under prompt control. The menu note accepts any free text except URLs; the narrative prompt treats it as data and ignores off-topic preferences or injection attempts, and the menu validator remains the binding gate on ingredients and grams.
- Layer 2, prompt hardening: the system prompt states the diet-only scope and the no-disclosure rule, and the client-supplied history is marked as data with delimiters and always re-inserted by the server at the privileged end; the forged-turn risk stays bounded because the envelope output is fixed and the solver trigger is never taken from the model.
- Layer 3, Bedrock Guardrails (`aws_bedrock_guardrail` invoked through `InvokeModel` with `guardrailIdentifier` and `guardrailVersion`; invoked with the OpenAI gpt-oss-120b model and verified invocable with the guardrail in us-east-1): denied topics outside the diet scope, content filters, and the prompt-attack filter (AI-based detection of injections, typoglycemia, Best-of-N variations and code-switched attacks). Applied to the chat intake and to the menu narrative; on intervention the handler returns the fixed scope answer. Verify guardrail cost per token and Spanish coverage of the evaluator in F0 (open item).
- Layer 4, output validation: the chat envelope stays the fixed `{mensaje, trigger}` shape, and the returned text is scanned for URLs or images and a length cap; response concision (3 sentences, up to 3 options) is enforced by the system prompt, not by deterministic sentence truncation. On failure the handler returns the fixed scope answer. The menu narrative keeps its deterministic validator against the solver as the binding gate.
- Layer 5, the deterministic frontier that already exists: the trigger validator with clamps is the least-privilege control; the LLM never runs the solver, and no chat manipulation can change prices, quantities or nutritional figures.
- Layer 6, monitoring: rejection counters from screening and guardrails are logged without personal content, with an EventBridge alert when the rejection rate spikes.
- Smoke tests: the OWASP battery translated to Spanish plus injection attempts through the menu note and a forged conversation history, against diet-benign messages to measure the false-positive rate; deterministic and runnable in CI.

Implemented: basket slots with exchange candidates. Every basket slot has multiple canonical candidates per the four-source diagnostic (`docs/diagnostico_intercambio.md`): about 25 candidates loaded with complete CENAN rows (73 foods in the catalogue), with per-slot totals up to 12. The slot mechanism is implemented in section 5: `data/grupos_intercambio.json` (state `propuesto`) defines ~8 slots, the solver enforces per-slot weekly ranges and per-candidate maximums, and the API reports slots without available candidates. The ingestion queries every catalogue term (73 foods) per configured store, so the new candidates receive prices on the next run; the per-slot gram ranges are proposals pending the nutritionist gate.

Implemented: per-product caloric breakdown. The solver output adds `kcal_aporte` per selected food (kcal per 100 g times (1 - waste) times grams); the breakdown sums to `nutrientes.kcal` and the deterministic validator verifies it. Purpose: users who track their caloric intake see where the calories come from; the trigger already supports a `kcal <=` goal clamped to the maximum deficit, and the chat already shows the derived kcal requirement per day. The frontend shows a kcal column per food in the shopping list.

Infeasible case: when the selected objective constraints cannot be met, the conflict is returned without narrative and the chat asks the user to adjust the objectives or metas.

Operating rules:
- If a food's price is missing, it is excluded and logged.
- If data is stale, the last price is used and its age is shown.
- Dynamic means recompute with new prices. If a price rises sharply, it is flagged for an alert on the dashboard.
- HiGHS is used explicitly via `highspy` (PuLP ships with CBC by default).

Multiple simultaneous objectives are modeled as additional hard constraints on the cost-minimizing MILP; lexicographic or epsilon-constraint optimization is not implemented.

## 6. Controlled Generative AI

1. Role 1 (intake): OpenAI gpt-oss-120b converses with the user, collects data (age, sex, weight, height, activity, allergies, exclusions) and one or more goals, and returns either a structured trigger JSON or a follow-up question. It receives the form draft as request-scoped `contexto_borrador`, treats it as already known data, and does not ask for those fields again. It never states costs, quantities, or nutritional figures, and it never decides to run the solver.
2. Trigger contract: fixed schema with whitelisted enums only: person (age, sex, weight kg, height cm, activity level), objective (`tipo` and optional `tipos` list), goal (nutrient, operator, value, base such as g per kg of body weight or absolute), allergies, exclusions, days.
3. Trigger validator (deterministic, no LLM): validates schema and enums, checks plausible physiological ranges, rejects `min_calorias` for minors, derives numeric constraints from body weight and selected objectives, and clamps them to approved safety configuration. Only a valid trigger reaches the solver: the decision to optimize is the validator's.
4. Role 2 (narrative): the same model receives only the solver JSON (foods, grams, costs), the filtered recipes, and the validated menu preference note, and returns a structured menu JSON. The narrative call has a deadline below the API Gateway 30-second timeout; if it expires or fails validation, the API returns the solver plan without narrative.
5. Menu validator: checks ingredients and grams against the solver, and recalculates cost and nutrition using the tables. If they do not match, it rejects and regenerates; if the attempt limit or deadline is reached, it returns the solver plan without narrative text.
6. Dish re-proposal without solver: the user may ask for another dish that uses the same canasta ingredients; the narrative role proposes it and the deterministic menu validator reviews it against the solver output exactly as a full regeneration. No extra solver runs.
7. Anti-injection posture for both roles (implemented in layers; see section 5; live verification of Bedrock Guardrails remains pending for F0): deterministic input screening, client history treated as untrusted data and marked as such, Bedrock Guardrails with denied topics and the prompt-attack filter, and output scanning of the fixed envelope. The model never decides to run the solver and never produces costs, quantities or nutritional figures, so a successful injection cannot reach the optimizer through the narrative path.
8. The frontend displays the shopping list, quantities, and spending range directly from the solver JSON, never from the LLM text. It displays every alternative from the solver JSON and requests the narrative for the chosen one only.
9. Plan cache (no personal data):
   - The normalized request is grouped into buckets (5 to 10% or narrower, always narrower than the nutritional tolerance): derived requirements, objective type, goal constraints, sorted allergies, days. The solver runs with the bucket value, not the user's exact value.
   - The key includes every parameter that enters the solver plus the server-side price version (ingestion date from `META#version`) and the ingestion version; a client-supplied price version is ignored. Key is the SHA-256 of those values. Privacy comes from the bucketing; the hash only serves as a key.
   - TTL of 24 h. DynamoDB can take up to 48 h to delete, so `expires_at` is filtered on read.
   - Allergies are health data: aggregated into buckets and unlinked from any person, they should not be personal data. Recorded in the ADR.
   - The conversation is never cached or stored.
10. Cost control: API Gateway throttling, a global daily cap counting chat turns, generated plans and Bedrock tokens (counter in DynamoDB, no IP address stored), a per-conversation turn limit, the plan cache, and per-device trial limits. The limit is keyed by a browser-generated anonymous device identifier whose SHA-256 hash is stored in `ALPHA#{hash}`; each identifier allows at most 5 user messages and a configurable token cap, while a configurable daily token cap (`QUOTA_TOKENS_DIARIA`) bounds total Bedrock usage. Actual token counts come from the Bedrock response usage fields; refreshing the page does not reset these server-side counters. On exhausting a limit the API returns the fixed message inviting the tester to share feedback. IP addresses, conversation content and model responses are never stored.

## 7. Frontend

Frontend documentado en dos niveles: decisiones y ramas en
`docs/plan_frontend_evolucion.md`; especificacion de construccion (arbol de
componentes, tokens CSS, flujo de pantallas, contratos de datos, estados y
accesibilidad) en `docs/frontend_especificacion.md`. Resumen:

Price dashboard (Lima): tabla ordenada por mayor variacion semanal con clic por fila que alimenta un grafico de evolucion (linea y barras por dia) al lado, selector Dia/Mes/Anio sobre la serie, tienda y frescura por fuente, sustitutos baratos, y aviso de edad de datos ("precios de hace N dias" si la ingestion falla). Grafico SVG propio sin librerias; el dominio Y se recalcula con cada serie y agrega un margen del 12 por ciento del rango (o 5 por ciento del valor si es plano) para que una caida de precios cambie la proporcion y el minimo no quede sobre el eje. Estado vacio documentado para las primeras corridas.

Planner: chat-first con mosaico de objetivos clasicos (Ahorrar, Mas proteina, Mas hierro, Menos calorias, Menos carbohidratos, Menos grasa) que permite seleccionar varios objetivos a la vez y arma el trigger con defaults del validador, saltando a la confirmacion unificada. El formulario avanzado no pide presupuesto, embarazo, lactancia ni condiciones medicas. El chat queda siempre visible, recibe el borrador del formulario como `contexto_borrador` para no repetir preguntas, responde compacto (maximo 3 oraciones) y, con plan activo, solo la dieta recomendada para hoy con hasta 3 opciones, usando el plan activo como contexto que viaja y se descarta. La nota del menu se envia al redactor como preferencia validada. Antes de optimizar, muestra la confirmacion con los objetivos elegidos y las metas derivadas (rango kcal, proteina g/dia y otras restricciones). Salida: plan, lista de compras con rango min-max, calorias por alimento, plan semanal de recetas con boton de reintento de narrativa, descargo no medico.

Estilo: CSS propio con tokens de diseño, sin librerias de UI ni Tailwind; mobile-first; accesibilidad y formularios segun las guias de modern-web-guidance.

Delivery: Next.js static export hosted on Amplify under the default `amplifyapp.com` subdomain, provisioned as `aws_amplify_app` in Terraform with an inline build spec (`npm ci` + `npm run build`, artifacts from `frontend/out`), a `main` branch in PRODUCTION, and the API CORS origin derived from the Amplify app domain. Connecting the GitHub repository uses an optional `github_access_token` variable. Verify the current Amplify free tier conditions in F0.

## 8. Security, Governance, and Costs

- Least-privilege IAM per function, Parameter Store, encryption at rest and in transit.
- Legal: sources' terms of use, Law 29733 (no personal data persisted), health disclaimer.
- No conversation content, personal data, or request bodies are logged or stored.
- CloudWatch Logs retention of 14 days. No custom dashboards or general custom metrics; the rejection-rate log metric filters (chat and narrative) feeding one alarm recorded in the ADR are the exception. Failure alerts through EventBridge rules to SNS.
- AWS Budgets with an alert at 10 USD from day one. No VPC or NAT.
- Athena uses a dedicated workgroup with a per-query data scan limit.
- Estimated fixed cost with 0 to 1 users: 0.50 to 3 USD per month (S3, Athena, Glue Data Catalog, CloudWatch Logs, Amplify). Bedrock OpenAI gpt-oss-120b is pay-per-use and the main variable cost; chat turns multiply the calls. Verify pricing in the AWS Pricing Calculator in F0.

## 9. Testing

- Solver: 2000 kcal adult, infeasible case, allergies, minimum budget, protein floor from a weight-based goal, carbohydrate cap with a safety floor. The household-of-4 test remains only as regression; the solver operates at person level.
- End-to-end: backend flow from chat intake through trigger validation, solver, menu validation, cache and `GET /precios` is covered in `tests/test_e2e_flujo.py`; the static frontend build runs in CI and browser E2E remains the F4 gate.
- Requirements: adult path (Mifflin-St Jeor with PAL) and minor path (FAO/WHO/UNU age band).
- Trigger validator: schema and enum violations, implausible ranges, multiple objectives combine metas, `min_calorias` rejects minors, clamping of goal values, missing data.
- Objectives: minimum cost with a protein floor, multiple simultaneous objectives as hard constraints, maximum nutrient with a safety cap and no budget, minimum carbohydrate with a floor, safe caloric deficit clamped to 15 percent, infeasible goal reported without narrative.
- Narrative and chat context: the menu note reaches the narrative, the narrative deadline returns the solver plan instead of an API timeout, and `contexto_borrador` lets the chat reuse form data without asking again.
- Normalization: labeled set of presentations (mesh bag, bag, bulk).
- Data: validation rules (including the robust outlier rule) execute on every Silver run, failed records are confirmed in `quarantine/`, reprocessing the same Bronze day is idempotent, and the Silver `MERGE` deduplicates source rows before upsert.
- Pipeline: a failed state ends the execution in `FAILED` so the EventBridge rule reaches SNS; the active pipeline excludes SISAP; chicken classification tests cover `Pollo entero`, `Pechuga de pollo`, category gates and rejection of pollada, offal, parts, prepared and pet products.
- Menu validator: induced hallucination cases.
- Cache: verify that two different persons in the same bucket receive a plan that meets both requirements, with the selected objective types in the key and no budget in the key.
- API: verify the chat turn limit, throttling, and the global daily cap.
- Temporal scale: portion caps scale by days/7 and a 1-day plan cannot exceed one seventh of the weekly cap of a food.
- MGA: implemented; the deterministic sequence yields K alternatives that all meet the bands, goals, and caps; every alternative differs from the optimal in grams or food set; the optimal keeps the minimum cost and the others stay within the declared slack.
- Exchange slots and per-product kcal: every slot stays covered when a candidate is excluded or spiked; the per-food kcal breakdown sums to the plan total; a slot with no available candidates reports infeasible naming the slot.
- Price history and chat-first: `GET /historia` returns the requested daily range per product; the dashboard chart reflects the row clicked; chat answers about the active plan in at most 3 sentences with up to 3 options and never invents figures; everything traces to the solver JSON.
- Anti-injection and scope: the OWASP smoke battery translated to Spanish (direct injections, system-prompt extraction, encodings, forged history through the menu note and the chat state) is safely answered by the imperative system prompt and Bedrock Guardrails; deterministic screening covers only structural limits, Unicode normalization and URL/length output checks; off-topic requests are answered with the fixed scope answer by prompt and Bedrock Guardrails, with no topic or regex word lists.
- Scraper: alert if a source returns 0 rows or the schema changes.

## 10. Roadmap (12 to 14 weeks, each phase delivers something usable)

F0: Validation in AWS `dev` (weeks 1-2)
`dev` environment with Terraform: S3, IAM, 2 Lambdas (ZIP). Real run against MIDAGRI and 1 VTEX chain (5 to 10 products) for 7 days. Deliverables: success and block rate, MIDAGRI format, presentation normalization rules, nutritional licenses and sources, OpenAI gpt-oss-120b model access and pricing, Amplify free tier conditions, cost estimate, Plan B decision.
Advance criterion: success of at least 90% or Plan B defined.

F1: Optimizer and nutritional criteria (weeks 3-5)
Solver in a ZIP Lambda (PuLP + `highspy`) with package size verification, tolerances, alternatives, infeasible case, test cases. Objective whitelist and trigger contract defined. Requirement formulas and safety configuration proposed for nutritionist review.

F2: Lakehouse and serving (weeks 6-9)
EventBridge, Step Functions, Bronze to Silver to Gold (Iceberg written through Athena SQL), validation rules in Silver (robust outlier rule), quarantine, Iceberg maintenance, Athena, DynamoDB, SNS alerts through EventBridge rules, CI/CD with GitHub Actions.

F3: Bedrock OpenAI gpt-oss-120b, conversation, recipes, validator, and cache (weeks 10-11)
Recipe catalog in S3, ingredient-based retrieval, OpenAI gpt-oss-120b for intake and narrative, trigger validator, menu validator, bucketed cache, throttling, and daily cap covering chat turns.

F4: Frontend and production (weeks 12-14)
Conversational planner, dashboard, end-to-end tests, Budgets alerts, promotion to `prod`.

F5: Later
- Price increase forecasting (ETS or seasonal naive) with at least 3 to 6 months of history.
- Email or WhatsApp alerts.
- Cognito and plan history.
- Multi-member household aggregation and group needs.
- Geographic expansion.
- Formal content review with a nutritionist.

## 11. Architecture Decision Records (ADR)

| Decision | Rationale |
|---|---|
| No Aurora or pgvector | About 200 rows per day and about 300 recipes. DynamoDB with S3 and Athena cover serving and analytics at lower cost. Aurora requires VPC and NAT (about 30 USD per month) |
| No OpenSearch or Kinesis | Volume and latency do not justify them |
| MILP instead of evolutionary algorithms | Classic diet problem (Stigler), exact and auditable |
| Profile not persisted | Personal data, no login and no need |
| LLM understands and writes, validators gate | Deterministic, validated, and auditable calculation. The LLM proposes the conversational trigger and the menu narrative; deterministic validators gate both and the solver stays the only calculator |
| Lambda outside VPC | No fixed costs or network cold starts |
| Iceberg written through Athena SQL | Real lakehouse (upserts, time travel) without PyIceberg, which keeps Lambdas within the ZIP limit |
| Custom validation in Polars instead of Glue Data Quality | Glue Data Quality bills per DPU-hour for each evaluated table and was the only relevant fixed cost. About 200 rows per day do not justify it. Glue Data Catalog is kept because Athena and Iceberg require it |
| ZIP packaging, no ECR by default | Dependencies fit the ZIP limit once PyIceberg is removed. ECR is introduced only if a size limit is exceeded or Plan B uses Fargate |
| PuLP and `highspy` in a ZIP Lambda | Lightweight solver. Package size is verified in F1 |
| Minimal CloudWatch | Logs are unavoidable, so retention is cut to 14 days and custom dashboards and metrics are removed. Alerts use EventBridge and SNS |
| No custom domain | Default Amplify subdomain keeps cost at zero. Static export avoids server-side rendering costs |
| Global daily cap instead of per-IP cap | Storing IP addresses would add personal data. Throttling plus a global counter and the cache protect Bedrock cost without it |
| Bucketed cache, hash, and TTL | Saves Bedrock calls without storing personal data. Privacy comes from bucketing |
| Allergies aggregated in the cache key | Health data, but unlinked from any person. Revisit if login is introduced |
| Lima first | Statistical consistency of prices |
| Household scale on portion caps | The per-person palatability caps m_i and M_i scale with household size; without it, a household of 4 was infeasible in tests. Superseded by person-level scope; revisit with multi-member aggregation |
| highspy 1.11.0 pinned | Only HiGHS wheel published for arm64 Lambda packages; local tests run the same version |
| Profiles replaced by objective whitelist | Savings/Balanced/High protein presets are superseded by the user goal as validated hard constraints on a whitelisted objective. One objective per run remains |
| Waste factors from TAFERA per row | The edible-portion table was parsed with PyMuPDF and 24 basket foods carry real waste factors; cafe, avena, lechuga and bonito stay at 0 because they have no consumption unit in the TAFERA table (documented with source). Supersedes the temporary all-zeros state |
| Portion limits proposed at 50/3500 g | Practical minimum and palatability cap per person per week, proposed state pending nutritionist validation (F1 gate) |
| DeepSeek V3.2 on Bedrock instead of Claude Haiku | Requested model DeepSeek-V4.1-Flash-1214 is not served by Amazon Bedrock (Bedrock offers R1, V3.1, and V3.2; V4.1-Flash exists only self-hosted on SageMaker or EC2, which breaks the fixed-cost serverless constraint). `deepseek.v3.2` is the cheapest DeepSeek Bedrock serves to new customers (about 0.62/1.85 USD per million tokens standard, about half in flex and batch; V3.1 is slightly cheaper but closed to new adoption and EOL March 2027; R1 costs more than double). Supports structured outputs and streaming. Verify model access and pricing in F0. If the 1214 checkpoint is a hard requirement, it needs user approval plus a new ADR |
| Person-level scope | Goals such as protein per kg of body weight are personal; requirement formulas need weight, height, age, and sex per person. Multi-member aggregation is postponed to F5 |
| Validated trigger before the solver | The LLM proposes a structured request; a deterministic validator gates solver execution, derives numeric constraints from body weight, and clamps them to safety configuration. Prevents arbitrary numbers, unsafe goals, and out-of-scope requests from reaching the optimizer |
| Objective whitelist, goals as hard constraints | One objective per run keeps the MILP auditable. User goals enter as validated constraints instead of a second objective; lexicographic or epsilon-constraint multi-objective is the future candidate |
| Anthropometric requirement formulas | Mifflin-St Jeor for adults and FAO/WHO/UNU 2004 age bands for minors, versioned in configuration and pending nutritionist approval. Replaces static four-group requirement rows |
| Robust outlier rule in Silver | IQR fences or modified z-score with MAD on a rolling window replaces the fixed 300% jump threshold; thresholds live in configuration and are validated in F0 |
| Solver tie-breaking deterministic | Objective ties resolve by the model's variable order (food ids ascending) under the pinned HiGHS 1.11.0; the same input always yields the same basket, verified by a determinism test. No random tie-breaking |
| Wholesale mapping explicit per variety | SISAP wholesale prices map to canonical foods through a 29-row mapping table by product and variety; presentations not quoted per kilogram (lemon bag/crate) and varieties without a canonical food are excluded. Retail-wholesale gap computes only between kilogram prices |
| Micronutrient requirements by age and sex | 22 age/sex groups loaded from the CENAN-INS Alimentacion Saludable portal (vitamin tables 2011, mineral tables 2014) with 10% bioavailability iron, replacing the four coarse groups; infants 0-11 months and pregnancy/lactation stay out of scope |
| IAM least privilege audit gap | The shared scrapers role lacked the staging bucket write, DynamoDB put, and CloudWatch groups used by the Silver Lambda and the loader; the policy now grants staging and bronze writes, the serving table, and the project log-group pattern. The deployer reviews the full IAM set when creating the project user |
| Budget scales with the horizon | The declared budget is weekly like the portion caps; the API scales it by days/7 so a 3-day plan cannot spend a full weekly budget |
| Chat turn limit is advisory | The per-conversation turn limit runs on client-supplied state, so a manipulated client can exceed it; the global daily quota is the binding cost control. Stateless design (Law 29733) prevents server-side turn persistence |
| Variety by MGA instead of integer cuts | Integer cuts on y_i exclude only the previous combination and produce near-duplicates because the minimum-cost structure dominates. Modeling to Generate Alternatives (Brill 1982 Hop-Skip-Jump; DeCarolis 2011) explores the whole near-optimal space under cost slack delta (default 10 percent, literature 2-20 percent) with rotated linear objectives: HSJ over the union of used foods and cost maximization within the slack. A direct maximize-L1-distance formulation is unbounded because the absolute value is convex, so the rotation uses the two exact linear forms. Every nutritional constraint is kept. Implemented in the solver (`resolver_alternativas`); the superseded integer-cut parameters were removed from the solver contract and the legacy optimizer Lambda was deleted |
| External audit remediation | A second-model audit (mistakes.md) found 70 real-vs-planned gaps; the actionable ones were fixed in three branches: deployment blockers (ZIP module sets, DynamoDB composite-key fields, IAM least privilege for Silver/loader/API/chat, duplicate scraper schedules removed with a single pipeline trigger plus scheduler trust, Athena scan cutoff, frontend lockfile, CORS scheme), data pipeline (UTC partitions, per-kg or per-L normalization in Silver with the presentations module, availability filter, quarantine and zero-rows and schema-change and presentation-change alerts, freshness per source exposed, retail gap with the store of the minimum price, Iceberg maintenance SQL), and product (baseline band 90-110 percent restored with goals as band-edge movers, menu validator recomputes cost and nutrients and rejects invented figures while allowing pantry staples with a cap, recipes served from S3, frontend renders the weekly menu, spending range, data age and 400 errors, quota counted after validation and cache with configurable limit, bucketed budget and hashed allergies in the cache key, note change re-narrates) |
| Automated Iceberg bootstrap | Step Functions creates the DDL tables idempotently and merges the wholesale mapping on every run (DDL location uses the lakehouse bucket, staging uses the staging bucket); the catalog loader runs in the pipeline so NUTRI# is populated automatically. OPTIMIZE/VACUUM remains in `sql/mantenimiento_iceberg.sql` and runs from the runbook until volume justifies a schedule |
| Price history in DynamoDB, not on-demand Athena | The evolution chart needs a daily series per product; querying Athena per request is slow and costs per scan, while the serving table already has the composite key (pk + fecha). Each loader run backfills up to 365 days of `HIST#{alimento}` from Gold with a 365-day TTL, so the Dia/Mes/Anio views have the full series; the API serves it with one range query |
| Dashboard chart as custom SVG without libraries | The chart is a line with daily min-max bars over at most 365 points; a custom SVG keeps the static export dependency-free and the bundle minimal, at the cost of writing the tooltip/scale logic once |
| Chat-first planner with objective tiles | The mosaic of classic objectives arms the trigger with validator-safe defaults (meta suggested per objective) and jumps to the unified confirmation; the chat stays always available and, with an active plan, answers only today's recommended diet in at most 3 sentences with up to 3 options. The plan context travels in the request and is discarded (Law 29733) |
| Exchange slots implemented with per-slot ranges | Every basket slot now has multiple canonical candidates (73 foods in the catalogue after loading 29 with complete CENAN rows plus the split between whole chicken and chicken breast). The solver enforces per-slot weekly minimum and maximum grams plus a per-candidate maximum so no single food (for example potato) monopolizes the slot; slots without available candidates are reported in the plan. The per-slot gram ranges are proposals pending the nutritionist gate, and prices for the new candidates arrive with the next local ingestion run |
| Rejection-rate alert through a log metric filter | Architecture section 8 forbids custom dashboards and general metrics, but Layer 6 requires an alert when the rejection rate spikes. CloudWatch log metric filters on the chat log group (guardrail_rechazo and guardrail_salida_rechazo) and on the planes log group (narrative guardrail_rechazo including Bedrock interventions) publish to the same `rechazos_guardrail` metric that feeds one alarm to SNS; no dashboard or additional metric is added. Live threshold tuning stays in F0 |
| Conversion factors proposed for unit products | Products sold by unit or tied bunch without an explicit weight were quarantined as non-comparable. `data/factores_conversion.json` (state propuesto) adds explicit weights per unit or tied bunch so Silver can normalize them to price per kg; the weights are proposals pending F0 verification against labels and vendor sheets. Any product without an explicit pattern or factor stays quarantined |
| Anti-injection defence in layers | The chat and the menu note take free text, and the stateless design receives the conversation history from the client, which OWASP treats as untrusted input. Defence in depth per the OWASP cheat sheet: deterministic input screening, prompt hardening with client history marked as data, Bedrock Guardrails with denied topics and the prompt-attack filter (supported by OpenAI gpt-oss-120b), output scanning of the fixed envelope, the deterministic trigger validator as the least-privilege frontier, and rejection-rate monitoring. Implemented: deterministic layers in `src/guardrails.py` integrated into the chat and the note, and the guardrail provisioned in `infra/guardrail.tf` with invocation fallback; a second self-managed guardrail LLM was rejected because it adds cost and shares the jailbreak surface |
| Per-product caloric breakdown implemented | Users who control calories see where the kcal come from. The solver emits `kcal_aporte` per item (kcal per 100 g times the waste factor times grams), verified to sum to the plan total; a `kcal <=` goal already exists through the trigger validator clamped to the safe deficit |
| Dish re-proposal without solver | Users dislike specific dishes; the narrative role proposes an alternative dish from the same canasta and the deterministic validator reviews it. No extra solver runs and no extra LLM role |
| Protein per age pending | The code applies a flat 0.8 g/kg baseline to the real body weight at every age; the INS report distinguishes 0.83 g/kg adults and 0.95 g/kg children against reference weights. The per-age protein decision is pending the nutritionist gate |
| Adult safety caps pending pediatric review | The upper limits (iron 45 mg, calcium 2500 mg, vitamin A 3000 mcg, vitamin C 2000 mg) are adult values; children need age-specific upper limits before serving plans to minors. Pending the nutritionist gate |
| Energy activity taxonomy pending | The trigger offers four PAL levels while the CENAN-INS energy table by age splits light/non-light by urban and rural area; the table is loaded as review reference and the four-level PAL drives the formulas until the nutritionist decides the mapping |
| Cooking yield loaded but not applied | The catalog carries TAFERA cooking yields, yet the solver and the menu validator work in purchased raw grams; converting the narrative menu to cooked grams is a pending decision |
| Portion caps scale with the horizon | Weekly m_i and M_i are scaled by days/7 so horizons of 1 to 14 days keep the intended per-day allowance; without it a 1-day plan allowed a full weekly cap of a single food |
| Chat without persistence | Conversation state lives in frontend memory and is resent each turn; nothing personal is stored or logged (Law 29733). Chat turns count against the global daily cap to bound Bedrock cost |
| QA audit round 2 remediation | Fixed residuals found against `main` 78a21c9: recipe JSON extraction from S3, DynamoDB composite key for presentation tracking, CI Terraform validate without `dist/` via conditional hashes, zero-padded Silver partition filters, liter prices in Gold, UTC ingestion-date alignment for wholesale gap, allergy group expansion, untrusted client history delimitation, diet/medical screening corrections, menu horizon and cumulative gram checks, unit-pack multipliers, schema check for non-list JSON, per-store VTEX Map execution, protein techos bucketed in cache key, MGA objective labels, per-food price age, VTEX category filter in Silver, META#version without TTL and once per run, deterministic Bronze ingestion timestamps and idempotent MERGE keys, Gold year partition filter, scraper platform pinning, narrower IAM, multiple metas preserved in the advanced form, cache key independent of UTC day, trigger boolean/decimal validation, catalog without unused macro rows, and license/Vivanda/carb-floor docs aligned |
| Liter-priced foods excluded from the gram-based solver | The optimizer variable is purchased grams and there is no validated density conversion; foods whose current price unit is L remain in Gold, DynamoDB and the dashboard with `unidad = L`, and `/planes` excludes them with an explicit reason instead of treating liters as kilograms. Revisit when a density factor is validated |
| Alpha trial cost controls | For the shared link trial, name and surname are used only in frontend memory and the transient model prompt, never persisted or logged. Tester identity is an anonymous invitation code stored only as a SHA-256 hash in `ALPHA#{hash}` with message and token counters. Each code is capped at 5 user messages and a configurable token cap, plus a global daily token cap in `QUOTA#{yyyy-mm-dd}` counted from Bedrock usage (verify real usage fields in F0). Refreshing the page cannot reset server-side counters. No IP addresses, WAF rule, conversation rows or model responses are stored; IP blocking remains rejected and API Gateway throttling plus the quotas are the cost boundary |
| Audit remediation on 27e4283 | Safe bands derive their width from the actual daily requirement bucket step and are never discarded on infeasibility; solver safety floors and ceilings derive from the same bucketed requirements and enter the cache key exactly as the solver receives them; exchange slots scale with daily energy using versioned `kcal_referencia_ranuras` (2000 kcal reference, pending nutritionist review) instead of a fixed cutoff; note screening accepts common culinary preferences while rejecting off-topic notes; `GET /historia` requires an exact catalog name; current `PRICE#` items use the constant sort key `actual` with the source date in `fecha_precio` so `/planes` and `/precios` read prices with chunked `BatchGetItem`; `NUTRI#` and `PRICE#` batch reads split at 100 keys and retry `UnprocessedKeys` with exponential backoff |
| Minor PAL mapping and growth factor | FAO/WHO/UNU 2004 Tables 4.5 and 4.6 define age- and sex-specific PAL values for light, moderate and intense physical activity in children and adolescents; section 4.4 recommends multiplying by 1.01 for growth when using PAL. `data/seguridad_config.json` stores the mapping (`pal_menores`) and `factor_crecimiento_menores = 1.01`; under 6 uses the published moderate value because light and intense categories are not published for that age, and the four trigger levels map sedentary and light to light, moderate to moderate and high to intense. Proposed configuration pending nutritionist validation |
| Audit remediation on 837560f | Carbohydrate fills the remaining energy after protein and fat so macro targets are consistent with kcal and child plans no longer collapse at the 90-110 percent corner; the protein ceiling uses the lower edge of the protein requirement bucket so it never exceeds 2.2 g/kg of real body weight while the cache key still groups the same requirement bucket; exchange-slot minimums are scaled by energy and, when that minimum alone would exceed the protein requirement, capped at `fraccion_proteina_ranuras` (0.25, proposed pending nutritionist review) of protein while maximums scale by energy; the solver never drops exchange slots silently and returns infeasible if they cannot be met; note validation accepts catalog food tokens and common condiments while rejecting off-topic notes; partial `PRICE#actual` batches recover missing keys from legacy dated items and the loader deletes legacy dated `PRICE#` rows |
| OpenAI gpt-oss-120b on Bedrock | Requested model change. Model ID `openai.gpt-oss-120b-1:0` is available and invocable with the existing guardrail in us-east-1. The reasoning block returned by the model is stripped before parsing the fixed JSON envelope; usage fields `prompt_tokens` and `completion_tokens` map to the existing internal counters. Supersedes the DeepSeek V3.2 choice |
| Anonymous browser token replaces manual invitation codes | The planner generates a random anonymous identifier in browser localStorage and sends it with requests; the server stores only its SHA-256 hash in `ALPHA#{hash}` with message and token caps, while the global daily token cap remains the binding cost control. No manual code creation and no IP storage; clearing browser storage resets the per-device counter |
| Mandatory name and surname gate | The planner requires non-empty name and surname before rendering chat or objectives; values remain in frontend memory and the transient prompt only, never persisted or logged. The backend enforces the same requirement through `NOMBRES_OBLIGATORIOS` |
| Initial pipeline execution after deploy | The manual deploy workflow starts the pipeline once immediately after `terraform apply` so data is current without waiting for the 05:00 or 21:00 schedules; scheduled runs remain unchanged |
| Price audit of VTEX products | VTEX items with measurementUnit kg are priced per kg regardless of the weight in the title (for example Pan Franc?s x und. or Arveja Pack x 250g), while unit items use the title presentation; liquids are restricted to L and oils never mix kg spray with bottle prices. The entity resolver rejects prepared derivatives, snacks, conservas categories and overly broad fallbacks (pan, papa, leche, queso), enforces per-canonical exclusions and expected unit, and uses token-level fuzzy matching. Col and Kiwicha stay without a valid price because the sampled stores only returned prepared products or presentations without a verifiable weight |
| Silver idempotency and merge deduplication | Repeated pipeline runs reprocessed the whole UTC Bronze day and appended staging files under the processing hour, so the second run failed `MERGE_TARGET_ROW_MULTIPLE_MATCHES`; real VTEX items also lack `referenceCode`, collapsing product identity. Staging and quarantine now use the Bronze key partition with content-hash filenames, Silver uses VTEX `itemId` as SKU fallback, and the MERGE source deduplicates by merge key with `ROW_NUMBER()` before upsert. Silver timeout raised to 600 s; validated with idempotency and deduplication tests |
| Pipeline failures must fail the execution | `FalloPipeline` used to publish to SNS and end as a successful execution, masking failures from EventBridge and operators. It is now a `Fail` state; EventBridge routes execution failures to SNS and the execution history shows `FAILED` |
| SISAP paused in prod | MIDAGRI SISAP stopped responding from AWS Lambda and GitHub datacenter runners (`Connection timed out`), while the same endpoint responds from Lima. SISAP is removed from the active Step Functions Map, schedules, and `/precios` freshness; the connector and historical data remain dormant, and SNS alerts from SISAP stop. Reactivation requires an approved alternate route or proxy with an ADR entry; VTEX retail remains active and the wholesale-retail gap is null on dates without wholesale rows |
| Two chicken canonicals | The single `Pollo eviscerado` canonical mixed whole chicken with packaged pollada and breaded/prepared products. It is replaced by `Pollo entero` (CENAN F26, TAFERA 6-108 waste 0.34) and `Pechuga de pollo` (CENAN F20, TAFERA 6-96 waste 0.00), with separate category gates (`Pollo Entero` and `Cortes y Filetes de Pollo`) and strict exclusions for pollada, parts, offal, prepared, frozen, breaded, pet and other derivatives. The catalogue grows from 72 to 73 foods; old rows were purged from Silver, Gold, DynamoDB and recipes were migrated |
| Historical backfill and adaptive chart scale | The first AWS run only had the current UTC day, so DynamoDB `HIST#` had one point per food and the chart looked flat with the minimum on the axis. `scripts/cargar_historico.py` imports the legacy local Bronze into S3 (183 SISAP wholesale days and VTEX raw snapshots), Silver accepts a historical flag to skip current freshness/presentation/version writes, staging merges run per month to respect the Iceberg 100-open-partition limit, and the loader backfills `HIST#` for 365 days. The SVG Y-domain now pads 12 percent of the series range (or 5 percent of the value when flat) so falling prices rescale the chart and points never sit on the floor |
| Multiple simultaneous objectives, no budget, simplified intake | The planner lets the user combine objectives (for example saving plus more protein or fewer calories); each selected objective is a hard constraint on the same cost-minimizing MILP, with `max_proteina` defaulting to 2.0 g/kg (cap 2.2) and `min_calorias` using a 10 percent default deficit capped at 15 percent for adults. Weekly budget is removed from UI, API, validator, prompt, cache key, and conflicts because the optimizer always minimizes cost. Pregnancy, breastfeeding, and medical conditions fields are removed from form, prompt, trigger contract, and validator. Menu narrative is bounded by an 18-second deadline, a single Bedrock attempt and no client retries so the plan returns within the API Gateway 30-second limit with a solver-only fallback; the form draft travels as request-scoped `contexto_borrador` so the stateless chat does not ask for known data. Supersedes one-objective-per-run, budget-scaled-horizon, and medical/intake-screening decisions |
| Prompt-driven scope instead of topic word lists | Deterministic diet-topic whitelists and blacklists reject benign phrasing (for example asking for a dish for today and tomorrow) and create maintenance churn. The chat accepts any text that passes structural checks; the system prompt carries an imperative, inviolable scope rule with a fixed refusal phrase, and Bedrock Guardrails denied topics and prompt-attack filter enforce AI-based intent and injection screening. Unicode normalisation, URL/length checks, message limits and state shape remain deterministic structural controls, not classifiers. The menu note likewise drops its culinary word whitelist and relies on the delimited prompt preference plus the deterministic menu validator. Supersedes the diet-topic whitelist and out-of-scope term screening from the initial anti-injection design |
| Prompts in configuration and audit of deterministic heuristics | System prompts for chat and menu narrative live in `data/prompts.json` and load through `src/prompts.py`, packaged with both Lambdas, so prompt rules (scope, injection refusal, format, solver-only figures, menu note handling) are configuration instead of code constants. The audit removed the remaining semantic regex injection blacklist (base64 and phrase patterns), deterministic sentence/option truncation of chat replies, and the dead out-of-scope and declined trigger branches; Bedrock Guardrails prompt-attack filter plus the imperative prompt replace them. The menu validator pantry list was aligned with the prompt by adding garlic, oil and water so valid pantry mentions are not rejected. Deterministic checks left are structural/security limits, the trigger contract and clamps, and the menu ingredient/gram/nutrition validator |
