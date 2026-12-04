from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Request
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, or_
from fastapi_cache.decorator import cache

from database import get_db
from models import (
    OrderDB,
    ProductDB,
    UserDB,
    ContactMessageDB,
    CartItemDB,
    AddressDB,
    TowerOrderDB,
)
from deps import get_current_admin, limiter
from email_utils import send_contact_form_notification, send_abandoned_cart_email
from utils import normalize_phone

router = APIRouter(tags=["Admin & General"])


class BulkCartActionRequest(BaseModel):
    user_ids: List[int]


class ContactMessage(BaseModel):
    name: str
    email: EmailStr
    message: str


@router.post("/contact")
@limiter.limit("5/minute")
async def send_contact_email(
    request: Request,
    contact: ContactMessage,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        new_msg = ContactMessageDB(
            name=contact.name, email=contact.email, message=contact.message
        )
        db.add(new_msg)
        db.commit()
    except Exception as e:
        print(f"Error saving contact message to DB: {e}")

    background_tasks.add_task(
        send_contact_form_notification, contact.name, contact.email, contact.message
    )

    return {"message": "Message sent successfully, queued for delivery"}


VALID_PAID_STATUSES = ["confirmed", "payment_received", "shipped", "out_for_delivery", "delivered"]


@router.get("/admin/stats")
async def get_admin_stats(
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(get_current_admin),
):
    total_orders = db.query(OrderDB).count()
    total_products = db.query(ProductDB).count()
    total_users = db.query(UserDB).count()

    # Real paid revenue: only confirmed, delivered, shipped orders (actual money collected)
    paid_revenue = (
        db.query(func.sum(OrderDB.total_amount))
        .filter(OrderDB.status.in_(VALID_PAID_STATUSES))
        .scalar()
        or 0.0
    )

    # Real paid orders count
    paid_orders = (
        db.query(OrderDB)
        .filter(OrderDB.status.in_(VALID_PAID_STATUSES))
        .count()
    )

    # Pending checkout revenue (unpaid attempts)
    pending_revenue = (
        db.query(func.sum(OrderDB.total_amount))
        .filter(OrderDB.status == "pending")
        .scalar()
        or 0.0
    )

    now = datetime.now(timezone.utc)
    thirty_days_ago = now - timedelta(days=30)
    sixty_days_ago = now - timedelta(days=60)

    current_paid_revenue = (
        db.query(func.sum(OrderDB.total_amount))
        .filter(
            OrderDB.status.in_(VALID_PAID_STATUSES),
            OrderDB.created_at >= thirty_days_ago,
        )
        .scalar()
        or 0.0
    )
    previous_paid_revenue = (
        db.query(func.sum(OrderDB.total_amount))
        .filter(
            OrderDB.status.in_(VALID_PAID_STATUSES),
            OrderDB.created_at >= sixty_days_ago,
            OrderDB.created_at < thirty_days_ago,
        )
        .scalar()
        or 0.0
    )

    if previous_paid_revenue == 0:
        growth = 100.0 if current_paid_revenue > 0 else 0.0
    else:
        growth = ((current_paid_revenue - previous_paid_revenue) / previous_paid_revenue) * 100.0

    return {
        "total_revenue": round(paid_revenue, 2),
        "pending_revenue": round(pending_revenue, 2),
        "total_orders": total_orders,
        "paid_orders": paid_orders,
        "total_products": total_products,
        "active_users": total_users,
        "growth": round(growth, 1),
    }


def _resolve_abandoned_cart_phones(db: Session, user_map: dict) -> None:
    """Resolve missing customer_phone values from AddressDB, OrderDB, and TowerOrderDB."""
    missing_uids = [uid for uid, data in user_map.items() if not data.get("customer_phone")]
    if not missing_uids:
        return

    # 1. Saved Address Book (default address first, then most recently updated)
    addresses = (
        db.query(AddressDB)
        .filter(AddressDB.user_id.in_(missing_uids), AddressDB.phone.isnot(None))
        .order_by(AddressDB.is_default.desc(), AddressDB.updated_at.desc(), AddressDB.id.desc())
        .all()
    )
    for addr in addresses:
        if not user_map[addr.user_id].get("customer_phone"):
            phone = normalize_phone(addr.phone)
            if phone:
                user_map[addr.user_id]["customer_phone"] = phone

    # 2. Previous or attempted Orders (matched by email)
    email_to_uid = {
        data["customer_email"].lower(): uid
        for uid, data in user_map.items()
        if not data.get("customer_phone") and data.get("customer_email")
    }
    if email_to_uid:
        orders = (
            db.query(OrderDB)
            .filter(
                func.lower(OrderDB.customer_email).in_(list(email_to_uid.keys())),
                OrderDB.phone.isnot(None),
            )
            .order_by(OrderDB.created_at.desc(), OrderDB.id.desc())
            .all()
        )
        for order in orders:
            uid = email_to_uid.get((order.customer_email or "").lower())
            if uid and not user_map[uid].get("customer_phone"):
                phone = normalize_phone(order.phone)
                if phone:
                    user_map[uid]["customer_phone"] = phone

    # 3. Tower Orders (matched by user_id or email)
    remaining_uids = [uid for uid, data in user_map.items() if not data.get("customer_phone")]
    remaining_email_to_uid = {
        data["customer_email"].lower(): uid
        for uid, data in user_map.items()
        if not data.get("customer_phone") and data.get("customer_email")
    }
    if remaining_uids or remaining_email_to_uid:
        filters = []
        if remaining_uids:
            filters.append(TowerOrderDB.user_id.in_(remaining_uids))
        if remaining_email_to_uid:
            filters.append(func.lower(TowerOrderDB.customer_email).in_(list(remaining_email_to_uid.keys())))

        tower_orders = (
            db.query(TowerOrderDB)
            .filter(or_(*filters), TowerOrderDB.customer_phone.isnot(None))
            .order_by(TowerOrderDB.created_at.desc(), TowerOrderDB.id.desc())
            .all()
        )
        for t_order in tower_orders:
            uid = t_order.user_id if t_order.user_id in user_map else remaining_email_to_uid.get((t_order.customer_email or "").lower())
            if uid and not user_map[uid].get("customer_phone"):
                phone = normalize_phone(t_order.customer_phone)
                if phone:
                    user_map[uid]["customer_phone"] = phone


@router.get("/admin/abandoned-carts")
async def get_abandoned_carts(
    hours_threshold: int = 1,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(get_current_admin),
):
    threshold_start = datetime.utcnow() - timedelta(hours=hours_threshold)
    threshold_end = datetime.utcnow() - timedelta(days=30)

    items = (
        db.query(CartItemDB)
        .options(joinedload(CartItemDB.user), joinedload(CartItemDB.product))
        .filter(
            CartItemDB.user_id.isnot(None),
            CartItemDB.quantity > 0,
            CartItemDB.updated_at <= threshold_start,
            CartItemDB.updated_at >= threshold_end,
        )
        .order_by(CartItemDB.updated_at.desc())
        .all()
    )

    user_map = {}
    for itm in items:
        if not itm.user:
            continue
        uid = itm.user_id
        if uid not in user_map:
            user_map[uid] = {
                "user_id": uid,
                "customer_name": itm.user.full_name or itm.user.email.split("@")[0],
                "customer_email": itm.user.email,
                "customer_phone": normalize_phone(getattr(itm.user, "phone", None)),
                "items": [],
                "cart_total": 0.0,
                "last_active": itm.updated_at,
                "reminder_sent": False,
                "reminder_sent_at": None,
                "raw_items": [],
            }

        prod_title = itm.product.title if itm.product else "Electronic Component"
        prod_price = float(itm.product.price or 0.0) if itm.product else 0.0
        prod_image = itm.product.image if itm.product else None
        item_subtotal = prod_price * itm.quantity

        user_map[uid]["items"].append({
            "cart_item_id": itm.id,
            "product_id": itm.product_id,
            "title": prod_title,
            "price": prod_price,
            "quantity": itm.quantity,
            "image": prod_image,
            "subtotal": round(item_subtotal, 2),
        })
        user_map[uid]["cart_total"] += item_subtotal
        user_map[uid]["raw_items"].append(itm)

        if itm.updated_at and itm.updated_at > user_map[uid]["last_active"]:
            user_map[uid]["last_active"] = itm.updated_at

        if itm.abandoned_email_sent_at:
            user_map[uid]["reminder_sent"] = True
            user_map[uid]["reminder_sent_at"] = itm.abandoned_email_sent_at

    _resolve_abandoned_cart_phones(db, user_map)

    # Filter out users who completed an order since their last cart activity
    abandoned_carts = []
    total_recoverable = 0.0
    reminders_sent_count = 0

    for uid, data in user_map.items():
        recent_order = (
            db.query(OrderDB)
            .filter(
                OrderDB.customer_email == data["customer_email"],
                OrderDB.created_at >= data["last_active"],
            )
            .first()
        )
        if not recent_order:
            data["cart_total"] = round(data["cart_total"], 2)
            total_recoverable += data["cart_total"]
            if data["reminder_sent"]:
                reminders_sent_count += 1
            # Remove raw_items from JSON payload
            data.pop("raw_items", None)
            abandoned_carts.append(data)

    # Sort most recent first
    abandoned_carts.sort(key=lambda c: c["last_active"] or datetime.min, reverse=True)

    return {
        "summary": {
            "total_abandoned_carts": len(abandoned_carts),
            "total_recoverable_revenue": round(total_recoverable, 2),
            "reminders_sent_count": reminders_sent_count,
            "pending_reminders_count": len(abandoned_carts) - reminders_sent_count,
        },
        "carts": abandoned_carts,
    }


@router.post("/admin/abandoned-carts/{target_user_id}/send")
async def send_single_abandoned_cart_reminder(
    target_user_id: int,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(get_current_admin),
):
    items = (
        db.query(CartItemDB)
        .options(joinedload(CartItemDB.user), joinedload(CartItemDB.product))
        .filter(CartItemDB.user_id == target_user_id)
        .all()
    )
    if not items or not items[0].user:
        raise HTTPException(status_code=404, detail="No active cart items found for this user")

    user = items[0].user
    success = send_abandoned_cart_email(user, items)
    if success:
        now = datetime.utcnow()
        for itm in items:
            itm.abandoned_email_sent_at = now
        db.commit()
        return {"message": f"Recovery reminder sent successfully to {user.email}", "success": True}
    else:
        raise HTTPException(status_code=500, detail="Failed to dispatch recovery email via Brevo")


@router.post("/admin/abandoned-carts/send-all")
async def send_all_abandoned_cart_reminders(
    hours_threshold: int = 1,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(get_current_admin),
):
    from scripts.abandoned_cart_check import check_abandoned_carts
    result = check_abandoned_carts(force_resend=False, hours_threshold=hours_threshold)
    return {
        "message": f"Bulk reminder check completed. Sent {result['emails_sent']} recovery emails.",
        "details": result,
    }


@router.post("/admin/abandoned-carts/send-bulk")
async def send_bulk_abandoned_cart_reminders(
    payload: BulkCartActionRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(get_current_admin),
):
    """Dispatch recovery reminders to selected user IDs."""
    if not payload.user_ids:
        return {"message": "No carts selected", "sent_count": 0}

    sent_count = 0
    now = datetime.utcnow()
    for uid in payload.user_ids:
        items = (
            db.query(CartItemDB)
            .options(joinedload(CartItemDB.user), joinedload(CartItemDB.product))
            .filter(CartItemDB.user_id == uid, CartItemDB.quantity > 0)
            .all()
        )
        if not items or not items[0].user or not items[0].user.email:
            continue
        user = items[0].user
        success = send_abandoned_cart_email(user, items)
        if success:
            sent_count += 1
            for itm in items:
                itm.abandoned_email_sent_at = now

    db.commit()
    return {
        "message": f"Successfully dispatched reminders to {sent_count} selected customer(s)",
        "success": True,
        "sent_count": sent_count,
    }


@router.delete("/admin/abandoned-carts/{target_user_id}")
async def delete_single_abandoned_cart(
    target_user_id: int,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(get_current_admin),
):
    """Delete an abandoned cart from DB by user ID."""
    deleted_count = (
        db.query(CartItemDB)
        .filter(CartItemDB.user_id == target_user_id)
        .delete()
    )
    db.commit()
    return {
        "message": f"Abandoned cart successfully deleted ({deleted_count} items removed)",
        "success": True,
        "deleted_count": deleted_count,
    }


@router.post("/admin/abandoned-carts/delete-bulk")
async def delete_bulk_abandoned_carts(
    payload: BulkCartActionRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(get_current_admin),
):
    """Delete multiple abandoned carts for selected user IDs."""
    if not payload.user_ids:
        return {"message": "No carts selected", "deleted_count": 0}

    deleted_count = (
        db.query(CartItemDB)
        .filter(CartItemDB.user_id.in_(payload.user_ids))
        .delete(synchronize_session=False)
    )
    db.commit()
    return {
        "message": f"Successfully deleted {len(payload.user_ids)} abandoned carts ({deleted_count} items removed)",
        "success": True,
        "deleted_count": deleted_count,
    }
