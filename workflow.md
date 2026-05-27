# Talking BI: Developer Query Pipeline Workflow

This document outlines the standard workflow for modifying or debugging the BI query pipeline logic.

## 1. Pipeline Architecture
The pipeline is managed by the `OrchestratorAgent` which coordinates several specialized agents.

### Core Stages:
1. **Cleaning & Context**: `InteractionAgent` handles normalization.
2. **Intent & Planning**: `IntentAgent` and `PlannerAgent` define the goal and steps.
3. **Data Retrieval**: `SQLAgent` generates SQL, `QueryValidatorAgent` sanitizes it, and `QueryExecutionService` executes it.
4. **Analysis & Visualization**: `InsightAgent` (textual findings), `ReasoningAgent` (deep analysis), and `ChartAgent` (frontend visual specs).
5. **Response Synthesis**: `ResponseAgent` combines all outputs into a natural language answer.

---

## 2. Modifying Logic

To add or modify logic in the pipeline:

### Step 1: Identify the Target Agent
- **Query cleaning issues?** Edit `app/agents/interaction_agent.py`.
- **Misclassification of questions?** Edit `app/agents/intent_agent.py`.
- **Incorrect SQL generation?** Edit `app/agents/sql_agent.py` or check `app/ai/sql_generator.py`.
- **Formatting of the final answer?** Edit `app/agents/response_agent.py`.

### Step 2: Update Prompts
Prompts for all agents are stored in `app/ai/prompt_builder.py`. Use the following pattern:
1. Locate the prompt function (e.g., `get_sql_generation_prompt`).
2. Update the system instructions or context variables.
3. Test with the `debug_ask.py` or individual agent unit tests.

### Step 3: Local Testing
Use the provided debug tools to verify changes:
```powershell
# Test the entire pipeline with a specific query
python debug_ask.py "What were the average sales by month in 2024?"

# Run specialized dashboard flow debugger
python debug_dashboard_flow.py
```

---

## 3. Adding a New Agent
To introduce a new capability (e.g., Anomaly Detection):
1. **Define the Agent**: Create `app/agents/anomaly_agent.py`.
2. **Update Orchestrator**:
   - Initialize the agent in `OrchestratorAgent.__init__`.
   - Call it in `OrchestratorAgent.run()` at the appropriate stage.
3. **Update Response**: Modify the `ResponseAgent` and the `AskResponse` schema in `app/agents/pipeline_models.py` to include the new output.
