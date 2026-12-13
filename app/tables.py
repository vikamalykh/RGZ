from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer,
    MetaData, String, Table, Text, Uuid,
)


#допустимые состояния заявления
STATUSES = ('registered', 'checking', 'checked', 'rework', 'decision', 'accepted', 'rejected', 'expired')
metadata = MetaData()


def now():
    return datetime.now(timezone.utc)


#таблица заявлений без orm
applications = Table(
    'applications', metadata,
    Column('id', Uuid, primary_key=True),
    Column('number', String(50), nullable=False, unique=True),
    Column('status', String(20), nullable=False, index=True),
    Column('created_at', DateTime(timezone=True), nullable=False),
    Column('updated_at', DateTime(timezone=True), nullable=False),
    Column('full_name', String(200), nullable=False),
    Column('email', String(200), nullable=False),
    Column('program', String(150), nullable=False, index=True),
    Column('education_document', String(100), nullable=False),
    Column('score', Integer, nullable=False),
    Column('documents_ok', Boolean),
    Column('scores_ok', Boolean),
    CheckConstraint(f'status IN {STATUSES}', name='valid_status'),
    CheckConstraint('score BETWEEN 0 AND 300', name='valid_score'),
)

#таблица истории действий
history = Table(
    'history', metadata,
    Column('id', Integer, primary_key=True),
    Column('application_id', Uuid, ForeignKey('applications.id'), nullable=False, index=True),
    Column('action', String(50), nullable=False),
    Column('from_status', String(20)),
    Column('to_status', String(20), nullable=False),
    Column('actor_role', String(30), nullable=False),
    Column('actor', String(200), nullable=False),
    Column('comment', Text),
    Column('occurred_at', DateTime(timezone=True), nullable=False),
)
