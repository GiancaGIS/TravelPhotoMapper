"""Store each provider's API key in the native OS credential store."""
import sys

from travel_photo_mapper.app_info import ORGANIZATION_NAME


def native_keyring():
    # Select only the OS backend. Never fall through to a file or null plugin.
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        vault = WinVaultKeyring()
        vault.persist = "local machine"
        return vault
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring
    elif sys.platform == "linux":
        from keyring.backends.SecretService import Keyring
    else:
        raise RuntimeError("No supported credential store")
    return Keyring()


class MapCredentials:
    def __init__(self):
        self._vault = None

    def _store(self):
        if self._vault is None:
            self._vault = native_keyring()
        return self._vault

    @staticmethod
    def _service(name):
        # Windows indexes generic credentials by target, not by username.
        return f"{ORGANIZATION_NAME}/basemap/{name}"

    def read(self, name):
        """Return None on access failure and an empty string for a missing key."""
        try:
            return self._store().get_password(self._service(name), name) or ""
        except Exception:
            # Native exceptions vary by OS and may contain sensitive details.
            return None

    def save(self, name, value):
        try:
            if value:
                self._store().set_password(self._service(name), name, value)
            else:
                stored = self.read(name)
                if stored is None:
                    return False
                if stored:
                    self._store().delete_password(self._service(name), name)
            return True
        except Exception:
            return False
