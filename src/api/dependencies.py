"""FastAPI dependency wiring.

Database sessions are injected per request from here. In Step 5b (Bearer token auth),
the authentication dependency will also live in this module and be attached once to
the versioned router.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from core.db import get_session

DbSession = Annotated[Session, Depends(get_session)]
"""Transactional SQLAlchemy session scoped to a single HTTP request."""
