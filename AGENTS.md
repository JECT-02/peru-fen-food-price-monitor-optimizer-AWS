## Project

Serverless platform on AWS that monitors daily staple food prices in Metropolitan Lima, understands each user's data and goal through a controlled conversational LLM, computes the minimum-cost personal food basket that covers nutritional requirements (or the user's explicit objective through validated constraints), and presents plans in natural language using Peruvian cuisine. The LLM proposes the conversational trigger and the narrative; the optimizer calculates; deterministic validators gate both.

## Source of Truth

- `Architecture.md` is the single source of truth for scope, architecture, phases, and decisions.
- Do not add services, features, or dependencies that `Architecture.md` does not include.
- If a task conflicts with `Architecture.md`, stop and ask the user before proceeding. Do not decide silently.
- Any approved deviation must be recorded as a new row in the Architecture Decision Records table of `Architecture.md`.
- When this file and `Architecture.md` disagree, report the inconsistency to the user and follow `Architecture.md` until it is resolved.

## Working Rules

1. Work step by step. Complete only what the user requests in the current message. Do not anticipate later phases or generate extra deliverables.
2. Before starting a task, state in one or two sentences what will be done and which phase it belongs to.
3. If requirements are ambiguous or missing, ask one concise question instead of assuming.
4. Keep responses short and direct. No filler, no summaries of what the user already knows.
5. Tone and formatting are strictly professional. No emojis, no decorative separators (such as lines of equals signs, asterisks, or dots), no informal language, in responses, documents, and commit messages.
6. Do not write comments in code. Express intent through clear names and small functions.
7. Do not invent data, URLs, endpoints, schemas, prices, nutritional values, or formula constants. If something must be verified, say so and list it as an open item.
8. Do not generate files that were not requested.

## Phase Gating

Work follows the roadmap phases in order. Do not start a phase until the previous phase meets its advance criterion.

| Phase | Scope | Advance criterion |
|---|---|---|
| F0 | Terraform dev environment (S3, IAM, 2 ZIP Lambdas). Seven-day real run against MIDAGRI and one VTEX chain for 5 to 10 products. Verify Amplify free tier conditions, OpenAI gpt-oss-120b model access and pricing, cost estimate | Success rate at or above 90 percent, or Plan B defined |
| F1 | Optimizer in a ZIP Lambda (PuLP with highspy) with package size verification, tolerances, alternatives, infeasible case, tests. Objective whitelist and trigger contract. Requirement formulas and safety configuration proposed for nutritionist review | Test cases pass and nutritionist review done |
| F2 | EventBridge, Step Functions, Bronze to Silver to Gold on Iceberg written through Athena SQL, validation rules in Silver (robust outlier rule), quarantine, Iceberg maintenance, DynamoDB, SNS alerts through EventBridge rules, GitHub Actions | Pipeline runs unattended with alerts |
| F3 | Recipes in S3, ingredient retrieval, OpenAI gpt-oss-120b intake and narrative, trigger validator, menu validator, bucketed cache, throttling, global daily cap counting chat turns | Validator rejects induced hallucinations and invalid triggers |
| F4 | Conversational frontend, guest mode and owner-created accounts (Cognito sign-in, profile and plan history persistence), planner, end-to-end tests, Budgets alerts, promotion to prod | End-to-end tests pass |
| F5 | Forecasting, alerts, multi-member household aggregation, geographic expansion, formal nutritionist review | Out of MVP scope |

Current phase: F4 in progress. Gates pending before closing F4: F0 deployment and 7-day validation in AWS (including live Bedrock Guardrails verification), F1 nutritionist review, browser end-to-end tests, guest and account access tests (Cognito JWT, persistence, quotas), Budgets alerts in AWS and promotion to `prod`. The backend end-to-end flow test is in `tests/test_e2e_flujo.py`; F2/F3 code is present in the repository and live pipeline validation remains tied to the F0 deployment window.

## Fixed Technical Decisions

