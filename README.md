# Министерство ничего

Небольшой пародийный сервис вымышленного федерального ведомства цифровой республики ОпенПейч. Проект состоит из независимых контейнеров frontend, backend и PostgreSQL.

## Запуск

```bash
cp .env.example .env
docker compose up --build -d
```

После запуска приложение доступно по адресу <http://localhost:8080>.

Проверка состояния:

```bash
curl http://localhost:8080/api/health
```

Остановка:

```bash
docker compose down
```

Данные PostgreSQL сохраняются в именованном volume `postgres_data`.

> Пародийный проект, не связанный с реальными государственными органами.
