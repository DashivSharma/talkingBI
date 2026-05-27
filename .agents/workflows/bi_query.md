---
description: Execute the Natural Language to BI Insight pipeline
---

// turbo
1. **Understand Intent**: Call `IntentAgent` and `PlannerAgent` to determine the user's BI goal.
2. **Retrieve Schema**: Use `MetadataCatalogService` to fetch the context of tables and columns.
3. **Generate SQL**: Call `SQLAgent` with the plan and schema to produce the query.
4. **Validate & Execute**: Call `QueryValidatorAgent` for security followed by `QueryExecutionService` for data.
5. **Analyze**: Call `InsightAgent` and `ChartAgent` to map results to front-end components.
6. **Respond**: Call `ResponseAgent` to synthesize the final answer.
