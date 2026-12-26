from pathlib import Path

p = Path('Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/api/rp_shop.py')
s = p.read_text(encoding='utf-8')
old = '''class ShopBase(DeclarativeBase):
    pass
'''
new = '''class ShopBase(DeclarativeBase):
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
'''
assert old in s, 'ShopBase not found'
assert '_UsersRef' not in s, 'stub already present'
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')
print('shop users stub added')
