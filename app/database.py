import os

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import create_async_engine


#подключение к postgresql через asyncpg
url = os.getenv('DATABASE_URL') or URL.create(
    'postgresql+asyncpg', username='postgres',
    password=os.getenv('POSTGRES_PASSWORD'),
    host=os.getenv('POSTGRES_HOST', 'db'), port=5432, database='admission',
)
engine = create_async_engine(url, pool_pre_ping=True)


async def get_db():
    async with engine.connect() as db:
        yield db
