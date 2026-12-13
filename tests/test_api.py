from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
PATH = '/api/v1/applications'


#используем один цикл событий для всех запросов тестов
@pytest.fixture(scope='session', autouse=True)
def session_client():
    with client:
        yield


def headers(role):
    return {'X-Role': role, 'X-Actor': 'Test user'}


def create_item(score=200):
    #создание отдельного тестового заявления
    data = {'full_name': 'Иван Иванов', 'email': 'test@example.com',
            'program': 'Бизнес-информатика', 'education_document': 'Аттестат 123', 'score': score}
    response = client.post(PATH, json=data, headers=headers('applicant'))
    assert response.status_code == 201
    result = response.json()
    return result


@pytest.fixture
def item():
    return create_item()


def act(item, action, role, data=None):
    return client.post(f"{PATH}/{item['id']}/actions/{action}",
                       json=data or {}, headers=headers(role))


def test_create(item):
    assert item['status'] == 'registered'
    assert item['documents_ok'] is None and item['scores_ok'] is None
    assert item['number'].startswith('APP-')
    history = client.get(f"{PATH}/{item['id']}/history").json()
    assert history[0]['action'] == 'create'
    assert history[0]['from_status'] is None
    assert history[0]['to_status'] == 'registered'


def test_submit(item):
    response = act(item, 'submit', 'system')
    assert response.status_code == 200
    assert response.json()['status'] == 'checking'


def test_invalid_action(item):
    response = act(item, 'approve', 'commission')
    assert response.status_code == 409
    assert response.json()['error'] == 'invalid_action'


def test_forbidden(item):
    assert act(item, 'submit', 'secretary').status_code == 403
    assert act(item, 'submit', 'applicant').status_code == 403
    assert client.get(f"{PATH}/{item['id']}/actions", headers=headers('system')).json() == ['submit']


def test_health():
    assert client.get('/health').json() == {'status': 'ok', 'db': 'ok'}


def test_accepted(item):
    assert act(item, 'submit', 'system').status_code == 200
    assert act(item, 'check_scores', 'commission').json()['status'] == 'checking'
    assert act(item, 'check_documents', 'secretary', {'documents_ok': True}).json()['status'] == 'checked'
    assert act(item, 'return_for_rework', 'system').status_code == 422
    assert act(item, 'send_to_decision', 'system').json()['status'] == 'decision'
    assert act(item, 'reject', 'commission').status_code == 422
    assert act(item, 'approve', 'commission').json()['status'] == 'accepted'
    assert client.get(f"{PATH}/{item['id']}/actions", headers=headers('commission')).json() == []
    assert act(item, 'approve', 'commission').status_code == 409


def test_rework_and_expire(item):
    act(item, 'submit', 'system')
    act(item, 'check_documents', 'secretary', {'documents_ok': False})
    act(item, 'check_scores', 'commission')
    assert act(item, 'return_for_rework', 'system').json()['status'] == 'rework'
    assert act(item, 'submit', 'system').status_code == 403
    assert act(item, 'submit', 'applicant').status_code == 422
    result = act(item, 'submit', 'applicant', {'education_document': 'Аттестат 456'}).json()
    assert result['status'] == 'checking'
    assert result['documents_ok'] is None and result['scores_ok'] is None
    assert result['education_document'] == 'Аттестат 456'
    act(item, 'check_documents', 'secretary', {'documents_ok': False})
    act(item, 'check_scores', 'commission')
    act(item, 'return_for_rework', 'system')
    assert act(item, 'expire', 'system').json()['status'] == 'expired'


def test_rejected():
    item = create_item(149)
    act(item, 'submit', 'system')
    act(item, 'check_documents', 'secretary', {'documents_ok': True})
    act(item, 'check_scores', 'commission')
    act(item, 'send_to_decision', 'system')
    assert act(item, 'approve', 'commission').status_code == 422
    assert act(item, 'reject', 'commission').json()['status'] == 'rejected'


def test_filters_and_errors(item):
    assert client.get(f'{PATH}/{uuid4()}').status_code == 404
    assert client.get(PATH, params={'limit': 101}).status_code == 422
    assert client.get(PATH, params=[('status', 'registered'), ('status', 'checking'),
                                    ('program', item['program'])]).json()['total'] >= 1
    assert client.get(f"{PATH}/{item['id']}").json()['id'] == item['id']
    assert act(item, 'submit', 'system', {'score': 301}).status_code == 422
    assert client.get(f"{PATH}/{item['id']}/history").json()[-1]['action'] == 'create'


def test_repeat_check(item):
    act(item, 'submit', 'system')
    assert act(item, 'check_documents', 'secretary', {'documents_ok': False}).json()['status'] == 'checking'
    assert act(item, 'check_documents', 'secretary', {'documents_ok': True}).status_code == 422
    assert act(item, 'check_scores', 'commission').json()['status'] == 'checked'
    history = client.get(f"{PATH}/{item['id']}/history").json()
    assert [row['action'] for row in history] == ['create', 'submit', 'check_documents', 'check_scores']


def test_score_boundary():
    item = create_item(150)
    act(item, 'submit', 'system')
    act(item, 'check_documents', 'secretary', {'documents_ok': True})
    assert act(item, 'check_scores', 'commission').json()['scores_ok'] is True
    act(item, 'send_to_decision', 'system')
    assert act(item, 'approve', 'commission').json()['status'] == 'accepted'


def test_rework_and_accept(item):
    act(item, 'submit', 'system')
    act(item, 'check_scores', 'commission')
    act(item, 'check_documents', 'secretary', {'documents_ok': False})
    act(item, 'return_for_rework', 'system')
    assert act(item, 'submit', 'applicant', {'education_document': 'Аттестат 456'}).json()['status'] == 'checking'
    act(item, 'check_documents', 'secretary', {'documents_ok': True})
    act(item, 'check_scores', 'commission')
    act(item, 'send_to_decision', 'system')
    assert act(item, 'approve', 'commission').json()['status'] == 'accepted'

#проверяем защиту ветки
def test_branch_protection():
    assert False
