async def test_provisioning_creates_tenant_database_with_seed(container) -> None:
    service = container.tenancy

    await service.provision("org-cdt")

    tenant = service.tenant_db("org-cdt")
    assert set(await tenant.list_collection_names()) == {"document_types", "settings", "documents"}
    types = await tenant["document_types"].count_documents({})
    assert types == 7
    settings = await tenant["settings"].find_one({"_id": "tenant"})
    assert settings is not None
    assert settings["org_id"] == "org-cdt"


async def test_provisioning_is_idempotent(container) -> None:
    service = container.tenancy

    await service.provision("org-cdt")
    await service.provision("org-cdt")

    tenant = service.tenant_db("org-cdt")
    assert await tenant["document_types"].count_documents({}) == 7


async def test_system_tenants_collection_records_provisioning(container) -> None:
    service = container.tenancy

    await service.provision("org-cdt")

    record = await container.tenancy.system_db["tenants"].find_one({"org_id": "org-cdt"})
    assert record is not None
    assert record["tenant_db"] == f"tenant_{'org-cdt'}"


async def test_system_db_has_users_and_connectors_collections(container) -> None:
    await container.tenancy.provision("org-cdt")

    system_db = container.tenancy.system_db
    names = await system_db.list_collection_names()
    assert "tenants" in names
    assert "users" in names
    assert "connectors" in names