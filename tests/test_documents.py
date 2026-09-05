async def test_document_id_sequence_is_per_tenant(container) -> None:
    service = container.tenancy
    await service.provision("org-cdt")
    await service.provision("org-finado")

    a1 = await service.next_document_id("org-cdt")
    a2 = await service.next_document_id("org-cdt")
    b1 = await service.next_document_id("org-finado")

    assert a1 == f"DOC-{a1.split('-')[1]}-000001"
    assert a2.endswith("000002")
    assert b1.endswith("000001")


async def test_document_record_has_uuid_primary_key_distinct_from_human_id(container) -> None:
    service = container.tenancy
    await service.provision("org-cdt")

    doc = await service.create_document("org-cdt", doc_number="DOC-2026-000001")
    assert doc.id is not None
    assert str(doc.id) != "DOC-2026-000001"

    assert doc.id == (await service.get_document("org-cdt", doc.id)).id