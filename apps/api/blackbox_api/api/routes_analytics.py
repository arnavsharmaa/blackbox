from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from blackbox_api.analytics import AnalyticsResponse, compute_analytics
from blackbox_api.api.auth import TokenScope, get_token_scope
from blackbox_api.reports.digest import FleetDigest, build_digest
from blackbox_api.storage.db import get_db
from blackbox_api.storage.repository import IncidentRepository

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/analytics", response_model=AnalyticsResponse)
def get_analytics(
    db: Annotated[Session, Depends(get_db)],
    scope: Annotated[TokenScope, Depends(get_token_scope)],
    facility: str | None = None,
    start_after: datetime | None = None,
    start_before: datetime | None = None,
) -> AnalyticsResponse:
    """Fleet analytics, scoped to the token's facility when limited.

    start_after/start_before window the aggregation (e.g. "this week"),
    except calibration, which always reflects all engineer verdicts.
    """
    return compute_analytics(
        IncidentRepository(db),
        facility=scope.facility or facility,
        start_after=start_after,
        start_before=start_before,
    )


@router.get("/digest", response_model=FleetDigest)
def get_digest(
    db: Annotated[Session, Depends(get_db)],
    scope: Annotated[TokenScope, Depends(get_token_scope)],
    days: Annotated[int, Query(ge=1, le=365)] = 7,
    facility: str | None = None,
) -> FleetDigest:
    """The window's incidents as one readable ops summary.

    JSON fields plus a ready-to-paste Markdown rendering; facility
    scoping follows the token, exactly like /api/analytics.
    """
    repo = IncidentRepository(db)
    return build_digest(repo, days, facility=scope.facility or facility)
