from dataclasses import dataclass, field, KW_ONLY
from pathlib import Path

from wsgi_framework import ModelGroup, AUTOINCREMENT, App, Router, db, AppConfig

host = "localhost"
port = 5000

models = ModelGroup()
router = Router()

@models.register
@dataclass
class User:
    _: KW_ONLY
    id: int = field(metadata={"primary_key": True}, default=AUTOINCREMENT)
    name: str


@router.endpoint("/user/([0-9]+)")
def get_user(user: int):
    instance = db.select_one(User, user)
    return f"{instance.name} says Hello World!"


db_path = Path() / "project.db"
if db_path.is_file():
    db_path.unlink()

app = App(router, models, AppConfig(database_path=db_path))
app.create_tables()

with app.context():
    inserted = db.add(User(name="Test User"))

print(f"http://{host}:{port}/user/{inserted.id}")
app.run()
