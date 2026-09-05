async def test_health_reports_service_up(client) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["mongo"] == "ok"


async def test_health_reports_mongo_error_when_database_unreachable(app, client) -> None:
    app.state.container.mongo.client.close()

    response = await client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "error"
    assert body["mongo"] == "error"