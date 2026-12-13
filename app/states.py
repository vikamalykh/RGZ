from fastapi import HTTPException


#условный минимальный балл учебной модели
MIN_SCORE = 150
EDIT_FIELDS = {'full_name', 'email', 'program', 'education_document', 'score'}


def require(condition, detail):
    if not condition:
        raise HTTPException(422, detail)


class State:
    actions = {}

    def available(self, role):
        return [action for action, allowed in self.actions.items() if allowed == role]

    def perform(self, item, action, role, data):
        if action not in self.actions:
            raise HTTPException(409, 'Действие недоступно в текущем состоянии')
        if self.actions[action] != role:
            raise HTTPException(403, 'Роль не имеет права на действие')
        fields = data.model_dump(exclude_unset=True, exclude={'comment'})
        allowed = set()
        if action == 'submit' and item['status'] == 'rework':
            allowed = EDIT_FIELDS
        elif action == 'check_documents':
            allowed = {'documents_ok'}
        require(set(fields) <= allowed, 'Переданы недопустимые поля')
        require(all(value is not None for value in fields.values()), 'Поля не могут быть пустыми')
        getattr(self, action)(item, fields)

    #повторная отправка сбрасывает результаты проверок
    def submit(self, item, fields):
        item.update(fields)
        item['documents_ok'] = None
        item['scores_ok'] = None
        item['status'] = 'checking'


class RegisteredState(State):
    actions = {'submit': 'system'}


class CheckingState(State):
    actions = {'check_documents': 'secretary', 'check_scores': 'commission'}

    def check_documents(self, item, fields):
        require(item['documents_ok'] is None, 'Документы уже проверены')
        require('documents_ok' in fields, 'Укажите результат проверки документов')
        item['documents_ok'] = fields['documents_ok']
        self.finish(item)

    def check_scores(self, item, fields):
        require(item['scores_ok'] is None, 'Баллы уже проверены')
        item['scores_ok'] = item['score'] >= MIN_SCORE
        self.finish(item)

    #статус меняется только после завершения обеих проверок
    def finish(self, item):
        if item['documents_ok'] is not None and item['scores_ok'] is not None:
            item['status'] = 'checked'


class CheckedState(State):
    actions = {'return_for_rework': 'system', 'send_to_decision': 'system'}

    def return_for_rework(self, item, fields):
        require(item['documents_ok'] is False, 'Документы не требуют доработки')
        item['status'] = 'rework'

    def send_to_decision(self, item, fields):
        require(item['documents_ok'] is True, 'Документы не прошли проверку')
        item['status'] = 'decision'


class ReworkState(State):
    actions = {'submit': 'applicant', 'expire': 'system'}

    def submit(self, item, fields):
        require(bool(fields), 'Передайте исправленные данные заявления')
        super().submit(item, fields)

    def expire(self, item, fields):
        item['status'] = 'expired'


class DecisionState(State):
    actions = {'approve': 'commission', 'reject': 'commission'}

    def approve(self, item, fields):
        require(item['scores_ok'] is True, 'Недостаточно баллов')
        item['status'] = 'accepted'

    def reject(self, item, fields):
        require(item['scores_ok'] is False, 'Условие отказа не выполнено')
        item['status'] = 'rejected'


class AcceptedState(State):
    pass


class RejectedState(State):
    pass


class ExpiredState(State):
    pass


#восстановление объекта состояния по статусу
STATES = {
    'registered': RegisteredState, 'checking': CheckingState, 'checked': CheckedState,
    'rework': ReworkState, 'decision': DecisionState, 'accepted': AcceptedState,
    'rejected': RejectedState, 'expired': ExpiredState,
}
