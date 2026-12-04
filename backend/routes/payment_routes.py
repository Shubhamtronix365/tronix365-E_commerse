import os
import hashlib
from typing import List, Optional
from urllib.parse import urlparse, quote
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Form, Request
from fastapi.responses import RedirectResponse, HTMLResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models import (
    OrderDB,
    OrderItemDB,
    ProductDB,
    BundleDB,
    CartItemDB,
    UserDB,
)
from deps import get_current_user
from payu_utils import generate_payu_hash, verify_payu_hash
from services.shiprocket import shiprocket_automation
from email_utils import send_order_status_email
from logging_config import get_logger
from utils import normalize_phone

logger = get_logger("payment")
router = APIRouter(tags=["Payments"])

SUSPENDED_RENDER_HOST = "tronix365-e-commerse.onrender.com"
SUSPENDED_RENDER_HOSTS = (
    "tronix365-e-commerse.onrender.com",
    "tronix365-e-commerse-xhlw.onrender.com",
)
ACTIVE_RENDER_HOST = "tronix365-e-commerse-lk8l.onrender.com"


def _resolve_backend_url(request: Request) -> str:
    """
    Resolves the canonical backend URL for payment gateway callbacks (surl/furl).
    Safely bypasses any legacy or suspended Render host configuration.
    """
    env_backend = (os.getenv("BACKEND_URL") or "").strip().rstrip("/")
    if env_backend and not any(sh in env_backend for sh in SUSPENDED_RENDER_HOSTS):
        return env_backend

    proto = request.headers.get("x-forwarded-proto", request.url.scheme or "https")
    host = request.headers.get("x-forwarded-host", request.headers.get("host", "")).strip()
    if host and not any(sh in host for sh in SUSPENDED_RENDER_HOSTS):
        return f"{proto}://{host}".rstrip("/")

    return f"https://{ACTIVE_RENDER_HOST}"


def _resolve_frontend_url(request: Request) -> str:
    """
    Resolves the frontend URL ensuring redirection to the live store.
    """
    env_frontend = (os.getenv("FRONTEND_URL") or "").strip().rstrip("/")
    host = request.headers.get("x-forwarded-host", request.headers.get("host", ""))
    is_cloud = "onrender.com" in host or "tronix365.in" in host or "tronix.in" in host

    if is_cloud and (not env_frontend or "localhost" in env_frontend or "127.0.0.1" in env_frontend):
        return "https://www.tronix365.in/e-commerse"

    if env_frontend:
        if ("tronix365.in" in env_frontend or "tronix.in" in env_frontend) and "/e-commerse" not in env_frontend:
            return f"{env_frontend}/e-commerse"
        return env_frontend

    return "http://localhost:5173"


def _render_redirect_page(target_url: str) -> HTMLResponse:
    """
    Renders an instant client-side auto-redirect HTML response.
    Guarantees seamless cross-origin navigation after gateway POST callback.
    """
    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta http-equiv="refresh" content="0; url={target_url}">
    <title>Redirecting to Tronix365...</title>
    <style>
        body {{
            background: #0F172A;
            color: #FFFFFF;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            display: flex;
            align-items: center;
            justify-content: center;
            height: 100vh;
            margin: 0;
            padding: 16px;
            box-sizing: border-box;
        }}
        .card {{
            text-align: center;
            padding: 32px 24px;
            background: rgba(30, 41, 59, 0.7);
            border-radius: 20px;
            border: 1px solid rgba(255, 255, 255, 0.1);
            max-width: 420px;
            width: 100%;
            box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.5);
            backdrop-filter: blur(12px);
        }}
        h2 {{
            margin: 0 0 8px 0;
            font-size: 22px;
            font-weight: 700;
        }}
        p {{
            color: #94A3B8;
            font-size: 14px;
            margin: 0 0 24px 0;
            line-height: 1.5;
        }}
        .btn {{
            display: inline-block;
            padding: 12px 24px;
            background: #8B5CF6;
            color: #FFFFFF;
            text-decoration: none;
            border-radius: 12px;
            font-weight: 600;
            font-size: 14px;
            transition: background 0.2s;
        }}
        .btn:hover {{
            background: #7C3AED;
        }}
        .spinner {{
            width: 36px;
            height: 36px;
            border: 3px solid rgba(139, 92, 246, 0.2);
            border-top-color: #8B5CF6;
            border-radius: 50%;
            animation: spin 0.8s linear infinite;
            margin: 0 auto 16px auto;
        }}
        @keyframes spin {{
            to {{ transform: rotate(360deg); }}
        }}
    </style>
