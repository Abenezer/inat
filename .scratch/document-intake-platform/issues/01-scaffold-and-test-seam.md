# 01: Scaffold + test seam

**What to build:** A runnable FastAPI service with a health endpoint, configuration from environment variables, async MongoDB wiring, Taskiq + Redis job infrastructure, and a dependency-injection container exposing clean seams for the LLM, file storage, notifications, and authentication. Docker Compose runs Mongo, Redis, and MinIO. The test harness drives the HTTP API through TestClient with Taskiq jobs executed inline and fakes for all external systems (OpenRouter, S3, catch, truAuth), against a real MongoDB in a test container. One green smoke test proves the seam works.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] `GET /health` returns 200 on the running service
- [ ] A request flows through the DI container to the configured Mongo client
- [ ] Taskiq jobs can be executed inline in tests (no external worker required)
- [ ] Each external system (LLM, storage, notifications, auth) is injectable as a fake in tests
- [ ] A smoke test drives the app through TestClient and passes
- [ ] The test suite runs against a real MongoDB in a test container
- [ ] Docker Compose boots Mongo, Redis, and MinIO