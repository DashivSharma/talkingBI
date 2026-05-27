from sqlalchemy import text
import asyncio
from app.core.database import engine, Base
from app.models.runtime import QueryHistory, PinnedChart
from app.models.organization import Organization
from app.models.user import User
from app.models.metadata import DataSource, TableMetadata, ColumnMetadata

async def init_db():
    async with engine.begin() as conn:
        # Note: sqlalchemy create_all won't drop existing, so we must drop first if we want change
        # Let's just drop them manually via SQL for speed since we know the names
        await conn.execute(text("DROP TABLE IF EXISTS pinned_charts CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS query_history CASCADE"))
        
        await conn.run_sync(Base.metadata.create_all)
    print("Database tables initialized successfully.")

if __name__ == "__main__":
    asyncio.run(init_db())
