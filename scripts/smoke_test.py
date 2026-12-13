import json
import time
from urllib.request import Request, urlopen

BASE = 'http://127.0.0.1:8000'


def post(path, data, expected, role):
    request = Request(BASE + path, data=json.dumps(data).encode(), method='POST',
                      headers={'Content-Type': 'application/json', 'X-Role': role, 'X-Actor': 'Smoke test'})
    with urlopen(request, timeout=5) as response:
        assert response.status == expected
        return json.load(response)


#ожидание готовности приложения
for attempt in range(60):
    try:
        with urlopen(BASE + '/health', timeout=3) as response:
            if response.status == 200 and json.load(response)['db'] == 'ok':
                break
    except OSError:
        time.sleep(2)
else:
    raise RuntimeError('Приложение не готово')

#создание заявления и его отправка на проверку
path = '/api/v1/applications'
item = post(path, {'full_name': 'Test Applicant', 'email': 'smoke@example.com',
                   'program': 'Business Informatics', 'education_document': 'Certificate', 'score': 200}, 201, 'applicant')
assert item['status'] == 'registered'
result = post(f"{path}/{item['id']}/actions/submit", {}, 200, 'system')
assert result['status'] == 'checking'
print('Smoke test passed')