- Cloud: 100 percent AWS. Infrastructure as code with Terraform. CI/CD with GitHub Actions. Environments: dev and prod.
- Lambdas run outside a VPC. Do not introduce VPC, NAT Gateway, Aurora, pgvector, OpenSearch, or Kinesis.
- Scheduling: EventBridge Scheduler at 05:00 and 21:00 Lima time, which is cron 10:00 and 02:00 in UTC.
- Orchestration: Step Functions with a Map state per source, retries, and native Athena integration. Data alerts are published to SNS. Execution failures are routed by an EventBridge rule to SNS.
- Ingestion: Python with httpx.
- Packaging: all Lambdas are ZIP packages. Verify the deployment package size in F1 against the 250 MB unzipped limit, layers included. If a Lambda exceeds the limit, reduce dependencies first. Do not provision ECR or container images unless a Lambda cannot fit the limit or Plan B option 1 (Fargate) is activated, and record the change in the ADR.
- Pin the architecture (arm64 or x86) in every Lambda and dependency build.
- Storage: S3 Bronze (raw, immutable). Silver and Gold are Iceberg tables registered in the Glue Data Catalog and queried with Athena.
- Iceberg writes go through Athena SQL (`INSERT` and `MERGE`). Do not add PyIceberg.
- Do not use Glue Data Quality, Glue ETL jobs, or Spark.
- Athena uses a dedicated workgroup with a per-query data scan limit.
- Serving: DynamoDB on-demand.
- Solver: PuLP with HiGHS through highspy. PuLP defaults to CBC, so HiGHS must be selected explicitly.
- LLM: Amazon Bedrock with OpenAI gpt-oss-120b, model ID `openai.gpt-oss-120b-1:0`, for both conversational intake and menu narrative. The model is available in `us-east-1` and invocable with the existing guardrail; reasoning blocks are stripped before parsing responses. Verify pricing in F0.
- Requirements are computed per person from anthropometric data with versioned configuration: Mifflin-St Jeor for adults with PAL activity factors, FAO/WHO/UNU (Schofield) age-band equations for minors, protein baseline 0.8 g/kg at every age, and Minsa/INS micronutrients for 22 age/sex groups (iron at 10 percent bioavailability). Constants and ranges pending nutritionist approval; open items: protein per age, pediatric safety caps, the activity taxonomy mapping against the INS energy table, and per-stage portion sources.
- Objectives: whitelist only, multiple objectives selectable at once. The solver always minimizes cost; each selected objective becomes a hard constraint (meta) derived and clamped by the trigger validator. `min_costo` (default); `max_proteina`, `max_hierro`, `max_calcio`, `max_vitamina_a`, `max_vitamina_c` with safety caps (`max_proteina` defaults to 2.0 g/kg, cap 2.2 g/kg); `min_carbohidrato`, `min_grasa` with safety floors; `min_calorias` with default 10 percent deficit, maximum 15 percent, adults only. No weekly budget is collected.
- Identity: two user types, guest and account. Guests use the planner without registration or name/surname; guest limits are keyed by a browser-generated anonymous device identifier whose SHA-256 hash lives in `ALPHA#{hash}` (5 user messages and a configurable token cap). Accounts live in a Cognito User Pool with self-signup disabled and are created only by the platform owner; account API routes use a Cognito JWT authorizer. Account users have no per-user or per-conversation message or token limit, and persist profile and plan history in DynamoDB under their Cognito subject.
- API: API Gateway HTTP API with guest routes `POST /conversacion` (intake turns, optional request-scoped `contexto_plan` and `contexto_borrador`, no name or surname required) and `POST /planes` (supports `solo_revision` preview, `narrar_alternativa` and `reintentar_narrativa`; price version derived server-side); account routes `POST /cuenta/conversacion`, `POST /cuenta/planes`, `GET/PUT /cuenta/perfil` and `GET /cuenta/planes` protected by the Cognito JWT authorizer; read routes `GET /precios` and `GET /historia`; throttling, a global daily cap counting chat turns, generated plans and Bedrock tokens, per-device guest limits through the automatic hashed anonymous device identifier, and CORS restricted to the frontend origin.

## Data Rules

