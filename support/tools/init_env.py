"""Create a local-only Compose password once. Helm manages its own Secret."""
from pathlib import Path
from secrets import token_hex

p = Path(__file__).resolve().parents[2] / ".env"
if p.exists():
    print("Keeping existing .env. Ensure MQ_PASS is set.")
else:
    with p.open("x", encoding="ascii") as f:
        f.write("MQ_PASS=" + token_hex(24) + "\n")
    print("Created .env. Keep it local.")
