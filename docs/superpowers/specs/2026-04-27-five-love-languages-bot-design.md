# Дизайн: Телеграм-бот «5 языков любви»

**Дата:** 2026-04-27  
**Статус:** Approved

---

## Обзор

Публичный Telegram-бот, помогающий пользователям регулярно проявлять заботу о близких людях в соответствии с их языками любви (по книге Гэри Чепмена «Пять языков любви»).

Пользователь ведёт список людей. Каждому человеку назначается от 1 до 5 языков любви с приоритетом (1 — самый важный). Языки, которые не откликаются, помечаются неактивными — по ним уведомлений нет. Бот отправляет умные уведомления с конкретными идеями действий, частота которых определяется приоритетом языка.

---

## Стек технологий

| Компонент | Технология |
|-----------|-----------|
| Бот | Python 3.12, aiogram 3.x |
| БД | PostgreSQL 15 |
| Очередь задач | Redis 7 + Celery |
| AI | Anthropic Claude API (claude-haiku-4-5) |
| Миграции | Alembic |
| ORM | SQLAlchemy 2.x (async) |
| Контейнеризация | Docker + Docker Compose |
| Reverse proxy | nginx + Let's Encrypt (certbot) |
| Хостинг | VPS, Ubuntu 22.04 (Hetzner CX22 ~4€/мес) |

---

## Архитектура

Система состоит из пяти Docker-сервисов:

- **bot** — aiogram-приложение, принимает Telegram webhook, обрабатывает команды и callback'и
- **celery_worker** — выполняет задачи: отправка уведомлений, запросы к Claude API
- **celery_beat** — планировщик, каждую минуту проверяет `notification_settings` и ставит задачи в очередь
- **postgres** — основная реляционная БД
- **redis** — брокер задач Celery

Бот работает через **webhook** (не polling): Telegram отправляет обновления на `https://<domain>/webhook`.

---

## Структура проекта

```
five-languages-of-love/
├── bot/
│   ├── handlers/        # Telegram command/callback handlers
│   ├── services/        # Бизнес-логика (people, notifications, quiz, ideas)
│   ├── models/          # SQLAlchemy модели
│   ├── tasks/           # Celery tasks
│   ├── ideas/           # Банк идей (JSON по языкам любви)
│   └── main.py          # Точка входа
├── alembic/             # Миграции БД
├── docker-compose.yml
├── Dockerfile
├── nginx.conf
├── .env.example
└── requirements.txt
```

---

## База данных

### `users`
| Поле | Тип | Описание |
|------|-----|----------|
| telegram_id | BIGINT PK | ID пользователя в Telegram |
| timezone | VARCHAR | Часовой пояс (напр. `Europe/Moscow`) |
| created_at | TIMESTAMPTZ | Дата регистрации |
| is_active | BOOLEAN | Не заблокировал ли бота |

### `people`
| Поле | Тип | Описание |
|------|-----|----------|
| id | UUID PK | |
| user_id | BIGINT FK → users | |
| name | VARCHAR(100) | Имя человека |
| notes | TEXT | Заметки (необязательно) |
| created_at | TIMESTAMPTZ | |

### `person_love_languages`
| Поле | Тип | Описание |
|------|-----|----------|
| id | UUID PK | |
| person_id | UUID FK → people | |
| love_language | ENUM | Один из 5 языков любви |
| priority | SMALLINT 1–5 | Приоритет (1 = самый важный) |
| is_active | BOOLEAN | false = не откликается, уведомлений нет |

Уникальный индекс: `(person_id, love_language)` — один язык один раз на человека.

### `notification_settings`
| Поле | Тип | Описание |
|------|-----|----------|
| id | UUID PK | |
| person_love_language_id | UUID FK → person_love_languages | |
| frequency_days | FLOAT | Интервал уведомлений в днях |
| last_sent_at | TIMESTAMPTZ | Когда отправили последний раз |
| next_send_at | TIMESTAMPTZ | Когда отправить следующий раз |
| smart_mode | BOOLEAN | Авто-частота по приоритету |
| is_active | BOOLEAN | Включены ли уведомления |

**Индекс:** `notification_settings(next_send_at, is_active)` — для быстрой выборки Celery Beat.

### `quiz_sessions`
| Поле | Тип | Описание |
|------|-----|----------|
| id | UUID PK | |
| user_id | BIGINT FK → users | |
| target_name | VARCHAR | Имя человека, для которого проходят тест |
| current_step | SMALLINT | Текущий шаг (0–9) |
| answers | JSONB | Накопленные ответы (баллы по всем 5 языкам) |
| created_at | TIMESTAMPTZ | |

