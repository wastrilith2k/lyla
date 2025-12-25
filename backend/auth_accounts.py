#!/usr/bin/env python3
"""
Quick authentication script for Gmail and Calendar
Run this to authenticate both accounts
"""
from main import get_gmail_service, get_calendar_service

print("=" * 60)
print("Lyla Account Authentication")
print("=" * 60)

# Account 1
print("\n[1/4] Authenticating Gmail for account1...")
try:
    gmail1 = get_gmail_service('account1')
    # Test it works
    gmail1.users().getProfile(userId='me').execute()
    print("✓ Gmail account1 authenticated successfully!")
except Exception as e:
    print(f"✗ Error: {e}")

print("\n[2/4] Authenticating Calendar for account1...")
try:
    cal1 = get_calendar_service('account1')
    # Test it works
    cal1.calendarList().list().execute()
    print("✓ Calendar account1 authenticated successfully!")
except Exception as e:
    print(f"✗ Error: {e}")

# Account 2
print("\n[3/4] Authenticating Gmail for account2...")
try:
    gmail2 = get_gmail_service('account2')
    # Test it works
    gmail2.users().getProfile(userId='me').execute()
    print("✓ Gmail account2 authenticated successfully!")
except Exception as e:
    print(f"✗ Error: {e}")

print("\n[4/4] Authenticating Calendar for account2...")
try:
    cal2 = get_calendar_service('account2')
    # Test it works
    cal2.calendarList().list().execute()
    print("✓ Calendar account2 authenticated successfully!")
except Exception as e:
    print(f"✗ Error: {e}")

print("\n" + "=" * 60)
print("Authentication complete!")
print("=" * 60)
