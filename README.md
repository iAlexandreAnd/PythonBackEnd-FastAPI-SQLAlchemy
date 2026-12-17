
## Running Locally

Start the full local stack with:

```sh
docker compose up --build
```

Once running, the services are available at:

- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- Backend healthcheck: `http://localhost:8000/health`
- PostgreSQL: `localhost:5432`

To reset the database and seeded data:

```sh
docker compose down -v
docker compose up --build
```