- Bronze stores the exact source response untransformed, with metadata: source, timestamp, HTTP status code, hash. Path: `bronze/{source}/year=/month=/day=/hour=/`. Dates across the pipeline are UTC: the schedules run at 02:00 and 10:00 UTC, so `fecha_ingesta`, Athena `current_date` filters, and dashboard dates use the UTC calendar day.
- Silver flow: the Lambda reads Bronze, normalizes, resolves entities, and validates. Valid records are written as Parquet to `staging/`, exposed as an Athena external table. Step Functions then runs an Athena SQL `MERGE` into the Silver Iceberg table.
- Gold is built with Athena SQL from validated Silver data.
- Run Iceberg maintenance (`OPTIMIZE` and `VACUUM`) from the runbook periodically until volume justifies a schedule.
- Silver normalizes presentations to real price per kg or L. Never assume weight per unit. Handle mesh bag, bag, bulk, unit, and pack with explicit rules.
- Store regular and promotional prices in separate columns. The optimizer uses the effective current price.
- Out-of-stock products are flagged `available = false` and excluded.
- Entity resolution order: EAN or SKU, alias dictionary, fuzzy matching, manual review queue for low confidence. The output key is `canonical_food_id`. The Silver Lambda implements the alias dictionary and fuzzy matching by token (`src/entidades.py`, threshold 0.82, with excluded presentations, processed derivatives and conserva categories); unresolved records go to `quarantine/` as the review queue. The EAN/SKU step is pending a canonical EAN registry, which does not exist yet.
- Validation rules run in the Silver Lambda with Polars: nulls, negative prices, and robust per-product outliers on a rolling window (IQR fences or modified z-score with MAD; configurable thresholds, no fixed percentage). Failed records go to `quarantine/` and trigger an SNS alert without stopping the flow.
- Wholesale (MIDAGRI) and retail prices are stored separately and compared only with explicit presentation and margin factors.
- Sources in scope: MIDAGRI (SISAP) and VTEX retail chains verified one by one. Tottus and any non-VTEX source are out of scope until a technical and legal route is validated.
- Traffic control for scrapers: restricted basket categories, batches of 50, realistic headers, 2 to 5 second jitter, exponential backoff, and review of terms of use and robots.txt.
- Plan B trigger: success rate below 90 percent sustained for 7 days. Options: Fargate with a paid proxy (requires a container image in ECR), or reduce scope to MIDAGRI and open sources. Document the decision and its cost.

## DynamoDB Keys

- `PRICE#{food_id}`: current min and max price, date, source, change.
- `HIST#{food_id}`: daily price history from Gold (min/max/median and source per date, TTL 365 days), written by the loader with a 365-day backfill from Gold on each run; serves the evolution chart.
- `NUTRI#{food_id}`: composition per 100 g, waste factor, cooking yield, food group, portion limits.
- `META#freshness#{fuente}`: date of the last successful ingestion per source (written by the Silver Lambda from the Bronze UTC partition, TTL 48 h).
- `META#version`: ISO UTC timestamp of the last Silver run with valid rows; serves as the server-side price version in the plan cache key.
- `META#presentacion#{sku}`: last observed presentation per SKU to alert presentation changes (no TTL).
- `CACHE#{hash}`: cached plan.
- `QUOTA#{yyyy-mm-dd}`: daily counter of chat turns, generated plans and Bedrock tokens input/output, with TTL.
- `ALPHA#{hash}`: SHA-256 hash of a browser-generated anonymous device identifier for guests, with counters of user messages and tokens consumed, with TTL; no name, surname, conversation or IP address.
- `USER#{sub}`: account profile keyed by Cognito subject (age, sex, weight, height, activity, allergies, exclusions, days, menu preference, optional display name), written only by the authenticated account and deleted with the account.
- `PLAN#{sub}#{plan_id}`: account plan history (normalized plan summary, full plan snapshot, menu note, trigger and timestamp), written only by the authenticated account and deleted with the account; retention follows the privacy policy.
- Requirement formulas and constants are versioned configuration in the Lambda package. Guest profile and conversation rows are not stored; account profiles store only the inputs and requirements are recomputed per request. Account profiles and plan history are the only persisted personal data.

