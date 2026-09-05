async def test_app_registered_tasks_run_inline(app) -> None:
    broker = app.state.broker
    task = broker.find_task("process_document")
    assert task is not None

    await task.kiq("12345678-1234-5678-1234-567812345678", "org-cdt")
    await broker.wait_all()