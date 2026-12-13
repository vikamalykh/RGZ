from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.database import get_db
from app.schemas import (
    ActionData, ApplicationCreate, ApplicationList, ApplicationOut, ErrorOut,
    HealthOut, HistoryOut,
)
from app.states import STATES
from app.tables import STATUSES, applications, history, now

app = FastAPI(title='Приёмная комиссия вуза')
PATH = '/api/v1/applications'
ROLES = {'applicant', 'secretary', 'commission', 'system'}
ERRORS = {404: 'not_found', 403: 'forbidden', 409: 'invalid_action',
          422: 'validation_error', 503: 'db_unavailable', 500: 'internal_error'}


#единый формат ошибок
@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    return JSONResponse(status_code=exc.status_code, content={
        'error': ERRORS.get(exc.status_code, 'http_error'), 'detail': str(exc.detail)})


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(status_code=422, content={
        'error': 'validation_error', 'detail': '; '.join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())})


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    return JSONResponse(status_code=503, content={
        'error': 'db_unavailable', 'detail': 'Ошибка доступа к базе данных'})


@app.exception_handler(Exception)
async def internal_error(request, exc):
    return JSONResponse(status_code=500, content={
        'error': 'internal_error', 'detail': 'Внутренняя ошибка сервера'})


#получаем роль и имя исполнителя из заголовков
def get_role(x_role: str = Header(..., alias='X-Role')):
    if x_role not in ROLES:
        raise HTTPException(403, 'Неизвестная роль')
    return x_role


def get_actor(x_actor: str = Header(..., alias='X-Actor', min_length=1, max_length=200)):
    if not x_actor.strip():
        raise HTTPException(422, 'Укажите имя исполнителя')
    return x_actor.strip()


#получаем заявление обычным запросом sql
async def get_item(db, item_id, lock=False):
    query = select(applications).where(applications.c.id == item_id)
    if lock:
        query = query.with_for_update()
    result = await db.execute(query)
    item = result.mappings().first()
    if item is None:
        raise HTTPException(404, 'Заявление не найдено')
    return dict(item)


#добавляем запись в историю
async def add_history(db, item, action, old, role, actor, comment=None):
    await db.execute(insert(history).values(
        application_id=item['id'], action=action, from_status=old,
        to_status=item['status'], actor_role=role, actor=actor,
        comment=comment, occurred_at=now(),
    ))


@app.post(PATH, response_model=ApplicationOut, status_code=201)
async def create_application(data: ApplicationCreate, role: str = Depends(get_role),
                             actor: str = Depends(get_actor), db: AsyncConnection = Depends(get_db)):
    if role != 'applicant':
        raise HTTPException(403, 'Создавать заявление может только абитуриент')
    item_id = uuid4()
    created = now()
    item = dict(data.model_dump(), id=item_id,
                number=f'APP-{created:%Y%m%d}-{item_id.hex[:12].upper()}',
                status='registered', created_at=created, updated_at=created,
                documents_ok=None, scores_ok=None)
    #сохраняем заявление и историю в одной транзакции
    async with db.begin():
        await db.execute(insert(applications).values(**item))
        await add_history(db, item, 'create', None, role, actor)
    return item


@app.get(PATH, response_model=ApplicationList)
async def list_applications(status: list[str] | None = Query(None),
                            created_from: datetime | None = None, created_to: datetime | None = None,
                            program: str | None = None, limit: int = Query(20, ge=1, le=100),
                            offset: int = Query(0, ge=0), db: AsyncConnection = Depends(get_db)):
    query = select(applications)
    if status:
        if not set(status) <= set(STATUSES):
            raise HTTPException(422, 'Неизвестный статус')
        query = query.where(applications.c.status.in_(status))
    if created_from:
        if created_from.tzinfo is None:
            created_from = created_from.replace(tzinfo=timezone.utc)
        query = query.where(applications.c.created_at >= created_from)
    if created_to:
        if created_to.tzinfo is None:
            created_to = created_to.replace(tzinfo=timezone.utc)
        query = query.where(applications.c.created_at <= created_to)
    if program:
        query = query.where(applications.c.program == program)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    result = await db.execute(query.order_by(applications.c.created_at.desc(), applications.c.id.desc())
                              .limit(limit).offset(offset))
    return {'items': [dict(row) for row in result.mappings()], 'total': total}


@app.get(PATH + '/{id}', response_model=ApplicationOut)
async def read_application(id: UUID, db: AsyncConnection = Depends(get_db)):
    return await get_item(db, id)


@app.get(PATH + '/{id}/actions', response_model=list[str])
async def available_actions(id: UUID, role: str = Depends(get_role), db: AsyncConnection = Depends(get_db)):
    item = await get_item(db, id)
    return STATES[item['status']]().available(role)


@app.post(PATH + '/{id}/actions/{action}', response_model=ApplicationOut)
async def execute_action(id: UUID, action: str, data: ActionData, role: str = Depends(get_role),
                         actor: str = Depends(get_actor), db: AsyncConnection = Depends(get_db)):
    #блокируем строку и выполняем действие в одной транзакции
    async with db.begin():
        item = await get_item(db, id, lock=True)
        old = item['status']
        STATES[old]().perform(item, action, role, data)
        item['updated_at'] = now()
        values = {key: value for key, value in item.items() if key != 'id'}
        await db.execute(update(applications).where(applications.c.id == id).values(**values))
        await add_history(db, item, action, old, role, actor, data.comment)
    return item


@app.get(PATH + '/{id}/history', response_model=list[HistoryOut])
async def read_history(id: UUID, db: AsyncConnection = Depends(get_db)):
    await get_item(db, id)
    result = await db.execute(select(history).where(history.c.application_id == id).order_by(history.c.id))
    return [dict(row) for row in result.mappings()]


@app.get('/health', response_model=HealthOut, responses={503: {'model': ErrorOut}})
async def health(db: AsyncConnection = Depends(get_db)):
    await db.execute(text('SELECT 1'))
    return {'status': 'ok', 'db': 'ok'}
