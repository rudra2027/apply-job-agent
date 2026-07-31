"""Local dev helper: runs ONE scan cycle and exits, without starting the webhook server.

Useful for testing your config/resume/WhatsApp setup before deploying the full app.py
service. The webhook (needed for the Apply/Skip buttons and OTP relay to actually work)
only runs inside app.py — use this just to sanity check that scanning + tailoring + the
WhatsApp alert message itself work end to end.

Usage: python main.py
"""
from src.orchestrator import run_scan_cycle

if __name__ == "__main__":
    print("Running one scan cycle...")
    run_scan_cycle()
    print("Done. Check WhatsApp for any alerts.")
