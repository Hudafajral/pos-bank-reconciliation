from app.db.base import Base
from app.db.session import engine
# from app.models import *  # noqa: F401,F403
import app.db.all_models  # noqa: F401
def bootstrap() -> None:
    Base.metadata.create_all(bind=engine)
