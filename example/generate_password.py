"""Generate a password compatible with the VictoriaMetrics cluster role."""
import secrets

if __name__ == "__main__":
    print(secrets.token_hex(16))
