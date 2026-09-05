async def test_app_registered_tasks_run_inline(app) -> None:
    broker = app.state.broker
    task = broker.find_task("process_document")
    assert task is not None

    await task.kiq("doc-1", "org-1")
    await broker.wait_all()