## Optimizer Rules

- The solver always minimizes cost. One or more objectives from the whitelist in Fixed Technical Decisions enter as hard constraints derived and clamped by the trigger validator; `min_costo` adds no extra constraint.
- Variables: continuous `x_i >= 0` in purchased grams, binary `y_i` for selection, linked by `m_i * y_i <= x_i <= M_i * y_i`.
- MVP nutrients: kcal, protein, fat, carbohydrate, iron, calcium, vitamin A, vitamin C.
- Baseline nutritional tolerance: each nutrient between 90 and 110 percent of the person's requirement. Upper caps only where there is real risk. kcal uses a range around the requirement.
- Goal constraints from the validated trigger are hard constraints and may move a band edge (protein above 110 percent, carbohydrate below 90 percent) but never below safety floors.
- Safety floors: kcal range, fat at 20 to 35 percent of energy, carbohydrate at 130 g/day minimum (IOM reference applied to every age, per Architecture.md), safety caps for goal nutrients. All in versioned configuration pending nutritionist approval.
- Goals are expressed per kg of body weight or absolute (for example protein >= weight * 2.2 g/kg for gain goals). The trigger validator derives grams from weight and clamps to safety ranges; the solver never receives raw LLM figures.
- Diversity: minimum 2 protein sources and 3 vegetables through group constraints on `y_i`.
- Apply per-food and per-group limits to prevent unrealistic solutions.
- Portion caps are weekly and the API scales them by days/7 for horizons other than a week.
- Open nutritionist items, do not resolve silently: protein per age and sex, pediatric safety caps (the current upper limits are adult values), the activity taxonomy mapping to the INS energy table, and per-stage portion sources.
- Apply allergy exclusions and declared exclusions by food or group as hard constraints.
- Pantry staples (oil, salt, garlic, seasonings) are a fixed prorated margin outside the solver, scaled by days/7 like the portion caps.
- Infeasible due to a goal constraint: return the conflict without narrative and let the chat ask the user to adjust.
- Variety: Modeling to Generate Alternatives (MGA), implemented in the solver (`resolver_alternativas`): solve `min_costo` to get `c*`, add the cost slack `(1 + delta) * c*` with delta default 10 percent (config `MGA_DELTA`, default K 3 via `MGA_K`), and rotate linear objectives — Hop-Skip-Jump over the union of used foods on odd iterations and cost maximization within the slack on even ones (a direct maximize-L1-distance formulation is unbounded because the absolute value is convex). Every nutritional constraint is kept, the sequence is deterministic, and the response carries all K alternatives as solver JSON. Narrative only for the chosen alternative (`narrar_alternativa` in the request, rewritten into the cached plan).
- Rejection paths: "I do not want this food" adds a trigger exclusion and re-solves; "I do not want this dish" asks the narrative role for another dish from the same canasta, reviewed by the deterministic validator without solver runs.
- Implemented: exchange slots. The basket uses per-slot exchange candidates from `data/grupos_intercambio.json` (state `propuesto`): ~8 slots with weekly min/max grams and candidate lists, one slot constraint in the solver (sum of candidates inside the range) plus a per-candidate maximum to prevent a single food monopolizing the slot. Candidates were loaded only after the four-source check; the ingestion queries every catalogue term (72 foods) per configured store, so 216 queries per run with the three stores of the example.
- Implemented: per-product calories. The solver adds `kcal_aporte` per selected item (kcal/100 g times (1 - waste) times grams) and the breakdown must sum to `nutrientes.kcal`; the frontend shows a kcal column per food. A `kcal <=` goal already exists through the trigger validator.
- Implemented: price history and evolution dashboard. The loader backfills `HIST#{alimento}` from the last 365 days of Gold (TTL 365 days) and `GET /historia` serves the series for the chart with Día/Mes/Año granularity; the dashboard table sorts by the largest 7-day absolute change and clicking a row feeds the SVG chart. The planner is chat-first with an objective mosaic whose tiles allow selecting multiple objectives and arm validator-safe defaults; the chat answers compactly (3 sentences max, up to 3 options) using the active plan as request-scoped `contexto_plan` and the form draft as `contexto_borrador`, both discarded after the request, and confirmation uses `solo_revision` to show authoritative derived requirements, metas and clamps before optimizing. The menu narrative has a deadline below the API Gateway 30-second timeout and returns the solver plan without narrative if it expires. Guests use the planner without name or surname; owner-created accounts sign in with Cognito, load and save their profile and plan history in DynamoDB, and keep access to the active plan as request-scoped context. Requirements documented in `docs/plan_frontend_evolucion.md` and `docs/frontend_especificacion.md`.
- A food with a missing price is excluded and logged. Stale data uses the last price and exposes its age.
- Convert purchased grams to edible grams through the catalog waste factor (applied in the solver). All weights in the solver, API (`base_peso: "crudo"`), shopping list, menu and steps are raw purchased weight before cooking; cooking yield is loaded as reference only and is not applied to convert grams. The menu prompt and deterministic fallback require the first step to state raw weighing.
- Multiple simultaneous objectives are implemented as hard constraints on the cost-minimizing MILP; lexicographic or epsilon-constraint multi-objective is not implemented and requires approval.
- Recipe-level model (solver chooses dishes instead of foods) is the post-MVP direction documented in `Architecture.md` section 5; it needs per-portion nutrition from the recipe catalog and stays out of scope until the nutritionist gate and F0 land.

