"""Run the real ASGI app against an isolated, empty user store for login tests."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.compiler import compiles


@compiles(ARRAY, "sqlite")
def compile_empty_role_arrays(_type, _compiler, **_kwargs):
    # The login rejection case needs an empty users table, never array operations.
    return "TEXT"


def main():
    with TemporaryDirectory() as directory:
        os.environ.update(
            PYTHON_DOTENV_DISABLED="1",
            DATABASE_URL=f"sqlite:///{Path(directory).as_posix()}/login.db",
            SECRET_KEY="temporary-local-login-test-key-32-chars",
            APP_ENV="test",
        )
        from app.database import engine
        from app.main import app
        from app.models import User

        try:
            User.__table__.create(engine)
            uvicorn.run(app, host="127.0.0.1", port=18081, lifespan="off")
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
