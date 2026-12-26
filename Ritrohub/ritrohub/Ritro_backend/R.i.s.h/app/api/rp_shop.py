"""Ritro Point (RP) shop: fair server-side pricing, RP purchases and approved refunds.

Owner decisions (2026-12-24):
* RP shop prices are set on the server and checked against fair price bands per rarity;
  the client never sends a price. RP is priced in Toman with volume-fair packs.
* A purchase can be refunded within the policy window, but **no RP returns without an
  admin's approval**: every refund request goes to an admin queue and the RP is credited
  only when an admin (or the owner) approves it.
* Once refunded, the item's licence is removed (the opposite of the permanent library).
* Tables are created lazily with ``create_all`` (own metadata), so no alembic revision
  is needed and nothing collides with the site's migrations.
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session

from app.api.deps import admin_user, optional_token_user, token_user
from app.db.session import engine, get_db
from app.models import User
from app.services.accounts import audit

# --- pricing policy (server-side, one place) -----------------------------------------

RP_BASE_TOMAN = 500  # 1 RP = 500 Toman at the base pack
RP_PACKS = [
    {"rp": 100, "toman": 50000},    # 500 Toman per RP
    {"rp": 250, "toman": 120000},   # 480 Toman per RP
    {"rp": 500, "toman": 230000},   # 460 Toman per RP
    {"rp": 1000, "toman": 440000},  # 440 Toman per RP
]

# Fair price band (RP) for each rarity; an admin price must stay inside its band.
PRICE_BANDS = {
    "common": (50, 400),
    "rare": (150, 1200),
    "epic": (400, 3000),
    "legendary": (1000, 10000),
}

REFUND_WINDOW_DAYS = 7

REFUND_POLICY_FA = (
    "سیاست بازگشت خرید فروشگاه RP ریترو: "
    "۱) هر خرید با RP تا ۷ روز پس از خرید قابل درخواست بازگشت است. "
    "۲) هیچ RP بدون تأیید مدیر برنمی‌گردد؛ درخواست شما در صف بررسی مدیران قرار می‌گیرد و "
    "فقط بعد از تأیید، همان مبلغ RP به کیف پولتان برمی‌گردد. "
    "۳) تا وقتی درخواست در صف است، آیتم معلق است و بعد از تأیید بازگشت از حسابتان برداشته می‌شود. "
    "۴) آیتم‌های مصرفی و آیتم‌های هدیه‌ای قابل بازگشت نیستند. "
    "۵) اگر آیتم از حساب حذف یا مصرف شده باشد یا خرید و بازگشت مکرر (سوءاستفاده) دیده شود، "
    "مدیر می‌تواند درخواست را رد کند و آیتم نزد شما می‌ماند. "
    "۶) بازگشت به همان کیف RP انجام می‌شود، نه به درگاه بانکی."
)

DEFAULT_ITEMS = [
    # key, name, kind, rarity, price_rp, game_appid, description
    ("bg-oled-night", "پس‌زمینهٔ پروفایل: شب OLED", "profile_background", "common", 120, 0,
     "پس‌زمینهٔ مشکی مطلق برای پروفایل، هم‌خانوادهٔ طراحی ریترو."),
    ("frame-olive", "قاب آواتار: زیتونی", "avatar_frame", "common", 200, 0,
     "قاب گرد آواتار با رنگ زیتونی برند گاتو."),
    ("badge-ritro", "نشان ریترو", "badge", "common", 150, 0,
     "نشان کوچک کنار اسم در پروفایل و کامنت‌ها."),
    ("showcase-games", "ویترین بازی‌های پروفایل", "showcase", "rare", 450, 0,
     "بخش «بازی‌های من» در پروفایل: تا ۶ بازی پین می‌شود."),
    ("avatar-animated", "آواتار متحرک", "avatar_animated", "epic", 1400, 0,
     "آواتار با انیمیشن کوتاه؛ فقط برای پرو یا این آیتم."),
    ("bg-animated", "پس‌زمینهٔ متحرک پروفایل", "profile_background_animated", "epic", 2200, 0,
     "پس‌زمینهٔ متحرک ملایم برای صفحهٔ پروفایل."),
    ("badge-gold", "نشان طلایی", "badge", "legendary", 2500, 0,
     "نشان طلایی ویژهٔ پروفایل."),
]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _iso(dt: Optional[datetime]) -> Optional[str]:
    dt = _aware(dt)
    return dt.isoformat() if dt else None


class ShopBase(DeclarativeBase):
    pass


class _UsersRef(ShopBase):
    """Minimal ``users`` stub so the shop FKs resolve inside ShopBase.metadata.

    The real ``users`` table is created by the site's own metadata/migrations.
    ``create_all(checkfirst=True)`` sees it already exists and leaves it alone;
    without this stub SQLAlchemy raises NoReferencedTableError for ``users`` and
    every /api/shop endpoint answers 500.
    """

    __tablename__ = "users"
    id = Column(Integer, primary_key=True)


class RpWallet(ShopBase):
    __tablename__ = "rp_wallets"
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    balance = Column(Integer, default=0, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow)


class RpLedger(ShopBase):
    __tablename__ = "rp_ledger"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    delta = Column(Integer, nullable=False)
    balance_after = Column(Integer, nullable=False)
    reason = Column(String(32), nullable=False)
    ref = Column(String(120), default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ShopItem(ShopBase):
    __tablename__ = "shop_items"
    id = Column(Integer, primary_key=True)
    key = Column(String(64), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(String(400), default="", nullable=False)
    kind = Column(String(32), default="cosmetic", nullable=False)
    rarity = Column(String(16), default="common", nullable=False)
    price_rp = Column(Integer, nullable=False)
    game_appid = Column(Integer, default=0, nullable=False)
    active = Column(Integer, default=1, nullable=False)
    sort_order = Column(Integer, default=0, nullable=False)
    data_json = Column(Text, default="{}", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ShopPurchase(ShopBase):
    __tablename__ = "shop_purchases"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    item_id = Column(Integer, ForeignKey("shop_items.id", ondelete="RESTRICT"), nullable=False)
    item_key = Column(String(64), nullable=False)
    item_name = Column(String(120), default="", nullable=False)
    price_rp = Column(Integer, nullable=False)
    status = Column(String(20), default="active", nullable=False)  # active | refund_pending | refunded | refund_denied
    idempotency_key = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_shop_purchase_idem"),)


class ShopRefund(ShopBase):
    __tablename__ = "shop_refunds"
    id = Column(Integer, primary_key=True)
    purchase_id = Column(Integer, ForeignKey("shop_purchases.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    reason = Column(String(500), default="", nullable=False)
    status = Column(String(16), default="pending", nullable=False)  # pending | approved | denied
    admin_id = Column(Integer, nullable=True)
    admin_note = Column(String(500), default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    decided_at = Column(DateTime(timezone=True), nullable=True)


_tables_ready = False
_tables_lock = threading.Lock()


def ensure_tables() -> None:
    global _tables_ready
    if _tables_ready:
        return
    with _tables_lock:
        if _tables_ready:
            return
        ShopBase.metadata.create_all(bind=engine, checkfirst=True)
        seed_default_items_once()
        _tables_ready = True


def seed_default_items_once() -> None:
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        count = int(db.query(func.count(ShopItem.id)).scalar() or 0)
        if count > 0:
            return
        for index, (key, name, kind, rarity, price, appid, desc) in enumerate(DEFAULT_ITEMS):
            db.add(ShopItem(key=key, name=name, description=desc, kind=kind, rarity=rarity,
                            price_rp=price, game_appid=appid, active=1, sort_order=index,
                            data_json="{}", created_at=utcnow()))
        db.commit()


# --- payloads -------------------------------------------------------------------------

def _item_payload(item: ShopItem) -> dict:
    low, high = PRICE_BANDS.get(item.rarity, (1, 100000))
    return {
        "id": int(item.id),
        "key": item.key,
        "name": item.name,
        "description": item.description or "",
        "kind": item.kind,
        "rarity": item.rarity,
        "price_rp": int(item.price_rp),
        "price_toman_reference": int(item.price_rp) * RP_BASE_TOMAN,
        "game_appid": int(item.game_appid or 0),
        "active": bool(item.active),
        "sort_order": int(item.sort_order or 0),
        "fair_band": {"min_rp": low, "max_rp": high},
    }


def _purchase_payload(p: ShopPurchase, item: Optional[ShopItem] = None, refund: Optional[ShopRefund] = None) -> dict:
    created = _aware(p.created_at)
    window_end = created + timedelta(days=REFUND_WINDOW_DAYS) if created else None
    consumable = bool(item is not None and (item.kind or "").startswith("consumable"))
    can_refund = bool(
        p.status == "active" and not consumable
        and window_end is not None and utcnow() <= window_end
    )
    return {
        "id": int(p.id),
        "item_key": p.item_key,
        "item_name": p.item_name or (item.name if item is not None else ""),
        "price_rp": int(p.price_rp),
        "status": p.status,
        "created_at": _iso(p.created_at),
        "refund_window_days": REFUND_WINDOW_DAYS,
        "refund_deadline": _iso(window_end),
        "can_request_refund": can_refund,
        "refund": None if refund is None else {
            "id": int(refund.id),
            "status": refund.status,
            "reason": refund.reason or "",
            "admin_note": refund.admin_note or "",
            "created_at": _iso(refund.created_at),
            "decided_at": _iso(refund.decided_at),
        },
    }


def _wallet_payload(db: Session, uid: int) -> dict:
    row = db.get(RpWallet, int(uid))
    balance = int(row.balance or 0) if row is not None else 0
    ledger = (db.query(RpLedger).filter(RpLedger.user_id == int(uid))
                .order_by(RpLedger.id.desc()).limit(30).all())
    return {
        "balance_rp": balance,
        "currency": "RP",
        "rp_base_toman": RP_BASE_TOMAN,
        "packs": RP_PACKS,
        "ledger": [{
            "id": int(r.id),
            "delta": int(r.delta),
            "balance_after": int(r.balance_after),
            "reason": r.reason,
            "ref": r.ref or "",
            "created_at": _iso(r.created_at),
        } for r in ledger],
    }


def _ensure_wallet(db: Session, uid: int) -> None:
    if db.get(RpWallet, int(uid)) is not None:
        return
    try:
        db.add(RpWallet(user_id=int(uid), balance=0, updated_at=utcnow()))
        db.commit()
    except IntegrityError:
        db.rollback()


# --- models ----------------------------------------------------------------------------

class BuyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    item_key: str = Field(min_length=1, max_length=64)
    idempotency_key: Optional[str] = Field(default=None, max_length=64)


class RefundRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=2, max_length=500)


class AdminNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(default="", max_length=500)


class AdminItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    price_rp: Optional[int] = Field(default=None, ge=1, le=100000)
    active: Optional[bool] = None
    name: Optional[str] = Field(default=None, max_length=120)
    rarity: Optional[str] = None
    sort_order: Optional[int] = None


router = APIRouter(prefix="/api/shop", tags=["shop"])
admin_router = APIRouter(prefix="/api/admin/shop", tags=["admin-shop"])


@router.get("/refund-policy")
def refund_policy():
    return {
        "currency": "RP",
        "refund_window_days": REFUND_WINDOW_DAYS,
        "admin_approval_required": True,
        "rp_base_toman": RP_BASE_TOMAN,
        "packs": RP_PACKS,
        "price_bands_rp": {k: {"min": v[0], "max": v[1]} for k, v in PRICE_BANDS.items()},
        "policy_fa": REFUND_POLICY_FA,
    }


@router.get("/items")
def shop_items(game_appid: int = 0, viewer: Optional[User] = Depends(optional_token_user),
               db: Session = Depends(get_db)):
    ensure_tables()
    query = db.query(ShopItem).filter(ShopItem.active == 1)
    if int(game_appid or 0) > 0:
        query = query.filter(ShopItem.game_appid == int(game_appid))
    rows = query.order_by(ShopItem.sort_order.asc(), ShopItem.id.asc()).all()
    owned: set[str] = set()
    if viewer is not None:
        owned = {p.item_key for p in db.query(ShopPurchase)
                 .filter(ShopPurchase.user_id == int(viewer.id),
                         ShopPurchase.status.in_(["active", "refund_pending"])).all()}
    items = []
    for row in rows:
        data = _item_payload(row)
        data["owned"] = row.key in owned
        items.append(data)
    return {"items": items, "total": len(items), "currency": "RP"}


@router.get("/wallet")
def shop_wallet(user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    return _wallet_payload(db, int(user.id))


@router.get("/inventory")
def shop_inventory(user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    rows = (db.query(ShopPurchase).filter(ShopPurchase.user_id == int(user.id),
                                          ShopPurchase.status == "active")
              .order_by(ShopPurchase.created_at.desc()).all())
    items = []
    for p in rows:
        item = db.get(ShopItem, p.item_id)
        payload = _item_payload(item) if item is not None else None
        items.append({
            "purchase_id": int(p.id),
            "item_key": p.item_key,
            "item_name": p.item_name or (item.name if item is not None else ""),
            "kind": item.kind if item is not None else "cosmetic",
            "rarity": item.rarity if item is not None else "common",
            "game_appid": int(item.game_appid or 0) if item is not None else 0,
            "owned_since": _iso(p.created_at),
            "item": payload,
        })
    return {"items": items, "total": len(items)}


@router.get("/purchases")
def shop_purchases(user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    rows = (db.query(ShopPurchase).filter(ShopPurchase.user_id == int(user.id))
              .order_by(ShopPurchase.created_at.desc(), ShopPurchase.id.desc()).limit(100).all())
    out = []
    for p in rows:
        item = db.get(ShopItem, p.item_id)
        refund = (db.query(ShopRefund).filter(ShopRefund.purchase_id == p.id)
                    .order_by(ShopRefund.id.desc()).first())
        out.append(_purchase_payload(p, item, refund))
    return {"items": out, "total": len(out)}


@router.post("/buy")
def shop_buy(body: BuyIn, request: Request, user: User = Depends(token_user),
             db: Session = Depends(get_db)):
    """Buy an item with RP: server price, atomic debit, one licence per item."""
    ensure_tables()
    uid = int(user.id)
    idem = (body.idempotency_key or "").strip() or None
    if idem:
        existing = (db.query(ShopPurchase).filter(ShopPurchase.user_id == uid,
                                                  ShopPurchase.idempotency_key == idem).first())
        if existing is not None:
            item = db.get(ShopItem, existing.item_id)
            return {"ok": True, "replayed": True, "purchase": _purchase_payload(existing, item)}
    item = db.query(ShopItem).filter(ShopItem.key == body.item_key).first()
    if item is None or not int(item.active or 0):
        raise HTTPException(status_code=404, detail="این آیتم در فروشگاه نیست.")
    price = int(item.price_rp)
    if price <= 0:
        raise HTTPException(status_code=409, detail="قیمت این آیتم هنوز درست تنظیم نشده.")
    if not (item.kind or "").startswith("consumable"):
        already = (db.query(ShopPurchase)
                     .filter(ShopPurchase.user_id == uid, ShopPurchase.item_id == item.id,
                             ShopPurchase.status.in_(["active", "refund_pending"])).first())
        if already is not None:
            raise HTTPException(status_code=409, detail="این آیتم را قبلاً داری.")
    _ensure_wallet(db, uid)
    now = utcnow()
    # Atomic debit: the row only changes while the balance covers the price.
    updated = (db.query(RpWallet)
                 .filter(RpWallet.user_id == uid, RpWallet.balance >= price)
                 .update({RpWallet.balance: RpWallet.balance - price, RpWallet.updated_at: now},
                         synchronize_session=False))
    if updated != 1:
        db.rollback()
        raise HTTPException(status_code=402, detail="موجودی RP کافی نیست.")
    wal = db.get(RpWallet, uid)
    db.refresh(wal)
    balance_after = int(wal.balance or 0)
    purchase = ShopPurchase(user_id=uid, item_id=item.id, item_key=item.key, item_name=item.name,
                            price_rp=price, status="active", idempotency_key=idem,
                            created_at=now, updated_at=now)
    db.add(purchase)
    db.add(RpLedger(user_id=uid, delta=-price, balance_after=balance_after,
                    reason="purchase", ref=item.key[:120], created_at=now))
    try:
        db.flush()
        audit(db, uid, "shop.buy", request, f"{item.key} -{price} RP")
        db.commit()
    except IntegrityError:
        db.rollback()
        if idem:
            existing = (db.query(ShopPurchase).filter(ShopPurchase.user_id == uid,
                                                      ShopPurchase.idempotency_key == idem).first())
            if existing is not None:
                return {"ok": True, "replayed": True,
                        "purchase": _purchase_payload(existing, db.get(ShopItem, existing.item_id))}
        raise HTTPException(status_code=409, detail="خرید انجام نشد؛ دوباره امتحان کن.") from None
    db.refresh(purchase)
    return {"ok": True, "purchase": _purchase_payload(purchase, item),
            "balance_rp": balance_after,
            "message": f"«{item.name}» با {price} RP خریده شد."}


@router.post("/purchases/{purchase_id}/refund")
def shop_refund_request(purchase_id: int, body: RefundRequestIn, request: Request,
                        user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Ask for a refund: nothing returns until an admin approves it in the queue."""
    ensure_tables()
    uid = int(user.id)
    purchase = db.get(ShopPurchase, int(purchase_id))
    if purchase is None or int(purchase.user_id) != uid:
        raise HTTPException(status_code=404, detail="این خرید پیدا نشد.")
    item = db.get(ShopItem, purchase.item_id)
    if item is not None and (item.kind or "").startswith("consumable"):
        raise HTTPException(status_code=422, detail="آیتم‌های مصرفی قابل بازگشت نیستند.")
    if purchase.status == "refunded":
        raise HTTPException(status_code=409, detail="این خرید قبلاً بازگشت داده شده.")
    if purchase.status == "refund_pending":
        raise HTTPException(status_code=409, detail="درخواست بازگشت این خرید همین حالا در صف بررسی مدیران است.")
    if purchase.status != "active":
        raise HTTPException(status_code=409, detail="برای این خرید بازگشت ممکن نیست.")
    created = _aware(purchase.created_at)
    if created is not None and utcnow() > created + timedelta(days=REFUND_WINDOW_DAYS):
        raise HTTPException(status_code=422, detail="مهلت ۷ روزهٔ درخواست بازگشت این خرید گذشته است.")
    now = utcnow()
    refund = ShopRefund(purchase_id=purchase.id, user_id=uid, reason=body.reason,
                        status="pending", created_at=now)
    db.add(refund)
    purchase.status = "refund_pending"
    purchase.updated_at = now
    db.flush()
    refund_id = int(refund.id)
    audit(db, uid, "shop.refund_requested", request, f"purchase {purchase.id} {purchase.item_key}")
    db.commit()
    return {
        "ok": True,
        "refund_id": refund_id,
        "status": "pending",
        "message": "درخواست بازگشت ثبت شد و در صف بررسی مدیران قرار گرفت؛ RP بعد از تأیید مدیر برمی‌گردد.",
    }


