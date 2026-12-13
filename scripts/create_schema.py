import asyncio

from app.database import engine
from app.tables import metadata


#создаём таблицы базы данных
async def main():
    async with engine.begin() as db:
        await db.run_sync(metadata.create_all)
    await engine.dispose()


if __name__ == '__main__':
    asyncio.run(main())
