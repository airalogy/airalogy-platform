from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routers.access import OrganizationalUnitCreateParams
from app.routers.projects import ProjectUpdateParams
from app.services.unit_scope import branch_ids


def test_branch_closure_is_scoped_and_rejects_invalid_trees():
    parents = {1: None, 2: 1, 3: 2, 4: 3, 5: 1}
    assert branch_ids(parents, 2, True) == {2, 3, 4}
    assert branch_ids(parents, 2, False) == {2}
    with pytest.raises(HTTPException) as missing:
        branch_ids(parents, 6, True)
    assert missing.value.status_code == 404
    with pytest.raises(HTTPException) as cycle:
        branch_ids({1: 2, 2: 1}, 1, True)
    assert cycle.value.status_code == 409


def test_custom_label_and_patch_semantics():
    data = dict(lab_id=uuid4(), uid="college", name="Science")
    assert OrganizationalUnitCreateParams(**data, type_label=" Faculty ").type_label == "Faculty"
    with pytest.raises(ValidationError):
        OrganizationalUnitCreateParams(**data, type_label="a" * 33)
    assert "responsible_unit_id" not in ProjectUpdateParams(name="Test").model_fields_set
    assert "responsible_unit_id" in ProjectUpdateParams(responsible_unit_id=None).model_fields_set
    with pytest.raises(ValidationError):
        ProjectUpdateParams(responsible_unit_id=0)