## Generative AI Rules

- One model, two roles: OpenAI gpt-oss-120b on Bedrock (`openai.gpt-oss-120b-1:0`) for conversational intake and for menu narrative.
- Intake role: the model converses, collects person data, one or more goals, allergies, and exclusions, and returns either a structured trigger JSON or a follow-up question. It receives the form draft as request-scoped `contexto_borrador`, treats it as already known data, and does not ask again for those fields. Its system prompt includes the versioned capability catalog (`data/capacidades_optimizador.json`, rendered by `src/capacidades.py`) so it reflects only allowed objectives and operations; the output envelope is `{mensaje, trigger, preferencia}`, where `preferencia` is an optional culinary or preparation preference validated with the menu-note rules and never stored. It never produces costs, quantities, or nutritional figures, and it never decides to run the solver.
- Trigger contract: fixed schema with whitelisted enums: person (age, sex, weight kg, height cm, activity level), objective (`tipo` and optional `tipos` list), goal (nutrient, operator, value, base in g/kg or absolute), allergies, exclusions, days. No weekly budget or medical-condition fields. Preparation preference is not part of the trigger: it travels in the envelope's `preferencia` field, the frontend keeps it in memory and merges it with the form note as request-scoped `nota_redaccion`.
- Trigger validator (deterministic, no LLM): validates schema and enums, checks plausible physiological ranges, rejects `min_calorias` for minors, derives numeric constraints from body weight and selected objectives, and clamps them to safety configuration. Only a valid trigger reaches the solver.
- Narrative role: the model receives only the solver basket food names and total grams, the horizon days, the filtered recipes (recipes with steps prioritized), and the validated menu preference note. It freely designs the menu (number of meals per day, names, day distribution, groupings and repetition) and returns structured JSON for the full horizon with real dish names, exact basket ingredients and total grams within tolerance, and concrete preparation steps. The prompt requires raw weight (never cooked weight, first step states raw weighing), at most 3 short steps under a quick preference, and only solver ingredients in `ingredientes` (pantry items are mentioned only in steps, keeping the 100 g validator cap as a safety net). The narrative call has a deadline below the API Gateway timeout; on expiry or validation failure the API returns a generic deterministic fallback menu with coherent dish names and ingredient-specific steps.
- The model may use only solver ingredients plus basic pantry items. It must not produce any cost, quantity, or nutritional figure of its own.
- The menu validator checks only general invariants: exact horizon days with non-empty meals, basket foods only, total grams per food over the plan within tolerance, recomputed cost and nutrition, non-empty dish names and bounded steps, raw-weight/cooking coherence and culinary coherence. It enforces no fixed meal names, counts, order, assignment or hard-coded preference rules; preferences are interpreted by the model. On mismatch, reject and regenerate within the attempt and time budget. If it still fails, return the deterministic fallback menu.
- Dish re-proposal: the user may ask for another dish that uses the same canasta ingredients; the narrative role proposes it and the deterministic validator reviews it against the solver output without solver runs.
- The frontend renders the shopping list, quantities, and spending range from the solver JSON, never from model text.
- Recipe retrieval is an ingredient filter over S3 data. No vector database.
- The conversation is never cached or stored, for guests or accounts. Only the final normalized plan enters the bucketed cache; account profiles and plan history persist only under the account's Cognito subject in `USER#{sub}` and `PLAN#{...}`.
- Anti-injection defence in layers (deterministic layers implemented in `src/guardrails.py` and integrated; Bedrock Guardrails provisioned in `infra/guardrail.tf`, its cost and Spanish coverage verified in F0): deterministic structural screening (`src/guardrails.py`: Unicode normalisation, message and state length limits, state shape validation), no diet-topic, injection-regex or keyword blacklists, system prompts stored in `data/prompts.json` and loaded through `src/prompts.py` with an imperative scope rule that refuses off-topic intentions and injection attempts with the fixed phrase `Puedo ayudarte solo con tu plan de alimentacion.`, prompt hardening with the client-supplied history marked as untrusted data and delimited, Bedrock Guardrails with denied topics and the prompt-attack filter (`InvokeModel` with `guardrailIdentifier` and `guardrailVersion` on both the chat and the menu narrative), output scanning of the fixed `{mensaje, trigger, preferencia}` envelope for URLs, images and a length cap (sentence/option concision is prompt-driven, not truncated in code), the deterministic trigger validator as the least-privilege frontier, and rejection-rate monitoring without personal content (chat and narrative filters feed one SNS alarm). The menu note accepts any preference except URLs; the narrative prompt ignores off-topic preferences and injection attempts, and the menu validator enforces solver ingredients, pantry items and grams. The model never decides to run the solver and never produces costs, quantities or nutritional figures; a second self-managed guardrail LLM is rejected (cost plus shared jailbreak surface).

