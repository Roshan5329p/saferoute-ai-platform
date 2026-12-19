"""User saved vehicles CRUD router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import User, Vehicle
from app.db.session import get_db

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


class VehicleCreate(BaseModel):
    category: str = Field(..., pattern="^(two_wheeler|car|heavy_vehicle)$")
    label: str = Field(..., min_length=1, max_length=100)
    height_m: float | None = Field(default=None, ge=0.5, le=6.0)
    weight_tons: float | None = Field(default=None, ge=0.05, le=80.0)
    is_default: bool = False


class VehiclePatch(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=100)
    height_m: float | None = Field(default=None, ge=0.5, le=6.0)
    weight_tons: float | None = Field(default=None, ge=0.05, le=80.0)
    is_default: bool | None = None


def _out(v: Vehicle) -> dict:
    return {
        "id": v.id,
        "category": v.category,
        "label": v.label,
        "height_m": v.height_m,
        "weight_tons": v.weight_tons,
        "is_default": v.is_default,
        "created_at": v.created_at.isoformat() if v.created_at else None,
    }


@router.get("")
def list_vehicles(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    items = db.query(Vehicle).filter(Vehicle.user_id == current_user.id).order_by(Vehicle.is_default.desc()).all()
    return [_out(v) for v in items]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_vehicle(
    body: VehicleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if body.is_default:
        db.query(Vehicle).filter(Vehicle.user_id == current_user.id).update({"is_default": False})
    v = Vehicle(
        user_id=current_user.id,
        category=body.category,
        label=body.label.strip(),
        height_m=body.height_m,
        weight_tons=body.weight_tons,
        is_default=body.is_default,
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return _out(v)


@router.patch("/{vehicle_id}")
def update_vehicle(
    vehicle_id: str,
    body: VehiclePatch,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    v = db.query(Vehicle).filter(Vehicle.id == vehicle_id, Vehicle.user_id == current_user.id).first()
    if v is None:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    if body.is_default is True:
        db.query(Vehicle).filter(Vehicle.user_id == current_user.id).update({"is_default": False})
    if body.label is not None:
        v.label = body.label.strip()
    if body.height_m is not None:
        v.height_m = body.height_m
    if body.weight_tons is not None:
        v.weight_tons = body.weight_tons
    if body.is_default is not None:
        v.is_default = body.is_default
    db.commit()
    db.refresh(v)
    return _out(v)


@router.delete("/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vehicle(
    vehicle_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    v = db.query(Vehicle).filter(Vehicle.id == vehicle_id, Vehicle.user_id == current_user.id).first()
    if v is None:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    db.delete(v)
    db.commit()
