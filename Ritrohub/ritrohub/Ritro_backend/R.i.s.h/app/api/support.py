"""Authenticated support tickets with a shared staff inbox and owner visibility."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload
from app.api.deps import current_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import User, SupportTicket, SupportTicketMessage
from app.services.accounts import audit

router = APIRouter(prefix="/api/support", tags=["support tickets"])
STAFF = {"admin", "owner"}
class TicketCreate(BaseModel):
    topic: str = Field(default="general", pattern=r"^(general|account|download|copyright|security|suggestion|advertising)$")
    subject: str = Field(min_length=3, max_length=120)
    message: str = Field(min_length=10, max_length=5000)
class MessageIn(BaseModel):
    body: str = Field(min_length=2, max_length=5000)
class StatusIn(BaseModel):
    status: str = Field(pattern=r"^(open|reviewing|resolved|closed)$")

def _staff(user): return user.role in STAFF
def _ticket(db, ticket_id):
    row=db.query(SupportTicket).filter(SupportTicket.id==ticket_id).first()
    if not row: raise HTTPException(404, "Ticket not found")
    return row
def _payload(row, db, include_messages=False):
    owner=db.get(User,row.user_id) if row.user_id else None
    out={"id":row.id,"subject":row.subject,"topic":row.topic,"status":row.status,"user_id":row.user_id,"user_email":owner.email if owner else row.email,"user_name":owner.display_name or owner.username if owner else row.name,"assigned_admin_id":row.assigned_admin_id,"created_at":row.created_at.isoformat() if row.created_at else None,"updated_at":row.updated_at.isoformat() if row.updated_at else None}
    if include_messages:
        msgs=db.query(SupportTicketMessage).options(joinedload(SupportTicketMessage.author)).filter_by(ticket_id=row.id).order_by(SupportTicketMessage.id.asc()).all()
        out["messages"]=[{"id":m.id,"author_id":m.author_id,"author":m.author.display_name or m.author.username,"author_role":m.author.role,"is_staff":m.is_staff,"body":m.body,"created_at":m.created_at.isoformat()} for m in msgs]
    return out

@router.post("/tickets", status_code=201)
def create_ticket(data: TicketCreate, request: Request, user: User=Depends(current_user), db: Session=Depends(get_db)):
    limiter.check(request,bucket="support-ticket-create",limit=8,window_seconds=3600)
    row=SupportTicket(user_id=user.id,name=user.display_name or user.username,email=user.email or "",topic=data.topic,subject=data.subject.strip(),message=data.message.strip(),status="open")
    db.add(row); db.flush(); db.add(SupportTicketMessage(ticket_id=row.id,author_id=user.id,body=data.message.strip(),is_staff=False)); audit(db,user.id,"support.ticket_created",request,str(row.id)); db.commit(); db.refresh(row)
    return {"ticket":_payload(row,db,True),"message":"تیکت ثبت شد و در صف پشتیبانی ادمین‌ها قرار گرفت."}

@router.get("/tickets")
def list_tickets(user: User=Depends(current_user), db: Session=Depends(get_db)):
    q=db.query(SupportTicket)
    if not _staff(user): q=q.filter(SupportTicket.user_id==user.id)
    rows=q.order_by(SupportTicket.updated_at.desc(),SupportTicket.id.desc()).limit(200).all()
    return {"items":[_payload(x,db) for x in rows],"scope":"staff" if _staff(user) else "mine"}

@router.get("/tickets/{ticket_id}")
def ticket_detail(ticket_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=_ticket(db,ticket_id)
    if not _staff(user) and row.user_id!=user.id: raise HTTPException(404,"Ticket not found")
    return {"ticket":_payload(row,db,True)}

@router.post("/tickets/{ticket_id}/messages",status_code=201)
def reply(ticket_id:int,data:MessageIn,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=_ticket(db,ticket_id); staff=_staff(user)
    if not staff and row.user_id!=user.id: raise HTTPException(404,"Ticket not found")
    if row.status=="closed" and not staff: raise HTTPException(409,"این تیکت بسته شده است؛ برای ادامه از پشتیبانی بخواه دوباره بازش کند.")
    if staff and row.assigned_admin_id is None: row.assigned_admin_id=user.id
    if staff and row.assigned_admin_id not in (None,user.id) and user.role!="owner": raise HTTPException(403,"این تیکت به ادمین دیگری تخصیص یافته است.")
    db.add(SupportTicketMessage(ticket_id=row.id,author_id=user.id,body=data.body.strip(),is_staff=staff)); row.updated_at=datetime.now(timezone.utc)
    if not staff and row.status in {"resolved","closed"}: row.status="open"
    audit(db,user.id,"support.ticket_reply",request,f"ticket={row.id};staff={staff}"); db.commit(); db.refresh(row)
    return {"ticket":_payload(row,db,True)}

@router.patch("/tickets/{ticket_id}/status")
def change_status(ticket_id:int,data:StatusIn,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if not _staff(user): raise HTTPException(403,"Administrator access required")
    row=_ticket(db,ticket_id)
    if row.assigned_admin_id not in (None,user.id) and user.role!="owner": raise HTTPException(403,"این تیکت به ادمین دیگری تخصیص یافته است.")
    row.status=data.status
    if _staff(user) and row.assigned_admin_id is None: row.assigned_admin_id=user.id
    row.updated_at=datetime.now(timezone.utc); audit(db,user.id,"support.ticket_status",request,f"ticket={row.id};status={row.status}"); db.commit(); db.refresh(row)
    return {"ticket":_payload(row,db,True)}