### `sent_ideas`
| Поле | Тип | Описание |
|------|-----|----------|
| id | UUID PK | |
| person_love_language_id | UUID FK → person_love_languages | |
| idea_text | TEXT | Текст отправленной идеи |
| sent_at | TIMESTAMPTZ | |

### `custom_ideas`
| Поле | Тип | Описание |
|------|-----|----------|
| id | UUID PK | |
| person_love_language_id | UUID FK → person_love_languages | |
| text | TEXT | Текст идеи, добавленной пользователем |
| scheduled_for | TIMESTAMPTZ nullable | Конкретная дата срабатывания; NULL = без срока |
| is_done | BOOLEAN | Пользователь отметил как выполненное |
| created_at | TIMESTAMPTZ | |

**Индекс:** `custom_ideas(scheduled_for, is_done)` — для выборки запланированных идей в Celery Beat.

---

## 5 языков любви (ENUM)

- `words_of_affirmation` — Слова признания
- `acts_of_service` — Помощь и забота
- `receiving_gifts` — Подарки
- `quality_time` — Качественное время
- `physical_touch` — Прикосновения

---

## Ключевые сценарии

### 1. Регистрация

`/start` → бот приветствует, запрашивает часовой пояс (список кнопок), создаёт запись в `users`.

### 2. Добавление человека

```
/add
→ Ввести имя
→ Выбрать способ определения языков любви:
    [А] Указать вручную  →  мультиселект из 5 языков + расставить приоритеты
    [Б] Пройти тест      →  Quiz flow (10 вопросов) → результат с подтверждением
→ Бот создаёт person_love_languages для каждого активного языка
→ Бот автоматически настраивает notification_settings по приоритету (smart mode)
   или предлагает указать частоту вручную
→ Готово
```

**Умная частота (smart_mode) по приоритету:**
| Приоритет | Частота |
|-----------|---------|
| 1 | каждые 3 дня |
| 2 | каждые 7 дней |
| 3 | каждые 14 дней |
| 4 | каждые 30 дней |
| 5 | каждые 60 дней |
| неактивный | нет уведомлений |

**Пример:** Маша — слова признания (приоритет 1, раз в 3 дня), качественное время (приоритет 2, раз в 7 дней), помощь и забота (приоритет 3, раз в 14 дней). Подарки и прикосновения — неактивны.

### 3. Тест на язык любви (Quiz flow)

10 вопросов-пар: пользователю предлагаются два высказывания, он выбирает более близкое. Каждый ответ начисляет балл одному из 5 языков. По итогу бот показывает все 5 языков, ранжированных по баллам:

```
Результат теста для Маши:
1. 💬 Слова признания — 6 баллов
2. ⏱ Качественное время — 4 балла
3. 🤝 Помощь и забота — 3 балла
4. 🎁 Подарки — 1 балл
5. 🤗 Прикосновения — 1 балл

[Подтвердить] [Скорректировать]
```

При корректировке пользователь может убрать языки, которые не откликаются, и изменить порядок приоритетов. Языки с нулевыми баллами предлагаются как неактивные по умолчанию.

Сессия сохраняется в `quiz_sessions` — пользователь может прервать и продолжить позже.

### 4. Добавление пользовательской идеи

```
/add_idea (или из главного меню)
→ Выбрать человека из списка
→ Выбрать язык любви (из активных для этого человека)
→ Написать текст идеи
→ Выбрать тип:
    [А] На конкретную дату → ввести дату → scheduled_for = дата
    [Б] Без срока          → always-on, highest priority (scheduled_for = NULL)
→ Сохранить в custom_ideas
```

### 5. Получение уведомления

```
Celery Beat (каждую минуту) — два типа проверок:

1. Регулярные уведомления:
   SELECT ns.* FROM notification_settings ns
   WHERE ns.next_send_at <= now() AND ns.is_active = true
   → ставит задачу send_regular_notification в очередь

2. Запланированные пользовательские идеи:
   SELECT ci.* FROM custom_ideas ci
   WHERE ci.scheduled_for <= now() AND ci.is_done = false
   → ставит задачу send_scheduled_idea в очередь

Celery Worker (send_regular_notification):
  1. Достаёт person_love_language → person → user
  2. Получает pending custom_ideas (is_done=false, scheduled_for IS NULL)
     для этого person_love_language_id — это слот с наивысшим приоритетом
  3. Добирает AI-идеи до 3 штук:
       0 custom → 3 AI-идеи
       1 custom → 1 custom + 2 AI
       2 custom → 2 custom + 1 AI
       3+ custom → 3 custom (AI не запрашивается)
  4. Отправляет сообщение с кнопками:
       ✅ Сделано
       ⏰ Напомнить завтра
       🔄 Другие идеи
  5. Сохраняет показанные AI-идеи в sent_ideas
  6. Обновляет last_sent_at, вычисляет next_send_at = now() + frequency_days

Celery Worker (send_scheduled_idea):
  1. Достаёт custom_idea → person_love_language → person → user
  2. Отправляет отдельное уведомление:
     "💡 Запланированная идея для {name}: {text}"
     Кнопки: ✅ Сделано | ⏰ Напомнить завтра
```