# --- admin queue -----------------------------------------------------------------------

def _queue_payload(r: ShopRefund, p: Optional[ShopPurchase], u: Optional[User],
                   item: Optional[ShopItem]) -> dict:
    return {
        "id": int(r.id),
        "status": r.status,
        "reason": r.reason or "",
        "admin_note": r.admin_note or "",
        "created_at": _iso(r.created_at),
        "decided_at": _iso(r.decided_at),
        "purchase": None if p is None else {
            "id": int(p.id),
            "item_key": p.item_key,
            "item_name": p.item_name,
            "price_rp": int(p.price_rp),
            "status": p.status,
            "created_at": _iso(p.created_at),
        },
        "user": None if u is None else {
            "id": int(u.id), "username": u.username,
            "display_name": u.display_name or u.username,
            "public_id": u.public_id,
        },
        "item": None if item is None else {
            "key": item.key, "name": item.name, "kind": item.kind, "rarity": item.rarity,
        },
    }


@admin_router.get("/refunds")
def admin_refund_queue(status: str = "pending", limit: int = 100,
                       admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    ensure_tables()
    limit = max(1, min(int(limit or 100), 200))
    query = db.query(ShopRefund)
    status_clean = (status or "pending").strip().lower()
    if status_clean in {"pending", "approved", "denied"}:
        query = query.filter(ShopRefund.status == status_clean)
    rows = query.order_by(ShopRefund.created_at.desc(), ShopRefund.id.desc()).limit(limit).all()
    items = []
    for r in rows:
        p = db.get(ShopPurchase, r.purchase_id)
        u = db.get(User, r.user_id)
        item = db.get(ShopItem, p.item_id) if p is not None else None
        items.append(_queue_payload(r, p, u, item))
    counts = dict(db.query(ShopRefund.status, func.count(ShopRefund.id))
                    .group_by(ShopRefund.status).all())
    return {"items": items, "total": len(items),
            "counts": {k: int(v) for k, v in counts.items()}}


@admin_router.post("/refunds/{refund_id}/approve")
def admin_refund_approve(refund_id: int, body: AdminNoteIn, request: Request,
                         admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Approve a refund: credit the RP back (atomic) and revoke the item's licence."""
    ensure_tables()
    refund = db.get(ShopRefund, int(refund_id))
    if refund is None:
        raise HTTPException(status_code=404, detail="درخواست بازگشت پیدا نشد.")
    if refund.status != "pending":
        raise HTTPException(status_code=409, detail="این درخواست قبلاً بررسی شده.")
    purchase = db.get(ShopPurchase, refund.purchase_id)
    if purchase is None:
        raise HTTPException(status_code=404, detail="خرید مربوط به این درخواست پیدا نشد.")
    now = utcnow()
    changed = (db.query(ShopRefund)
                 .filter(ShopRefund.id == refund.id, ShopRefund.status == "pending")
                 .update({ShopRefund.status: "approved", ShopRefund.admin_id: int(admin.id),
                          ShopRefund.admin_note: body.note[:500], ShopRefund.decided_at: now},
                         synchronize_session=False))
    if changed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="این درخواست همین حالا توسط مدیر دیگری بررسی شد.")
    uid = int(refund.user_id)
    price = int(purchase.price_rp or 0)
    _ensure_wallet(db, uid)
    (db.query(RpWallet).filter(RpWallet.user_id == uid)
       .update({RpWallet.balance: RpWallet.balance + price, RpWallet.updated_at: now},
               synchronize_session=False))
    wal = db.get(RpWallet, uid)
    db.refresh(wal)
    balance_after = int(wal.balance or 0) if wal is not None else price
    purchase.status = "refunded"
    purchase.updated_at = now
    db.add(RpLedger(user_id=uid, delta=price, balance_after=balance_after,
                    reason="refund", ref=f"purchase:{purchase.id}", created_at=now))
    audit(db, int(admin.id), "shop.refund_approved", request,
          f"refund {refund_id} purchase {purchase.id} +{price} RP to user {uid}")
    db.commit()
    return {"ok": True, "status": "approved", "refund_id": int(refund_id),
            "rp_returned": price, "user_id": uid, "user_balance_rp": balance_after,
            "message": f"{price} RP به حساب کاربر برگشت و آیتم از حسابش برداشته شد."}


@admin_router.post("/refunds/{refund_id}/deny")
def admin_refund_deny(refund_id: int, body: AdminNoteIn, request: Request,
                      admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Deny a refund: no RP moves; the item stays usable on the account."""
    ensure_tables()
    refund = db.get(ShopRefund, int(refund_id))
    if refund is None:
        raise HTTPException(status_code=404, detail="درخواست بازگشت پیدا نشد.")
    if refund.status != "pending":
        raise HTTPException(status_code=409, detail="این درخواست قبلاً بررسی شده.")
    purchase = db.get(ShopPurchase, refund.purchase_id)
    now = utcnow()
    changed = (db.query(ShopRefund)
                 .filter(ShopRefund.id == refund.id, ShopRefund.status == "pending")
                 .update({ShopRefund.status: "denied", ShopRefund.admin_id: int(admin.id),
                          ShopRefund.admin_note: body.note[:500], ShopRefund.decided_at: now},
                         synchronize_session=False))
    if changed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="این درخواست همین حالا توسط مدیر دیگری بررسی شد.")
    if purchase is not None and purchase.status == "refund_pending":
        purchase.status = "refund_denied"
        purchase.updated_at = now
    audit(db, int(admin.id), "shop.refund_denied", request,
          f"refund {refund_id} purchase {refund.purchase_id} denied")
    db.commit()
    return {"ok": True, "status": "denied", "refund_id": int(refund_id),
            "message": "درخواست بازگشت رد شد؛ RP برنگشت و آیتم نزد کاربر می‌ماند."}


@admin_router.get("/items")
def admin_shop_items(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    ensure_tables()
    rows = db.query(ShopItem).order_by(ShopItem.sort_order.asc(), ShopItem.id.asc()).all()
    return {"items": [_item_payload(r) for r in rows], "total": len(rows)}


@admin_router.patch("/items/{item_key}")
def admin_shop_item_patch(item_key: str, body: AdminItemPatch, request: Request,
                          admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Change an item's price/name/active; the price must stay inside its rarity band."""
    ensure_tables()
    item = db.query(ShopItem).filter(ShopItem.key == item_key).first()
    if item is None:
        raise HTTPException(status_code=404, detail="این آیتم در فروشگاه نیست.")
    changes = body.model_dump(exclude_unset=True)
    rarity = str(changes.get("rarity") or item.rarity or "common").strip().lower()
    if rarity not in PRICE_BANDS:
        raise HTTPException(status_code=422, detail="رتبه باید یکی از common/rare/epic/legendary باشد.")
    price = int(changes.get("price_rp") if changes.get("price_rp") is not None else item.price_rp)
    low, high = PRICE_BANDS[rarity]
    if changes.get("price_rp") is not None or changes.get("rarity") is not None:
        if not (low <= price <= high):
            raise HTTPException(
                status_code=422,
                detail=f"قیمت باید داخل بازهٔ عادلانهٔ رتبهٔ {rarity} باشد: {low} تا {high} RP.",
            )
    item.rarity = rarity
    if changes.get("price_rp") is not None:
        item.price_rp = price
    if changes.get("active") is not None:
        item.active = 1 if changes["active"] else 0
    if changes.get("name"):
        item.name = changes["name"][:120]
    if changes.get("sort_order") is not None:
        item.sort_order = int(changes["sort_order"])
    audit(db, int(admin.id), "shop.item_updated", request,
          f"{item.key} price={item.price_rp} active={item.active} rarity={item.rarity}")
    db.commit()
    db.refresh(item)
    return {"ok": True, "item": _item_payload(item)}