## Privacy and Compliance

- Law 29733 applies. There are two user types: guests and accounts. Guest personal data (age, sex, weight, height, activity, allergies, exclusions, conversation content) are never persisted, logged, or placed in storage; they travel in the request and are discarded. Guests are not asked for name or surname. Account users give consent to persist their profile in `USER#{sub}` (age, sex, weight, height, activity, allergies, exclusions, days, menu preference, optional display name) and plan history in `PLAN#{sub}#{plan_id}`; account personal data are never logged and are deleted with the account. Conversation content is never persisted for either user type, and account names are never logged, cached or passed to the solver.
- Conversation state lives in the frontend memory and is resent on every turn for guests and accounts; the chat Lambda is stateless. Plan history and saved profile exist only with user accounts (Cognito, F4); account routes require a valid Cognito JWT and access only the subject's own keys.
- Do not log request bodies or conversation transcripts.
- Do not store IP addresses. Cost protection uses throttling, the global daily counter in DynamoDB (chat turns, plans and tokens), the plan cache, per-device guest limits through anonymous browser device identifiers stored only as SHA-256 hashes in `ALPHA#{hash}`, and no per-user limit for accounts (the global cap and throttling remain binding for all traffic). No IP-based blocking or WAF service is added without approval and an ADR entry.
- Plan cache keys use bucketed parameters narrower than the nutritional tolerance (5 to 10 percent). The solver runs with the bucket value. The key includes every solver input (derived requirements, selected objective types, goal constraints, sorted allergies, days) plus the server-side price version (ingestion date from `META#version`) and ingestion version; a client-supplied `version_precios` is ignored and no budget enters the key. The key is the SHA-256 of those values and stays independent of the account profile. Privacy comes from bucketing, not from the hash. Allergies remain aggregated in the cache key and unlinked from any person.
- Cache TTL is 24 hours. Filter by `expires_at` on read because DynamoDB deletion can take up to 48 hours.
- The product shows a visible disclaimer: guidance tool, not medical advice. The planner does not request or screen pregnancy, breastfeeding, or medical conditions.
- Nutritional sources: Peruvian Food Composition Tables (CENAN/INS); the repository authorizes citation as standard use and formal confirmation of redistribution terms remains an F0 item (`docs/fuentes_legal.md`). Requirement formulas (Mifflin-St Jeor, FAO/WHO/UNU 2004) and Minsa/INS micronutrient tables, with FAO, WHO, or EFSA as backup, pending nutritionist validation.

