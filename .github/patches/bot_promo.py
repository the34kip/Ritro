from pathlib import Path

p = Path('Bot/src/bot.rs')
s = p.read_text(encoding='utf-8')
old = 'const PROMO_EVERY: i64 = 20;'
new = 'const PROMO_EVERY: i64 = 10;'
assert old in s, 'PROMO_EVERY=20 not found'
s = s.replace(old, new, 1)

old2 = '''    if o.ok { app.commit_tick(chat, tick); }
'''
new2 = '''    if o.ok {
        if app.commit_tick(chat, tick) {
            // تبلیغ خودکار سایت بعد از هر ۱۰ استفاده (PROMO_EVERY) در همان چت
            let _ = api.send_message_plain(chat, PROMO_FA, None);
        }
    }
'''
assert old2 in s, 'commit_tick call not found'
s = s.replace(old2, new2, 1)
assert 'api.send_message_plain(chat, PROMO_FA, None)' in s
p.write_text(s, encoding='utf-8')
print('bot promo restored: every 10 uses')
