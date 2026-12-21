# Serverless Nutrition Optimization and Food Price Monitoring Platform on AWS

## 1. Scope and Assumptions

Problem: El Niño (ENSO) events drive up staple food prices (for example, potato +300%). Vulnerable households cut portions or substitute foods without nutritional criteria.

Solution: A platform that monitors daily prices, mathematically optimizes the household food basket (minimum cost, nutrition covered), and presents plans in natural language using Peruvian cuisine.

Product decisions:
- Geography: Metropolitan Lima.
- Unit: household (sum of each member's requirements).
- Users: healthy adults and children. Pregnancy, breastfeeding, and medical conditions are excluded.
- No login in the MVP. The household profile is not persisted: it travels in the request and is discarded (Law 29733, Peru's Personal Data Protection Law). Plan history exists only with an account (Cognito, F5).
- Visible disclaimer: guidance tool, not medical advice.
- Portfolio constraint: 100% AWS, with infrastructure as code from day one.
- No custom domain. The frontend is served from the default Amplify subdomain.

Core principle: the optimizer calculates, the LLM only writes, a validator verifies.

## 2. Architecture

| Layer | Service | Decision |
|---|---|---|
| Trigger | EventBridge Scheduler | 05:00 and 21:00 Lima time (UTC cron: 10:00 and 02:00) |
| Orchestration | Step Functions | Map state per source, retries, native Athena integration, data alerts published to SNS. Execution failures are routed by an EventBridge rule to SNS |
| Ingestion | Lambda (Python, `httpx`), outside VPC | One connector per source, ZIP package |
| Bronze | S3 | Immutable raw data: `bronze/{source}/year=/month=/day=/hour=/` |
| Silver | S3 + Iceberg, Glue Data Catalog, Athena | Lambda (Polars or DuckDB) normalizes, resolves entities, and validates. Valid records are written as Parquet to `staging/`. Athena SQL upserts them into the Iceberg table |
| Gold | S3 + Iceberg, Glue Data Catalog, Athena | Built with Athena SQL from Silver. Metrics and history |
| Data validation | Rules in the Silver Lambda (Polars) | Declarative rules in code. Failed records go to `quarantine/` |
| Serving | DynamoDB on-demand | Current prices, indicators, nutritional catalog, plan cache, and daily quota counter (no personal data) |
| Optimizer | Lambda, ZIP package (PuLP + `highspy`) | On-demand per request |
| Recipes | S3 (Parquet or JSON) | 100 to 300 recipes, ingredient filtering, no vector DB |
| LLM | Bedrock (Claude Haiku) | Receives only the solver JSON and filtered recipes |
| API | API Gateway HTTP API + Lambda | Throttling, global daily cap on plan generation, CORS restricted to the frontend origin |
| Frontend | Next.js static export on Amplify Hosting (alternative: S3 + CloudFront) | Dashboard and planner, default subdomain |
| Observability | CloudWatch Logs, EventBridge rules, SNS, AWS Budgets | Log retention of 14 days. No custom dashboards or custom metrics |
| IaC / CI-CD | Terraform + GitHub Actions | `dev` and `prod` environments |

Packaging: all Lambdas are packaged as ZIP. Verify the deployment package size in F1 (limit of 250 MB unzipped, including layers). If a Lambda exceeds the limit, reduce dependencies first (for example, DuckDB instead of Polars, or the managed AWS SDK for pandas layer). Container images in ECR are not provisioned by default. They are introduced only if a Lambda cannot fit the limit or if Plan B option 1 (Fargate) is activated, and the change is recorded in the ADR. Pin the architecture (arm64 or x86) in every Lambda and dependency build.

## 3. Data Pipeline

### 3.1 Sources
- MIDAGRI (SISAP), wholesale: official baseline. In F0, verify whether it is an API, Excel, or PDF.
- VTEX retail (Plaza Vea, Metro, Wong, Vivanda): public endpoint `/api/catalog_system/pub/products/search`. Verify store by store that it runs on VTEX. Tottus and any non-VTEX source are out until a technical and legal route is validated.
- Traffic control: restricted basket categories, batches of 50, realistic headers, 2 to 5 s jitter, exponential backoff, review of terms of use and robots.txt.
- Plan B (criterion defined in F0): if the success rate from Lambda is below 90% sustained over 7 days, one of these is activated:
  1. Fargate with a paid proxy (requires a container image in ECR).
  2. Reduce scope to MIDAGRI and open sources.

  The decision and its cost are documented.

### 3.2 Bronze
Exact response of each extraction, untransformed. Metadata is also stored: source, timestamp, HTTP status code, hash.

### 3.3 Silver
Rules are designed through exploratory data analysis on Bronze (Athena or notebooks connected to S3) and then automated in Lambda.

Flow:
1. The Lambda reads Bronze, normalizes, resolves entities, and validates.
2. Valid records are written as Parquet to `staging/`, exposed as an Athena external table.
3. Step Functions runs an Athena SQL `MERGE` into the Silver Iceberg table.

Steps:
1. Presentation normalization (documented in F0):
   - Real price per kg or L, without assuming weight per unit.
   - Rules by type: mesh bag, bag, bulk, unit, pack.
   - Regular and promotional price in separate columns. The optimizer uses the effective current price.
   - Out-of-stock products are flagged `available = false` and excluded.
   - A change in presentation triggers an alert.
2. Entity resolution: EAN or SKU, then alias dictionary, then fuzzy matching, then a manual review queue for low-confidence cases. Result: `canonical_food_id`.
3. Validation rules in Polars: nulls, negative prices, abnormal jumps (above 300%), and per-product outliers. Failed records go to `quarantine/` and trigger an SNS alert without stopping the flow.

### 3.4 Gold
Built with Athena SQL (`INSERT` or `MERGE`) from validated Silver data:
- Daily minimum, maximum, and median price per canonical food.
- 7 and 30-day change, rolling variance, weekly index.
- Wholesale-retail gap adjusted by explicit presentation and margin factors.
- Forecasting is outside the MVP (see F5).

Iceberg maintenance (`OPTIMIZE` and `VACUUM`) is scheduled periodically to control small files and storage.

### 3.5 Serving (DynamoDB)
A final step in the state machine loads the latest Gold results into DynamoDB.
- `PRICE#{food_id}`: current min and max price, date, source, change.
- `NUTRI#{food_id}`: composition per 100 g, waste factor, cooking yield, food group, portion limits.
- `META#freshness`: date of the last successful ingestion per source.
- `CACHE#{hash}`: cached plan (see section 6).
- `QUOTA#{yyyy-mm-dd}`: daily counter of generated plans, with TTL.
- Household profiles are not stored.

## 4. Reference Data

- Food composition: Peruvian Food Composition Tables (CENAN/INS). Verify version and license in F0.
- Requirements: Minsa/INS, with FAO, WHO, or EFSA as backup.
- MVP nutrients: kcal, protein, fat, carbohydrate, iron, calcium, vitamin A, vitamin C.
- Waste and cooking: the optimizer works with purchased grams. They are converted to edible and cooked grams using catalog factors.
- Validation: advisory nutritionist from F1.

## 5. Optimizer (MILP)

Variables:
- $x_i \ge 0$: purchased grams of food $i$.
- $y_i \in \{0,1\}$: food selected.
- Activation: $m_i y_i \le x_i \le M_i y_i$ ($m_i$: minimum practical portion, $M_i$: weekly palatability cap).

Single objective: $\min \sum p_i x_i$

Constraints:
- Household nutrition with tolerances: each nutrient between 90% and 110% of the requirement (upper caps only where there is real risk, for example vitamin A). For kcal, a range around the requirement.
- Diversity: $\sum y_i \ge k_g$ per group (minimum 2 protein sources and 3 vegetables).
- Limits per food and per group. They prevent solutions such as 20 kg of lentils.
- Allergy exclusions.
- Pantry staples (oil, salt, garlic, seasonings): fixed prorated margin, outside the solver.
- Maximum budget declared by the user.

User options:
- Profiles (Savings, Balanced, High protein): epsilon-constraint or changed floors (protein, diversity). One objective per run.
- Variety: integer cuts only on $y_i$ to exclude the previous combination. K=3.

Infeasible case: a second run without the budget cap. The minimum viable cost of the day is reported.

Operating rules:
- If a food's price is missing, it is excluded and logged.
- If data is stale, the last price is used and its age is shown.
- Dynamic means recompute with new prices. If a price rises more than X%, it is flagged for an alert on the dashboard.
- HiGHS is used explicitly via `highspy` (PuLP ships with CBC by default).

## 6. Controlled Generative AI

1. Retrieval: filter by basket ingredients (at least N matches). In-memory semantic search only if needed.
2. Prompt: Haiku receives only the solver JSON (foods, grams, costs) and the filtered recipes.
3. Hard rules: only solver ingredients plus basic pantry items. No invented figures.
4. Structured output (JSON): meals per day, ingredients, grams, steps.
5. Deterministic validator: checks ingredients and grams against the solver, recalculates cost and nutrition using the tables. If they do not match, it rejects and regenerates (maximum 2 attempts). If it still fails, it returns the solver plan without narrative text.
6. The frontend displays the shopping list, quantities, and spending range directly from the solver JSON, never from the LLM text.
7. Plan cache (no personal data):
   - Household parameters are grouped into buckets (5 to 10% or narrower, always narrower than the nutritional tolerance). The solver runs with the bucket value, not the user's exact value.
   - The key includes all parameters that enter the solver (kcal, protein, iron, calcium, vitamin A and C, profile, goal, budget, sorted allergies) plus the price version (ingestion date).
   - Key is the SHA-256 of those values. Privacy comes from the bucketing; the hash only serves as a key.
   - TTL of 24 h. DynamoDB can take up to 48 h to delete, so `expires_at` is filtered on read.
   - Allergies are health data: aggregated into buckets and unlinked from any person, they should not be personal data. Recorded in the ADR.
8. Cost control: API Gateway throttling, a global daily cap on plan generation (counter in DynamoDB, no IP address stored), and the plan cache.

## 7. Frontend

Price dashboard (Lima): biggest increases, trends, low-cost substitutes, data age ("prices from N days ago" if ingestion fails).

Household planner: members (age, sex, weight, height), goal, weekly budget, allergies. Output: 3 baskets, shopping list with min-max range, weekly recipe plan, non-medical disclaimer.

Delivery: Next.js static export hosted on Amplify under the default `amplifyapp.com` subdomain. Verify the current Amplify free tier conditions in F0.

## 8. Security, Governance, and Costs

- Least-privilege IAM per function, Parameter Store, encryption at rest and in transit.
- Legal: sources' terms of use, Law 29733 (no personal data persisted), health disclaimer.
- CloudWatch Logs retention of 14 days. No custom dashboards or custom metrics. Failure alerts through EventBridge rules to SNS.
- AWS Budgets with an alert at 10 USD from day one. No VPC or NAT.
- Athena uses a dedicated workgroup with a per-query data scan limit.
- Estimated fixed cost with 0 to 1 users: 0.50 to 3 USD per month (S3, Athena, Glue Data Catalog, CloudWatch Logs, Amplify). Bedrock is pay-per-use, costs 0 without traffic, and is the main variable cost. These figures are estimates: validate them in the AWS Pricing Calculator in F0 and adjust.

## 9. Testing

- Solver: 2000 kcal adult, household of 4 (2 adults, 2 children), infeasible case, allergies, minimum budget.
- Normalization: labeled set of presentations (mesh bag, bag, bulk).
- Data: validation rules execute on every Silver run, and failed records are confirmed in `quarantine/`.
- Validator: induced hallucination cases.
- Cache: verify that two different households in the same bucket receive a plan that meets both requirements.
- API: verify throttling and the global daily cap.
- Scraper: alert if a source returns 0 rows or the schema changes.

## 10. Roadmap (12 to 14 weeks, each phase delivers something usable)

F0: Validation in AWS `dev` (weeks 1-2)
`dev` environment with Terraform: S3, IAM, 2 Lambdas (ZIP). Real run against MIDAGRI and 1 VTEX chain (5 to 10 products) for 7 days. Deliverables: success and block rate, MIDAGRI format, presentation normalization rules, nutritional licenses and sources, Amplify free tier conditions, cost estimate, Plan B decision.
Advance criterion: success of at least 90% or Plan B defined.

F1: Optimizer and nutritional criteria (weeks 3-5)
Solver in a ZIP Lambda (PuLP + `highspy`) with package size verification, tolerances, alternatives, infeasible case, test cases. Review with the nutritionist.

F2: Lakehouse and serving (weeks 6-9)
EventBridge, Step Functions, Bronze to Silver to Gold (Iceberg written through Athena SQL), validation rules in Silver, quarantine, Iceberg maintenance, Athena, DynamoDB, SNS alerts through EventBridge rules, CI/CD with GitHub Actions.

F3: Bedrock, recipes, validator, and cache (weeks 10-11)
Recipe catalog in S3, ingredient-based retrieval, Haiku, validator, bucketed cache, throttling, and daily cap.

F4: Frontend and production (weeks 12-14)
Dashboard and planner, end-to-end tests, Budgets alerts, promotion to `prod`.

F5: Later
- Price increase forecasting (ETS or seasonal naive) with at least 3 to 6 months of history.
- Email or WhatsApp alerts.
- Cognito and plan history.
- Geographic expansion.
- Formal content review with a nutritionist.

## 11. Architecture Decision Records (ADR)

| Decision | Rationale |
|---|---|
| No Aurora or pgvector | About 200 rows per day and about 300 recipes. DynamoDB with S3 and Athena cover serving and analytics at lower cost. Aurora requires VPC and NAT (about 30 USD per month) |
| No OpenSearch or Kinesis | Volume and latency do not justify them |
| MILP instead of evolutionary algorithms | Classic diet problem (Stigler), exact and auditable |
| Profile not persisted | Personal data of minors, no login and no need |
| LLM only writes | Deterministic, validated, and auditable calculation |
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
| Household scale on portion caps | The per-person palatability caps m_i and M_i scale with household size; without it, a household of 4 was infeasible in tests |
| highspy 1.11.0 pinned | Only HiGHS wheel published for arm64 Lambda packages; local tests run the same version |
| Profiles change protein floors | Savings/Balanced/High protein set the protein floor at 90/100/110 percent and 2-3 protein sources, one objective per run |
| Waste factors at 0 temporarily | The TAFERA edible-portion extraction is pending reliable per-row alignment; the solver underestimates purchased grams for peel foods until then |
| Portion limits proposed at 50/3500 g | Practical minimum and palatability cap per person per week, proposed state pending nutritionist validation (F1 gate) |