</head>
<body>
    <div class="card">
        <div class="spinner"></div>
        <h2>Redirecting to Tronix365</h2>
        <p>Taking you back to review your order details...</p>
        <a class="btn" href="{target_url}">Click here if not redirected automatically</a>
    </div>
    <script>
        window.location.replace("{target_url}");
    </script>
</body>
</html>"""
    return HTMLResponse(content=html_content, status_code=200)



class PaymentItem(BaseModel):
    product_id: int
    quantity: int
    bundle_id: Optional[int] = None


class PaymentInitiate(BaseModel):
    amount: float
    firstname: str
    email: EmailStr
    productinfo: str
    items: List[PaymentItem]
    phone: str
    address_line: str
    city: str
    state: str
    pincode: str
    coupon_code: Optional[str] = None
    discount_amount: float = 0.0
    is_gst_invoice: Optional[bool] = False
    gstin: Optional[str] = None
    company_name: Optional[str] = None
    company_address: Optional[str] = None
    gst_rate: Optional[float] = 18.0
    gst_amount: Optional[float] = None
    subtotal_before_gst: Optional[float] = None
    shipping_method: Optional[str] = 'surface'
    shipping_cost: Optional[float] = 0.0


@router.post("/payment/initiate")
async def initiate_payment(
    request: Request,
    payment: PaymentInitiate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    items_for_order = []
    for item in payment.items:
        product = db.query(ProductDB).filter(ProductDB.id == item.product_id).first()
        if not product:
            logger.warning_event(
                module="PAYMENT",
                event="PRODUCT_NOT_FOUND_AT_CHECKOUT",
                message=f"Product #{item.product_id} not found in database during checkout",
                action="Rejecting payment initiation",
                result="PRODUCT_NOT_FOUND",
                product_id=item.product_id,
            )
            raise HTTPException(
                status_code=404, detail=f"Product {item.product_id} not found"
            )
        if product.stock < item.quantity:
            logger.warning_event(
                module="PAYMENT",
                event="INSUFFICIENT_STOCK_AT_CHECKOUT",
                message=f"Insufficient stock for '{product.title}' (#{product.id}). Available: {product.stock}, requested: {item.quantity}",
                action="Rejecting payment initiation",
                result="INSUFFICIENT_STOCK",
                product_id=product.id,
                available_stock=product.stock,
                requested_quantity=item.quantity,
            )
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {product.title}. Only {product.stock} left.",
            )

        if item.bundle_id:
            bundle = db.query(BundleDB).filter(BundleDB.id == item.bundle_id).first()
            if not bundle:
                logger.warning_event(
                    module="PAYMENT",
                    event="BUNDLE_INVALID_AT_CHECKOUT",
                    message=f"Bundle #{item.bundle_id} is missing from database",
                    action="Rejecting payment initiation",
                    result="BUNDLE_NOT_FOUND",
                    bundle_id=item.bundle_id,
                )
                raise HTTPException(
                    status_code=400,
                    detail="A promotional bundle in your cart is no longer available. Your cart has been updated with individual pricing. Please review and try again."
                )
            if not bundle.is_active:
                logger.warning_event(
                    module="PAYMENT",
                    event="BUNDLE_INACTIVE_AT_CHECKOUT",
                    message=f"Bundle '{bundle.name}' (#{bundle.id}) is inactive",
                    action="Rejecting payment initiation",
                    result="BUNDLE_INACTIVE",
                    bundle_id=bundle.id,
                )
                raise HTTPException(
                    status_code=400,
                    detail=f"Bundle '{bundle.name}' is inactive. Your cart has been updated with individual pricing. Please review and try again."
                )
            if bundle.expiry_date:
                from datetime import datetime
                now = datetime.now(bundle.expiry_date.tzinfo) if bundle.expiry_date.tzinfo else datetime.utcnow()
                if now > bundle.expiry_date:
                    logger.warning_event(
                        module="PAYMENT",
                        event="BUNDLE_EXPIRED_AT_CHECKOUT",
                        message=f"Bundle '{bundle.name}' (#{bundle.id}) has expired on {bundle.expiry_date}",
                        action="Rejecting payment initiation",
                        result="BUNDLE_EXPIRED",
                        bundle_id=bundle.id,
                    )
                    raise HTTPException(
                        status_code=400,
                        detail=f"Bundle '{bundle.name}' has expired. Your cart has been updated with individual pricing. Please review and try again."
                    )
            if bundle.usage_limit and (bundle.used_count or 0) >= bundle.usage_limit:
                logger.warning_event(
                    module="PAYMENT",
                    event="BUNDLE_LIMIT_REACHED_AT_CHECKOUT",
                    message=f"Bundle '{bundle.name}' (#{bundle.id}) usage limit ({bundle.usage_limit}) reached",
                    action="Rejecting payment initiation",
                    result="USAGE_LIMIT_EXCEEDED",
                    bundle_id=bundle.id,
                )
                raise HTTPException(
                    status_code=400,
                    detail=f"Bundle '{bundle.name}' has reached its usage limit. Your cart has been updated with individual pricing. Please review and try again."
                )

        order_item = OrderItemDB(
            product_id=item.product_id,
            bundle_id=item.bundle_id,
            quantity=item.quantity,
            price_at_purchase=(
                product.price if product.price is not None else (product.sale_price or 0.0)
            ),
        )
        items_for_order.append(order_item)

    key = os.getenv("PAYU_KEY")
    salt = os.getenv("PAYU_SALT")
    txnid = f"TXN{int(payment.amount)}{os.urandom(4).hex()}"

    total_amount = round(max(0.0, payment.amount), 2)
    shipping_cost = round(payment.shipping_cost if payment.shipping_cost is not None else 0.0, 2)
    items_total_with_gst = round(max(0.0, total_amount - shipping_cost), 2)
    gst_rate = payment.gst_rate if payment.gst_rate is not None else 18.0
    subtotal_before_gst = round(items_total_with_gst / (1 + (gst_rate / 100)), 2)
    gst_amount = round(items_total_with_gst - subtotal_before_gst, 2)

    new_order = OrderDB(
        customer_email=current_user.email,
        total_amount=total_amount,
        status="pending",
        items=items_for_order,
        txnid=txnid,
        full_name=payment.firstname,
        phone=payment.phone,
        address_line=payment.address_line,
        city=payment.city,
        state=payment.state,
        pincode=payment.pincode,
        coupon_code=payment.coupon_code,
        discount_amount=round(payment.discount_amount, 2) if payment.discount_amount else 0.0,
        is_gst_invoice=payment.is_gst_invoice or False,
        gstin=payment.gstin.strip().upper() if payment.gstin else None,
        company_name=payment.company_name.strip() if payment.company_name else None,
        company_address=payment.company_address.strip() if payment.company_address else None,
        gst_rate=gst_rate,
        gst_amount=round(payment.gst_amount, 2) if payment.gst_amount is not None else gst_amount,
        subtotal_before_gst=round(payment.subtotal_before_gst, 2) if payment.subtotal_before_gst is not None else subtotal_before_gst,
        shipping_method=payment.shipping_method or 'surface',
        shipping_cost=shipping_cost,
    )
    db.add(new_order)
    if not current_user.phone:
        synced_phone = normalize_phone(payment.phone)
        if synced_phone:
            current_user.phone = synced_phone
    db.commit()
    db.refresh(new_order)

    logger.info_event(
        module="PAYMENT",
        event="PAYMENT_INITIATED",
        message=f"Customer initiated checkout for order #{new_order.id} (txnid: {txnid}, total: INR {total_amount})",
        action="Created order record in 'pending' state and prepared PayU payment gateway payload",
        result="SUCCESS",
        order_id=new_order.id,
        txnid=txnid,
        total_amount=total_amount,
        items_count=len(items_for_order),
        customer_email=current_user.email,
        is_gst_invoice=new_order.is_gst_invoice,
        shipping_method=new_order.shipping_method,
    )

    backend_base = _resolve_backend_url(request)
    payu_env = os.getenv("PAYU_ENV", "MOCK").upper()
    if payu_env == "PROD":
        action_url = "https://secure.payu.in/_payment"
    elif payu_env == "TEST":
        action_url = "https://test.payu.in/_payment"
    else:
        action_url = f"{backend_base}/payment/mock-process"

    amount_str = f"{payment.amount:.2f}"

    hash_value = generate_payu_hash(
        key,
        txnid,
        amount_str,
        payment.productinfo,
        payment.firstname,
        current_user.email,
        salt,
    )

    return {
        "key": key,
        "txnid": txnid,
        "amount": amount_str,
        "productinfo": payment.productinfo,
        "firstname": payment.firstname,
        "email": current_user.email,
        "phone": payment.phone,
        "surl": f"{backend_base}/payment/callback",
        "furl": f"{backend_base}/payment/callback",
        "hash": hash_value,
        "action": action_url,
    }


@router.post("/payment/retry/{order_id}")
async def retry_payment(
    order_id: int,
    request: Request,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = (
        db.query(OrderDB)
        .options(joinedload(OrderDB.items).joinedload(OrderItemDB.product))
        .filter(OrderDB.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.customer_email != current_user.email and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to access this order")

    if order.status in ["confirmed", "shipped", "delivered"]:
        raise HTTPException(status_code=400, detail="Order is already paid/confirmed")

    for item in order.items:
        product = db.query(ProductDB).filter(ProductDB.id == item.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        if product.stock < item.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {product.title}. Only {product.stock} left."
            )

        if item.bundle_id:
            bundle = db.query(BundleDB).filter(BundleDB.id == item.bundle_id).first()
            if not bundle:
                raise HTTPException(
                    status_code=400,
                    detail="A promotional bundle in this order is no longer available. Please review your cart."
                )
            if not bundle.is_active:
                raise HTTPException(status_code=400, detail=f"Bundle '{bundle.name}' is inactive")
            if bundle.expiry_date:
                from datetime import datetime
                now = datetime.now(bundle.expiry_date.tzinfo) if bundle.expiry_date.tzinfo else datetime.utcnow()
                if now > bundle.expiry_date:
                    raise HTTPException(status_code=400, detail=f"Bundle '{bundle.name}' has expired")
            if bundle.usage_limit and (bundle.used_count or 0) >= bundle.usage_limit:
                raise HTTPException(status_code=400, detail=f"Bundle '{bundle.name}' has reached its usage limit")

    txnid = f"TXN{int(order.total_amount)}{os.urandom(4).hex()}"
    order.txnid = txnid
    order.status = "pending"
    db.commit()
    db.refresh(order)

    logger.info_event(
        module="PAYMENT",
        event="PAYMENT_RETRY_INITIATED",
        message=f"Customer re-initiated payment for order #{order.id} with new txnid {txnid} (amount: INR {order.total_amount})",
        action="Generated fresh PayU payment transaction hash and reset order status to 'pending'",
        result="SUCCESS",
        order_id=order.id,
        txnid=txnid,
        total_amount=order.total_amount,
        customer_email=order.customer_email,
    )

    key = os.getenv("PAYU_KEY")
    salt = os.getenv("PAYU_SALT")

    backend_base = _resolve_backend_url(request)
    payu_env = os.getenv("PAYU_ENV", "MOCK").upper()
    if payu_env == "PROD":
        action_url = "https://secure.payu.in/_payment"
    elif payu_env == "TEST":
        action_url = "https://test.payu.in/_payment"
    else:
        action_url = f"{backend_base}/payment/mock-process"

    amount_str = f"{order.total_amount:.2f}"
    productinfo = f"Order for {len(order.items)} items"

    hash_value = generate_payu_hash(
        key,
        txnid,
        amount_str,
        productinfo,
        order.full_name or "Customer",
        order.customer_email,
        salt,
    )

    return {
        "key": key,
        "txnid": txnid,
        "amount": amount_str,
        "productinfo": productinfo,
        "firstname": order.full_name or "Customer",
        "email": order.customer_email,
        "phone": order.phone or "",
        "surl": f"{backend_base}/payment/callback",
        "furl": f"{backend_base}/payment/callback",
        "hash": hash_value,
        "action": action_url,
    }


@router.post("/payment/mock-process")
async def mock_payment_process(
    request: Request,
    key: str = Form(...),
    txnid: str = Form(...),
    amount: str = Form(...),
    productinfo: str = Form(...),
    firstname: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    surl: str = Form(...),
    furl: str = Form(...),
    hash: str = Form(...),
):
    backend_url = _resolve_backend_url(request)
    frontend_url = _resolve_frontend_url(request)
    
    parsed_backend = urlparse(backend_url)
    parsed_frontend = urlparse(frontend_url)
    parsed_surl = urlparse(surl)
    parsed_furl = urlparse(furl)

    allowed_hosts = {
        parsed_backend.netloc,
        parsed_frontend.netloc,
        "localhost:8000",
        "127.0.0.1:8000",
        "localhost:5173",
        "127.0.0.1:5173",
        "www.tronix365.in",
        "tronix365.in",
    }
    
    def is_allowed_host(host: str) -> bool:
        if not host:
            return True
        return host in allowed_hosts or host.endswith(".onrender.com")
    
    if parsed_surl.netloc and not is_allowed_host(parsed_surl.netloc):
        raise HTTPException(status_code=400, detail="Invalid success redirect URL (Open Redirect prohibited)")
    if parsed_furl.netloc and not is_allowed_host(parsed_furl.netloc):
        raise HTTPException(status_code=400, detail="Invalid failure redirect URL (Open Redirect prohibited)")

    fn_lower = (firstname or "").lower().strip()
    status = "success"
    unmappedstatus = "captured"
    error_msg = ""
    target_url = surl

    if "bounce" in fn_lower:
        status = "failure"
        unmappedstatus = "bounced"
        error_msg = "Bank server bounced transaction - card declined"
        target_url = furl
    elif "cancel" in fn_lower:
        status = "failure"
        unmappedstatus = "userCancelled"
        error_msg = "Customer cancelled payment at checkout"
        target_url = furl
    elif "fail" in fn_lower:
        status = "failure"
        unmappedstatus = "failed"
        error_msg = "Gateway declined payment authorization"
        target_url = furl

    salt = os.getenv("PAYU_SALT")

    hash_string = f"{salt}|{status}|||||||||||{email}|{firstname}|{productinfo}|{amount}|{txnid}|{key}"
    response_hash = hashlib.sha512(hash_string.encode("utf-8")).hexdigest()

    html_content = f"""
    <html>
        <head><title>Processing Payment...</title></head>
        <body onload="document.forms[0].submit()">
            <form action="{target_url}" method="post">
                <input type="hidden" name="status" value="{status}" />
                <input type="hidden" name="unmappedstatus" value="{unmappedstatus}" />
                <input type="hidden" name="error" value="{error_msg}" />
                <input type="hidden" name="firstname" value="{firstname}" />
                <input type="hidden" name="amount" value="{amount}" />
                <input type="hidden" name="txnid" value="{txnid}" />
                <input type="hidden" name="hash" value="{response_hash}" />
                <input type="hidden" name="productinfo" value="{productinfo}" />
                <input type="hidden" name="email" value="{email}" />
                <input type="hidden" name="key" value="{key}" />
            </form>
        </body>
    </html>
    """
    return HTMLResponse(content=html_content, status_code=200)


@router.post("/payment/callback")
async def payment_callback(
    request: Request,
    background_tasks: BackgroundTasks,
    status: str = Form(...),
    firstname: str = Form(...),
    amount: str = Form(...),
    txnid: str = Form(...),
    hash: str = Form(...),
    productinfo: str = Form(...),
    email: str = Form(...),
    error: Optional[str] = Form(None),
    unmappedstatus: Optional[str] = Form(None),
    error_Message: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    key = os.getenv("PAYU_KEY")
    salt = os.getenv("PAYU_SALT")
    frontend_url = _resolve_frontend_url(request)

    logger.info_event(
        module="PAYMENT",
        event="PAYMENT_CALLBACK_RECEIVED",
        message=f"Received payment callback from PayU gateway for txnid: {txnid}, status: {status}, amount: {amount}",
        action="Verifying cryptographic response hash and synchronizing order status",
        result="PROCESSING",
        txnid=txnid,
        status=status,
        amount=amount,
        unmappedstatus=unmappedstatus,
        error=error or error_Message,
    )

    if not verify_payu_hash(
        salt, status, "", email, firstname, productinfo, amount, txnid, key, hash
    ):
        logger.critical_event(
            module="PAYMENT",
            event="PAYMENT_HASH_VERIFICATION_FAILED",
            message=f"Cryptographic hash verification failed for callback txnid: {txnid}! Received hash does not match computed signature.",
            action="Marked order as 'tampered' and redirected customer to failure page",
            result="SECURITY_ALERT",
            txnid=txnid,
            status=status,
            customer_email=email,
        )
        order = db.query(OrderDB).filter(OrderDB.txnid == txnid).first()
        if order:
            order.status = "tampered"
            db.commit()

        return _render_redirect_page(f"{frontend_url}/payment/failure?txnid={txnid}&status=tampered&reason=tampered")

    logger.info_event(
        module="PAYMENT",
        event="PAYMENT_HASH_VERIFIED",
        message=f"Cryptographic PayU response hash successfully verified for txnid: {txnid}",
        action="Validated gateway authenticity",
        result="VALID",
        txnid=txnid,
    )

    order = db.query(OrderDB).filter(OrderDB.txnid == txnid).first()
    if order:
        if status == "success":
            if not order.status or order.status == "pending":
                order.status = "confirmed"
            db.commit()
            db.refresh(order)

            logger.info_event(
                module="PAYMENT",
                event="PAYMENT_CAPTURED",
                message=f"Payment successfully captured and confirmed for order #{order.id} (txnid: {txnid}, total: INR {order.total_amount})",
                action="Updated order status to 'confirmed', cleared purchased cart items, and triggered fulfillment jobs",
                result="SUCCESS",
                order_id=order.id,
                txnid=txnid,
                total_amount=order.total_amount,
                customer_email=order.customer_email,
            )

            user_obj = db.query(UserDB).filter(UserDB.email == order.customer_email).first()
            if user_obj:
                db.query(CartItemDB).filter(CartItemDB.user_id == user_obj.id, CartItemDB.selected == True).delete()
                db.commit()

            # Automatic Shiprocket Order Placement for eligible shipping methods (Surface, Express, etc.)
            if shiprocket_automation.is_shiprocket_eligible(order.shipping_method):
                background_tasks.add_task(shiprocket_automation.auto_create_shiprocket_shipment, order.id)

            # Automatic Order Confirmation Email to both Customer and Store Admin
            background_tasks.add_task(send_order_status_email, order.id, "confirmed", True)
        else:
            err_lower = f"{error or ''} {error_Message or ''} {unmappedstatus or ''}".lower().strip()
            from datetime import datetime

            if "bounce" in err_lower:
                order.status = "payment_bounced"
                order.cancellation_reason = f"Payment Bounced: {error or error_Message or 'Bank declined / card transaction bounced'}"
            elif "cancel" in err_lower or "usercancelled" in err_lower:
                order.status = "payment_cancelled"
                order.cancellation_reason = f"Payment Cancelled: {error or error_Message or 'Cancelled by user at gateway'}"
            else:
                order.status = "payment_failed"
                order.cancellation_reason = f"Payment Failed: {error or error_Message or 'Transaction declined by payment gateway'}"

            order.cancellation_date = datetime.utcnow()
            db.commit()

            logger.warning_event(
                module="PAYMENT",
                event="PAYMENT_FAILED_OR_CANCELLED",
                message=f"Payment not completed for order #{order.id} (txnid: {txnid}). Status: {order.status}. Reason: {order.cancellation_reason}",
                action="Recorded payment failure/cancellation on order record",
                result=order.status.upper(),
                order_id=order.id,
                txnid=txnid,
                status=order.status,
                reason=order.cancellation_reason,
            )

    if status == "success":
        target_url = f"{frontend_url}/payment/success?txnid={txnid}"
    else:
        order_st = order.status if order else "payment_failed"
        err_msg = error or error_Message or unmappedstatus or "Payment was not completed"
        target_url = f"{frontend_url}/payment/failure?txnid={txnid}&status={order_st}&reason={quote(str(err_msg))}"

    return _render_redirect_page(target_url)


@router.post("/payment/cancel/{txnid}")
async def cancel_payment_by_txnid(
    txnid: str,
    db: Session = Depends(get_db),
):
    """Allows customer or frontend to explicitly register payment cancellation when checkout is aborted."""
    order = db.query(OrderDB).filter(OrderDB.txnid == txnid).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status in ["pending", "failed", "payment_failed"]:
        from datetime import datetime
        order.status = "payment_cancelled"
        order.cancellation_reason = "Payment Cancelled: Customer aborted checkout"
        order.cancellation_date = datetime.utcnow()
        db.commit()
        db.refresh(order)

        logger.info_event(
            module="PAYMENT",
            event="PAYMENT_CANCELLED_BY_CUSTOMER",
            message=f"Customer aborted checkout for order #{order.id} (txnid: {txnid})",
            action="Updated order status to payment_cancelled",
            result="CANCELLED",
            order_id=order.id,
            txnid=txnid,
        )
    return {"message": "Payment marked as cancelled", "status": order.status}
