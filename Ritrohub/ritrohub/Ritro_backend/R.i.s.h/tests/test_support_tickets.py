import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User, SupportTicket, SupportTicketMessage


def signup(client, prefix):
    suffix=uuid.uuid4().hex[:8]
    r=client.post('/api/auth/register',json={'email':f'{prefix}-{suffix}@example.com','username':f'{prefix}_{suffix}','display_name':prefix,'password':'secure-ticket-test-password-123'})
    assert r.status_code==201,r.text
    return r.json()['user']['id']


def test_user_ticket_and_staff_reply_owner_can_audit_all_messages():
    old=settings.email_verification_required; settings.email_verification_required=False
    try:
        with TestClient(app) as user, TestClient(app) as admin, TestClient(app) as owner:
            uid=signup(user,'ticketuser'); aid=signup(admin,'ticketadmin'); oid=signup(owner,'ticketowner')
            with SessionLocal() as db:
                db.get(User,aid).role='admin'; db.get(User,oid).role='owner'; db.commit()
            created=user.post('/api/support/tickets',json={'topic':'account','subject':'Login trouble','message':'I need help with my account login.'})
            assert created.status_code==201,created.text
            tid=created.json()['ticket']['id']
            assert user.get('/api/support/tickets').json()['items'][0]['id']==tid
            assert admin.get('/api/support/tickets').json()['items'][0]['id']==tid
            assert user.get('/api/support/tickets/'+str(tid)).status_code==200
            assert admin.post(f'/api/support/tickets/{tid}/messages',json={'body':'We are checking the login issue.'}).status_code==201
            detail=user.get(f'/api/support/tickets/{tid}').json()['ticket']
            assert len(detail['messages'])==2 and detail['messages'][1]['is_staff'] is True
            owner_detail=owner.get(f'/api/support/tickets/{tid}').json()['ticket']
            assert owner_detail['messages'][1]['author_role']=='admin'
            assert owner.patch(f'/api/support/tickets/{tid}/status',json={'status':'resolved'}).status_code==200
            assert user.get(f'/api/support/tickets/{tid}').json()['ticket']['status']=='resolved'
    finally: settings.email_verification_required=old


def test_user_cannot_read_or_reply_to_another_users_ticket():
    old=settings.email_verification_required; settings.email_verification_required=False
    try:
        with TestClient(app) as first, TestClient(app) as second:
            signup(first,'ticketfirst'); signup(second,'ticketsecond')
            r=first.post('/api/support/tickets',json={'topic':'general','subject':'A request','message':'Please help with this request.'})
            tid=r.json()['ticket']['id']
            assert second.get(f'/api/support/tickets/{tid}').status_code==404
            assert second.post(f'/api/support/tickets/{tid}/messages',json={'body':'Trying to access this ticket'}).status_code==404
            assert all(t['id']!=tid for t in second.get('/api/support/tickets').json()['items'])
    finally: settings.email_verification_required=old


def test_support_tickets_require_login():
    with TestClient(app) as c:
        assert c.get('/api/support/tickets').status_code==401
        assert c.post('/api/support/tickets',json={'subject':'Test ticket','message':'This is a test message.'}).status_code==401
