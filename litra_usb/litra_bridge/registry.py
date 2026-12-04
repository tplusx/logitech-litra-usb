"""Persist identifiers so previously discovered, unplugged lights stay unavailable."""

import json
import re
from hashlib import sha256
from os import fsync
from pathlib import Path
from uuid import uuid4

DEVICE_KEY = re.compile(r"litra_[a-f0-9]{24}")


def light_id(product_id: int, identity: str) -> str:
    digest = sha256(f"{product_id:04x}:{identity}".encode()).hexdigest()[:24]
    return f"litra_{digest}"


class Registry:
    def __init__(self, path: Path):
        self.path = path
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.installation = uuid4().hex
            self.known = set()
            self.duplicate_owners = {}
            self._save(self.known, self.duplicate_owners)
        else:
            installation = data["installation"]
            known = data["known"]
            owners = data.get("duplicate_owners", {})
            if (
                not re.fullmatch("[a-f0-9]{32}", installation)
                or not isinstance(known, list)
                or any(not DEVICE_KEY.fullmatch(key) for key in known)
                or not isinstance(owners, dict)
                or any(
                    key not in known or not DEVICE_KEY.fullmatch(port)
                    for key, port in owners.items()
                )
            ):
                raise ValueError("Invalid saved Litra device registry")
            self.installation = installation
            self.known = set(known)
            self.duplicate_owners = owners

    def _save(self, known: set[str], owners: dict[str, str]) -> None:
        temporary = self.path.with_suffix(".tmp")
        data = {
            "installation": self.installation,
            "known": sorted(known),
            "duplicate_owners": owners,
        }
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(data, file)
            file.flush()
            fsync(file.fileno())
        temporary.replace(self.path)

    def remember(self, key: str) -> None:
        if key not in self.known:
            updated = self.known | {key}
            self._save(updated, self.duplicate_owners)
            self.known = updated

    def remember_duplicate_owner(self, key: str, port: str) -> None:
        owners = self.duplicate_owners | {key: port}
        self._save(self.known, owners)
        self.duplicate_owners = owners
