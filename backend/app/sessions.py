"""In-memory session store. The student rank and chat history live here only, never in the database."""
import threading
import time
from dataclasses import dataclass, field

from app.orientation.engine import StudentProfile


@dataclass
class SessionState:
    history: list[dict] = field(default_factory=list)
    profile: StudentProfile | None = None
    last_seen: float = 0.0


class SessionStore:
    def __init__(self, ttl_seconds: float = 3600, clock=time.monotonic):
        self.ttl = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionState] = {}

    def get(self, session_id: str) -> SessionState:
        """Return the session (created on miss); expired sessions are purged first."""
        with self._lock:
            now = self._clock()
            for sid in [s for s, st in self._sessions.items() if now - st.last_seen >= self.ttl]:
                del self._sessions[sid]
            state = self._sessions.get(session_id)
            if state is None:
                state = self._sessions[session_id] = SessionState()
            state.last_seen = now
            return state

    def clear(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)


sessions = SessionStore()