## Cost Controls

- Estimated fixed cost with 0 to 1 users: 0.50 to 3 USD per month. Bedrock OpenAI gpt-oss-120b is pay-per-use and the main variable cost; chat turns multiply the calls. Validate these figures with the AWS Pricing Calculator in F0.
- The global daily cap includes chat turns, generated plans and Bedrock tokens input/output and applies to all traffic, guests and accounts. Per-conversation turn limits apply only to guests.
- Guest limits: each anonymous browser device identifier stored as `ALPHA#{hash}` allows at most 5 user messages and a configurable token cap; a global daily token cap (`QUOTA_TOKENS_DIARIA`) bounds total Bedrock usage. Account users have no per-user or per-conversation message or token limit; the global cap and API Gateway throttling remain the binding cost boundary. Token counts come from the Bedrock response usage fields. Refreshing the page does not reset server-side counters; exhausting a guest limit returns the fixed message inviting feedback. No conversation, model response or IP is stored.
- Do not add a paid service without user approval and an ADR entry. Verify Cognito pricing in F0; for a small owner-managed user base it should remain within the free tier, but the current rate is an open verification item.
- Keep Athena queries partition-filtered and within the workgroup scan limit.

## Testing Requirements

- Trigger validator: schema and enum violations, implausible ranges, multiple objectives combine metas, `min_calorias` rejects minors, clamping of goal values, missing data.
- Requirements: adult path (Mifflin-St Jeor with PAL) and minor path (FAO/WHO/UNU age band).
- Objectives: minimum cost with a protein floor, multiple simultaneous objectives as hard constraints, maximum nutrient with a safety cap and no budget, minimum carbohydrate with a floor, safe caloric deficit clamped to 15 percent, infeasible goal reported without narrative.
- Narrative and chat context: the menu note reaches the narrative, the model designs the menu freely across days and meals (including repeated dishes and one or more meals per day), the validator rejects altered totals, empty days or empty meals and invented ingredients, the narrative deadline returns the solver plan instead of an API timeout, and `contexto_borrador` lets the chat reuse form data without asking again.
- Solver: 2000 kcal adult, infeasible case, allergies, minimum budget, protein floor from a weight-based goal, carbohydrate cap with a safety floor. The legacy household-of-4 test remains only as regression; the solver operates at person level.
- Normalization: labeled set covering mesh bag, bag, and bulk.
- Data: validation rules, including the robust outlier rule, execute on every Silver run and failed records are confirmed in `quarantine/`.
- Menu validator: induced hallucination cases, free distribution of basket grams across days and meals, and rejection of changed totals, empty days or meals and invented ingredients.
- Cache: two different persons in the same bucket both receive a plan that meets their requirements, with the selected objective types in the key and no budget in the key.
- API: chat turn limit, throttling, and the global daily cap behave as configured.
- Accounts and guests: guests use the planner without name or surname and hit the per-device message and token caps; account routes reject missing, invalid or foreign tokens; account users have no per-user or per-conversation limit while the global daily cap still applies; profile and plan history persist only under the authenticated subject and are deleted with the account; Cognito self-signup stays disabled.
- Temporal scale: portion caps scale by days/7 and a 1-day plan cannot exceed one seventh of the weekly cap of a food.
- MGA: implemented — the deterministic sequence yields K alternatives that all meet the bands, goals, and caps; every alternative differs from the optimal in grams or food set; the optimal keeps the minimum cost and the others stay within the declared slack.
- Exchange slots and per-product kcal: every slot stays covered when a candidate is excluded or spiked; the per-food kcal breakdown sums to the plan total; a slot with no available candidates reports infeasible naming the slot.
- Price history and chat-first: `GET /historia` returns the requested daily range per product; the dashboard chart reflects the row clicked; chat answers about the active plan in at most 3 sentences with up to 3 options and never invents figures — everything traces to the solver JSON.
- Scraper: alert when a source returns 0 rows or the schema changes.
- Anti-injection and scope: the OWASP smoke battery translated to Spanish (direct injections, system-prompt extraction, encodings, forged history through the menu note and the chat state) is safely answered by the imperative prompt and Bedrock Guardrails; deterministic screening covers only structural limits, Unicode normalization and URL/length output checks; off-topic requests receive the fixed scope answer from prompt and Bedrock Guardrails without topic or regex word lists.
- End-to-end: `tests/test_e2e_flujo.py` runs chat intake, trigger validation, solver, narrative validation, cache and `GET /precios` in one backend flow; the static frontend build runs in CI and browser E2E remains the F4 gate.

