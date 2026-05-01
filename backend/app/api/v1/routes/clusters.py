"""Cluster endpoints — read-only views over the asset_clusters table.

The table is populated by the daily background scheduler. Endpoints are
authenticated to keep usage attributable, but the data itself is global
(not per-user).
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.asset_cluster import AssetClusterRead, ClusterListResponse
from app.services import asset_clustering

router = APIRouter(prefix="/clusters", tags=["clusters"])


@router.get("", response_model=ClusterListResponse)
async def list_clusters(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClusterListResponse:
    items = await asset_clustering.list_clusters(db)
    return ClusterListResponse(
        items=[AssetClusterRead.model_validate(it) for it in items],
        total=len(items),
    )


@router.get("/{coin_id}", response_model=AssetClusterRead)
async def get_cluster_for_coin(
    coin_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssetClusterRead:
    row = await asset_clustering.get_cluster_for_coin(db, coin_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No cluster assignment for coin_id={coin_id!r}",
        )
    return AssetClusterRead.model_validate(row)
