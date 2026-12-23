#!/usr/bin/env python3
from pathlib import Path
p = Path('Bot/src/bot.rs')
s = p.read_text(encoding='utf-8')
assert s.count('u.split("://", 1).nth(1)') == 1
s = s.replace('u.split("://", 1).nth(1)', 'u.split("://").nth(1)', 1)
p.write_text(s, encoding='utf-8')
print('split fix applied')