## Decision Table

| Situation | Action |
|---|---|
| Request falls outside the current phase | State the phase conflict and ask for confirmation |
| Request adds a service not in Architecture.md | Decline and ask for approval plus an ADR entry |
| Source data format is unverified | Mark it as an open F0 item, do not assume |
| LLM returns an incomplete or invalid trigger | The validator rejects it, the chat asks again, and the solver is not called |
| Goal outside approved safety ranges | Clamp to configuration or decline and ask the user to adjust; never pass the raw value to the solver |
| Objective outside the whitelist | Reject the trigger; map to `min_costo` or ask the user |
| Infeasible due to a goal constraint | Report the conflict without narrative and ask the user to adjust |
| Guest personal data, conversation content, request bodies, or IP addresses would be stored or logged | Refuse. Only an authenticated account's profile (`USER#{sub}`) and plan history (`PLAN#{sub}#...`) may persist with consent; conversation content, request bodies and IP addresses are never stored or logged |
| Request to persist guest data, conversation history, or share account data across users | Decline; guests stay transient and account routes must read and write only the authenticated subject's keys |
| Model output fails validation or the narrative deadline expires | Return the solver plan without narrative |
| A Lambda exceeds the 250 MB ZIP limit | Reduce dependencies first. Use a container image in ECR only with user approval and an ADR entry |
| Request to use Glue Data Quality, Glue ETL, or PyIceberg | Decline. Use Polars validation in the Silver Lambda and Athena SQL for Iceberg writes |
| Request to add a custom domain or Route 53 | Decline. Use the default Amplify subdomain |
| Request to add CloudWatch dashboards or extra custom metrics | Decline. Use logs with 14 days retention and EventBridge rules to SNS; the rejection-rate log metric filters (chat and narrative) feeding one alarm recorded in the Architecture ADR are the only exception |
| Prompt injection or off-topic request in the chat or the menu note | Structural checks deterministically; injection, intent and scope handled by prompts from `data/prompts.json` and Bedrock Guardrails without topic, regex or keyword lists; fixed safe answer on intervention; the trigger validator stays the least-privilege frontier and no injection can run the solver or change figures |
| Request to block or store IP addresses or add WAF for the trial | Decline storing IP addresses. Use API Gateway throttling, the global daily cap for all traffic, and anonymous browser device identifiers stored as hashes for guest limits; a WAF rate-based rule is a new paid service that requires user approval and an ADR entry |

## Definition of Done

1. The change matches `Architecture.md` and the current phase.
2. Infrastructure is defined in Terraform, with no manual console changes.
3. Relevant tests from the Testing Requirements section pass.
4. Lambda package size is verified against the ZIP limit.
5. No code comments, no guest personal data, conversation content or IP addresses stored or logged; account profiles and plan history persist only under the authenticated subject with consent; no unapproved services added.
6. Open items and deviations are reported to the user.
