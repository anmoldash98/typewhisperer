"""One owner credential. Call under Access.lock."""
import secrets
import time
from fido2.server import Fido2Server, reject_cross_origin
from fido2.webauthn import AttestedCredentialData, UserVerificationRequirement

class Passkeys:
    def __init__(self, host, path):
        self.path = path
        self.server = Fido2Server({"id": host.split(":")[0], "name": "Typewhisperer"},
                                  verify_origin=lambda origin: origin == "https://" + host,
                                  verify_top_origin=reject_cross_origin, timeout=60000)
        self.pending = {}

    def begin(self, register):
        if register == self.path.exists():
            raise ValueError
        uv = UserVerificationRequirement.REQUIRED
        if register:
            options, state = self.server.register_begin(
                {"name": "Typewhisperer owner", "displayName": "Typewhisperer owner", "id": secrets.token_bytes(32)},
                resident_key_requirement="required", authenticator_attachment="platform",
                user_verification=uv)
        else:
            options, state = self.server.authenticate_begin(user_verification=uv)
        ticket = secrets.token_urlsafe(24)
        if len(self.pending) >= 32:
            self.pending.pop(next(iter(self.pending)))
        self.pending[ticket] = (register, time.monotonic()+90, state)
        return {"ticket": ticket, **dict(options)}

    def finish(self, register, data):
        kind, until, state = self.pending.pop(data["ticket"])
        if register != kind or time.monotonic() >= until:
            raise ValueError
        credential = data["credential"]
        if register:
            auth = self.server.register_complete(state, credential)
            if not auth.credential_data or self.path.exists():
                raise ValueError
            tmp = self.path.with_suffix(".tmp")
            tmp.write_bytes(bytes(auth.credential_data))
            tmp.chmod(0o600)
            tmp.replace(self.path)
        else:
            saved = AttestedCredentialData(self.path.read_bytes())
            self.server.authenticate_complete(state, [saved], credential)
        self.pending.clear()