### 6. Реакции на уведомление

**Регулярное уведомление:**
- **✅ Сделано** → `next_send_at = now() + frequency_days`; кастомные идеи в этом уведомлении помечаются `is_done = true`; AI-идеи сохраняются в `sent_ideas`
- **⏰ Напомнить завтра** → `next_send_at = now() + 1 day`; ничего не помечается выполненным
- **🔄 Другие идеи** → генерирует новый набор (исключая уже показанные в этой сессии); кастомные идеи остаются на месте, заменяются только AI-идеи

**Запланированное уведомление:**
- **✅ Сделано** → `custom_ideas.is_done = true`
- **⏰ Напомнить завтра** → `custom_ideas.scheduled_for = now() + 1 day`

### 7. Управление списком

- `/list` — показать всех людей; для каждого — активные языки любви с приоритетом и датой следующего уведомления
- `/edit` — изменить имя, заметки, языки любви (приоритеты, активность), частоту уведомлений
- `/ideas` — показать все pending `custom_ideas` пользователя с возможностью отметить выполненной или удалить
- `/pause <имя>` — приостановить все уведомления по человеку (`is_active = false` для всех его `notification_settings`)
- `/delete <имя>` — удалить человека и все связанные записи

---

## Генерация идей (Ideas Engine)

**Двухуровневый подход:**

1. **Банк идей** — JSON-файл для каждого языка любви, ~20–30 заготовок (шаблоны с плейсхолдером `{name}`).  
   Пример для `words_of_affirmation`: `"Напиши {name} сообщение с тремя вещами, которые тебе в ней/нём нравятся"`

2. **Персонализация через Claude** — Claude Haiku берёт 3 заготовки из банка и адаптирует их под конкретное имя, делая идеи живыми. Промпт передаёт: имя, язык любви, уже отправленные идеи для исключения повторов.

**Исчерпание идей:** если все шаблоны из банка уже были отправлены для данной пары `(person, love_language)`, `sent_ideas` для неё очищается и цикл начинается заново.

**Фолбек:** если Claude API недоступен — отправляется сырой шаблон из банка без персонализации.

---

## Деплой

### Окружение (.env)

```
BOT_TOKEN=                    # Telegram Bot Token
ANTHROPIC_API_KEY=            # Anthropic API Key
DATABASE_URL=postgresql+asyncpg://user:pass@postgres:5432/lovebot
REDIS_URL=redis://redis:6379/0
WEBHOOK_URL=https://<domain>/webhook
WEBHOOK_SECRET=               # Случайная строка — передаётся в setWebhook как secret_token, aiogram проверяет каждый входящий запрос
```

### Шаги деплоя

1. Арендовать VPS (Ubuntu 22.04, минимум 2GB RAM — Hetzner CX22)
2. Установить Docker + Docker Compose
3. `git clone` репозитория, заполнить `.env`
4. Получить SSL-сертификат (certbot + nginx в Compose)
5. `docker compose up -d`
6. `docker compose exec bot alembic upgrade head` — применить миграции
7. Зарегистрировать Telegram webhook: `POST https://api.telegram.org/bot<token>/setWebhook`

### docker-compose.yml — сервисы

- `postgres` — том для персистентности данных
- `redis` — том для персистентности очереди
- `bot` — depends_on postgres, redis; restart: always
- `celery_worker` — depends_on redis, postgres; restart: always
- `celery_beat` — depends_on redis, postgres; restart: always
- `nginx` — 80→443 redirect, SSL termination, proxy → bot:8080

---

## Обработка ошибок

- **Claude API недоступен** → фолбек на шаблоны из банка идей, уведомление всё равно отправляется
- **Telegram недоступен** → Celery retry с exponential backoff (макс. 3 попытки)
- **Пользователь заблокировал бота** → TelegramForbiddenError → `users.is_active = false`, уведомления отключаются
- **Потеря соединения с БД** → SQLAlchemy connection pool с автореконнектом

---

## Тестирование

- Unit-тесты: services (логика расписания, подсчёт результатов quiz, расстановка приоритетов), ideas engine (банк + фолбек)
- Integration-тесты: handlers с mock Telegram API, Celery tasks с тестовой БД
- Нет мокирования БД — тесты используют реальный PostgreSQL в Docker
