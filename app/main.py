from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from .config import settings
from .deps import require_role
from .limiting import limiter
from .models import Role, User
from .routers import admin, auth, portal

# Tables ab Alembic banata hai, yahan create_all nahi

app = FastAPI(title="DawaAlliaj API")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(portal.router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


# Role check ki misaal
@app.get("/patient/dashboard", tags=["demo"])
def patient_dashboard(user: User = Depends(require_role(Role.patient))):
    return {"message": f"Welcome {user.full_name}"}


@app.get("/doctor/dashboard", tags=["demo"])
def doctor_dashboard(user: User = Depends(require_role(Role.doctor))):
    return {"message": f"Welcome Dr. {user.full_name}"}