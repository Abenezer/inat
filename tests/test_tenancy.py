async def test_provisioning_creates_tenant_database_with_seed(container) -> None:
    from inat.domain import SYSTEM_DOCUMENT_TYPES

    service = container.tenancy

    await service.provision("org-cdt")

    tenant = service.tenant_db("org-cdt")
    assert set(await tenant.list_collection_names()) == {"document_types", "settings", "documents"}
    types = await tenant["document_types"].count_documents({})
    assert types == len(SYSTEM_DOCUMENT_TYPES)
    settings = await tenant["settings"].find_one({"_id": "tenant"})
    assert settings is not None
    assert settings["org_id"] == "org-cdt"


async def test_provisioning_is_idempotent(container) -> None:
    from inat.domain import SYSTEM_DOCUMENT_TYPES

    service = container.tenancy

    await service.provision("org-cdt")
    await service.provision("org-cdt")

    tenant = service.tenant_db("org-cdt")
    assert (
        await tenant["document_types"].count_documents({}) == len(SYSTEM_DOCUMENT_TYPES)
    )


async def test_provisioning_refreshes_system_types_for_existing_tenants(container) -> None:
    from inat.domain import SYSTEM_DOCUMENT_TYPES

    service = container.tenancy
    await service.provision("org-cdt")
    tenant = service.tenant_db("org-cdt")

    current = await tenant["document_types"].find_one({"code": "outgoing_invoice"})
    assert {f["field"] for f in current["fields"]} == {
        "customerName",
        "customerTin",
        "invoiceNumber",
        "date",
        "amount",
        "lineItems",
    }

    await tenant["document_types"].update_one(
        {"code": "outgoing_invoice"},
        {
            "$set": {
                "fields": [
                    f for f in current["fields"] if f["field"] in ("customerName", "amount")
                ]
            }
        },
    )

    await service.provision("org-cdt")
    refreshed = await tenant["document_types"].find_one({"code": "outgoing_invoice"})
    outgoing = next(t for t in SYSTEM_DOCUMENT_TYPES if t.code == "outgoing_invoice")
    assert {f["field"] for f in refreshed["fields"]} == {f.field for f in outgoing.fields}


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