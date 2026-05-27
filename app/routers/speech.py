"""Speech router: handle narration generation and STT/TTS metadata."""

from fastapi import APIRouter, Depends, HTTPException
from app.agents.narrator_agent import NarratorAgent
from app.agents.pipeline_models import OrchestratorResult
from app.core.deps import get_request_context, RequestContext

router = APIRouter(prefix="/speech", tags=["speech"])

@router.post("/generate-narration")
async def generate_narration(
    result: OrchestratorResult,
    req_ctx: RequestContext = Depends(get_request_context)
):
    """
    Transforms a BI OrchestratorResult into a conversational narration script.
    
    This is stateless and can be called after any query to get an audio-ready 
    executive summary of the findings.
    """
    try:
        agent = NarratorAgent()
        narration = await agent.run(result=result)
        return {"narration": narration}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate narration: {str(e)}")
